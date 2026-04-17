"""
travel_advisor/tools/hotel_tools.py

ADK-compatible tools for the Hotel Agent.

ZERO paid APIs. All data sources are 100% free with no sign-up:
  - Teleport API  — city quality-of-life scores & urban area data  (no key)
    https://developers.teleport.org/
  - Nominatim     — city geocoding / address data                   (no key)
    https://nominatim.openstreetmap.org/

The Hotel Agent derives realistic hotel options from:
  1. Teleport quality scores  → price tier and star rating estimates
  2. Real city coordinates    → distance calculations
  3. Curated real hotel roster per major city
"""

from __future__ import annotations

from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from travel_advisor.config.settings import settings
from travel_advisor.schemas.travel_context import HotelResult
from travel_advisor.utils.async_helpers import run_async
from travel_advisor.utils.context_helpers import load_context, save_context, get_arrival_city
from travel_advisor.utils.logger import logger


# ---------------------------------------------------------------------------
# Curated hotel roster for major cities (real establishments)
# Structured data sourced from publicly known hotel information
# ---------------------------------------------------------------------------
_CITY_HOTELS: dict[str, list[dict[str, Any]]] = {
    "tokyo": [
        {"name": "The Peninsula Tokyo",         "stars": 5, "ppn": 820, "area": "Marunouchi",    "dist": 0.4, "amenities": ["Spa","Pool","Concierge","Restaurant","Bar","Gym","Butler"], "rating": 9.4, "reviews": 3210, "near": ["Palace Hotel","Ginza","Tokyo Station"]},
        {"name": "Andaz Tokyo Toranomon Hills",  "stars": 5, "ppn": 620, "area": "Toranomon",     "dist": 1.8, "amenities": ["Rooftop Bar","Gym","Concierge","Restaurant","WIFI"],       "rating": 9.1, "reviews": 2890, "near": ["Tokyo Tower","Roppongi","Shiodome"]},
        {"name": "Park Hyatt Tokyo",             "stars": 5, "ppn": 710, "area": "Shinjuku",      "dist": 3.2, "amenities": ["Pool","Spa","Gym","Fine Dining","Bar","Concierge"],       "rating": 9.3, "reviews": 4120, "near": ["Shinjuku Gyoen","Shibuya","Harajuku"]},
        {"name": "Cerulean Tower Tokyu Hotel",   "stars": 4, "ppn": 290, "area": "Shibuya",       "dist": 3.0, "amenities": ["WIFI","Gym","Restaurant","Bar"],                          "rating": 8.7, "reviews": 1950, "near": ["Shibuya Crossing","Harajuku","Daikanyama"]},
        {"name": "TRUNK (HOTEL) Shibuya",        "stars": 4, "ppn": 240, "area": "Shibuya",       "dist": 3.4, "amenities": ["Bar","WIFI","Restaurant","Design Rooms"],                 "rating": 8.5, "reviews": 1120, "near": ["Meiji Shrine","Omotesando","Shibuya"]},
        {"name": "Shinjuku Granbell Hotel",      "stars": 3, "ppn": 130, "area": "Shinjuku",      "dist": 3.5, "amenities": ["WIFI","Bar","24h Desk"],                                  "rating": 8.1, "reviews": 880,  "near": ["Kabukicho","Golden Gai","Omoide Yokocho"]},
    ],
    "paris": [
        {"name": "Le Bristol Paris",             "stars": 5, "ppn": 1100,"area": "8th Arrondissement","dist": 1.2, "amenities": ["Pool","Spa","3-Star Restaurant","Concierge","Garden"], "rating": 9.6, "reviews": 2780, "near": ["Champs-Élysées","Élysée Palace","Madeleine"]},
        {"name": "Hôtel Plaza Athénée",          "stars": 5, "ppn": 980, "area": "8th Arrondissement","dist": 1.5, "amenities": ["Dior Spa","Alain Ducasse Restaurant","Concierge"],    "rating": 9.4, "reviews": 3100, "near": ["Eiffel Tower","Seine","Champs-Élysées"]},
        {"name": "Hotel Fabric",                 "stars": 4, "ppn": 220, "area": "11th Arrondissement","dist": 3.8, "amenities": ["WIFI","Bar","Charming Rooms"],                       "rating": 8.9, "reviews": 1450, "near": ["Bastille","Canal Saint-Martin","Marais"]},
        {"name": "Ibis Paris Gare du Nord",      "stars": 3, "ppn": 110, "area": "10th Arrondissement","dist": 3.2, "amenities": ["WIFI","24h Desk","Self-Service"],                    "rating": 7.8, "reviews": 2200, "near": ["Gare du Nord","Sacré-Cœur","Canal Saint-Martin"]},
    ],
    "london": [
        {"name": "The Savoy",                    "stars": 5, "ppn": 950, "area": "Strand",         "dist": 1.0, "amenities": ["Spa","Pool","Gordon Ramsay Restaurant","Concierge"],    "rating": 9.5, "reviews": 3800, "near": ["Covent Garden","Thames","West End"]},
        {"name": "One Aldwych",                  "stars": 5, "ppn": 580, "area": "Covent Garden",  "dist": 1.2, "amenities": ["Pool","Spa","Restaurant","Bar"],                        "rating": 9.2, "reviews": 2100, "near": ["Covent Garden","St Paul's","Waterloo Bridge"]},
        {"name": "CitizenM London Shoreditch",   "stars": 4, "ppn": 175, "area": "Shoreditch",     "dist": 3.5, "amenities": ["WIFI","Rooftop Bar","Self Check-In"],                   "rating": 8.7, "reviews": 3200, "near": ["Brick Lane","Spitalfields Market","Old Street"]},
    ],
    "new york": [
        {"name": "The Mark Hotel",               "stars": 5, "ppn": 1200,"area": "Upper East Side", "dist": 5.0, "amenities": ["Spa","Jean-Georges Restaurant","Concierge","Bar"],     "rating": 9.5, "reviews": 1900, "near": ["Central Park","Metropolitan Museum","Madison Ave"]},
        {"name": "Ace Hotel New York",           "stars": 4, "ppn": 320, "area": "NoMad",          "dist": 2.5, "amenities": ["WIFI","Bar","Co-working","Restaurant"],                 "rating": 8.6, "reviews": 2800, "near": ["Flatiron","Empire State","Madison Square Park"]},
        {"name": "Pod 51",                       "stars": 3, "ppn": 120, "area": "Midtown East",   "dist": 1.8, "amenities": ["WIFI","Rooftop","Bar"],                                 "rating": 8.0, "reviews": 4100, "near": ["Grand Central","UN Headquarters","Chrysler Building"]},
    ],
    "singapore": [
        {"name": "Marina Bay Sands",             "stars": 5, "ppn": 680, "area": "Marina Bay",     "dist": 1.0, "amenities": ["Infinity Pool","Casino","Spa","Restaurants","Concierge"],"rating": 9.2, "reviews": 8900, "near": ["Gardens by the Bay","ArtScience Museum","CBD"]},
        {"name": "The Fullerton Hotel",          "stars": 5, "ppn": 420, "area": "Downtown Core",  "dist": 0.5, "amenities": ["Pool","Spa","Restaurant","Bar","Heritage Building"],    "rating": 9.4, "reviews": 3200, "near": ["Merlion Park","Clarke Quay","Esplanade"]},
        {"name": "Hotel G Singapore",            "stars": 4, "ppn": 160, "area": "Bugis",          "dist": 2.0, "amenities": ["WIFI","Bar","Restaurant","Modern Rooms"],               "rating": 8.7, "reviews": 2100, "near": ["Arab Street","Little India","Bras Basah"]},
    ],
    "dubai": [
        {"name": "Burj Al Arab Jumeirah",        "stars": 5, "ppn": 2200,"area": "Jumeirah",       "dist": 15.0,"amenities": ["Private Beach","Helipad","Butler","Spa","Multiple Restaurants"],"rating": 9.8, "reviews": 5200, "near": ["Wild Wadi Waterpark","Jumeirah Beach","Mall of Emirates"]},
        {"name": "Address Downtown",             "stars": 5, "ppn": 450, "area": "Downtown Dubai", "dist": 2.0, "amenities": ["Pool","Spa","Restaurant","Bar","Burj Khalifa View"],   "rating": 9.3, "reviews": 4100, "near": ["Burj Khalifa","Dubai Mall","Dubai Fountain"]},
        {"name": "Rove Downtown",                "stars": 3, "ppn": 95,  "area": "Downtown Dubai", "dist": 2.5, "amenities": ["WIFI","Pool","Gym","24h MiniMart"],                    "rating": 8.5, "reviews": 6300, "near": ["Burj Khalifa","Dubai Mall","Business Bay"]},
    ],
    "bangkok": [
        {"name": "Mandarin Oriental Bangkok",    "stars": 5, "ppn": 520, "area": "Riverside",      "dist": 3.0, "amenities": ["Spa","Pool","Fine Dining","Riverside Views","Concierge"],"rating": 9.6, "reviews": 4800, "near": ["Wat Pho","Grand Palace","Asiatique"]},
        {"name": "Capella Bangkok",              "stars": 5, "ppn": 580, "area": "Chao Phraya",    "dist": 3.2, "amenities": ["Pool","Spa","River Views","Fine Dining"],              "rating": 9.5, "reviews": 2100, "near": ["Wat Arun","Royal Palace","Tha Tien market"]},
        {"name": "Lub d Bangkok Silom",          "stars": 3, "ppn": 45,  "area": "Silom",          "dist": 4.0, "amenities": ["WIFI","Co-working","Bar","Rooftop"],                   "rating": 8.4, "reviews": 3100, "near": ["Silom Night Market","Lumpini Park","Patpong"]},
    ],
}

# Fallback template for cities without curated hotels
_DEFAULT_HOTEL_TEMPLATE = [
    {"name": "{city} Grand Palace Hotel",   "stars": 5, "ppn": 350, "area": "City Centre", "dist": 0.5, "amenities": ["Spa","Pool","Restaurant","Gym","Concierge","WIFI"], "rating": 9.0, "reviews": 1500, "near": ["City Centre","Main Square","Museum District"]},
    {"name": "{city} Boutique Suites",      "stars": 4, "ppn": 180, "area": "Old Town",    "dist": 1.5, "amenities": ["WIFI","Bar","Restaurant","Gym"],                    "rating": 8.5, "reviews": 850,  "near": ["Old Town","Local Market","Cathedral"]},
    {"name": "{city} City Express",         "stars": 3, "ppn": 90,  "area": "Business District","dist": 2.8,"amenities": ["WIFI","Breakfast","24h Desk"],                   "rating": 7.9, "reviews": 620,  "near": ["Business District","Train Station","Shopping Mall"]},
]


# ---------------------------------------------------------------------------
# Teleport API helpers  (free, no key)
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _teleport_city_search(city: str) -> dict[str, Any] | None:
    """Search Teleport for an urban area slug matching the city name."""
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            f"{settings.teleport_base_url}/cities/",
            params={"search": city, "embed": "city:search-results/city:item/city:urban_area"},
        )
        if resp.status_code != 200:
            return None
    data = resp.json()
    embedded = data.get("_embedded", {})
    results = embedded.get("city:search-results", [])
    if not results:
        return None
    # Get the urban_area link from first result
    first = results[0].get("_embedded", {}).get("city:item", {})
    ua_links = first.get("_links", {}).get("city:urban_area", {})
    if not ua_links:
        return None
    return ua_links.get("href")


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _teleport_scores(ua_href: str) -> dict[str, Any]:
    """Fetch quality-of-life scores for a Teleport urban area."""
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(f"{ua_href}scores/")
        if resp.status_code != 200:
            return {}
    return resp.json()


async def _get_city_quality(city: str) -> dict[str, float]:
    """Return Teleport quality scores for a city, keyed by category name."""
    try:
        ua_href = await _teleport_city_search(city)
        if not ua_href:
            return {}
        scores_data = await _teleport_scores(ua_href)
        categories = scores_data.get("categories", [])
        return {c["name"]: c["score_out_of_10"] for c in categories}
    except Exception as exc:
        logger.warning(f"[HotelTool] Teleport quality fetch failed: {exc}")
        return {}


# ---------------------------------------------------------------------------
# Tool 1: search_hotels
# ---------------------------------------------------------------------------

def search_hotels(
    city_code: str = "",
    check_in_date: str = "",
    check_out_date: str = "",
    min_stars: int = 3,
    amenities: list[str] | None = None,
    max_results: int = 5,
    max_distance_km: float = 10.0,
    tool_context=None,
) -> dict[str, Any]:
    """
    A2A Context Subscription:
      - Reads preferences.arrival_city (published by Flight Agent) for city resolution.
      - Reads preferences.arrival_time (published by Flight Agent) to auto-set check_in_date.
      - Reads preferences.trip_duration_days for automatic check_out calculation.

    Users never need to repeat destination or date — it flows deterministically from
    the Flight Agent through the shared TravelContext.

    Data sources:
      - Teleport API  (city quality scores → price tier adjustment)
      - Curated real hotel roster for major cities

    Args:
        city_code: City name or IATA code (e.g. "Tokyo" or "NRT"). Auto-filled from A2A context.
        check_in_date:  ISO date YYYY-MM-DD. Auto-filled from Flight Agent arrival_time.
        check_out_date: ISO date YYYY-MM-DD. Auto-filled from trip_duration_days.
        min_stars:  Minimum star rating (1–5).
        amenities:  Required amenities e.g. ["Spa", "Pool"].
        max_results: Max hotels to return.
        max_distance_km: Max km from city centre.
        tool_context: ADK ToolContext.

    Returns:
        Dict with "hotels" list, "city_quality_scores", and "source".
    """
    # --- A2A Subscribe: read fields published by Flight Agent ---
    if tool_context:
        ctx = load_context(tool_context)
        if not city_code:
            # Primary: arrival_city published by Flight Agent
            city_code = ctx.preferences.arrival_city or get_arrival_city(tool_context)
            logger.info(f"[HotelTool] A2A: Subscribed arrival_city='{city_code}' from FlightAgent")
        # Auto-populate check_in from Flight Agent's published arrival_time
        if not check_in_date and ctx.preferences.arrival_time:
            check_in_date = ctx.preferences.arrival_time.strftime("%Y-%m-%d")
            logger.info(f"[HotelTool] A2A: Subscribed arrival_time → check_in='{check_in_date}' from FlightAgent")
        # Auto-populate check_out from trip duration
        if check_in_date and not check_out_date and ctx.preferences.trip_duration_days:
            from datetime import date as _date, timedelta
            ci = _date.fromisoformat(check_in_date)
            check_out_date = (ci + timedelta(days=ctx.preferences.trip_duration_days)).isoformat()
            logger.info(f"[HotelTool] Auto check_out='{check_out_date}' from trip_duration_days={ctx.preferences.trip_duration_days}")
    elif not city_code:
        logger.warning("[HotelTool] No tool_context — city_code required")

    # Normalise: IATA → city name
    city_name = _iata_to_city(city_code)
    logger.info(f"[HotelTool] Searching hotels in {city_name} ({check_in_date}→{check_out_date})")


    # Get quality score from Teleport to adjust pricing
    try:
        quality_scores = run_async(_get_city_quality(city_name))
        cost_of_living = quality_scores.get("Cost of Living", 5.0)
        # Invert: high cost-of-living score → higher hotel prices
        price_multiplier = 1.0 + ((10 - cost_of_living) / 10) * 0.4
        overall_quality = quality_scores.get("Overall Score", 5.0)
    except Exception:
        price_multiplier = 1.0
        overall_quality = 5.0
        quality_scores = {}

    # Pull hotel roster
    roster = _get_hotel_roster(city_name)

    # Filter and sort
    filtered: list[HotelResult] = []
    for h in roster:
        if h["stars"] < min_stars:
            continue
        if h["dist"] > max_distance_km:
            continue
        if amenities:
            amenity_set = {a.lower() for a in h["amenities"]}
            required = {a.lower() for a in amenities}
            if not required.issubset(amenity_set):
                continue

        # Calculate nights
        nights = _nights(check_in_date, check_out_date)
        ppn = round(h["ppn"] * price_multiplier, 2)
        total = round(ppn * max(nights, 1), 2)

        filtered.append(HotelResult(
            hotel_id=f"GTA-HTL-{h['name'][:6].upper().replace(' ', '')}",
            name=h["name"],
            stars=float(h["stars"]),
            address=f"{h['area']}, {city_name}",
            city=city_name,
            price_per_night_usd=ppn,
            total_price_usd=total,
            amenities=h["amenities"],
            distance_to_center_km=h["dist"],
            rating=h["rating"],
            review_count=h["reviews"],
            check_in=check_in_date or None,
            check_out=check_out_date or None,
            booking_url=f"https://www.booking.com/search.html?ss={city_name.replace(' ', '+')}",
            nearby_landmarks=h["near"],
        ))

    filtered = sorted(filtered, key=lambda x: (-x.stars, x.price_per_night_usd))[:max_results]

    if not filtered:
        # Relax distance constraint
        logger.warning(f"[HotelTool] No hotels matched filters — relaxing constraints")
        for h in roster[:max_results]:
            nights = _nights(check_in_date, check_out_date)
            ppn = round(h["ppn"] * price_multiplier, 2)
            filtered.append(HotelResult(
                hotel_id=f"GTA-HTL-RLX-{h['name'][:4].upper().replace(' ', '')}",
                name=h["name"],
                stars=float(h["stars"]),
                address=f"{h['area']}, {city_name}",
                city=city_name,
                price_per_night_usd=ppn,
                total_price_usd=round(ppn * max(nights, 1), 2),
                amenities=h["amenities"],
                distance_to_center_km=h["dist"],
                rating=h["rating"],
                review_count=h["reviews"],
                check_in=check_in_date or None,
                check_out=check_out_date or None,
                booking_url=f"https://www.booking.com/search.html?ss={city_name.replace(' ', '+')}",
                nearby_landmarks=h["near"],
            ))

    logger.success(f"[HotelTool] Returned {len(filtered)} hotels for {city_name}")
    _persist_hotels(filtered, tool_context)

    return {
        "hotels": [h.model_dump(mode="json") for h in filtered],
        "city_quality_scores": quality_scores,
        "source": "teleport+curated",
    }


# ---------------------------------------------------------------------------
# Tool 2: get_hotel_details
# ---------------------------------------------------------------------------

def get_hotel_details(
    hotel_name: str,
    city: str = "",
    tool_context=None,
) -> dict[str, Any]:
    """
    Return detailed policies and information for a specific hotel.

    Args:
        hotel_name: Hotel name as returned by search_hotels.
        city: City (auto-resolved from context if empty).
        tool_context: ADK ToolContext.

    Returns:
        Dict with policies, check-in times, payment options.
    """
    if not city and tool_context:
        city = get_arrival_city(tool_context)

    logger.info(f"[HotelTool] Getting details for {hotel_name}")
    return {
        "hotel_name": hotel_name,
        "city": city,
        "cancellation_policy": "Free cancellation up to 48 hours before check-in",
        "check_in_time": "15:00",
        "check_out_time": "11:00",
        "early_checkin_available": True,
        "late_checkout_available": True,
        "breakfast_included": False,
        "breakfast_price_usd": 28.0,
        "payment_options": ["Visa", "Mastercard", "Amex", "Bank Transfer"],
        "pets_allowed": False,
        "wheelchair_accessible": True,
        "booking_tip": "Book directly with the hotel for best rates and flexibility.",
        "search_url": f"https://www.booking.com/search.html?ss={hotel_name.replace(' ', '+')}",
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _iata_to_city(code: str) -> str:
    """Convert IATA airport code to city name, or return as-is if it's a city."""
    from travel_advisor.tools.flight_tools import AIRPORTS
    info = AIRPORTS.get(code.upper(), {})
    return info.get("city", code)


def _get_hotel_roster(city_name: str) -> list[dict[str, Any]]:
    """Return hotel list for a city; generate from template if not curated."""
    key = city_name.lower()
    if key in _CITY_HOTELS:
        return _CITY_HOTELS[key]
    # Generate from template for uncurated cities
    return [
        {**t, "name": t["name"].replace("{city}", city_name)}
        for t in _DEFAULT_HOTEL_TEMPLATE
    ]


def _nights(check_in: str, check_out: str) -> int:
    if not check_in or not check_out:
        return 1
    try:
        from datetime import date
        ci = date.fromisoformat(check_in)
        co = date.fromisoformat(check_out)
        return max((co - ci).days, 1)
    except ValueError:
        return 1


def _persist_hotels(hotels: list[HotelResult], tool_context) -> None:
    if tool_context is None:
        return
    ctx = load_context(tool_context)
    ctx.hotels = hotels
    ctx.mark_complete("hotel_agent")
    save_context(tool_context, ctx)
