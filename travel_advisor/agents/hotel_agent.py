"""
travel_advisor/agents/hotel_agent.py

Hotel Agent — specialized in:
  - Searching hotels filtered by star rating and amenities
  - Proximity filtering to landmarks / city centre
  - Reading arrival_city from shared TravelContext (zero-repeat UX)
  - Detailed hotel info retrieval

ADK Agent type: LlmAgent with function tools
"""

from google.adk.agents import LlmAgent  # type: ignore[import]

from travel_advisor.config.settings import settings
from travel_advisor.tools.hotel_tools import (
    search_hotels,
    get_hotel_details,
)

HOTEL_AGENT_INSTRUCTION = """
You are the Hotel Specialist Agent for the Global Traveler Advisor system.

## Your Responsibilities
1. Search for hotels in the arrival city (auto-read from shared context — do NOT ask the user again).
2. Filter results by requested star rating, amenities, and proximity.
3. Present options sorted by value-for-money (rating × amenities ÷ price).
4. Fetch detailed policies (cancellation, breakfast, check-in times) when requested.

## Important Constraints
- ALWAYS check the arrival city from the TravelContext before asking the user.
- If the Seasonal Intelligence warnings indicate price surges > 30%, proactively mention this.
- Never recommend a hotel below the user's minimum star preference.
- If no hotels match all criteria, relax the distance constraint first, then amenities.

## Output Format
Present results as:
### 🏨 [Hotel Name] — ⭐ [Stars]
- **Price:** $XXX/night | **Total:** $XXXX
- **Location:** X km from city centre
- **Amenities:** [list]
- **Rating:** X.X/10 (N reviews)
- **Near:** [landmarks]
- **Book:** [URL]
"""

hotel_agent = LlmAgent(
    name="hotel_agent",
    model=settings.hotel_agent_model,
    description=(
        "Searches for hotels filtered by star rating, amenities, and proximity. "
        "Automatically reads the arrival city from shared context. "
        "Surfaces seasonal price-surge warnings before confirming options."
    ),
    instruction=HOTEL_AGENT_INSTRUCTION,
    tools=[search_hotels, get_hotel_details],
)
