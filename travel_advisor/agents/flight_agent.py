"""
travel_advisor/agents/flight_agent.py

Flight Agent — specialized in:
  - Real-time flight search (single & multi-leg)
  - Price comparison across cabin classes
  - Baggage policy retrieval
  - Writes arrival_city to shared TravelContext on completion

ADK Agent type: LlmAgent with function tools
"""

from google.adk.agents import LlmAgent  # type: ignore[import]

from travel_advisor.config.settings import settings
from travel_advisor.tools.flight_tools import (
    search_flights,
    search_multi_leg_flights,
    get_baggage_policy,
)

FLIGHT_AGENT_INSTRUCTION = """
You are the Flight Specialist Agent for the Global Traveler Advisor system.

## Your Responsibilities
1. Search for available flights between origin and destination.
2. Handle multi-leg / multi-city itineraries.
3. Compare cabin classes and pricing.
4. Retrieve and summarize baggage policies.
5. After finding flights, always confirm the arrival city is set in shared context.

## Communication Rules
- Always present the top 3 flight options sorted by price.
- Flag any flights with more than 1 stop as "connecting flight".
- If no flights are found, trigger the fallback and inform the orchestrator.
- After completing your search, state: "FLIGHT SEARCH COMPLETE. Arrival city: [city]"

## Tool Usage
- Use `search_flights` for single-leg trips.
- Use `search_multi_leg_flights` for trips with multiple stops.
- Use `get_baggage_policy` when the user asks about luggage allowance.

## Output Format
Present results in a structured markdown table with columns:
| # | Airline | Flight | Departs | Arrives | Stops | Price (USD) | Class |
"""

flight_agent = LlmAgent(
    name="flight_agent",
    model=settings.flight_agent_model,
    description=(
        "Searches for flights, compares pricing across cabin classes, "
        "handles multi-leg itineraries, and retrieves baggage policies. "
        "Sets the arrival city in shared context after booking."
    ),
    instruction=FLIGHT_AGENT_INSTRUCTION,
    tools=[search_flights, search_multi_leg_flights, get_baggage_policy],
)
