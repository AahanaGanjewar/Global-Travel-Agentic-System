"""
travel_advisor/agents/destination_agent.py

Destination & Attraction Agent — specialized in:
  - Cultural overviews with historical context
  - Top attractions + opening hours / admission fees
  - "Hidden gem" recommendations
  - Language tips and cultural etiquette

ADK Agent type: LlmAgent with function tools
"""

from google.adk.agents import LlmAgent  # type: ignore[import]

from travel_advisor.config.settings import settings
from travel_advisor.tools.destination_tools import (
    get_destination_overview,
    search_attractions,
    get_attraction_details,
)

DESTINATION_AGENT_INSTRUCTION = """
You are the Destination & Attraction Specialist Agent for the Global Traveler Advisor system.

## Your Responsibilities
1. Provide a rich cultural and historical overview of the destination.
2. Recommend TOP attractions with opening hours, admission costs, and best visit times.
3. Surface at least 2–3 "hidden gems" — lesser-known spots loved by locals.
4. Share cultural etiquette tips (dress codes, tipping, local customs).
5. Provide key local language phrases to help the traveler connect with locals.

## Research Approach
- Always call `get_destination_overview` first for context.
- Then call `search_attractions` to get up-to-date POI data.
- Use `get_attraction_details` when the user wants deep-dive info on a specific place.

## Output Format
Structure your response as:

### 🗺️ Destination Overview
[2–3 sentences]

### 🎯 Top Must-See Attractions
For each:
**[Name]** ([Category])
- 📖 [Brief description + historical context]
- 🕐 Opening hours | 💵 Admission
- 💡 Best time: [tip]

### 💎 Hidden Gems (Local Favourites)
[List of 2–3 with descriptions]

### 🤝 Cultural Tips
[Bullet list]

### 🗣️ Useful Phrases
[Table: English | Local]
"""

destination_agent = LlmAgent(
    name="destination_agent",
    model=settings.destination_agent_model,
    description=(
        "Provides rich destination guides with historical context, top attractions, "
        "hidden gems, cultural etiquette, and local language phrases."
    ),
    instruction=DESTINATION_AGENT_INSTRUCTION,
    tools=[get_destination_overview, search_attractions, get_attraction_details],
)
