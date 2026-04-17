"""
travel_advisor/schemas/travel_context.py

Shared Pydantic schemas that flow through the entire multi-agent pipeline.
The TravelContext object is stored in ADK session state and is the single
source of truth that every sub-agent reads from and writes to.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class CabinClass(str, Enum):
    ECONOMY = "economy"
    PREMIUM_ECONOMY = "premium_economy"
    BUSINESS = "business"
    FIRST = "first"


class HotelStar(int, Enum):
    ONE = 1
    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5


class SeasonRisk(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EXTREME = "extreme"


# ---------------------------------------------------------------------------
# Sub-schemas (written by individual agents)
# ---------------------------------------------------------------------------

class UserPreferences(BaseModel):
    """Parsed from the user's initial request by the Orchestrator."""
    origin_city: str = ""
    destination_city: str = ""
    # ── A2A Published by Flight Agent ────────────────────────────────────────
    # These fields are written by the Flight Agent upon completion and are
    # consumed deterministically by the Hotel Agent (check-in date/city) and
    # the Culinary Agent (destination city for cuisine personalisation).
    arrival_city: str = ""          # IATA code of arrival airport
    arrival_airport: str = ""       # Human-readable airport name
    arrival_time: datetime | None = None  # Actual scheduled arrival datetime
    # ─────────────────────────────────────────────────────────────────────────
    departure_date: date | None = None
    return_date: date | None = None
    trip_duration_days: int = 5
    num_travelers: int = 1
    budget_usd: float | None = None
    cabin_class: CabinClass = CabinClass.ECONOMY
    dietary_restrictions: list[str] = Field(default_factory=list)   # e.g. ["vegan", "gluten-free"]
    hotel_min_stars: HotelStar = HotelStar.THREE
    preferred_amenities: list[str] = Field(default_factory=list)    # e.g. ["pool", "spa"]
    interests: list[str] = Field(default_factory=list)              # e.g. ["history", "food"]
    trip_style: str = "standard"                                    # "luxury", "budget", "adventure"
    special_requests: str = ""


class FlightResult(BaseModel):
    """Populated by the Flight Agent."""
    flight_id: str = ""
    airline: str = ""
    flight_number: str = ""
    origin: str = ""
    destination: str = ""
    departure_time: datetime | None = None
    arrival_time: datetime | None = None
    duration_minutes: int = 0
    stops: int = 0
    price_usd: float = 0.0
    cabin_class: CabinClass = CabinClass.ECONOMY
    baggage_policy: str = ""
    booking_url: str = ""
    legs: list[dict[str, Any]] = Field(default_factory=list)   # multi-leg details
    fallback_used: bool = False                                 # True if backup result


class HotelResult(BaseModel):
    """Populated by the Hotel Agent."""
    hotel_id: str = ""
    name: str = ""
    stars: float = 0.0
    address: str = ""
    city: str = ""
    price_per_night_usd: float = 0.0
    total_price_usd: float = 0.0
    amenities: list[str] = Field(default_factory=list)
    distance_to_center_km: float = 0.0
    rating: float = 0.0
    review_count: int = 0
    check_in: date | None = None
    check_out: date | None = None
    booking_url: str = ""
    nearby_landmarks: list[str] = Field(default_factory=list)


class Attraction(BaseModel):
    """A single attraction or POI."""
    name: str
    category: str = ""
    description: str = ""
    historical_context: str = ""
    opening_hours: str = ""
    admission_fee_usd: float | None = None
    is_hidden_gem: bool = False
    google_maps_url: str = ""
    rating: float | None = None


class DestinationInfo(BaseModel):
    """Populated by the Destination & Attraction Agent."""
    city: str = ""
    country: str = ""
    overview: str = ""
    top_attractions: list[Attraction] = Field(default_factory=list)
    hidden_gems: list[Attraction] = Field(default_factory=list)
    cultural_tips: list[str] = Field(default_factory=list)
    local_language_phrases: dict[str, str] = Field(default_factory=dict)


class SeasonalWarning(BaseModel):
    """A single warning from the Seasonal Intelligence Agent."""
    category: str       # "weather", "crowd", "price", "event"
    severity: SeasonRisk
    message: str
    recommendation: str


class SeasonalAnalysis(BaseModel):
    """Populated by the Seasonal Intelligence Agent."""
    destination: str = ""
    travel_month: int = 0
    season: str = ""
    avg_temp_celsius: float | None = None
    avg_humidity_pct: float | None = None
    precipitation_mm: float | None = None
    is_peak_season: bool = False
    price_surge_pct: float = 0.0     # estimated % above baseline
    crowd_level: SeasonRisk = SeasonRisk.LOW
    warnings: list[SeasonalWarning] = Field(default_factory=list)
    best_months_to_visit: list[str] = Field(default_factory=list)


class MealRecommendation(BaseModel):
    """A single restaurant / food recommendation."""
    name: str
    cuisine_type: str = ""
    address: str = ""
    price_range: str = ""            # "$", "$$", "$$$", "$$$$"
    dietary_tags: list[str] = Field(default_factory=list)
    signature_dish: str = ""
    rating: float | None = None
    google_maps_url: str = ""


class CulinaryGuide(BaseModel):
    """Populated by the Culinary Agent."""
    destination: str = ""
    local_specialties: list[str] = Field(default_factory=list)
    dietary_friendly_options: list[str] = Field(default_factory=list)
    must_try_dishes: list[str] = Field(default_factory=list)
    restaurants: list[MealRecommendation] = Field(default_factory=list)
    food_markets: list[str] = Field(default_factory=list)
    culinary_tips: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Master context — stored in ADK session state under key "travel_context"
# ---------------------------------------------------------------------------

class TravelContext(BaseModel):
    """
    Shared state object — the A2A (Agent-to-Agent) communication backbone.
    Stored in ADK session state as a JSON dict under key 'travel_context'.

    A2A Protocol — deterministic context-passing lifecycle:

      ① Orchestrator        parses user intent
                            → writes: preferences (destination, dates, dietary, trip_style)

      ② SeasonalAgent       reads:  preferences.destination_city, preferences.departure_date
                            → writes: seasonal_analysis (peak-season warnings, price-surge %)
                            !! CONSTRAINT: must complete before Hotel Agent to warn on pricing

      ③ FlightAgent         reads:  preferences.origin_city, destination_city, departure_date
                            → writes: flights[], preferences.arrival_city,
                                      preferences.arrival_airport, preferences.arrival_time
                            ↳ PUBLISHES arrival_city + arrival_time for downstream agents

      ④ HotelAgent          reads:  preferences.arrival_city   ← from FlightAgent
                                    preferences.arrival_time   ← from FlightAgent (auto check-in)
                                    seasonal_analysis.warnings ← from SeasonalAgent
                            → writes: hotels[]

      ⑤ DestinationAgent    reads:  preferences.arrival_city   ← from FlightAgent
                            → writes: destination_info (attractions, culture, hidden gems)

      ⑥ CulinaryAgent       reads:  destination_info.city      ← from DestinationAgent
                                    preferences.dietary_restrictions ← from Orchestrator
                                    preferences.arrival_city   ← from FlightAgent (fallback)
                            → writes: culinary_guide

      ⑦ Orchestrator        reads: all fields
                            → writes: final_itinerary (synthesised Markdown)
    """

    session_id: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    flights: list[FlightResult] = Field(default_factory=list)
    hotels: list[HotelResult] = Field(default_factory=list)
    destination_info: DestinationInfo = Field(default_factory=DestinationInfo)
    seasonal_analysis: SeasonalAnalysis = Field(default_factory=SeasonalAnalysis)
    culinary_guide: CulinaryGuide = Field(default_factory=CulinaryGuide)

    # Agent execution metadata
    agents_completed: list[str] = Field(default_factory=list)
    agents_failed: list[str] = Field(default_factory=list)
    fallback_messages: list[str] = Field(default_factory=list)
    final_itinerary: str = ""       # Markdown itinerary composed by Orchestrator

    def mark_complete(self, agent_name: str) -> None:
        if agent_name not in self.agents_completed:
            self.agents_completed.append(agent_name)

    def mark_failed(self, agent_name: str, reason: str) -> None:
        if agent_name not in self.agents_failed:
            self.agents_failed.append(agent_name)
        self.fallback_messages.append(f"[{agent_name}] {reason}")

    def to_state_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict suitable for ADK session state storage."""
        return self.model_dump(mode="json")

    @classmethod
    def from_state_dict(cls, data: dict[str, Any]) -> "TravelContext":
        """Deserialize from ADK session state dict."""
        return cls.model_validate(data)
