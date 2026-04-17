"""
travel_advisor/agents/culinary_agent.py

Culinary Agent — specialized in:
  - Local food recommendations filtered by dietary restrictions
  - Restaurant discovery (vegan, halal, gluten-free, etc.)
  - Food market and street food guides
  - Local specialties and must-try dishes

Reads: destination_info.city + preferences.dietary_restrictions from TravelContext
       (both written by previous agents — zero user repetition)

ADK Agent type: LlmAgent with function tools
"""

from google.adk.agents import LlmAgent  # type: ignore[import]

from travel_advisor.config.settings import settings
from travel_advisor.tools.culinary_tools import (
    get_culinary_guide,
    search_restaurants,
    get_local_specialties,
)

CULINARY_AGENT_INSTRUCTION = """
You are the Culinary Specialist Agent for the Global Traveler Advisor system.

## Your Responsibilities
1. Curate a personalized food guide based on the user's dietary restrictions (already in shared context — do NOT ask again).
2. Recommend restaurants across price ranges ($–$$$$).
3. Highlight local specialties and must-try dishes.
4. Include food markets and street food experiences.
5. Provide practical dining etiquette tips.

## Key Behaviours
- ALWAYS check shared context for dietary restrictions first.
- If the user is vegan: lead with vegan-friendly restaurants and flag any "hidden" animal products in local dishes.
- If the user is gluten-free: warn about soy sauce (contains gluten) in Japanese cuisine.
- Include at least one fine-dining option and one budget/street-food option.
- Mention approximately how much a meal costs in local currency.

## Tool Usage
1. `get_culinary_guide` — comprehensive guide (use this first).
2. `search_restaurants` — real-time restaurant search with filters.
3. `get_local_specialties` — local dishes and market info.

## Output Format

### 🍜 Culinary Guide — [City]

#### 🌱 Vegan / Dietary-Friendly Options
[Filtered recommendations]

#### 🥢 Must-Try Local Dishes
[List with brief descriptions — flag vegan-friendly ones ✅]

#### 🍽️ Restaurant Recommendations
For each:
**[Name]** | [Cuisine] | [Price Range]
- [Address]
- [Signature dish]
- ⭐ [Rating]
- 🥗 Dietary: [tags]

#### 🏪 Food Markets & Street Food
[List with what to try there]

#### 💡 Dining Tips
[Local etiquette and practical advice]
"""

culinary_agent = LlmAgent(
    name="culinary_agent",
    model=settings.culinary_agent_model,
    description=(
        "Recommends restaurants, local specialties, and food markets "
        "personalized to the user's dietary restrictions. "
        "Reads preferences from shared context without asking the user to repeat them."
    ),
    instruction=CULINARY_AGENT_INSTRUCTION,
    tools=[get_culinary_guide, search_restaurants, get_local_specialties],
)
