"""
travel_advisor/tools/seasonal_tools.py

ADK-compatible tools for the Seasonal Intelligence Agent.

ZERO paid APIs. All data sources are 100% free with no sign-up:
  - Open-Meteo Forecast API     — 7-day forecast               (no key)
    https://api.open-meteo.com/v1/forecast
  - Open-Meteo Historical Archive — historical climate data    (no key)
    https://archive-api.open-meteo.com/v1/archive
  - Nominatim                   — city → lat/lon coordinates   (no key)
    https://nominatim.openstreetmap.org/

The Open-Meteo Archive can retrieve 80+ years of climate data,
enabling accurate month-by-month analysis without any paid subscriptions.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from travel_advisor.config.settings import settings
from travel_advisor.schemas.travel_context import (
    SeasonalAnalysis, SeasonalWarning, SeasonRisk
)
from travel_advisor.utils.async_helpers import run_async
from travel_advisor.utils.context_helpers import load_context, save_context
from travel_advisor.utils.logger import logger


# ---------------------------------------------------------------------------
# Nominatim geocoding  (shared utility, cached per call)
# ---------------------------------------------------------------------------

_coords_cache: dict[str, dict[str, float]] = {}


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _geocode(city: str) -> dict[str, float] | None:
    if city.lower() in _coords_cache:
        return _coords_cache[city.lower()]
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            f"{settings.nominatim_base_url}/search",
            params={"q": city, "format": "json", "limit": 1},
            headers={"User-Agent": settings.nominatim_user_agent},
        )
        resp.raise_for_status()
    results = resp.json()
    if results:
        coord = {"lat": float(results[0]["lat"]), "lon": float(results[0]["lon"])}
        _coords_cache[city.lower()] = coord
        return coord
    return None


# ---------------------------------------------------------------------------
# Open-Meteo Archive — historical monthly climate averages  (no key)
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _open_meteo_historical_month(
    lat: float, lon: float, year: int, month: int
) -> dict[str, float]:
    """
    Fetch historical daily data for a specific year+month and aggregate to averages.
    Uses last 3 years of same month for more stable averages.
    """
    # Sample 3 recent years for the same month
    totals: dict[str, list[float]] = {"temp": [], "precip": [], "humidity": []}

    async with httpx.AsyncClient(timeout=15) as client:
        for y in range(year - 3, year):
            m_str = f"{month:02d}"
            # Last day of month
            import calendar
            last_day = calendar.monthrange(y, month)[1]
            try:
                resp = await client.get(
                    settings.open_meteo_archive_url,
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "start_date": f"{y}-{m_str}-01",
                        "end_date": f"{y}-{m_str}-{last_day}",
                        "daily": "temperature_2m_mean,precipitation_sum,relative_humidity_2m_mean",
                        "timezone": "auto",
                    },
                )
                if resp.status_code != 200:
                    continue
                daily = resp.json().get("daily", {})
                temps = [t for t in daily.get("temperature_2m_mean", []) if t is not None]
                precip = [p for p in daily.get("precipitation_sum", []) if p is not None]
                humid = [h for h in daily.get("relative_humidity_2m_mean", []) if h is not None]
                if temps:
                    totals["temp"].append(sum(temps) / len(temps))
                if precip:
                    totals["precip"].append(sum(precip))
                if humid:
                    totals["humidity"].append(sum(humid) / len(humid))
            except Exception:
                continue

    return {
        "avg_temp_c": round(sum(totals["temp"]) / len(totals["temp"]), 1) if totals["temp"] else None,
        "total_precip_mm": round(sum(totals["precip"]) / len(totals["precip"]), 1) if totals["precip"] else None,
        "avg_humidity_pct": round(sum(totals["humidity"]) / len(totals["humidity"]), 1) if totals["humidity"] else None,
    }


# ---------------------------------------------------------------------------
# Peak-season knowledge base (curated, authoritative)
# ---------------------------------------------------------------------------

_PEAK_DATA: dict[str, dict[int, dict[str, Any]]] = {
    "tokyo": {
        1:  {"season": "New Year",            "is_peak": True,  "surge_pct": 55, "crowd": SeasonRisk.EXTREME, "events": ["New Year Celebrations (Jan 1–3)", "Hatsumode (first shrine visit)"]},
        2:  {"season": "Winter",              "is_peak": False, "surge_pct": 5,  "crowd": SeasonRisk.LOW,     "events": ["Setsubun Bean Throwing Festival (Feb 3)"]},
        3:  {"season": "Cherry Blossom",      "is_peak": True,  "surge_pct": 45, "crowd": SeasonRisk.EXTREME, "events": ["Sakura Season (late Mar–early Apr)", "Tokyo Marathon"]},
        4:  {"season": "Spring",              "is_peak": True,  "surge_pct": 35, "crowd": SeasonRisk.HIGH,    "events": ["Sakura Season continues", "Showa Day holiday"]},
        5:  {"season": "Golden Week",         "is_peak": True,  "surge_pct": 60, "crowd": SeasonRisk.EXTREME, "events": ["Golden Week holidays (Apr 29–May 5) — record domestic tourism"]},
        6:  {"season": "Rainy Season",        "is_peak": False, "surge_pct": -10,"crowd": SeasonRisk.LOW,     "events": ["Tsuyu (rainy season begins mid-June)"]},
        7:  {"season": "Summer",              "is_peak": True,  "surge_pct": 20, "crowd": SeasonRisk.HIGH,    "events": ["Sumidagawa Fireworks Festival", "Tanabata Festival"]},
        8:  {"season": "Summer / Obon",       "is_peak": True,  "surge_pct": 25, "crowd": SeasonRisk.EXTREME, "events": ["Bon Festival (mid-Aug) — many businesses close", "Tokyo Koenji Awa Odori Dance"]},
        9:  {"season": "Early Autumn",        "is_peak": False, "surge_pct": 10, "crowd": SeasonRisk.MEDIUM,  "events": ["Tokyo Game Show (mid-Sep)"]},
        10: {"season": "Autumn Foliage",      "is_peak": True,  "surge_pct": 30, "crowd": SeasonRisk.HIGH,    "events": ["Autumn leaves begin in Nikko & Hakone", "Tokyo International Film Festival"]},
        11: {"season": "Peak Autumn Foliage", "is_peak": True,  "surge_pct": 40, "crowd": SeasonRisk.HIGH,    "events": ["Peak koyo (autumn leaves) season", "Shichi-Go-San Festival (Nov 15)", "Tokyo Design Week"]},
        12: {"season": "Winter / Festive",    "is_peak": True,  "surge_pct": 50, "crowd": SeasonRisk.EXTREME, "events": ["Christmas illuminations (Tokyo Midtown, Roppongi Hills)", "New Year Eve crowds"]},
    },
    "paris": {
        1:  {"season": "Winter",              "is_peak": False, "surge_pct": 5,  "crowd": SeasonRisk.LOW,     "events": ["Paris Fashion Week (Men's, Jan)"]},
        2:  {"season": "Winter",              "is_peak": False, "surge_pct": 8,  "crowd": SeasonRisk.LOW,     "events": ["Paris Fashion Week (Women's Couture)"]},
        3:  {"season": "Early Spring",        "is_peak": False, "surge_pct": 15, "crowd": SeasonRisk.MEDIUM,  "events": ["Paris Fashion Week (Ready-to-Wear)"]},
        4:  {"season": "Spring",              "is_peak": True,  "surge_pct": 25, "crowd": SeasonRisk.HIGH,    "events": ["Easter holidays", "Printemps des Rues"]},
        5:  {"season": "Spring",              "is_peak": True,  "surge_pct": 30, "crowd": SeasonRisk.HIGH,    "events": ["French Open (Roland Garros)", "Nuit des Musées (free museums night)"]},
        6:  {"season": "Summer",              "is_peak": True,  "surge_pct": 30, "crowd": SeasonRisk.HIGH,    "events": ["Fête de la Musique (June 21 — free concerts everywhere)", "Paris Pride Parade"]},
        7:  {"season": "High Summer",         "is_peak": True,  "surge_pct": 40, "crowd": SeasonRisk.EXTREME, "events": ["Bastille Day (July 14)", "Tour de France finale (Champs-Élysées)", "Paris Plages beach areas"]},
        8:  {"season": "Summer",              "is_peak": True,  "surge_pct": 35, "crowd": SeasonRisk.EXTREME, "events": ["Many local Parisians leave on vacation — some restaurants close"]},
        9:  {"season": "Early Autumn",        "is_peak": True,  "surge_pct": 25, "crowd": SeasonRisk.HIGH,    "events": ["Paris Fashion Week (Sep)", "Journées du Patrimoine (free heritage sites)"]},
        10: {"season": "Autumn",              "is_peak": True,  "surge_pct": 20, "crowd": SeasonRisk.MEDIUM,  "events": ["Paris Fashion Week (Oct)", "Nuit Blanche art event"]},
        11: {"season": "Late Autumn",         "is_peak": False, "surge_pct": 10, "crowd": SeasonRisk.MEDIUM,  "events": ["Beaujolais Nouveau release (3rd Thursday)"]},
        12: {"season": "Festive",             "is_peak": True,  "surge_pct": 25, "crowd": SeasonRisk.HIGH,    "events": ["Christmas Markets (Champs-Élysées)", "New Year on Champs-Élysées"]},
    },
    "london": {
        6:  {"season": "Summer",              "is_peak": True,  "surge_pct": 25, "crowd": SeasonRisk.HIGH,    "events": ["Wimbledon Championship", "Trooping the Colour (King's Birthday)"]},
        7:  {"season": "Summer",              "is_peak": True,  "surge_pct": 35, "crowd": SeasonRisk.EXTREME, "events": ["Notting Hill Carnival (late Aug)", "The Proms starts"]},
        8:  {"season": "Summer",              "is_peak": True,  "surge_pct": 30, "crowd": SeasonRisk.EXTREME, "events": ["Notting Hill Carnival (biggest Europe street festival)", "Edinburgh Fringe"]},
        12: {"season": "Festive",             "is_peak": True,  "surge_pct": 20, "crowd": SeasonRisk.HIGH,    "events": ["Oxford Street Christmas Lights", "NYE Thames fireworks"]},
    },
    "bangkok": {
        11: {"season": "Cool Season",         "is_peak": True,  "surge_pct": 35, "crowd": SeasonRisk.HIGH,    "events": ["Loy Krathong Festival (floating lanterns)", "Cool and dry — peak comfort"]},
        12: {"season": "Cool Season",         "is_peak": True,  "surge_pct": 40, "crowd": SeasonRisk.EXTREME, "events": ["New Year celebrations", "Christmas in Thailand"]},
        1:  {"season": "Cool Season",         "is_peak": True,  "surge_pct": 35, "crowd": SeasonRisk.HIGH,    "events": ["Best weather of the year"]},
        4:  {"season": "Songkran (New Year)", "is_peak": True,  "surge_pct": 50, "crowd": SeasonRisk.EXTREME, "events": ["Songkran Water Festival (Apr 13–15) — Thailand's biggest holiday; streets flood"]},
        6:  {"season": "Monsoon",             "is_peak": False, "surge_pct": -15,"crowd": SeasonRisk.LOW,     "events": ["Monsoon season starts — heavy daily rain"]},
        7:  {"season": "Monsoon",             "is_peak": False, "surge_pct": -20,"crowd": SeasonRisk.LOW,     "events": ["Heavy rains; lowest prices of year"]},
        8:  {"season": "Monsoon",             "is_peak": False, "surge_pct": -18,"crowd": SeasonRisk.LOW,     "events": []},
    },
    "dubai": {
        11: {"season": "Pleasant Winter",     "is_peak": True,  "surge_pct": 30, "crowd": SeasonRisk.HIGH,    "events": ["Dubai Airshow (odd years)", "Dubai Rugby Sevens"]},
        12: {"season": "Peak Winter",         "is_peak": True,  "surge_pct": 45, "crowd": SeasonRisk.EXTREME, "events": ["Dubai Shopping Festival begins", "New Year celebrations at Burj Khalifa"]},
        1:  {"season": "Peak Winter",         "is_peak": True,  "surge_pct": 40, "crowd": SeasonRisk.EXTREME, "events": ["Dubai Shopping Festival", "ADIPEC Energy conference"]},
        7:  {"season": "Extreme Summer",      "is_peak": False, "surge_pct": -30,"crowd": SeasonRisk.LOW,     "events": ["Dubai Summer Surprises (sales)", "Heat exceeds 45°C"]},
        8:  {"season": "Extreme Summer",      "is_peak": False, "surge_pct": -35,"crowd": SeasonRisk.LOW,     "events": ["Lowest prices of year — outdoor activities impossible"]},
    },
    "new york": {
        6:  {"season": "Summer",              "is_peak": True,  "surge_pct": 20, "crowd": SeasonRisk.HIGH,    "events": ["NYC Pride Parade (biggest in world)", "Shakespeare in the Park begins"]},
        7:  {"season": "Summer",              "is_peak": True,  "surge_pct": 25, "crowd": SeasonRisk.HIGH,    "events": ["Macy's 4th of July Fireworks", "NYC Outdoor Film Screenings"]},
        11: {"season": "Autumn",              "is_peak": True,  "surge_pct": 30, "crowd": SeasonRisk.HIGH,    "events": ["Macy's Thanksgiving Day Parade (4th Thursday)", "NYC Marathon (first Sunday)"]},
        12: {"season": "Festive",             "is_peak": True,  "surge_pct": 35, "crowd": SeasonRisk.EXTREME, "events": ["Rockefeller Christmas Tree Lighting", "New Year's Eve Times Square (1M+ visitors)"]},
    },
    "singapore": {
        2:  {"season": "Chinese New Year",    "is_peak": True,  "surge_pct": 30, "crowd": SeasonRisk.HIGH,    "events": ["Chinese New Year (Dates vary)", "River Hongbao festival"]},
        8:  {"season": "National Day",        "is_peak": True,  "surge_pct": 25, "crowd": SeasonRisk.HIGH,    "events": ["Singapore National Day (Aug 9) — fireworks, parades"]},
    },
}


# ---------------------------------------------------------------------------
# Tool 1: analyze_season
# ---------------------------------------------------------------------------

def analyze_season(
    destination: str = "",
    travel_month: int = 0,
    departure_date: str = "",
    tool_context=None,
) -> dict[str, Any]:
    """
    Analyse seasonal conditions for the destination using real historical
    climate data from Open-Meteo Archive and curated peak-season knowledge.

    Runs BEFORE hotel booking to surface price/crowd warnings proactively.

    Args:
        destination: City name (auto-read from context if empty).
        travel_month: 1–12. Auto-parsed from departure_date or context if 0.
        departure_date: ISO date YYYY-MM-DD (used if travel_month is 0).
        tool_context: ADK ToolContext.

    Returns:
        Dict matching SeasonalAnalysis schema.
    """
    # --- Resolve from context ---
    if tool_context:
        ctx = load_context(tool_context)
        if not destination:
            destination = ctx.preferences.destination_city
        if travel_month == 0 and ctx.preferences.departure_date:
            travel_month = ctx.preferences.departure_date.month
    if travel_month == 0 and departure_date:
        try:
            travel_month = int(departure_date.split("-")[1])
        except (IndexError, ValueError):
            pass
    if travel_month == 0:
        travel_month = 11  # default demo month

    logger.info(f"[SeasonalTool] Analyzing {destination} — month {travel_month}")

    # Peak-season lookup
    city_key = destination.lower()
    city_peak = _PEAK_DATA.get(city_key, {}).get(travel_month, {
        "season": "Standard", "is_peak": False, "surge_pct": 0,
        "crowd": SeasonRisk.MEDIUM, "events": [],
    })

    # Fetch real historical climate from Open-Meteo Archive via Nominatim coords
    climate = _fetch_real_climate(destination, travel_month)

    # Build warnings
    warnings: list[SeasonalWarning] = []

    surge = city_peak.get("surge_pct", 0)
    if surge >= 30:
        warnings.append(SeasonalWarning(
            category="price",
            severity=SeasonRisk.EXTREME if surge >= 50 else SeasonRisk.HIGH,
            message=(
                f"⚠️ Prices in {destination} are approximately {surge}% above baseline "
                f"in {_month_name(travel_month)} ({city_peak['season']} season)."
            ),
            recommendation="Book flights and hotels at least 3–4 months in advance.",
        ))
    elif surge >= 15:
        warnings.append(SeasonalWarning(
            category="price",
            severity=SeasonRisk.MEDIUM,
            message=f"ℹ️ Mild price increase (~{surge}%) expected during {city_peak['season']}.",
            recommendation="Book 6–8 weeks ahead for best rates.",
        ))

    crowd = city_peak.get("crowd", SeasonRisk.MEDIUM)
    if crowd in (SeasonRisk.HIGH, SeasonRisk.EXTREME):
        warnings.append(SeasonalWarning(
            category="crowd",
            severity=crowd,
            message=(
                f"🏙️ {destination} is {'extremely' if crowd == SeasonRisk.EXTREME else 'very'} busy "
                f"during {city_peak['season']}. Expect 1–2 hour queues at major attractions."
            ),
            recommendation="Purchase skip-the-line tickets in advance (GetYourGuide / Klook).",
        ))

    precip = climate.get("total_precip_mm")
    if precip and precip > 150:
        warnings.append(SeasonalWarning(
            category="weather",
            severity=SeasonRisk.MEDIUM,
            message=f"🌧️ Heavy rainfall expected in {_month_name(travel_month)} (~{precip:.0f}mm average).",
            recommendation="Pack a compact umbrella and lightweight waterproof jacket.",
        ))

    temp = climate.get("avg_temp_c")
    if temp is not None:
        if temp > 35:
            warnings.append(SeasonalWarning(
                category="weather", severity=SeasonRisk.HIGH,
                message=f"🌡️ Extreme heat: average {temp}°C in {_month_name(travel_month)}.",
                recommendation="Stay hydrated, avoid outdoor activities 12:00–15:00, use SPF50+.",
            ))
        elif temp < 0:
            warnings.append(SeasonalWarning(
                category="weather", severity=SeasonRisk.MEDIUM,
                message=f"❄️ Sub-zero temperatures: average {temp}°C in {_month_name(travel_month)}.",
                recommendation="Pack thermal layers and waterproof boots.",
            ))

    # Events warnings
    for event in city_peak.get("events", []):
        if "holiday" in event.lower() or "festival" in event.lower() or "golden week" in event.lower():
            warnings.append(SeasonalWarning(
                category="event", severity=SeasonRisk.MEDIUM,
                message=f"📅 Major event: {event}",
                recommendation="Check if the event affects transport, hotel prices, or site closures.",
            ))

    best_months = _best_months_to_visit(city_key)

    analysis = SeasonalAnalysis(
        destination=destination,
        travel_month=travel_month,
        season=city_peak["season"],
        avg_temp_celsius=climate.get("avg_temp_c"),
        avg_humidity_pct=climate.get("avg_humidity_pct"),
        precipitation_mm=climate.get("total_precip_mm"),
        is_peak_season=city_peak["is_peak"],
        price_surge_pct=float(surge),
        crowd_level=crowd,
        warnings=warnings,
        best_months_to_visit=best_months,
    )

    if tool_context:
        ctx = load_context(tool_context)
        ctx.seasonal_analysis = analysis
        ctx.mark_complete("seasonal_agent")
        save_context(tool_context, ctx)

    return analysis.model_dump(mode="json")


def _fetch_real_climate(destination: str, month: int) -> dict[str, Any]:
    """Fetch real historical climate using Open-Meteo Archive + Nominatim."""
    try:
        coords = run_async(_geocode(destination))
        if not coords:
            return {}
        current_year = date.today().year
        climate = run_async(
            _open_meteo_historical_month(coords["lat"], coords["lon"], current_year, month)
        )
        logger.debug(f"[SeasonalTool] Real climate for {destination} month={month}: {climate}")
        return climate
    except Exception as exc:
        logger.warning(f"[SeasonalTool] Climate fetch failed: {exc}")
        return {}


# ---------------------------------------------------------------------------
# Tool 2: get_weather_forecast
# ---------------------------------------------------------------------------

def get_weather_forecast(
    city: str = "",
    start_date: str = "",
    end_date: str = "",
    latitude: float = 0.0,
    longitude: float = 0.0,
    tool_context=None,
) -> dict[str, Any]:
    """
    Fetch a detailed day-by-day weather forecast using Open-Meteo (free, no key).

    Supports either city name (geocoded via Nominatim) or direct lat/lon.

    Args:
        city: City name (preferred; auto-geocoded via Nominatim).
        start_date: ISO date YYYY-MM-DD.
        end_date:   ISO date YYYY-MM-DD.
        latitude:   Use directly if city is not provided.
        longitude:  Use directly if city is not provided.
        tool_context: ADK ToolContext.

    Returns:
        Dict with {forecast: [{date, temp_max_c, temp_min_c, precipitation_mm, weather_description}]}.
    """
    # Resolve coordinates
    if city and (not latitude or not longitude):
        if tool_context and not city:
            ctx = load_context(tool_context)
            city = ctx.preferences.destination_city
        try:
            coords = run_async(_geocode(city))
            if coords:
                latitude, longitude = coords["lat"], coords["lon"]
        except Exception as exc:
            logger.warning(f"[SeasonalTool] Geocoding failed: {exc}")

    if not latitude or not longitude:
        return {"error": "Could not resolve coordinates for the requested city.", "forecast": []}

    logger.info(f"[SeasonalTool] Fetching forecast ({latitude:.2f},{longitude:.2f}) {start_date}→{end_date}")
    try:
        result = run_async(
            _open_meteo_forecast(latitude, longitude, start_date, end_date)
        )
        return result
    except Exception as exc:
        logger.error(f"[SeasonalTool] Forecast failed: {exc}")
        return {"error": str(exc), "forecast": []}


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
async def _open_meteo_forecast(lat: float, lon: float, start: str, end: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        resp = await client.get(
            f"{settings.open_meteo_base_url}/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "start_date": start,
                "end_date": end,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode,windspeed_10m_max",
                "timezone": "auto",
            },
        )
        resp.raise_for_status()
    daily = resp.json().get("daily", {})
    forecast = [
        {
            "date": daily.get("time", [])[i],
            "temp_max_c": daily.get("temperature_2m_max", [None])[i],
            "temp_min_c": daily.get("temperature_2m_min", [None])[i],
            "precipitation_mm": daily.get("precipitation_sum", [None])[i],
            "wind_kmh": daily.get("windspeed_10m_max", [None])[i],
            "weather_description": _wmo_code(daily.get("weathercode", [0])[i]),
        }
        for i in range(len(daily.get("time", [])))
    ]
    return {"forecast": forecast, "source": "open-meteo (free, no key)"}


# ---------------------------------------------------------------------------
# Tool 3: get_local_events
# ---------------------------------------------------------------------------

def get_local_events(
    destination: str,
    month: int,
    tool_context=None,
) -> dict[str, Any]:
    """
    Return major local events for the destination month from the curated database.

    Args:
        destination: City name.
        month: 1–12.
        tool_context: ADK ToolContext.

    Returns:
        Dict with events list and travel impact ratings.
    """
    logger.info(f"[SeasonalTool] Events for {destination} month={month}")
    city_data = _PEAK_DATA.get(destination.lower(), {}).get(month, {})
    events = city_data.get("events", [])
    return {
        "destination": destination,
        "month": _month_name(month),
        "season": city_data.get("season", "Standard"),
        "is_peak": city_data.get("is_peak", False),
        "events": [{"name": e, "impact": "High" if any(w in e.lower() for w in ["golden week", "new year", "songkran"]) else "Medium"} for e in events],
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _month_name(m: int) -> str:
    return ["", "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December"][m]


def _best_months_to_visit(city_key: str) -> list[str]:
    peak = _PEAK_DATA.get(city_key, {})
    best = [_month_name(m) for m, d in sorted(peak.items())
            if not d.get("is_peak") and d.get("surge_pct", 0) <= 10]
    return best if best else ["February", "September"]


def _wmo_code(code: int | None) -> str:
    if code is None:
        return "Unknown"
    mapping = {
        0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
        45: "Foggy", 48: "Icy fog", 51: "Light drizzle", 53: "Moderate drizzle",
        55: "Dense drizzle", 61: "Light rain", 63: "Moderate rain", 65: "Heavy rain",
        71: "Light snow", 73: "Moderate snow", 75: "Heavy snow",
        80: "Light showers", 81: "Moderate showers", 82: "Heavy showers",
        95: "Thunderstorm", 99: "Thunderstorm with hail",
    }
    return mapping.get(code, f"WMO code {code}")
