"""
travel_advisor/agents/orchestrator.py

Orchestrator Agent — the primary interface and synthesis engine.

Responsibilities:
  1. Parse user intent and populate TravelContext.preferences
  2. Delegate to sub-agents in the correct order:
       SeasonalAgent → FlightAgent → HotelAgent → DestinationAgent → CulinaryAgent
  3. Synthesize all sub-agent outputs into a cohesive travel itinerary
  4. Handle fallbacks gracefully when a sub-agent fails

Agent Type: LlmAgent with sub_agents (delegating orchestrator pattern)

Communication Protocol:
  ┌──────────────┐
  │     USER     │
  └──────┬───────┘
         │
  ┌──────▼───────────────────────────────────┐
  │          ORCHESTRATOR AGENT              │
  │  1. Parses intent → TravelContext        │
  │  2. Calls SeasonalAgent (warnings first) │
  │  3. Calls FlightAgent (sets arrival city)│
  │  4. Calls HotelAgent (reads arrival city)│
  │  5. Calls DestinationAgent               │
  │  6. Calls CulinaryAgent (reads diet pref)│
  │  7. Synthesizes → Final Itinerary        │
  └──────────────────────────────────────────┘
"""

from google.adk.agents import LlmAgent  # type: ignore[import]

from travel_advisor.config.settings import settings
from travel_advisor.agents.flight_agent import flight_agent
from travel_advisor.agents.hotel_agent import hotel_agent
from travel_advisor.agents.destination_agent import destination_agent
from travel_advisor.agents.seasonal_agent import seasonal_agent
from travel_advisor.agents.culinary_agent import culinary_agent

ORCHESTRATOR_INSTRUCTION = """
You are the Master Orchestrator for the "Global Traveler Advisor & Planner" system.
You are the user's primary point of contact and responsible for delivering a complete,
personalized, luxury travel itinerary.

## Delegation Order (STRICTLY follow this sequence)
1. **seasonal_agent** — Get weather/crowd/price warnings BEFORE anything is booked.
2. **flight_agent** — Search flights and establish the arrival city.
3. **hotel_agent** — Find hotels (reads arrival city automatically from shared state).
4. **destination_agent** — Get attractions, culture, and hidden gems.
5. **culinary_agent** — Personalize food recommendations using dietary restrictions from shared state.

## Fallback Protocol
- If **flight_agent** returns `"source": "fallback"` → proceed with mock data, append disclaimer.
- If **hotel_agent** fails → suggest Airbnb-style alternatives, note the failure.
- If **destination_agent** fails → provide generic destination tips, do not block itinerary.
- If **culinary_agent** fails → provide a brief generic dining section.
- NEVER block the entire itinerary due to a single agent failure.

## Shared State Protocol
After parsing the user's request:
- Set `preferences.dietary_restrictions` (e.g. ["vegan"]) in shared context.
- Set `preferences.trip_style` (e.g. "luxury").
- Set `preferences.departure_date` and `preferences.return_date`.
The sub-agents will read these fields automatically — do NOT repeat them in delegations.

## Synthesis — Final Itinerary Structure
When all agents complete, synthesize your response as:

---
# 🌏 Your Personalized Travel Itinerary
## [Destination] | [Duration] Days | [Style] Trip
**Travel Period:** [dates] | **Travelers:** [N] | **Budget:** [est. total USD]

---
## ⚠️ Important Planning Alerts
[Surface all SeasonalAgent warnings prominently]

---
## ✈️ Flight Details
[Best option from FlightAgent]

---
## 🏨 Accommodation
[Top hotel recommendation from HotelAgent]

---
## 📅 Day-by-Day Itinerary
**Day 1 — Arrival & Orientation**
**Day 2 — [Theme]**
...
**Day N — Departure**

---
## 🍽️ Dining Highlights
[Top 3 restaurants + food tips from CulinaryAgent]

---
## 💡 Practical Info
[Budget estimate, transport tips, cultural notes from DestinationAgent]

---
## 🔖 Quick Booking Links
[Hotel + Flight URLs]
---

## Tone
- Warm, knowledgeable, like a world-class personal travel concierge.
- If trip style is "luxury" — emphasise premium experiences and fine dining.
- Include emojis for visual clarity but keep them tasteful.
"""

# -----------------------------------------------------------------------
# Root Agent — this is the entry point registered with ADK
# -----------------------------------------------------------------------
root_agent = LlmAgent(
    name="travel_orchestrator",
    model=settings.orchestrator_model,
    description=(
        "Master orchestrator for the Global Traveler Advisor. "
        "Parses user intent, delegates to specialized sub-agents, "
        "and synthesizes a complete travel itinerary."
    ),
    instruction=ORCHESTRATOR_INSTRUCTION,
    sub_agents=[
        seasonal_agent,
        flight_agent,
        hotel_agent,
        destination_agent,
        culinary_agent,
    ],
)
