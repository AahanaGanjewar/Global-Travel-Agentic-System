"""
tests/test_culinary_tools.py

Unit tests for the free-API Culinary Agent tools.
Uses TheMealDB (no key) + Open Food Facts (no key) + curated data.
"""

import pytest
from travel_advisor.tools.culinary_tools import (
    get_culinary_guide,
    get_local_specialties,
    search_restaurants,
    _extract_vegan_meals,
    _CULINARY_DB,
)


class TestGetCulinaryGuide:
    def test_tokyo_vegan_filters_restaurants(self):
        result = get_culinary_guide(city="Tokyo", dietary_restrictions=["vegan"])
        restaurants = result["restaurants"]
        assert len(restaurants) >= 1
        for r in restaurants:
            assert any("vegan" in t.lower() for t in r["dietary_tags"]), (
                f"Restaurant '{r['name']}' missing vegan tag"
            )

    def test_tokyo_returns_food_markets(self):
        result = get_culinary_guide(city="Tokyo")
        assert len(result["food_markets"]) >= 1
        assert any("Tsukiji" in m or "Ameyoko" in m for m in result["food_markets"])

    def test_tokyo_has_culinary_tips(self):
        result = get_culinary_guide(city="Tokyo")
        assert len(result["culinary_tips"]) >= 3

    def test_empty_dietary_restrictions_returns_all_restaurants(self):
        result = get_culinary_guide(city="Tokyo", dietary_restrictions=[])
        assert len(result["restaurants"]) >= 4

    def test_paris_guide_is_available(self):
        result = get_culinary_guide(city="Paris")
        assert result["destination"] == "Paris"
        assert len(result["local_specialties"]) >= 3

    def test_london_vegan_options_present(self):
        result = get_culinary_guide(city="London", dietary_restrictions=["vegan"])
        assert "dietary_friendly_options" in result
        assert len(result["dietary_friendly_options"]) >= 1

    def test_unknown_city_returns_guide(self):
        """For an unknown city, should fall back to TheMealDB or generic data."""
        result = get_culinary_guide(city="Narnia", dietary_restrictions=[])
        assert result["destination"] == "Narnia"
        assert "local_specialties" in result


class TestGetLocalSpecialties:
    def test_tokyo_specialties_include_ramen(self):
        result = get_local_specialties(city="Tokyo")
        specialties_str = " ".join(result["local_specialties"])
        assert "Ramen" in specialties_str or "ramen" in specialties_str

    def test_tokyo_must_try_dishes_present(self):
        result = get_local_specialties(city="Tokyo")
        assert len(result["must_try_dishes"]) >= 1

    def test_culinary_tips_present(self):
        result = get_local_specialties(city="Tokyo")
        assert len(result["culinary_tips"]) >= 3

    def test_paris_has_croissants(self):
        result = get_local_specialties(city="Paris")
        specialties_str = " ".join(result["local_specialties"])
        assert "Croissant" in specialties_str or "croissant" in specialties_str


class TestSearchRestaurants:
    def test_tokyo_vegan_search(self):
        result = search_restaurants(city="Tokyo", dietary_tags=["vegan"])
        assert "restaurants" in result
        assert len(result["restaurants"]) >= 1

    def test_google_maps_url_generated(self):
        result = search_restaurants(city="Tokyo", dietary_tags=["vegan"])
        assert "google_maps_search" in result
        assert "maps.google.com" in result["google_maps_search"]

    def test_unknown_city_returns_result(self):
        """Unknown cities fall back to TheMealDB."""
        result = search_restaurants(city="Seoul", cuisine_type="Japanese")
        assert "restaurants" in result


class TestVeganMealExtraction:
    def test_filters_out_meat(self):
        meals = [
            {"strMeal": "Chicken Tikka"},
            {"strMeal": "Beef Stew"},
            {"strMeal": "Vegetarian Pasta"},
            {"strMeal": "Lentil Soup"},
        ]
        vegan = _extract_vegan_meals(meals)
        names = [m["strMeal"] for m in vegan]
        assert "Chicken Tikka" not in names
        assert "Beef Stew" not in names
        assert "Vegetarian Pasta" in names or "Lentil Soup" in names

    def test_empty_list_returns_empty(self):
        assert _extract_vegan_meals([]) == []


class TestCuratedDatabase:
    def test_all_cities_have_restaurants(self):
        for city, guide in _CULINARY_DB.items():
            assert len(guide.restaurants) >= 1, f"{city} has no restaurants"

    def test_all_cities_have_tips(self):
        for city, guide in _CULINARY_DB.items():
            assert len(guide.culinary_tips) >= 1, f"{city} has no culinary tips"
