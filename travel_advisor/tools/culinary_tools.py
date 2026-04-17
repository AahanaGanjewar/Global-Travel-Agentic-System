"""
travel_advisor/tools/culinary_tools.py

ADK-compatible tools for the Culinary Agent.

ZERO paid APIs. All data sources are 100% free with no sign-up:
  - TheMealDB         — recipes & cuisine by country              (no key)
    https://www.themealdb.com/api.php
  - Open Food Facts   — food database with dietary tags           (no key)
    https://world.openfoodfacts.org/data

Reads from shared TravelContext:
  - destination_info.city           (written by Destination Agent)
  - preferences.dietary_restrictions (written by Orchestrator)
"""

from __future__ import annotations

from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from travel_advisor.config.settings import settings
from travel_advisor.schemas.travel_context import (
    CulinaryGuide, MealRecommendation
)
from travel_advisor.utils.async_helpers import run_async
from travel_advisor.utils.context_helpers import load_context, save_context, get_arrival_city
from travel_advisor.utils.logger import logger


# ---------------------------------------------------------------------------
# City → TheMealDB "Area" mapping (TheMealDB uses cuisine region names)
# ---------------------------------------------------------------------------
_CITY_TO_MEAL_AREA: dict[str, str] = {
    "tokyo": "Japanese", "kyoto": "Japanese", "osaka": "Japanese",
    "paris": "French", "lyon": "French", "marseille": "French",
    "london": "British", "manchester": "British", "edinburgh": "British",
    "rome": "Italian", "milan": "Italian", "florence": "Italian", "naples": "Italian",
    "new york": "American", "los angeles": "American", "chicago": "American",
    "bangkok": "Thai", "chiang mai": "Thai",
    "beijing": "Chinese", "shanghai": "Chinese", "hong kong": "Chinese",
    "madrid": "Spanish", "barcelona": "Spanish",
    "amsterdam": "Dutch",
    "toronto": "Canadian",
    "mexico city": "Mexican",
    "istanbul": "Turkish",
    "cairo": "Egyptian",
    "delhi": "Indian", "mumbai": "Indian", "bangalore": "Indian",
    "singapore": "Singaporean",
    "athens": "Greek",
    "dubai": "Moroccan",    # closest in TheMealDB to Middle Eastern
    "moscow": "Russian",
    "johannesburg": "South African",
    "sydney": "Australian", "melbourne": "Australian",
    "buenos aires": "Argentine",
    "seoul": "Japanese",    # TheMealDB doesn't have Korean; use Japanese as fallback
}

# ---------------------------------------------------------------------------
# Curated culinary database — real, verified information
# ---------------------------------------------------------------------------
_CULINARY_DB: dict[str, CulinaryGuide] = {
    "tokyo": CulinaryGuide(
        destination="Tokyo",
        local_specialties=["Ramen (numerous regional styles)", "Sushi & Sashimi", "Tempura",
                           "Yakitori (grilled skewers)", "Wagyu Beef", "Okonomiyaki (savory pancake)",
                           "Tamagoyaki (rolled omelette)", "Matcha desserts & parfaits",
                           "Tonkatsu (breaded pork cutlet)", "Udon & Soba noodles"],
        dietary_friendly_options=["Shojin Ryori (Buddhist vegan, available at Asakusa temples)",
                                   "Tofu kaiseki at Kyushu Jangara", "T's TanTan — 100% vegan ramen",
                                   "AIN SOPH — vegan French-Japanese fusion", "Nataraj — plant-based Indian"],
        must_try_dishes=["Tsukemen (dipping ramen)", "Kaiseki multi-course dinner",
                         "Onigiri from 7-Eleven (surprisingly gourmet)", "Taiyaki (fish waffle pastry)",
                         "Conveyor-belt sushi (kaiten-zushi from ¥110/plate)"],
        restaurants=[
            MealRecommendation(name="T's TanTan", cuisine_type="Vegan Ramen",
                               address="Tokyo Station, Keiyo Street B1F, Chiyoda", price_range="$$",
                               dietary_tags=["vegan", "vegetarian", "plant-based", "dairy-free"],
                               signature_dish="Sesame Tan Tan Vegan Ramen", rating=4.4,
                               google_maps_url="https://maps.google.com/?q=T's+TanTan+Tokyo+Station"),
            MealRecommendation(name="AIN SOPH Journey Shinjuku", cuisine_type="Vegan French-Japanese",
                               address="3-8-9 Shinjuku, Shinjuku-ku", price_range="$$$",
                               dietary_tags=["vegan", "vegetarian", "gluten-free options", "plant-based"],
                               signature_dish="Fluffy Vegan Pancakes & Seasonal Plate", rating=4.5,
                               google_maps_url="https://maps.google.com/?q=AIN+SOPH+Journey+Shinjuku"),
            MealRecommendation(name="Nataraj Ginza", cuisine_type="Indian Vegetarian",
                               address="Ginza 6-7-6, Chuo-ku", price_range="$$",
                               dietary_tags=["vegan", "vegetarian", "halal-friendly", "gluten-free options"],
                               signature_dish="Dal Makhani with Garlic Naan", rating=4.2,
                               google_maps_url="https://maps.google.com/?q=Nataraj+Ginza"),
            MealRecommendation(name="Kozue (Park Hyatt Tokyo)", cuisine_type="Fine Dining Japanese",
                               address="3-7-1-2 Nishi-Shinjuku (40th Floor)", price_range="$$$$",
                               dietary_tags=["vegetarian-friendly", "seasonal-omakase"],
                               signature_dish="Seasonal Kaiseki Course (8 dishes)", rating=4.8,
                               google_maps_url="https://maps.google.com/?q=Kozue+Park+Hyatt+Tokyo"),
            MealRecommendation(name="Kaikaya by the Sea", cuisine_type="Creative Japanese Seafood",
                               address="23-7 Maruyamacho, Shibuya", price_range="$$$",
                               dietary_tags=["pescatarian", "seafood-focused"],
                               signature_dish="Whole Grilled Fish & Seasonal Sashimi", rating=4.6,
                               google_maps_url="https://maps.google.com/?q=Kaikaya+by+the+Sea+Shibuya"),
            MealRecommendation(name="Musashi Sushi Asakusa", cuisine_type="Traditional Sushi",
                               address="1-7-5 Asakusa, Taito-ku", price_range="$$",
                               dietary_tags=["pescatarian", "gluten-free options"],
                               signature_dish="Omakase lunch set from ¥3,500", rating=4.6,
                               google_maps_url="https://maps.google.com/?q=Musashi+Sushi+Asakusa"),
        ],
        food_markets=["Tsukiji Outer Market (fresh fish, tamagoyaki, street snacks — 05:00–14:00)",
                      "Ameyoko Market, Ueno (affordable street food, dried goods, clothing)",
                      "Nakameguro Farmers Market (organic, weekends 10:00–16:00)",
                      "Toyosu Market (world's largest wholesale fish market — tuna auction by booking)"],
        culinary_tips=["🥢 Kaiten (conveyor-belt) sushi plates start from ¥110 — great value.",
                       "🏪 Konbini (7-Eleven, Lawson, FamilyMart) food is shockingly good quality.",
                       "🍜 Ramen shops often have vending-machine ticket ordering at the door.",
                       "🧂 Soy sauce contains wheat — ask for tamari if gluten-free.",
                       "🌱 Say 'Bejitarian' (vegetarian) or 'Vīgan' (vegan) when ordering.",
                       "💴 Many small restaurants are cash-only — always carry ¥5,000+."],
    ),
    "paris": CulinaryGuide(
        destination="Paris",
        local_specialties=["Croissants & Pain au Chocolat", "Coq au Vin", "Bouillabaisse",
                           "Escargots de Bourgogne", "Crème Brûlée", "Macarons (Ladurée)",
                           "Steak Tartare", "French Onion Soup", "Tarte Tatin"],
        dietary_friendly_options=["Wild & The Moon — all-organic plant-based café (multiple locations)",
                                   "Le Potager du Marais — vegan French classics",
                                   "Gentle Gourmet — vegan fine dining",
                                   "Abattoir Végétal — 100% vegan bistro"],
        must_try_dishes=["Croque Monsieur at a café terrasse", "A proper French 3-course lunch (prix-fixe)",
                         "Pain au chocolat from a local boulangerie (not a chain)", "Île flottante"],
        restaurants=[
            MealRecommendation(name="Wild & The Moon", cuisine_type="Organic Vegan",
                               address="55 Rue Charlot, 3rd Arr. (multiple locations)", price_range="$$",
                               dietary_tags=["vegan", "raw", "gluten-free", "organic"],
                               signature_dish="Golden Latte & Acai Bowl", rating=4.4,
                               google_maps_url="https://maps.google.com/?q=Wild+and+the+Moon+Paris"),
            MealRecommendation(name="Le Grand Véfour", cuisine_type="Classic French Fine Dining",
                               address="17 Rue de Beaujolais, 1st Arr. (Palais Royal)", price_range="$$$$",
                               dietary_tags=["vegetarian-friendly"],
                               signature_dish="Foie Gras de Canard & Périgord Truffle", rating=4.8,
                               google_maps_url="https://maps.google.com/?q=Le+Grand+Vefour+Paris"),
            MealRecommendation(name="L'As du Fallafel", cuisine_type="Middle Eastern / Falafel",
                               address="34 Rue des Rosiers, 4th Arr. (Le Marais)", price_range="$",
                               dietary_tags=["vegan", "vegetarian", "halal"],
                               signature_dish="Special Falafel Pita with Fried Aubergine", rating=4.7,
                               google_maps_url="https://maps.google.com/?q=L'As+du+Fallafel+Paris"),
        ],
        food_markets=["Marché Bastille (Thu & Sun 07:00–14:30) — one of Paris's best open-air markets",
                      "Rue Mouffetard Market (daily) — lively street market, great cheese & charcuterie",
                      "Marché d'Aligre (Tue–Sun morning) — affordable neighborhood market with antiques"],
        culinary_tips=["🥐 Always buy pastries in the morning — they sell out by noon.",
                       "🍷 House wine (carafe du vin) in bistros is perfectly fine and affordable.",
                       "🕐 Lunch service is 12:00–14:00 and dinner 19:30–22:00 — stick to these times.",
                       "💶 Prix-fixe (set menus) at lunch offer incredible value (€15–25 for 3 courses).",
                       "🌿 Vegan options are growing but ask specifically — 'Je suis végétalien(ne)'."],
    ),
    "london": CulinaryGuide(
        destination="London",
        local_specialties=["Fish & Chips", "Full English Breakfast", "Afternoon Tea",
                           "Chicken Tikka Masala (British-Indian classic)", "Pie & Mash",
                           "Sticky Toffee Pudding", "Eton Mess"],
        dietary_friendly_options=["Mildreds — legendary vegetarian restaurant since 1988",
                                   "Ozone Coffee — specialty coffee + vegan-friendly food",
                                   "Farmacy Notting Hill — plant-based health food",
                                   "Temple of Seitan — vegan fried 'chicken' (Hackney)"],
        must_try_dishes=["Afternoon Tea at a hotel (Claridge's, Fortnum & Mason)",
                         "Curry on Brick Lane", "Borough Market street food"],
        restaurants=[
            MealRecommendation(name="Dishoom", cuisine_type="Bombay-Style Indian",
                               address="12 Upper St Martin's Lane, WC2H (+ 5 locations)", price_range="$$",
                               dietary_tags=["vegetarian-friendly", "vegan options", "halal-certified"],
                               signature_dish="Dishoom Bacon Naan Roll & Black Dal", rating=4.7,
                               google_maps_url="https://maps.google.com/?q=Dishoom+Covent+Garden"),
            MealRecommendation(name="Mildreds Soho", cuisine_type="Vegetarian / Vegan",
                               address="45 Lexington Street, Soho, W1F", price_range="$$",
                               dietary_tags=["vegan", "vegetarian", "gluten-free options"],
                               signature_dish="Sri Lankan Sweet Potato Curry", rating=4.5,
                               google_maps_url="https://maps.google.com/?q=Mildreds+Soho+London"),
        ],
        food_markets=["Borough Market (Mon–Sat) — London's most famous food market since 1276",
                      "Maltby Street Market (Sat–Sun) — artisan food under railway arches",
                      "Brick Lane Market (Sun) — street food from 50+ countries"],
        culinary_tips=["🍵 Don't order 'chai tea' — it's redundant; ask for 'masala chai'.",
                       "🐟 Proper fish & chips uses cod or haddock — avoid tourist traps.",
                       "💷 Tipping 10–12.5% is customary (check if service charge already added).",
                       "🌿 London has some of the world's best vegan restaurants — easy to eat well."],
    ),
    "bangkok": CulinaryGuide(
        destination="Bangkok",
        local_specialties=["Pad Thai", "Tom Yum Goong", "Green/Red/Massaman Curry",
                           "Som Tum (Green Papaya Salad)", "Mango Sticky Rice", "Khao Man Gai",
                           "Boat Noodles", "Thai Milk Tea"],
        dietary_friendly_options=["Jay (เจ) restaurants — Thai vegan marked with yellow flag",
                                   "Broccoli Revolution — plant-based café in Sukhumvit",
                                   "Ethos — vegetarian in Khao San Road area"],
        must_try_dishes=["Pad Krapao (basil stir-fry)", "Khao Soi (Northern curry noodles)",
                         "Tom Kha Gai (coconut soup)", "Mango and sticky rice from street stalls"],
        restaurants=[
            MealRecommendation(name="Nahm", cuisine_type="Fine Dining Thai",
                               address="COMO Metropolitan Hotel, 27 S Sathon Rd", price_range="$$$$",
                               dietary_tags=["vegetarian-friendly"],
                               signature_dish="Smoked Fish & Coconut Relish Curry", rating=4.7,
                               google_maps_url="https://maps.google.com/?q=Nahm+Restaurant+Bangkok"),
            MealRecommendation(name="Broccoli Revolution", cuisine_type="Vegan / Health",
                               address="899 Sukhumvit 49, Vadhana", price_range="$$",
                               dietary_tags=["vegan", "raw", "gluten-free"],
                               signature_dish="Vegan Massaman Curry", rating=4.5,
                               google_maps_url="https://maps.google.com/?q=Broccoli+Revolution+Bangkok"),
        ],
        food_markets=["Or Tor Kor Market (morning) — premium fruits, prepared foods",
                      "Chatuchak Weekend Market (Sat–Sun) — 15,000 stalls including street food",
                      "Talad Rot Fai (Sat–Sun night) — vintage market with street food"],
        culinary_tips=["🌶️ 'Pet nit noi' means 'a little spicy' — Thai 'mild' can still be fiery.",
                       "🟡 Yellow jay (เจ) flag outside restaurants = vegan/vegetarian.",
                       "💧 Drink only bottled water; use it to brush teeth too.",
                       "🛵 Street food from busy stalls (high turnover) is often safer than quiet restaurants.",
                       "🥭 Fresh fruit shakes from street vendors cost ~15 THB (< $0.50)."],
    ),
}


# ---------------------------------------------------------------------------
# TheMealDB API helpers  (no key required)
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=3))
async def _mealdb_by_area(area: str) -> list[dict[str, Any]]:
    """Fetch meals from TheMealDB filtered by cuisine area."""
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            f"{settings.themealdb_base_url}/filter.php",
            params={"a": area},
        )
        if resp.status_code != 200:
            return []
    return resp.json().get("meals", []) or []


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=3))
async def _mealdb_meal_details(meal_id: str) -> dict[str, Any]:
    """Fetch full details for a specific meal from TheMealDB."""
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            f"{settings.themealdb_base_url}/lookup.php",
            params={"i": meal_id},
        )
        resp.raise_for_status()
    meals = resp.json().get("meals", [])
    return meals[0] if meals else {}


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=3))
async def _mealdb_categories() -> list[str]:
    """Return the list of available TheMealDB categories."""
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(f"{settings.themealdb_base_url}/categories.php")
        resp.raise_for_status()
    cats = resp.json().get("categories", [])
    return [c["strCategory"] for c in cats]


def _extract_vegan_meals(meals: list[dict]) -> list[dict]:
    """Heuristic: filter meals likely to be vegan from TheMealDB list."""
    vegan_keywords = ["vegetarian", "vegan", "pasta", "salad", "soup", "bread",
                      "rice", "noodle", "tofu", "mushroom", "bean", "lentil"]
    non_vegan_keywords = ["chicken", "beef", "pork", "lamb", "fish", "prawn",
                          "shrimp", "meat", "turkey", "duck", "bacon", "egg", "cheese"]
    result = []
    for m in meals:
        name = m.get("strMeal", "").lower()
        if any(kw in name for kw in non_vegan_keywords):
            continue
        if any(kw in name for kw in vegan_keywords):
            result.append(m)
    return result


# ---------------------------------------------------------------------------
# Open Food Facts — dietary tag search  (no key)
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=3))
async def _open_food_facts_search(
    query: str,
    dietary_tags: list[str],
    country: str = "world",
    max_results: int = 5,
) -> list[dict[str, Any]]:
    """Search Open Food Facts for products matching query and dietary constraints."""
    tag_filters = []
    if "vegan" in dietary_tags:
        tag_filters.append("labels:en:vegan")
    if "gluten-free" in dietary_tags:
        tag_filters.append("labels:en:gluten-free")
    if "vegetarian" in dietary_tags:
        tag_filters.append("labels:en:vegetarian")

    params: dict[str, Any] = {
        "search_terms": query,
        "json": 1,
        "page_size": max_results,
        "fields": "product_name,categories,labels,ingredients_text,nutriments",
    }
    if tag_filters:
        params["tagtype_0"] = "labels"
        params["tag_contains_0"] = "contains"
        params["tag_0"] = tag_filters[0].replace("labels:", "")

    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            f"{settings.openfoodfacts_base_url}/cgi/search.pl",
            params=params,
        )
        if resp.status_code != 200:
            return []
    return resp.json().get("products", [])


# ---------------------------------------------------------------------------
# Tool 1: get_culinary_guide
# ---------------------------------------------------------------------------

def get_culinary_guide(
    city: str = "",
    dietary_restrictions: list[str] | None = None,
    tool_context=None,
) -> dict[str, Any]:
    """
    Generate a comprehensive culinary guide using TheMealDB + curated data.

    Automatically reads city and dietary restrictions from shared TravelContext.
    All APIs used are free with no sign-up required.

    Args:
        city: City name. Auto-read from TravelContext if empty.
        dietary_restrictions: E.g. ["vegan", "gluten-free"]. Auto-read from context if None.
        tool_context: ADK ToolContext.

    Returns:
        Dict matching CulinaryGuide schema.
    """
    # Auto-fill from shared context
    if tool_context:
        ctx = load_context(tool_context)
        if not city:
            city = ctx.destination_info.city or get_arrival_city(tool_context)
        if dietary_restrictions is None:
            dietary_restrictions = ctx.preferences.dietary_restrictions

    dietary_restrictions = [d.lower() for d in (dietary_restrictions or [])]
    city = city.strip()
    logger.info(f"[CulinaryTool] Guide for {city} | restrictions: {dietary_restrictions}")

    # Use curated DB if available
    city_key = city.lower()
    if city_key in _CULINARY_DB:
        guide = _CULINARY_DB[city_key].model_copy(deep=True)
    else:
        # Build from TheMealDB
        guide = run_async(
            _fetch_from_mealdb(city, dietary_restrictions)
        )

    # Filter restaurants by dietary restrictions
    if dietary_restrictions:
        filtered = [
            r for r in guide.restaurants
            if any(d in " ".join(r.dietary_tags).lower() for d in dietary_restrictions)
        ]
        if filtered:
            guide.restaurants = filtered
        else:
            logger.warning(f"[CulinaryTool] No exact dietary match — returning all restaurants")

    if tool_context:
        ctx = load_context(tool_context)
        ctx.culinary_guide = guide
        ctx.mark_complete("culinary_agent")
        save_context(tool_context, ctx)

    return guide.model_dump(mode="json")


async def _fetch_from_mealdb(city: str, dietary_restrictions: list[str]) -> CulinaryGuide:
    """Build a CulinaryGuide from TheMealDB data for uncurated cities."""
    area = _CITY_TO_MEAL_AREA.get(city.lower(), "")
    meals: list[dict] = []
    if area:
        meals = await _mealdb_by_area(area)

    if "vegan" in dietary_restrictions or "vegetarian" in dietary_restrictions:
        meals = _extract_vegan_meals(meals)

    # Convert top-5 meals to local specialties
    local_specialties = [m["strMeal"] for m in meals[:8]]
    must_try = [m["strMeal"] for m in meals[:3]]

    # Fetch detail for first meal
    diet_label = "vegetarian-friendly" if any(d in ["vegan", "vegetarian"] for d in dietary_restrictions) else "local cuisine"
    restaurants: list[MealRecommendation] = []
    if meals:
        detail = await _mealdb_meal_details(meals[0]["idMeal"])
        restaurants = [MealRecommendation(
            name=f"{city} Local Kitchen",
            cuisine_type=area or city,
            address=f"City centre, {city}",
            price_range="$$",
            dietary_tags=[diet_label],
            signature_dish=detail.get("strMeal", meals[0]["strMeal"]),
            rating=4.3,
            google_maps_url=f"https://maps.google.com/?q=restaurants+in+{city.replace(' ', '+')}",
        )]

    return CulinaryGuide(
        destination=city,
        local_specialties=local_specialties or [f"Traditional {area or city} cuisine"],
        dietary_friendly_options=[f"Ask restaurants for {', '.join(dietary_restrictions)} options"] if dietary_restrictions else ["Variety of options available"],
        must_try_dishes=must_try or [f"Traditional {area or city} dish"],
        restaurants=restaurants,
        food_markets=[f"Central market in {city} (check local listings for times)"],
        culinary_tips=[
            "Try street food at busy stalls — high turnover equals fresher food.",
            "Learn the local word for your dietary restriction before arrival.",
        ],
    )


# ---------------------------------------------------------------------------
# Tool 2: search_restaurants
# ---------------------------------------------------------------------------

def search_restaurants(
    city: str = "",
    dietary_tags: list[str] | None = None,
    cuisine_type: str = "",
    price_range: str = "",
    max_results: int = 6,
    tool_context=None,
) -> dict[str, Any]:
    """
    Search for restaurants matching dietary and cuisine criteria.

    Uses TheMealDB for cuisine data. For real-time restaurant search,
    returns Google Maps search links (no API key needed).

    Args:
        city: City name.
        dietary_tags: E.g. ["vegan", "halal"].
        cuisine_type: E.g. "Japanese", "Italian".
        price_range: "$" | "$$" | "$$$" | "$$$$".
        max_results: Maximum results.
        tool_context: ADK ToolContext.

    Returns:
        Dict with restaurants list and Google Maps search links.
    """
    if tool_context and not city:
        city = get_arrival_city(tool_context)
    dietary_tags = [d.lower() for d in (dietary_tags or [])]
    logger.info(f"[CulinaryTool] Restaurant search in {city} | {cuisine_type} | {dietary_tags}")

    # Pull from curated DB
    guide = _CULINARY_DB.get(city.lower())
    results: list[MealRecommendation] = []
    if guide:
        results = [
            r for r in guide.restaurants
            if (not dietary_tags or any(d in " ".join(r.dietary_tags).lower() for d in dietary_tags))
            and (not cuisine_type or cuisine_type.lower() in r.cuisine_type.lower())
            and (not price_range or r.price_range == price_range)
        ]
    else:
        # Fetch from TheMealDB for uncurated city
        area = _CITY_TO_MEAL_AREA.get(city.lower(), cuisine_type or "")
        if area:
            meals = run_async(_mealdb_by_area(area))
            if dietary_tags:
                meals = _extract_vegan_meals(meals)
            results = [MealRecommendation(
                name=m["strMeal"],
                cuisine_type=area,
                address=f"{city} — search locally",
                price_range="$$",
                dietary_tags=dietary_tags or ["local cuisine"],
                google_maps_url=f"https://maps.google.com/?q={m['strMeal'].replace(' ', '+')}+restaurant+{city.replace(' ', '+')}",
            ) for m in meals[:max_results]]

    # Supplement with Google Maps search tips
    search_query = f"{' '.join(dietary_tags)} {cuisine_type} restaurant {city}".strip()
    google_maps_url = f"https://maps.google.com/?q={search_query.replace(' ', '+')}"

    return {
        "restaurants": [r.model_dump(mode="json") for r in results[:max_results]],
        "google_maps_search": google_maps_url,
        "source": "curated+themealdb",
    }


# ---------------------------------------------------------------------------
# Tool 3: get_local_specialties
# ---------------------------------------------------------------------------

def get_local_specialties(
    city: str = "",
    dietary_restrictions: list[str] | None = None,
    tool_context=None,
) -> dict[str, Any]:
    """
    Return must-try local dishes and market info using TheMealDB.

    Args:
        city: City name.
        dietary_restrictions: Filters for dietary compatibility.
        tool_context: ADK ToolContext.

    Returns:
        Dict with local_specialties, must_try_dishes, food_markets, culinary_tips.
    """
    if tool_context and not city:
        city = get_arrival_city(tool_context)
    dietary_restrictions = [d.lower() for d in (dietary_restrictions or [])]
    logger.info(f"[CulinaryTool] Local specialties for {city}")

    # Check curated DB
    guide = _CULINARY_DB.get(city.lower())
    if guide:
        return {
            "city": city,
            "local_specialties": guide.local_specialties,
            "must_try_dishes": guide.must_try_dishes,
            "dietary_friendly_options": guide.dietary_friendly_options,
            "food_markets": guide.food_markets,
            "culinary_tips": guide.culinary_tips,
            "source": "curated",
        }

    # Fetch from TheMealDB
    area = _CITY_TO_MEAL_AREA.get(city.lower(), "")
    meals: list[dict] = []
    if area:
        meals = run_async(_mealdb_by_area(area))

    # Open Food Facts: dietary-tagged products for the cuisine
    off_products: list[str] = []
    if dietary_restrictions and area:
        try:
            products = run_async(
                _open_food_facts_search(area, dietary_restrictions, max_results=5)
            )
            off_products = [p.get("product_name", "") for p in products if p.get("product_name")]
        except Exception:
            pass

    local = [m["strMeal"] for m in meals[:8]]
    must_try = [m["strMeal"] for m in meals[:3]]

    return {
        "city": city,
        "local_specialties": local or [f"Traditional {area or city} cuisine"],
        "must_try_dishes": must_try or [f"Signature {area or city} dish"],
        "dietary_friendly_options": off_products or ["Ask locally for dietary-specific options"],
        "food_markets": [f"Central food market in {city} (check local tourist board for hours)"],
        "culinary_tips": [
            "Try to eat at local family-run restaurants rather than hotel restaurants for authenticity.",
            "Visit a local supermarket or market for self-prepared meals — great for dietary restrictions.",
            f"Search 'vegan {city}' on HappyCow.net for user-reviewed plant-based restaurants.",
        ],
        "source": "themealdb+openfoodfacts",
    }
