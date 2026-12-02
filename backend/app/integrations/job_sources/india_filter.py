import re
from dataclasses import dataclass
from typing import Tuple

INDIAN_CITIES = {
    "hyderabad": "Hyderabad",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "chennai": "Chennai",
    "mumbai": "Mumbai",
    "pune": "Pune",
    "delhi ncr": "Delhi NCR",
    "delhi": "Delhi NCR",
    "new delhi": "Delhi NCR",
    "noida": "Delhi NCR",
    "gurugram": "Delhi NCR",
    "gurgaon": "Delhi NCR",
    "visakhapatnam": "Visakhapatnam",
    "vizag": "Visakhapatnam",
    "vijayawada": "Vijayawada",
    "kolkata": "Kolkata",
    "ahmedabad": "Ahmedabad",
    "jaipur": "Jaipur",
    "kochi": "Kochi",
    "thiruvananthapuram": "Thiruvananthapuram",
    "trivandrum": "Thiruvananthapuram",
    "coimbatore": "Coimbatore",
    "indore": "Indore",
    "chandigarh": "Chandigarh",
    "bhubaneswar": "Bhubaneswar",
    "nagpur": "Nagpur",
    "surat": "Surat",
    "lucknow": "Lucknow",
    "vadodara": "Vadodara",
    "mysuru": "Mysuru",
    "mysore": "Mysuru",
    "tirupati": "Tirupati",
    "guntur": "Guntur",
}

INDIAN_STATES = {
    "telangana", "karnataka", "tamil nadu", "maharashtra", "andhra pradesh",
    "uttar pradesh", "haryana", "west bengal", "gujarat", "kerala", "rajasthan",
    "madhya pradesh", "odisha", "punjab", "bihar", "assam",
}

NON_INDIA_MARKERS = [
    "usa", "united states", "u.s.", "us only", "uk", "united kingdom",
    "canada", "germany", "france", "spain", "netherlands", "poland",
    "australia", "new zealand", "singapore", "dubai", "uae", "saudi",
    "europe", "eu only", "emea", "latam", "north america", "americas",
    "san francisco", "new york", "seattle", "austin", "london", "berlin",
    "toronto", "vancouver", "tokyo", "japan", "brazil", "mexico",
]

RELOCATION_OUTSIDE_INDIA_PATTERNS = [
    r"relocat(?:e|ion)\s+(?:to|outside)\s+(?:the\s+)?(?:us|usa|uk|europe|canada|germany|singapore|dubai|uae|australia)",
    r"must\s+be\s+(?:located|residing|authorized)\s+in\s+(?:the\s+)?(?:us|usa|uk|eu|europe|canada|australia)",
]


CITY_TO_STATE = {
    "Hyderabad": "Telangana",
    "Bengaluru": "Karnataka",
    "Mysuru": "Karnataka",
    "Chennai": "Tamil Nadu",
    "Coimbatore": "Tamil Nadu",
    "Mumbai": "Maharashtra",
    "Pune": "Maharashtra",
    "Nagpur": "Maharashtra",
    "Delhi NCR": "Delhi NCR",
    "Visakhapatnam": "Andhra Pradesh",
    "Vijayawada": "Andhra Pradesh",
    "Tirupati": "Andhra Pradesh",
    "Guntur": "Andhra Pradesh",
    "Kolkata": "West Bengal",
    "Ahmedabad": "Gujarat",
    "Surat": "Gujarat",
    "Vadodara": "Gujarat",
    "Jaipur": "Rajasthan",
    "Kochi": "Kerala",
    "Thiruvananthapuram": "Kerala",
    "Indore": "Madhya Pradesh",
    "Chandigarh": "Chandigarh",
    "Bhubaneswar": "Odisha",
    "Lucknow": "Uttar Pradesh",
}


@dataclass
class IndiaLocationValidation:
    is_india_verified: bool
    country: str
    city: str
    normalized_location: str
    rejection_reason: str = ""
    state: str = ""


def validate_india_location(
    location: str,
    title: str = "",
    description: str = "",
) -> IndiaLocationValidation:
    """Strictly verify whether an opportunity is located in India or explicitly open to India residents."""
    raw_loc = (location or "").strip()
    loc_low = raw_loc.lower()
    combined_low = f"{raw_loc} {title} {description[:1500]}".lower()

    if not raw_loc:
        return IndiaLocationValidation(False, "", "", "", "Location is missing.")

    # Reject explicit relocation outside India
    for pat in RELOCATION_OUTSIDE_INDIA_PATTERNS:
        if re.search(pat, combined_low):
            return IndiaLocationValidation(False, "", "", raw_loc, "Requires location or relocation outside India.")

    # Check if an Indian city is explicitly present in location
    matched_city = ""
    for key, canonical in INDIAN_CITIES.items():
        if re.search(rf"(?<![a-z]){re.escape(key)}(?![a-z])", loc_low):
            matched_city = canonical
            break

    has_india_in_loc = bool(
        matched_city
        or re.search(r"(?<![a-z])india(?![a-z])", loc_low)
        or re.search(r"(?:,\s*|\b)(?:in|ind)\b$", loc_low)
        or any(re.search(rf"(?<![a-z]){re.escape(st)}(?![a-z])", loc_low) for st in INDIAN_STATES)
    )

    # Check for non-India markers in the location string itself
    has_non_india_in_loc = any(
        re.search(rf"(?<![a-z]){re.escape(m)}(?![a-z])", loc_low) for m in NON_INDIA_MARKERS
    )

    if has_non_india_in_loc and not has_india_in_loc:
        return IndiaLocationValidation(False, "", "", raw_loc, f"Non-India location: {raw_loc}")

    if has_india_in_loc:
        norm = f"{matched_city}, India" if matched_city else ("Remote, India" if "remote" in loc_low or "work from home" in loc_low else raw_loc)
        if "india" not in norm.lower():
            norm = f"{norm}, India"
        state = CITY_TO_STATE.get(matched_city, "")
        return IndiaLocationValidation(True, "India", matched_city, norm, state=state)

    # Remote / APAC jobs explicitly open to India-based candidates in description or title
    is_generic_remote = any(
        k in loc_low for k in ("remote", "work from home", "wfh", "anywhere", "apac", "asia")
    )
    india_remote_patterns = (
        r"remote\s+(?:in|within|from)\s+india",
        r"(?:open|available)\s+to\s+(?:candidates\s+in\s+)?india",
        r"india[-\s]?based\s+candidates",
        r"work\s+from\s+home\s*[-–,]?\s*india",
        r"location\s*:\s*[^.\n]*\bindia\b",
    )
    if is_generic_remote and not has_non_india_in_loc and any(re.search(p, combined_low) for p in india_remote_patterns):
        return IndiaLocationValidation(True, "India", "", "Remote, India", state="")

    # Ambiguous remote (e.g. "Remote", "Anywhere", "Worldwide") without explicit India mention -> exclude
    return IndiaLocationValidation(
        False,
        "",
        "",
        raw_loc,
        f"Location '{raw_loc}' does not explicitly specify India.",
    )
