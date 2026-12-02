import asyncio
import json
import logging
import math
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

PERMANENT_HTTP_STATUSES = {400, 401, 403, 404}
_disabled_providers: set[str] = set()


@dataclass
class AIResponse:
    content: str
    parsed_json: Optional[Dict[str, Any]] = None
    provider: str = "local_fallback"
    model: str = "deterministic"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class TokenTracker:
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    requests_count: int = 0
    last_request_ts: float = 0.0
    history: List[Dict[str, Any]] = field(default_factory=list)

    def record(self, resp: AIResponse, service_name: str) -> None:
        self.total_prompt_tokens += resp.prompt_tokens
        self.total_completion_tokens += resp.completion_tokens
        self.requests_count += 1
        self.last_request_ts = time.time()
        self.history.append({
            "service": service_name,
            "provider": resp.provider,
            "model": resp.model,
            "tokens": resp.total_tokens,
            "ts": self.last_request_ts,
        })
        if len(self.history) > 100:
            self.history = self.history[-100:]


token_tracker = TokenTracker()


class AIProviderService:
    """Configurable AI provider supporting OpenAI, Gemini, and deterministic local fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def active_provider(self) -> str:
        provider = (self.settings.AI_PROVIDER or "local_fallback").lower()
        if provider in _disabled_providers:
            return "local_fallback"
        if provider == "openai" and self.settings.OPENAI_API_KEY:
            return "openai"
        if provider == "gemini" and self.settings.GEMINI_API_KEY:
            return "gemini"
        return "local_fallback"

    def _extract_json(self, text: str) -> Optional[Dict[str, Any]]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    return None
        return None

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        service_name: str = "generic",
        max_retries: int = 2,
    ) -> Optional[AIResponse]:
        provider = self.active_provider
        if provider == "local_fallback":
            return None

        last_err: Optional[Exception] = None
        for attempt in range(max_retries + 1):
            try:
                if provider == "openai":
                    resp = await self._call_openai_json(system_prompt, user_prompt)
                else:
                    resp = await self._call_gemini_json(system_prompt, user_prompt)
                token_tracker.record(resp, service_name)
                return resp
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                if status_code in PERMANENT_HTTP_STATUSES:
                    _disabled_providers.add(provider)
                    logger.warning(
                        "AI provider %s returned permanent HTTP %d for %s; disabling %s and falling back to local_fallback.",
                        provider,
                        status_code,
                        service_name,
                        provider,
                    )
                    return None
                last_err = exc
                logger.warning("AI call failed (%s attempt %d): HTTP %d", provider, attempt + 1, status_code)
            except Exception as exc:
                last_err = exc
                logger.warning("AI call failed (%s attempt %d): %s", provider, attempt + 1, type(exc).__name__)

            if attempt < max_retries:
                await asyncio.sleep(0.5 * (attempt + 1))

        logger.warning("AI provider %s exhausted retries (%s); using local_fallback.", provider, last_err)
        return None

    async def _call_openai_json(self, system_prompt: str, user_prompt: str) -> AIResponse:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.OPENAI_MODEL,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            r = await client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return AIResponse(
            content=content,
            parsed_json=self._extract_json(content),
            provider="openai",
            model=self.settings.OPENAI_MODEL,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
        )

    async def _call_gemini_json(self, system_prompt: str, user_prompt: str) -> AIResponse:
        model = self.settings.GEMINI_MODEL
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {
            "x-goog-api-key": self.settings.GEMINI_API_KEY,
            "Content-Type": "application/json",
        }
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            r = await client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()

        candidates = data.get("candidates", [])
        content = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            content = "".join(p.get("text", "") for p in parts)
        usage = data.get("usageMetadata", {})
        return AIResponse(
            content=content,
            parsed_json=self._extract_json(content),
            provider="gemini",
            model=model,
            prompt_tokens=usage.get("promptTokenCount", 0),
            completion_tokens=usage.get("candidatesTokenCount", 0),
            total_tokens=usage.get("totalTokenCount", 0),
        )

    async def get_embedding(self, text: str) -> List[float]:
        provider = self.active_provider
        clean_text = (text or "").strip()[:8000]
        if not clean_text:
            return []

        if provider == "openai":
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    r = await client.post(
                        "https://api.openai.com/v1/embeddings",
                        headers={"Authorization": f"Bearer {self.settings.OPENAI_API_KEY}"},
                        json={"model": self.settings.OPENAI_EMBEDDING_MODEL, "input": clean_text},
                    )
                    r.raise_for_status()
                    return r.json()["data"][0]["embedding"]
            except Exception as exc:
                logger.warning("OpenAI embedding failed, falling back to local: %s", type(exc).__name__)

        if provider == "gemini":
            try:
                model = self.settings.GEMINI_EMBEDDING_MODEL
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:embedContent"
                headers = {
                    "x-goog-api-key": self.settings.GEMINI_API_KEY,
                    "Content-Type": "application/json",
                }
                async with httpx.AsyncClient(timeout=30.0) as client:
                    r = await client.post(url, headers=headers, json={"content": {"parts": [{"text": clean_text}]}})
                    r.raise_for_status()
                    return r.json()["embedding"]["values"]
            except Exception as exc:
                logger.warning("Gemini embedding failed, falling back to local: %s", type(exc).__name__)

        return []

    @staticmethod
    def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
        if not vec_a or not vec_b or len(vec_a) != len(vec_b):
            return 0.0
        dot = sum(a * b for a, b in zip(vec_a, vec_b))
        norm_a = math.sqrt(sum(a * a for a in vec_a))
        norm_b = math.sqrt(sum(b * b for b in vec_b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return max(0.0, min(1.0, dot / (norm_a * norm_b)))

    @staticmethod
    def lexical_cosine_similarity(text_a: str, text_b: str) -> float:
        tokens_a = re.findall(r"[a-z0-9\+\#\.]+", (text_a or "").lower())
        tokens_b = re.findall(r"[a-z0-9\+\#\.]+", (text_b or "").lower())
        if not tokens_a or not tokens_b:
            return 0.0
        ca = Counter(tokens_a)
        cb = Counter(tokens_b)
        common = set(ca.keys()) & set(cb.keys())
        dot = sum(ca[k] * cb[k] for k in common)
        na = math.sqrt(sum(v * v for v in ca.values()))
        nb = math.sqrt(sum(v * v for v in cb.values()))
        if na == 0 or nb == 0:
            return 0.0
        return max(0.0, min(1.0, dot / (na * nb)))
