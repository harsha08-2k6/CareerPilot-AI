import time
from collections import defaultdict
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    analytics,
    applications,
    ats,
    auth,
    automation,
    email,
    interviews,
    jobs,
    profile,
    resumes,
)
from app.core.config import get_settings
from app.core.database import Base, engine, ensure_schema_columns
import app.models  # noqa: F401

settings = get_settings()

# Simple in-memory sliding-window rate limiter per client IP
_rate_buckets: dict[str, list[float]] = defaultdict(list)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="AI-Powered Internship & Job Discovery, Resume Matching & Application Automation Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - 60.0
        bucket = [ts for ts in _rate_buckets[ip] if ts > window_start]
        if len(bucket) >= settings.RATE_LIMIT_REQUESTS_PER_MINUTE:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Rate limit exceeded. Please wait before retrying."},
            )
        bucket.append(now)
        _rate_buckets[ip] = bucket
    return await call_next(request)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "ai_provider": settings.AI_PROVIDER,
        "demo_mode": settings.DEMO_MODE,
    }


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(resumes.router)
app.include_router(ats.router)
app.include_router(jobs.router)
app.include_router(applications.router)
app.include_router(automation.router)
app.include_router(email.router)
app.include_router(interviews.router)
app.include_router(analytics.router)
