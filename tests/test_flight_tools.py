"""
tests/test_flight_tools.py

Unit tests for the free-API Flight Agent tools.
No API keys required — all tests use the built-in IATA database.
"""

import pytest
from travel_advisor.tools.flight_tools import (
    search_flights,
    get_baggage_policy,
    search_multi_leg_flights,
    _haversine_km,
    _estimate_fare,
    AIRPORTS,
)


class TestSearchFlights:
    def test_returns_flights_for_known_iata_codes(self):
        result = search_flights(origin_iata="JFK", destination_iata="NRT", departure_date="2024-11-01")
        assert "flights" in result
        assert len(result["flights"]) >= 1

    def test_flight_has_required_fields(self):
        result = search_flights("JFK", "NRT", "2024-11-01")
        flight = result["flights"][0]
        for field in ["origin", "destination", "price_usd", "airline", "flight_number", "duration_minutes"]:
            assert field in flight, f"Missing field: {field}"

    def test_destination_city_is_correct(self):
        result = search_flights("JFK", "NRT", "2024-11-01")
        flight = result["flights"][0]
        assert flight["destination"] == "NRT"

    def test_business_class_price_is_higher_than_economy(self):
        economy = search_flights("JFK", "NRT", "2024-11-01", cabin_class="ECONOMY")
        business = search_flights("JFK", "NRT", "2024-11-01", cabin_class="BUSINESS")
        eco_price = economy["flights"][0]["price_usd"]
        biz_price = business["flights"][0]["price_usd"]
        assert biz_price > eco_price

    def test_distance_km_is_positive(self):
        result = search_flights("JFK", "NRT", "2024-11-01")
        assert result.get("distance_km", 0) > 1000  # JFK→NRT is ~10,800 km

    def test_city_name_input_works(self):
        result = search_flights("New York", "Tokyo", "2024-11-01")
        assert "flights" in result
        assert len(result["flights"]) >= 1

    def test_multi_leg_search(self):
        result = search_multi_leg_flights(
            legs=[
                {"origin": "JFK", "destination": "LHR", "date": "2024-11-01"},
                {"origin": "LHR", "destination": "NRT", "date": "2024-11-05"},
            ]
        )
        assert "multi_leg_results" in result
        assert len(result["multi_leg_results"]) == 2


class TestGetBaggagePolicy:
    def test_economy_policy(self):
        result = get_baggage_policy("ANA", "ECONOMY")
        assert "carry_on" in result
        assert "checked_bag" in result
        assert "extra_bag_fee" in result

    def test_business_policy_has_more_allowance(self):
        economy = get_baggage_policy("BA", "ECONOMY")
        business = get_baggage_policy("BA", "BUSINESS")
        # Business should mention 32 kg or more generous allowance
        assert "32" in business["checked_bag"]


class TestHaversine:
    def test_jfk_to_nrt_approx_distance(self):
        jfk = AIRPORTS["JFK"]
        nrt = AIRPORTS["NRT"]
        dist = _haversine_km(jfk["lat"], jfk["lon"], nrt["lat"], nrt["lon"])
        # JFK to NRT is approximately 10,800 km
        assert 10000 < dist < 12000, f"Unexpected distance: {dist}"

    def test_same_point_is_zero(self):
        dist = _haversine_km(35.6762, 139.6503, 35.6762, 139.6503)
        assert dist < 0.001

    def test_short_haul_europe(self):
        lhr = AIRPORTS["LHR"]
        cdg = AIRPORTS["CDG"]
        dist = _haversine_km(lhr["lat"], lhr["lon"], cdg["lat"], cdg["lon"])
        # LHR to CDG is ~344 km
        assert 300 < dist < 420, f"Unexpected LHR→CDG distance: {dist}"


class TestFareEstimation:
    def test_economy_fare_increases_with_distance(self):
        short = _estimate_fare(500, "economy", 1.0)
        long = _estimate_fare(5000, "economy", 1.0)
        assert long > short

    def test_minimum_fare_enforced(self):
        tiny_fare = _estimate_fare(10, "economy", 1.0)  # 10 km route
        assert tiny_fare >= 89  # minimum economy fare

    def test_first_class_most_expensive(self):
        e = _estimate_fare(5000, "economy", 1.0)
        b = _estimate_fare(5000, "business", 1.0)
        f = _estimate_fare(5000, "first", 1.0)
        assert e < b < f


class TestAirportDatabase:
    def test_major_hubs_present(self):
        for code in ["JFK", "LHR", "CDG", "NRT", "SIN", "DXB"]:
            assert code in AIRPORTS, f"Missing airport: {code}"

    def test_airport_has_valid_coordinates(self):
        for code, info in AIRPORTS.items():
            assert -90 <= info["lat"] <= 90, f"Invalid lat for {code}"
            assert -180 <= info["lon"] <= 180, f"Invalid lon for {code}"
