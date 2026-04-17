"""
travel_advisor/config/settings.py

Centralised configuration — loaded from .env file.

All external data APIs used in this project are:
  - Completely FREE
  - Require NO sign-up / NO API key
  - Open source or publicly open

Only GOOGLE_API_KEY is required (for the Gemini LLM backbone via Google ADK).
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Google / Gemini  (only paid key in the entire project)              #
    # ------------------------------------------------------------------ #
    google_api_key: str = ""
    google_genai_use_vertexai: bool = False
    google_cloud_project: str = ""
    google_cloud_region: str = "us-central1"

    # --- Model IDs ---
    orchestrator_model: str = "gemini-2.5-flash"
    flight_agent_model: str = "gemini-2.5-flash"
    hotel_agent_model: str = "gemini-2.5-flash"
    destination_agent_model: str = "gemini-2.5-flash"
    seasonal_agent_model: str = "gemini-2.5-flash"
    culinary_agent_model: str = "gemini-2.5-flash"

    # ------------------------------------------------------------------ #
    # 100% FREE APIs — No key, no sign-up required                        #
    # ------------------------------------------------------------------ #

    # Open-Meteo  — free weather forecast + historical archive (no key)
    # https://open-meteo.com/
    open_meteo_base_url: str = "https://api.open-meteo.com/v1"
    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"

    # Nominatim / OpenStreetMap — geocoding (no key)
    # Policy: include User-Agent header  https://nominatim.org/release-docs/develop/api/Overview/
    nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    nominatim_user_agent: str = "GlobalTravelerAdvisor/1.0 (github.com/travel-advisor)"

    # REST Countries — country metadata (no key)
    # https://restcountries.com/
    rest_countries_url: str = "https://restcountries.com/v3.1"

    # Wikipedia REST — city summaries & travel context (no key)
    # https://en.wikipedia.org/api/rest_v1/
    wikipedia_rest_url: str = "https://en.wikipedia.org/api/rest_v1"

    # Wikivoyage — travel guides (no key, same MediaWiki protocol)
    wikivoyage_api_url: str = "https://en.wikivoyage.org/w/api.php"

    # Teleport API — city quality-of-life scores & urban area details (no key)
    # https://developers.teleport.org/
    teleport_base_url: str = "https://api.teleport.org/api"

    # TheMealDB — cuisine / recipes by country (no key, public tier 1)
    # https://www.themealdb.com/api.php
    themealdb_base_url: str = "https://www.themealdb.com/api/json/v1/1"

    # Open Food Facts — food database, dietary tags (no key)
    # https://world.openfoodfacts.org/data
    openfoodfacts_base_url: str = "https://world.openfoodfacts.org"

    # ------------------------------------------------------------------ #
    # App Settings                                                         #
    # ------------------------------------------------------------------ #
    log_level: str = "INFO"
    session_timeout_minutes: int = 60
    max_agent_retries: int = 3
    enable_tracing: bool = False

    # HTTP request timeout (seconds)
    http_timeout: int = 12


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


# Convenience singleton
settings = get_settings()
