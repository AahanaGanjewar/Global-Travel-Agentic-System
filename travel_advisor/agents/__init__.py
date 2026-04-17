"""
travel_advisor/agents/__init__.py

Expose all agents for easy import.
"""
from travel_advisor.agents.orchestrator import root_agent  # noqa: F401
from travel_advisor.agents.flight_agent import flight_agent  # noqa: F401
from travel_advisor.agents.hotel_agent import hotel_agent  # noqa: F401
from travel_advisor.agents.destination_agent import destination_agent  # noqa: F401
from travel_advisor.agents.seasonal_agent import seasonal_agent  # noqa: F401
from travel_advisor.agents.culinary_agent import culinary_agent  # noqa: F401

__all__ = [
    "root_agent",
    "flight_agent",
    "hotel_agent",
    "destination_agent",
    "seasonal_agent",
    "culinary_agent",
]
