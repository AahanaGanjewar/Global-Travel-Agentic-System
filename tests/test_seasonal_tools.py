"""
tests/test_seasonal_tools.py

Unit tests for the free-API Seasonal Intelligence tools.
Uses Open-Meteo (no key) + curated peak-season data.
"""

import pytest
from travel_advisor.tools.seasonal_tools import (
    analyze_season,
    get_local_events,
    _month_name,
    _best_months_to_visit,
    _wmo_code,
)
from travel_advisor.schemas.travel_context import SeasonRisk


class TestAnalyzeSeason:
    def test_tokyo_november_is_peak(self):
        result = analyze_season(destination="Tokyo", travel_month=11)
        assert result["is_peak_season"] is True
        assert result["price_surge_pct"] >= 30

    def test_tokyo_november_has_price_warning(self):
        result = analyze_season(destination="Tokyo", travel_month=11)
        categories = [w["category"] for w in result["warnings"]]
        assert "price" in categories

    def test_tokyo_june_is_not_peak(self):
        result = analyze_season(destination="Tokyo", travel_month=6)
        assert result["is_peak_season"] is False

    def test_paris_july_is_peak(self):
        result = analyze_season(destination="Paris", travel_month=7)
        assert result["is_peak_season"] is True
        assert result["crowd_level"] == SeasonRisk.EXTREME.value

    def test_unknown_city_returns_default(self):
        result = analyze_season(destination="Atlantis", travel_month=3)
        assert result["destination"] == "Atlantis"
        assert isinstance(result["season"], str)

    def test_month_defaults_when_zero(self):
        result = analyze_season(destination="Tokyo", travel_month=0)
        assert result["travel_month"] == 11  # default

    def test_golden_week_has_extreme_surge(self):
        result = analyze_season(destination="Tokyo", travel_month=5)  # Golden Week
        assert result["price_surge_pct"] >= 50

    def test_result_has_best_months(self):
        result = analyze_season(destination="Tokyo", travel_month=11)
        assert isinstance(result["best_months_to_visit"], list)
        assert len(result["best_months_to_visit"]) >= 1


class TestGetLocalEvents:
    def test_tokyo_november_has_events(self):
        result = get_local_events("Tokyo", 11)
        assert result["destination"] == "Tokyo"
        assert len(result["events"]) > 0

    def test_tokyo_golden_week_events(self):
        result = get_local_events("Tokyo", 5)
        event_names = [e["name"] for e in result["events"]]
        assert any("Golden" in n for n in event_names)

    def test_unknown_city_returns_empty_events(self):
        result = get_local_events("Atlantis", 5)
        assert result["events"] == []

    def test_paris_july_has_bastille_day(self):
        result = get_local_events("Paris", 7)
        event_names = [e["name"] for e in result["events"]]
        assert any("Bastille" in n for n in event_names)


class TestHelperFunctions:
    def test_month_name_all_months(self):
        assert _month_name(1) == "January"
        assert _month_name(6) == "June"
        assert _month_name(11) == "November"
        assert _month_name(12) == "December"

    def test_best_months_returns_non_peak(self):
        months = _best_months_to_visit("tokyo")
        assert isinstance(months, list)
        assert len(months) >= 1
        # February and September should be there (low surge in Tokyo)
        assert any(m in months for m in ["February", "September", "June"])

    def test_best_months_fallback_for_unknown_city(self):
        months = _best_months_to_visit("atlantis")
        assert isinstance(months, list)
        assert len(months) >= 1

    def test_wmo_code_clear_sky(self):
        assert _wmo_code(0) == "Clear sky"

    def test_wmo_code_rain(self):
        assert "rain" in _wmo_code(63).lower()

    def test_wmo_code_none(self):
        assert _wmo_code(None) == "Unknown"
