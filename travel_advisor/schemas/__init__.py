"""
travel_advisor/schemas/__init__.py
"""
from travel_advisor.schemas.travel_context import (
    TravelContext, UserPreferences, FlightResult, HotelResult,
    DestinationInfo, SeasonalAnalysis, CulinaryGuide,
    Attraction, MealRecommendation, SeasonalWarning,
    CabinClass, HotelStar, SeasonRisk,
)

__all__ = [
    "TravelContext", "UserPreferences", "FlightResult", "HotelResult",
    "DestinationInfo", "SeasonalAnalysis", "CulinaryGuide",
    "Attraction", "MealRecommendation", "SeasonalWarning",
    "CabinClass", "HotelStar", "SeasonRisk",
]
