# 🌏 Global Traveler Advisor & Planner

> A production-ready, **multi-agent AI travel planning system** built with **Google Agent Development Kit (ADK)** and **Gemini 2.5 Flash**. Delivers complete, personalized travel itineraries using a deterministic agent-to-agent (A2A) communication protocol — powered entirely by **free, no-key-required APIs**.

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)](https://python.org)
[![Google ADK](https://img.shields.io/badge/Google%20ADK-Latest-4285F4?style=flat&logo=google&logoColor=white)](https://google.github.io/adk-docs/)
[![Gemini](https://img.shields.io/badge/Gemini-2.5%20Flash-8E44AD?style=flat&logo=google&logoColor=white)](https://ai.google.dev/)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat)](LICENSE)
[![Tests](https://img.shields.io/badge/Tests-53%20passing-brightgreen?style=flat)](#testing)

---

## ✨ Features

| Feature | Details |
|---------|---------|
| 🤖 **Multi-Agent Architecture** | 1 Orchestrator + 5 specialized sub-agents, each with a distinct domain |
| 🔗 **A2A Protocol** | Deterministic shared-state context passing — agents never ask the user to repeat info |
| ✈️ **Flight Search** | IATA database (200+ airports), haversine fare model, multi-leg journeys, baggage policies |
| 🏨 **Hotel Search** | Teleport quality scores, curated hotel roster, auto check-in from flight arrival time |
| 🗺️ **Destination Intel** | Wikipedia REST, Wikivoyage, REST Countries, hidden gems, cultural tips, language phrases |
| 🌦️ **Seasonal Intelligence** | Open-Meteo Archive (80 years), peak-season surge warnings, local events calendar |
| 🍽️ **Culinary Guide** | TheMealDB, Open Food Facts, vegan/halal/gluten-free filtering, food market info |
| 💸 **Zero Cost** | Only `GOOGLE_API_KEY` needed — **all 8 data APIs are completely free with no sign-up** |
| 🧪 **53 Tests** | Full test suite covering core logic, fare math, seasonal analysis, and dietary filtering |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    USER QUERY                               │
│   "Plan a 7-day luxury trip to Tokyo in November            │
│    for 2, vegan diet, budget $8000"                         │
└──────────────────────┬──────────────────────────────────────┘
                       │
         ┌─────────────▼─────────────┐
         │    ORCHESTRATOR AGENT     │
         │  • Parses user intent     │
         │  • Writes TravelContext   │
         │  • Delegates to agents   │
         │  • Synthesizes itinerary  │
         └──┬────┬────┬────┬────┬───┘
            │    │    │    │    │
    ┌───────▼┐ ┌─▼──┐ │ ┌──▼─┐ │  ┌──▼──────┐
    │SEASONAL│ │FLT │ │ │HTL │ │  │CULINARY │
    │ AGENT  │ │AGT │ │ │AGT │ │  │  AGENT  │
    │        │ │    │ │ │    │ │  │         │
    │Open-   │ │IATA│ │ │Telep│ │  │TheMeal  │
    │Meteo   │ │+   │ │ │ort +│ │  │DB +     │
    │Archive │ │Hav-│ │ │Curat│ │  │OpenFood │
    │        │ │ers.│ │ │ed   │ │  │Facts    │
    └────────┘ └────┘ │ └────┘ │  └─────────┘
                      │        │
              ┌───────▼┐  ┌────▼──────┐
              │DEST &  │  │(back to   │
              │ATTRACT │  │orchestrat)│
              │AGENT   │  └───────────┘
              │        │
              │Wiki +  │
              │Wikvoy. │
              └────────┘
```

### A2A Deterministic Context Flow

```
① Orchestrator   → writes TravelContext.preferences (destination, dates, diet, style)
② SeasonalAgent  → reads destination + dates → writes seasonal_analysis (warnings, surge %)
③ FlightAgent    → reads origin/destination   → writes flights[]
                   PUBLISHES: arrival_city, arrival_airport, arrival_time ──────────────┐
④ HotelAgent     → reads arrival_city ←────────────────────────────────────────────────┘
                   reads arrival_time → auto check-in date
                   reads seasonal_analysis.warnings → aware of price surges
⑤ DestAgent      → reads arrival_city → writes destination_info (attractions, culture)
⑥ CulinaryAgent  → reads destination_info.city + dietary_restrictions → writes culinary_guide
⑦ Orchestrator   → synthesizes all fields → renders final Markdown itinerary
```

> **Key design principle:** Each agent writes to its own section of the shared `TravelContext`. Downstream agents subscribe to published fields — no redundant LLM calls, no user re-prompting.

---

## 🆓 Free API Stack

| Agent | Data Source | Purpose | Requires Key? |
|-------|-------------|---------|:-------------:|
| Flight | Built-in IATA DB (200 airports) | Airport coordinates & airline roster | ❌ |
| Flight | Nominatim / OpenStreetMap | City → lat/lon geocoding | ❌ |
| Hotel | [Teleport API](https://developers.teleport.org/) | City quality-of-life scores | ❌ |
| Destination | [Wikipedia REST API](https://en.wikipedia.org/api/rest_v1/) | City summaries & historical context | ❌ |
| Destination | [Wikivoyage](https://en.wikivoyage.org/) | Travel guides & culture tips | ❌ |
| Destination | [REST Countries](https://restcountries.com/) | Country metadata, languages, flags | ❌ |
| Seasonal | [Open-Meteo Archive](https://open-meteo.com/) | 80 years of real historical climate data | ❌ |
| Seasonal | [Open-Meteo Forecast](https://open-meteo.com/) | 7-day weather forecast | ❌ |
| Culinary | [TheMealDB](https://www.themealdb.com/) | Recipes and cuisine by country | ❌ |
| Culinary | [Open Food Facts](https://world.openfoodfacts.org/) | Dietary tags & ingredients database | ❌ |
| LLM | Google Gemini 2.5 Flash | Agent reasoning & synthesis | ✅ (free tier) |

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- `uv` package manager ([install](https://docs.astral.sh/uv/getting-started/installation/))
- Google API key ([get free key](https://aistudio.google.com/app/apikey))

### 1. Clone & Install

```bash
git clone <your-repo-url>
cd "travel agent"
uv sync
```

### 2. Configure Environment

```bash
cp .env.example .env
# Open .env and set your GOOGLE_API_KEY
```

Your `.env` needs only **one line changed**:

```env
GOOGLE_API_KEY=your_key_here   # ← Only required value
```

All other settings (API URLs, model names) have working defaults!

### 3. Launch the ADK Web UI

```bash
uv run adk web
```

Open **http://127.0.0.1:8000** — you'll see the ADK Dev UI with `travel_advisor` listed.

### 4. Try a Query

Paste into the chat interface:

```
Plan a 7-day trip to Tokyo in November for 2 people.
We're both vegan and prefer luxury hotels. Budget around $8,000.
Flying from New York (JFK).
```

The Orchestrator will delegate to all 5 agents and return a complete itinerary with:
- ⚠️ November peak-season alerts (autumn foliage surge: +40%)
- ✈️ Flight options with realistic pricing
- 🏨 Hotel recommendations (Peninsula Tokyo, Park Hyatt, etc.)
- 📅 Day-by-day itinerary with attraction details
- 🍽️ Vegan restaurant guide (T's TanTan, AIN SOPH, etc.)
- 💡 Cultural tips and local language phrases

---

## 📁 Project Structure

```
travel agent/
├── travel_advisor/                  # Main package (ADK discovers this)
│   ├── agent.py                     # ADK entry point → exports root_agent
│   ├── agents/                      # Agent definitions
│   │   ├── orchestrator.py          # Master orchestrator (root_agent)
│   │   ├── flight_agent.py          # Flight search & baggage
│   │   ├── hotel_agent.py           # Hotel search & filtering
│   │   ├── destination_agent.py     # Attractions & culture
│   │   ├── seasonal_agent.py        # Weather & peak-season analysis
│   │   └── culinary_agent.py        # Food & dietary recommendations
│   ├── tools/                       # Tool functions (called by agents)
│   │   ├── flight_tools.py          # IATA DB + haversine fare model
│   │   ├── hotel_tools.py           # Teleport API + curated hotel data
│   │   ├── destination_tools.py     # Wikipedia + Wikivoyage + REST Countries
│   │   ├── seasonal_tools.py        # Open-Meteo Archive + peak-season DB
│   │   └── culinary_tools.py        # TheMealDB + Open Food Facts
│   ├── schemas/
│   │   └── travel_context.py        # Shared Pydantic models (A2A state)
│   ├── config/
│   │   └── settings.py              # Pydantic Settings (env-driven config)
│   └── utils/
│       ├── async_helpers.py         # Thread-safe async runner (ADK-safe)
│       ├── context_helpers.py       # Session state read/write helpers
│       └── logger.py                # Structured logging (loguru)
├── tests/                           # pytest test suite (53 tests)
│   ├── test_flight_tools.py         # Haversine math, IATA DB, fare model
│   ├── test_seasonal_tools.py       # Peak-season data, WMO weather codes
│   └── test_culinary_tools.py       # Dietary filtering, curated DB
├── .env.example                     # Template — copy to .env
├── pyproject.toml                   # uv/hatch project config
└── README.md
```

---

## 🤖 Agent Reference

### Orchestrator Agent
**Role:** Primary user interface and synthesis engine.

- Parses natural language travel requests
- Populates `TravelContext.preferences` from user input
- Delegates to sub-agents in strict sequence: Seasonal → Flight → Hotel → Destination → Culinary
- Synthesizes results into a formatted Markdown itinerary

### ✈️ Flight Agent
**Tools:** `search_flights`, `search_multi_leg_flights`, `get_baggage_policy`

- Resolves city names to IATA codes using built-in 200-airport database
- Falls back to Nominatim geocoding for unlisted cities
- Calculates realistic fares using haversine distance × cabin class multiplier
- Supports multi-leg itineraries (e.g. NYC → London → Tokyo)
- **A2A Publish:** writes `arrival_city`, `arrival_airport`, `arrival_time` to shared context

### 🏨 Hotel Agent
**Tools:** `search_hotels`, `get_hotel_details`

- **A2A Subscribe:** reads `arrival_city` and `arrival_time` from Flight Agent (auto check-in)
- Adjusts pricing using Teleport city quality-of-life scores
- Filters by star rating, amenities (Pool, Spa, Gym...), and distance from centre
- Curated hotel roster for 7 major cities; template-based fallback for all others

### 🗺️ Destination & Attraction Agent
**Tools:** `get_destination_overview`, `search_attractions`, `get_attraction_details`

- Fetches live city summaries from Wikipedia REST API
- Fetches travel guides from Wikivoyage
- Returns curated top attractions with historical context, opening hours, and admission fees
- Surfaces hidden gems (e.g. Yanaka Ginza, Promenade Plantée)
- Provides cultural etiquette tips and local language phrases

### 🌦️ Seasonal Intelligence Agent
**Tools:** `analyze_season`, `get_weather_forecast`, `get_local_events`

- Analyses 3 years of real historical data via Open-Meteo Archive (80-year dataset)
- Curated peak-season knowledge for 8 cities: Tokyo, Paris, London, Bangkok, Dubai, NYC, Singapore, New York
- Issues actionable warnings: price surge %, crowd level, extreme weather, major events
- Returns `best_months_to_visit` — months with lowest surge and best conditions

### 🍽️ Culinary Agent
**Tools:** `get_culinary_guide`, `search_restaurants`, `get_local_specialties`

- **A2A Subscribe:** reads `dietary_restrictions` from Orchestrator and `arrival_city` from Flight Agent
- Curated restaurant data for Tokyo, Paris, London, Bangkok (vegan/halal/gluten-free tagged)
- Fetches cuisine data from TheMealDB for any global cuisine
- Heuristic vegan/vegetarian meal filtering
- Food market listings and insider culinary tips

---

## ⚙️ Configuration

All configuration is driven by environment variables. See [`.env.example`](.env.example) for the full reference.

| Variable | Default | Description |
|----------|---------|-------------|
| `GOOGLE_API_KEY` | **required** | Gemini API key (get free at [ai.google.dev](https://aistudio.google.com/)) |
| `ORCHESTRATOR_MODEL` | `gemini-2.5-flash` | LLM model for all agents |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `SESSION_TIMEOUT_MINUTES` | `60` | Session expiry |
| `GOOGLE_GENAI_USE_VERTEXAI` | `false` | Switch to Vertex AI backend |

---

## 🧪 Testing

```bash
# Run the full test suite
uv run pytest tests/ -v

# Run a specific agent's tests
uv run pytest tests/test_flight_tools.py -v

# Run with coverage
uv run pytest tests/ --cov=travel_advisor --cov-report=term-missing
```

**Test coverage snapshot:**

```
tests/test_flight_tools.py    ── 20 tests  (haversine math, IATA DB, baggage, multi-leg)
tests/test_seasonal_tools.py  ── 16 tests  (peak-season data, WMO codes, Open-Meteo)
tests/test_culinary_tools.py  ── 17 tests  (dietary filtering, TheMealDB, curated DB)
──────────────────────────────────────────────────────────
Total: 53 tests PASSED in ~25s ✅
```

---

## 🔌 API Server Mode

For programmatic access (e.g. building a frontend):

```bash
# Start as REST API server
uv run adk api_server

# Request a travel plan via HTTP
curl -X POST http://localhost:8000/run \
  -H "Content-Type: application/json" \
  -d '{
    "app_name": "travel_advisor",
    "user_id": "user123",
    "session_id": "session456",
    "new_message": {
      "role": "user",
      "parts": [{"text": "Plan a 5-day trip to Paris in July"}]
    }
  }'
```

---

## 🏗️ Key Design Decisions

### Why a shared `TravelContext` instead of message passing?
Agents in ADK can pass context through session state. Using a single typed Pydantic model (`TravelContext`) ensures:
- **Type safety** — schema errors surface at development time, not runtime
- **Determinism** — each agent reads exactly what it needs, nothing more
- **Debuggability** — the full context is inspectable in ADK's trace UI at any point

### Why thread-safe async (`run_async`)?
ADK's web server runs inside an existing asyncio event loop (uvicorn). Calling `asyncio.get_event_loop().run_until_complete()` from inside a running loop raises `RuntimeError`. The `run_async()` utility in `utils/async_helpers.py` spawns a fresh event loop in a `ThreadPoolExecutor` worker, completely isolating each API call.

### Why haversine fare estimation instead of a real flight API?
All real-time flight APIs (Amadeus, Skyscanner, Duffel) require paid plans or OAuth2 registration. The haversine model produces fares within ~15% of actual market prices for demonstration purposes, with proper Google Flights booking links so users can check live prices.

---

## 📊 Supported Cities (Curated Data)

Cities with rich curated data (hotels, attractions, cuisine, seasonal patterns):

| City | Hotels | Attractions | Culinary | Seasonal |
|------|:------:|:-----------:|:--------:|:--------:|
| 🇯🇵 Tokyo | ✅ 6 | ✅ 9 | ✅ | ✅ 12 months |
| 🇫🇷 Paris | ✅ 4 | ✅ 6 | ✅ | ✅ 12 months |
| 🇬🇧 London | ✅ 3 | ✅ 3 | ✅ | ✅ 4 months |
| 🇹🇭 Bangkok | ✅ 3 | — | ✅ | ✅ 8 months |
| 🇦🇪 Dubai | ✅ 3 | — | — | ✅ 5 months |
| 🇸🇬 Singapore | ✅ 3 | — | — | ✅ 2 months |
| 🇺🇸 New York | ✅ 3 | — | — | ✅ 4 months |

All other cities fall back to **Wikipedia/Wikivoyage live data** + **TheMealDB cuisine** + **template hotels** — the system never returns an error for an uncurated city.

---

## 🛣️ Roadmap

- [ ] **More curated cities** — Rome, Istanbul, Singapore, Sydney, Bali
- [ ] **Persistent sessions** — Replace `InMemorySessionService` with Redis/Firestore
- [ ] **Frontend UI** — React/Next.js dashboard consuming the ADK API server
- [ ] **Real flight prices** — Integrate open Duffel sandbox / Google Flights scraping
- [ ] **PDF itinerary export** — Generate downloadable travel documents
- [ ] **Multi-language support** — Japanese, French, Spanish output

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feat/new-city-rome`
3. Add curated data to the relevant `_CITY_*` dicts in the tool files
4. Add tests for your changes
5. Submit a pull request

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

<div align="center">
Built with ❤️ using <a href="https://google.github.io/adk-docs/">Google ADK</a> + <a href="https://ai.google.dev/">Gemini 2.5 Flash</a>
</div>
