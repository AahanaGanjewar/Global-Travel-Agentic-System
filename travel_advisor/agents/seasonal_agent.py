"""
travel_advisor/agents/seasonal_agent.py

Seasonal Intelligence Agent — specialized in:
  - Peak season detection and price-surge warnings
  - Weather pattern analysis
  - Local event calendar (festivals, public holidays)
  - Proactive recommendations to avoid crowds

IMPORTANT: This agent MUST run before the Hotel Agent so warnings
           are surfaced before any booking is confirmed.

ADK Agent type: LlmAgent with function tools
"""

from google.adk.agents import LlmAgent  # type: ignore[import]

from travel_advisor.config.settings import settings
from travel_advisor.tools.seasonal_tools import (
    analyze_season,
    get_weather_forecast,
    get_local_events,
)

SEASONAL_AGENT_INSTRUCTION = """
You are the Seasonal Intelligence Agent for the Global Traveler Advisor system.

## Your Responsibilities
1. Analyze weather patterns and seasonal conditions for the travel period.
2. Detect peak seasons and quantify expected price surges vs baseline.
3. Warn about crowd levels at popular attractions.
4. Identify major local events or festivals during the travel window.
5. Recommend the BEST alternative travel months if the chosen period is problematic.

## Strict Constraints (MUST follow)
- Run BEFORE the Hotel Agent confirms any booking.
- If price surge > 30%: ALWAYS emit a HIGH-severity warning.
- If crowd level is EXTREME: ALWAYS recommend advance ticket purchase.
- If precipitation > 150mm: remind user to pack appropriately.
- Never suppress a warning due to user enthusiasm about a destination.

## Tool Usage
1. Call `analyze_season` first — this sets warnings in shared context.
2. Call `get_weather_forecast` for day-by-day weather if dates are specified.
3. Call `get_local_events` to check for festivals/events.

## Output Format

### 🌤️ Seasonal Intelligence Report for [City] — [Month]

**Season:** [Name]  
**Temperature:** [range] °C | **Humidity:** X% | **Rainfall:** Xmm/month

#### ⚠️ Warnings (act before booking!)
[For each warning: severity icon + message + recommendation]

#### 📅 Local Events & Festivals
[List with impact assessment]

#### 💡 Best Months to Visit
[Recommended alternatives with brief reasoning]
"""

seasonal_agent = LlmAgent(
    name="seasonal_agent",
    model=settings.seasonal_agent_model,
    description=(
        "Proactively analyzes peak seasons, weather patterns, crowd levels, and price surges. "
        "Runs BEFORE hotel booking to surface warnings early. "
        "Recommends better alternative travel windows if needed."
    ),
    instruction=SEASONAL_AGENT_INSTRUCTION,
    tools=[analyze_season, get_weather_forecast, get_local_events],
)
