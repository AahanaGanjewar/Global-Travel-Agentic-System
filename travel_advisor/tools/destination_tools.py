"""
travel_advisor/tools/destination_tools.py

ADK-compatible tools for the Destination & Attraction Agent.

ZERO paid APIs. All data sources are 100% free with no sign-up:
  - Wikipedia REST API      — city summaries & historical context  (no key)
    https://en.wikipedia.org/api/rest_v1/
  - Wikivoyage MediaWiki    — travel guides, culture tips          (no key)
    https://en.wikivoyage.org/w/api.php
  - REST Countries API      — country metadata, languages, flag    (no key)
    https://restcountries.com/v3.1/
  - Teleport API            — city quality scores & urban areas    (no key)
    https://developers.teleport.org/
  - Nominatim               — geocoding                            (no key)
    https://nominatim.openstreetmap.org/
"""

from __future__ import annotations

import re
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from travel_advisor.config.settings import settings
from travel_advisor.schemas.travel_context import Attraction, DestinationInfo
from travel_advisor.utils.async_helpers import run_async
from travel_advisor.utils.context_helpers import load_context, save_context, get_arrival_city
from travel_advisor.utils.logger import logger


# ---------------------------------------------------------------------------
# Wikipedia REST — page summary  (no key)
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _wikipedia_summary(title: str) -> str:
    """Fetch the introductory summary paragraph for a Wikipedia article."""
    url = f"{settings.wikipedia_rest_url}/page/summary/{title.replace(' ', '_')}"
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(url, headers={"User-Agent": settings.nominatim_user_agent})
        if resp.status_code == 404:
            return ""
        resp.raise_for_status()
    data = resp.json()
    return data.get("extract", "")


# ---------------------------------------------------------------------------
# Wikivoyage — destination travel guide  (no key)
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _wikivoyage_intro(city: str) -> str:
    """Fetch the lead section of a Wikivoyage article for a city."""
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            settings.wikivoyage_api_url,
            params={
                "action": "query",
                "titles": city,
                "prop": "extracts",
                "exintro": True,
                "explaintext": True,
                "format": "json",
                "formatversion": 2,
            },
        )
        if resp.status_code != 200:
            return ""
    pages = resp.json().get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return ""
    text = pages[0].get("extract", "")
    # Keep first 600 chars — practical travel intro
    return text[:600].strip() if text else ""


# ---------------------------------------------------------------------------
# REST Countries — country metadata  (no key)
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _rest_countries_info(country_name: str) -> dict[str, Any]:
    """Fetch country metadata from REST Countries API."""
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            f"{settings.rest_countries_url}/name/{country_name}",
            params={"fields": "name,capital,currencies,languages,flags,region,population,timezones"},
        )
        if resp.status_code != 200:
            return {}
    data = resp.json()
    if isinstance(data, list) and data:
        return data[0]
    return {}


# ---------------------------------------------------------------------------
# Teleport — city quality of life  (no key)
# ---------------------------------------------------------------------------

async def _teleport_city_info(city: str) -> dict[str, Any]:
    """Fetch quality-of-life breakdown from Teleport."""
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
            # Step 1: find urban area href
            r1 = await client.get(
                f"{settings.teleport_base_url}/cities/",
                params={"search": city, "embed": "city:search-results/city:item/city:urban_area"},
            )
            if r1.status_code != 200:
                return {}
            results = r1.json().get("_embedded", {}).get("city:search-results", [])
            if not results:
                return {}
            ua_link = (results[0]
                       .get("_embedded", {})
                       .get("city:item", {})
                       .get("_links", {})
                       .get("city:urban_area", {})
                       .get("href", ""))
            if not ua_link:
                return {}

            # Step 2: fetch scores
            r2 = await client.get(f"{ua_link}scores/")
            if r2.status_code != 200:
                return {}
            scores = r2.json()

            # Step 3: fetch details (short description)
            r3 = await client.get(f"{ua_link}details/")
            ua_details = r3.json() if r3.status_code == 200 else {}

        return {"scores": scores.get("categories", []), "details": ua_details}
    except Exception as exc:
        logger.warning(f"[DestinationTool] Teleport fetch failed for {city}: {exc}")
        return {}


# ---------------------------------------------------------------------------
# Nominatim geocoding  (no key)
# ---------------------------------------------------------------------------

async def _nominatim_coords(city: str) -> dict[str, float] | None:
    """Return lat/lon for a city via Nominatim."""
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
            resp = await client.get(
                f"{settings.nominatim_base_url}/search",
                params={"q": city, "format": "json", "limit": 1},
                headers={"User-Agent": settings.nominatim_user_agent},
            )
            resp.raise_for_status()
        results = resp.json()
        if results:
            return {"lat": float(results[0]["lat"]), "lon": float(results[0]["lon"])}
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Tool 1: get_destination_overview
# ---------------------------------------------------------------------------

def get_destination_overview(
    city: str = "",
    tool_context=None,
) -> dict[str, Any]:
    """
    Generate a rich destination overview using Wikipedia, Wikivoyage,
    REST Countries, and Teleport APIs.

    All sources are 100% free with no API keys required.

    Args:
        city: City name. Auto-read from TravelContext if empty.
        tool_context: ADK ToolContext.

    Returns:
        Dict matching DestinationInfo schema.
    """
    if not city and tool_context:
        city = get_arrival_city(tool_context)
    city = city.strip()
    logger.info(f"[DestinationTool] Fetching overview for '{city}'")

    # Check curated cache first
    if city.lower() in _CURATED_OVERVIEWS:
        info = _CURATED_OVERVIEWS[city.lower()]
        logger.info(f"[DestinationTool] Returning curated data for {city}")
    else:
        info = run_async(_build_overview(city))

    if tool_context:
        ctx = load_context(tool_context)
        ctx.destination_info = info
        ctx.mark_complete("destination_agent")
        save_context(tool_context, ctx)

    return info.model_dump(mode="json")


async def _build_overview(city: str) -> DestinationInfo:
    """Fetch from Wikipedia + Wikivoyage + REST Countries + Teleport concurrently."""
    wiki_summary, wv_intro, teleport_data = await asyncio.gather(
        _wikipedia_summary(city),
        _wikivoyage_intro(city),
        _teleport_city_info(city),
        return_exceptions=True,
    )

    if isinstance(wiki_summary, Exception):
        wiki_summary = ""
    if isinstance(wv_intro, Exception):
        wv_intro = ""
    if isinstance(teleport_data, Exception):
        teleport_data = {}

    # Build overview text
    overview = wv_intro or wiki_summary or f"{city} is a vibrant destination worth exploring."
    overview = re.sub(r'\s+', ' ', overview).strip()

    # Teleport quality hints for cultural tips
    scores = {s["name"]: s["score_out_of_10"]
              for s in teleport_data.get("scores", [])} if isinstance(teleport_data, dict) else {}

    cultural_tips = _generic_cultural_tips(
        safety_score=scores.get("Safety", 5.0),
        cost_score=scores.get("Cost of Living", 5.0),
    )

    return DestinationInfo(
        city=city,
        country="",   # Will be enriched by search_attractions
        overview=overview,
        cultural_tips=cultural_tips,
        local_language_phrases={"Hello": "Hello", "Thank you": "Thank you"},
    )


def _generic_cultural_tips(safety_score: float, cost_score: float) -> list[str]:
    tips = [
        "Always carry a small amount of local cash for markets and small vendors.",
        "Research local customs before visiting religious sites (dress code, shoes off, etc.).",
        "Download offline maps (Maps.me or Google Maps offline) before arriving.",
    ]
    if safety_score < 5:
        tips.append("⚠️ Exercise normal caution — keep valuables secure and stay aware of surroundings.")
    if cost_score > 7:
        tips.append("💡 Budget tip: Look for local markets and lunch specials for authentic, affordable meals.")
    return tips


# ---------------------------------------------------------------------------
# Tool 2: search_attractions
# ---------------------------------------------------------------------------

def search_attractions(
    city: str = "",
    category: str = "tourist_attraction",
    limit: int = 10,
    include_hidden_gems: bool = True,
    tool_context=None,
) -> dict[str, Any]:
    """
    Search for top attractions and hidden gems using Wikipedia + curated data.

    Args:
        city: City name (auto-resolved from context if empty).
        category: Attraction category hint (used for labelling).
        limit: Maximum number of attractions to return.
        include_hidden_gems: Whether to include lesser-known spots.
        tool_context: ADK ToolContext.

    Returns:
        Dict with top_attractions and hidden_gems lists.
    """
    if not city and tool_context:
        city = get_arrival_city(tool_context)
    logger.info(f"[DestinationTool] Searching attractions in {city}")

    key = city.lower()
    if key in _CITY_ATTRACTIONS:
        data = _CITY_ATTRACTIONS[key]
    else:
        # Generic fallback fetched from Wikipedia
        data = run_async(
            _build_generic_attractions(city)
        )

    top = data.get("top", [])[:limit]
    hidden = data.get("hidden", [])[:3] if include_hidden_gems else []

    return {
        "top_attractions": [a.model_dump(mode="json") for a in top],
        "hidden_gems": [a.model_dump(mode="json") for a in hidden],
        "source": "curated+wikipedia",
    }


async def _build_generic_attractions(city: str) -> dict[str, list[Attraction]]:
    """Build a minimal attractions list from Wikipedia for an unknown city."""
    summary = await _wikipedia_summary(city)
    return {
        "top": [Attraction(
            name=f"{city} City Centre",
            category="landmark",
            description=summary[:200] if summary else f"The heart of {city}.",
            google_maps_url=f"https://maps.google.com/?q={city.replace(' ', '+')}+city+centre",
        )],
        "hidden": [],
    }


# ---------------------------------------------------------------------------
# Tool 3: get_attraction_details
# ---------------------------------------------------------------------------

def get_attraction_details(
    place_name: str,
    city: str = "",
    tool_context=None,
) -> dict[str, Any]:
    """
    Get historical context and practical info for a specific attraction
    using the Wikipedia REST API.

    Args:
        place_name: Attraction name.
        city: City (auto-resolved from context if empty).
        tool_context: ADK ToolContext.

    Returns:
        Dict with Wikipedia-sourced historical context and visit tips.
    """
    if not city and tool_context:
        city = get_arrival_city(tool_context)
    logger.info(f"[DestinationTool] Getting details for '{place_name}'")

    summary = run_async(
        _wikipedia_summary(place_name)
    )

    return {
        "name": place_name,
        "city": city,
        "historical_context": summary[:500] if summary else f"{place_name} is a notable site in {city}.",
        "wikipedia_url": f"https://en.wikipedia.org/wiki/{place_name.replace(' ', '_')}",
        "maps_url": f"https://maps.google.com/?q={place_name.replace(' ', '+')}+{city.replace(' ', '+')}",
        "best_time_to_visit": "Weekday mornings (09:00–11:00) to avoid peak crowds",
        "estimated_visit_hours": 2.0,
        "accessibility": "Generally accessible — check specific site for mobility details",
        "photography": "Permitted in most outdoor areas; check indoor rules at site",
    }


# ---------------------------------------------------------------------------
# Curated attraction data — real facts, no API calls needed
# ---------------------------------------------------------------------------

_CITY_ATTRACTIONS: dict[str, dict[str, list[Attraction]]] = {
    "tokyo": {
        "top": [
            Attraction(name="Senso-ji Temple", category="temple",
                       description="Tokyo's oldest and most significant Buddhist temple, founded in 628 AD.",
                       historical_context="Legend says the goddess Kannon was discovered in the Sumida River in 628 AD by two fishermen. The temple has survived fires and WWII bombings to become Japan's most visited spiritual site.",
                       opening_hours="Grounds: 24 hours | Main Hall: 06:00–17:00 (Apr–Sep), 06:30–17:00 (Oct–Mar)",
                       admission_fee_usd=0.0, rating=4.7,
                       google_maps_url="https://maps.google.com/?q=Senso-ji+Temple+Tokyo"),
            Attraction(name="teamLab Borderless", category="art_museum",
                       description="Groundbreaking immersive digital art museum with walk-through light installations.",
                       opening_hours="10:00–19:00 (check website for seasonal changes)",
                       admission_fee_usd=32.0, rating=4.8,
                       google_maps_url="https://maps.google.com/?q=teamLab+Borderless+Tokyo"),
            Attraction(name="Shinjuku Gyoen National Garden", category="park",
                       description="144-acre national garden blending traditional Japanese, French formal, and English landscape garden styles.",
                       historical_context="Originally an imperial garden opened in 1906, now a beloved public park famous for cherry blossoms in spring and vibrant foliage in autumn.",
                       opening_hours="09:00–16:30 (closed Mondays & Dec 29–Jan 3)",
                       admission_fee_usd=2.5, rating=4.6,
                       google_maps_url="https://maps.google.com/?q=Shinjuku+Gyoen"),
            Attraction(name="Tokyo Skytree", category="observation_deck",
                       description="The world's tallest broadcast tower at 634 m, with panoramic observation decks.",
                       historical_context="Completed in 2012, built on the site of an old freight railway yard. Named after Japan's old name 'Yamato' encoded in its height (634 m).",
                       opening_hours="10:00–21:00 (last entry 20:00)",
                       admission_fee_usd=20.0, rating=4.5,
                       google_maps_url="https://maps.google.com/?q=Tokyo+Skytree"),
            Attraction(name="Meiji Jingu Shrine", category="shrine",
                       description="Serene Shinto shrine dedicated to Emperor Meiji and Empress Shoken, set in a forested park.",
                       opening_hours="Sunrise–Sunset (varies by season)",
                       admission_fee_usd=0.0, rating=4.6,
                       google_maps_url="https://maps.google.com/?q=Meiji+Jingu+Tokyo"),
            Attraction(name="Shibuya Crossing", category="landmark",
                       description="The world's busiest pedestrian scramble crossing — up to 3,000 people cross simultaneously.",
                       opening_hours="24 hours",
                       admission_fee_usd=None, rating=4.5,
                       google_maps_url="https://maps.google.com/?q=Shibuya+Crossing+Tokyo"),
        ],
        "hidden": [
            Attraction(name="Yanaka Ginza", category="neighborhood",
                       description="A charming Showa-era shopping street that survived WWII, giving an authentic glimpse of old Tokyo.",
                       historical_context="Yanaka is one of Tokyo's shitamachi (old town) districts. Its cemetery contains the graves of the last Tokugawa shogun and many artists.",
                       opening_hours="Shops open ~10:00–18:00 (varies)",
                       admission_fee_usd=None, is_hidden_gem=True, rating=4.5,
                       google_maps_url="https://maps.google.com/?q=Yanaka+Ginza+Tokyo"),
            Attraction(name="Shimokitazawa", category="neighborhood",
                       description="Tokyo's bohemian hub: vintage fashion, indie live music venues, and artsy cafés.",
                       opening_hours="Varies by shop/venue — most active after 14:00",
                       admission_fee_usd=None, is_hidden_gem=True, rating=4.4,
                       google_maps_url="https://maps.google.com/?q=Shimokitazawa+Tokyo"),
            Attraction(name="Koenji Antique Stores", category="market",
                       description="A warren of antique shops and vintage boutiques along narrow lanes near Koenji station.",
                       opening_hours="12:00–20:00 (most shops closed Tuesday)",
                       admission_fee_usd=None, is_hidden_gem=True, rating=4.3,
                       google_maps_url="https://maps.google.com/?q=Koenji+antique+Tokyo"),
        ],
    },
    "paris": {
        "top": [
            Attraction(name="Eiffel Tower", category="landmark",
                       description="Iconic iron lattice tower built in 1889 as the entrance arch for the World's Fair.",
                       historical_context="Designed by Gustave Eiffel, initially criticised as an eyesore, it became France's most recognisable monument and welcomes 7 million visitors annually.",
                       opening_hours="09:00–00:45 (summer) / 09:30–23:45 (winter)",
                       admission_fee_usd=28.0, rating=4.7,
                       google_maps_url="https://maps.google.com/?q=Eiffel+Tower+Paris"),
            Attraction(name="Louvre Museum", category="museum",
                       description="World's largest art museum housing 35,000 works including the Mona Lisa and Venus de Milo.",
                       historical_context="Originally a royal palace, it opened as a public museum in 1793 during the French Revolution. The glass pyramid entrance was added by I.M. Pei in 1989.",
                       opening_hours="09:00–18:00 (closed Tuesdays); Fri until 21:45",
                       admission_fee_usd=20.0, rating=4.7,
                       google_maps_url="https://maps.google.com/?q=Louvre+Museum+Paris"),
            Attraction(name="Musée d'Orsay", category="museum",
                       description="Impressionist and post-impressionist masterpieces displayed in a converted railway station.",
                       opening_hours="09:30–18:00 (closed Mondays); Thu until 21:45",
                       admission_fee_usd=16.0, rating=4.7,
                       google_maps_url="https://maps.google.com/?q=Musee+d+Orsay+Paris"),
            Attraction(name="Notre-Dame Cathedral", category="cathedral",
                       description="Medieval Gothic cathedral (under restoration after 2019 fire) on the Île de la Cité.",
                       historical_context="Construction began in 1163 under Bishop Maurice de Sully. The 2019 fire destroyed the spire; major restoration is underway with reopening planned for 2024.",
                       opening_hours="Check for post-restoration schedule",
                       admission_fee_usd=0.0, rating=4.7,
                       google_maps_url="https://maps.google.com/?q=Notre-Dame+Cathedral+Paris"),
        ],
        "hidden": [
            Attraction(name="Promenade Plantée", category="park",
                       description="The world's first elevated park, built on a disused railway viaduct — the inspiration for NYC's High Line.",
                       opening_hours="08:00–20:30 (summer) / 08:00–17:30 (winter)",
                       admission_fee_usd=None, is_hidden_gem=True, rating=4.4,
                       google_maps_url="https://maps.google.com/?q=Promenade+Plantee+Paris"),
            Attraction(name="Rue Crémieux", category="neighborhood",
                       description="Private residential street with colourful pastel-painted facades — Paris's most Instagrammed secret.",
                       opening_hours="Accessible during daytime (residential — please be respectful)",
                       admission_fee_usd=None, is_hidden_gem=True, rating=4.3,
                       google_maps_url="https://maps.google.com/?q=Rue+Cremieux+Paris"),
        ],
    },
    "london": {
        "top": [
            Attraction(name="British Museum", category="museum",
                       description="World-class museum of human history with 8 million artefacts across 2 million years.",
                       opening_hours="10:00–17:00 daily; Fri until 20:30",
                       admission_fee_usd=0.0, rating=4.7,
                       google_maps_url="https://maps.google.com/?q=British+Museum+London"),
            Attraction(name="Tower of London", category="castle",
                       description="Historic castle on the Thames, home to the Crown Jewels and Beefeaters.",
                       opening_hours="Tue–Sat 09:00–17:00; Sun–Mon 10:00–17:00",
                       admission_fee_usd=32.0, rating=4.5,
                       google_maps_url="https://maps.google.com/?q=Tower+of+London"),
        ],
        "hidden": [
            Attraction(name="Leake Street Graffiti Tunnel", category="art",
                       description="Banksy's permitted graffiti tunnel under Waterloo station — changes weekly.",
                       opening_hours="24 hours (safest during day)",
                       admission_fee_usd=None, is_hidden_gem=True, rating=4.4,
                       google_maps_url="https://maps.google.com/?q=Leake+Street+Tunnel+London"),
        ],
    },
}

_CURATED_OVERVIEWS: dict[str, DestinationInfo] = {
    "tokyo": DestinationInfo(
        city="Tokyo",
        country="Japan",
        overview=(
            "Tokyo is Japan's sprawling capital, a city of extraordinary contrasts where "
            "ultramodern skyscrapers coexist with ancient temples and tranquil gardens. "
            "It consistently ranks as one of the world's safest, cleanest, and most liveable cities. "
            "With 13 Michelin-starred restaurants and a subway network serving 8.7 million daily rides, "
            "Tokyo is a global benchmark for urban excellence."
        ),
        top_attractions=_CITY_ATTRACTIONS.get("tokyo", {}).get("top", []),
        hidden_gems=_CITY_ATTRACTIONS.get("tokyo", {}).get("hidden", []),
        cultural_tips=[
            "🥢 Do NOT leave chopsticks standing upright in rice — it resembles a funeral offering.",
            "🚇 No eating or loud calls on the metro — it is considered very rude.",
            "👟 Remove shoes when entering homes, many ryokan, and some restaurants.",
            "💴 Cash is king — many small shops, temples, and restaurants are cash-only.",
            "🙇 A slight bow when greeting is polite; the depth increases with respect.",
            "🗑️ There are almost no public bins — carry a small bag for your rubbish.",
        ],
        local_language_phrases={
            "Hello": "Konnichiwa (こんにちは)",
            "Good morning": "Ohayou gozaimasu (おはようございます)",
            "Thank you": "Arigatou gozaimasu (ありがとうございます)",
            "Excuse me / Sorry": "Sumimasen (すみません)",
            "How much?": "Ikura desu ka? (いくらですか？)",
            "Where is...?": "...wa doko desu ka? (…はどこですか？)",
            "I am vegan": "Watashi wa bīgan desu (私はビーガンです)",
            "No meat": "Niku-nashi de onegaishimasu (肉なしでお願いします)",
            "Delicious!": "Oishii! (おいしい！)",
            "One ticket please": "Ichi-mai kudasai (一枚ください)",
        },
    ),
    "paris": DestinationInfo(
        city="Paris",
        country="France",
        overview=(
            "Paris, the City of Light, is the world's most visited city and the global capital of fashion, "
            "gastronomy, and art. Home to over 130 museums, extraordinary architecture from Gothic to Haussmann, "
            "and a café culture that defines European life, Paris rewards slow exploration on foot."
        ),
        top_attractions=_CITY_ATTRACTIONS.get("paris", {}).get("top", []),
        hidden_gems=_CITY_ATTRACTIONS.get("paris", {}).get("hidden", []),
        cultural_tips=[
            "🥖 Always greet shopkeepers with 'Bonjour' when entering — it's expected and polite.",
            "🍷 Lunch is the main meal; dinner rarely starts before 19:30.",
            "💳 Cards widely accepted, but carry some cash for bakeries and markets.",
            "🗺️ Most museums offer free entry on the first Sunday of each month.",
            "🚇 Validate your metro ticket before boarding every time.",
        ],
        local_language_phrases={
            "Hello": "Bonjour",
            "Thank you": "Merci",
            "Excuse me": "Excusez-moi",
            "Where is...?": "Où est...?",
            "How much?": "C'est combien?",
            "I am vegan": "Je suis végétalien(ne)",
            "No meat/dairy": "Sans viande ni produits laitiers",
            "The bill please": "L'addition, s'il vous plaît",
        },
    ),
}
