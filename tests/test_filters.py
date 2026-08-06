"""Tests for the filters module (cochera criteria)."""

import pytest
from filters import matches


def make_ap(price=150000, expensas=30000, address="40 e/ 5 y 6", rooms=None):
    return {
        "price": price,
        "rooms": rooms,
        "expensas": expensas,
        "address": address,
    }


class TestMatches:
    """Tests for the matches function."""

    @pytest.fixture
    def criteria(self):
        """Default test criteria."""
        return {
            "max_price": 300000,
            "max_expensas": 100000
        }

    def test_matching_listing(self, criteria):
        """A listing that meets all criteria should match."""
        assert matches(make_ap(), criteria) is True

    def test_price_too_high(self, criteria):
        """A listing with price above max should not match."""
        assert matches(make_ap(price=400000), criteria) is False

    def test_price_at_limit(self, criteria):
        """A listing with price exactly at max should match."""
        assert matches(make_ap(price=300000, expensas=100000), criteria) is True

    def test_min_price(self):
        """A listing below min_price should not match."""
        criteria = {
            "min_price": 50000,
            "max_price": 300000
        }
        assert matches(make_ap(price=40000, expensas=None), criteria) is False

    def test_rooms_ignored(self, criteria):
        """Cocheras have no rooms - the field should be ignored entirely."""
        for rooms in [None, 0, 1, 5]:
            assert matches(make_ap(rooms=rooms), criteria) is True

    def test_expensas_too_high(self, criteria):
        """A listing with expensas above max should not match."""
        assert matches(make_ap(expensas=150000), criteria) is False

    def test_expensas_at_limit(self, criteria):
        """A listing with expensas exactly at max should match."""
        assert matches(make_ap(expensas=100000), criteria) is True

    def test_missing_price(self, criteria):
        """A listing with None price (e.g. USD) should not match."""
        assert matches(make_ap(price=None), criteria) is False

    def test_missing_expensas(self, criteria):
        """A listing with None expensas should match."""
        assert matches(make_ap(expensas=None), criteria) is True

    def test_max_total_cost(self):
        """When max_total_cost is set, price + expensas above it should not match."""
        criteria = {
            "max_price": 300000,
            "max_total_cost": 200000
        }
        assert matches(make_ap(price=180000, expensas=30000), criteria) is False

    def test_zero_expensas(self, criteria):
        """A listing with zero expensas should match."""
        assert matches(make_ap(expensas=0), criteria) is True


class TestLocationZone:
    """Tests for zone filtering: rectangle between streets 37-41 and 4-8."""

    @pytest.fixture
    def criteria(self):
        return {"max_price": 1000000}

    def _ap(self, address):
        return make_ap(price=150000, expensas=None, address=address)

    def test_inside_zone_between_streets(self, criteria):
        assert matches(self._ap("39 e/ 5 y 6"), criteria) is True

    def test_inside_zone_intersection(self, criteria):
        assert matches(self._ap("7 y 40"), criteria) is True

    def test_inside_zone_boundary_corner(self, criteria):
        assert matches(self._ap("38 y 5"), criteria) is True

    def test_inside_zone_house_number(self, criteria):
        # 6 N° 350 -> cross streets 38/39 (centena * 2 + 32)
        assert matches(self._ap("6 N° 350"), criteria) is True

    def test_inside_zone_plaza_olazabal(self, criteria):
        # Plaza Olazábal is at 7 y 38, inside the zone
        assert matches(self._ap("Cochera frente a Plaza Olazábal"), criteria) is True

    def test_inside_zone_boundary_streets(self, criteria):
        # Zone is 2 blocks in every direction from 39 y 6 (37-41 / 4-8)
        assert matches(self._ap("39 e/ 4 y 5"), criteria) is True
        assert matches(self._ap("37 y 4"), criteria) is True
        assert matches(self._ap("41 y 8"), criteria) is True

    def test_inside_zone_diagonal_olazabal(self, criteria):
        # Diagonals 107/108 are the short ones at Plaza Olazábal - inside
        assert matches(self._ap("Diagonal 108 N° 500"), criteria) is True

    def test_outside_zone_wrong_block(self, criteria):
        # Calle 39 but between 3 and 4 -> just outside the 4-8 band
        assert matches(self._ap("39 e/ 3 y 4"), criteria) is False
        assert matches(self._ap("42 y 6"), criteria) is False
        assert matches(self._ap("36 y 6"), criteria) is False
        assert matches(self._ap("40 y 9"), criteria) is False

    def test_outside_zone_far_away(self, criteria):
        assert matches(self._ap("50 y 10"), criteria) is False

    def test_outside_zone_house_number(self, criteria):
        # 6 N° 1250 -> cross streets 56/57, outside 38-41
        assert matches(self._ap("6 N° 1250"), criteria) is False

    def test_outside_zone_other_localidad(self, criteria):
        assert matches(self._ap("Cochera en Tolosa"), criteria) is False

    def test_outside_zone_avenida_word_between_crosses(self, criteria):
        # Main street 11 is outside 5-7 even though crosses 38/39 are valid
        assert matches(self._ap("11 e/ Avenida 38 y 39"), criteria) is False

    def test_outside_zone_high_cross_street(self, criteria):
        # 115 is outside the casco; must not be silently dropped
        assert matches(self._ap("41 y 115"), criteria) is False

    def test_outside_zone_plaza_reference(self, criteria):
        # Plaza Rocha is at 7 y 60; Plaza Güemes at 19 y 38
        assert matches(self._ap("Cochera amplia cerca de Plaza Rocha"), criteria) is False
        assert matches(self._ap("Cochera en Plaza Güemes"), criteria) is False

    def test_outside_zone_other_diagonal(self, criteria):
        # Diagonal 73 runs along the NE edge of the casco - outside
        assert matches(self._ap("Dg. 73 Entre 3 Y 4"), criteria) is False

    def test_unknown_address_excluded(self, criteria):
        """Listings whose location can't be determined are excluded."""
        assert matches(self._ap(""), criteria) is False
        assert matches(self._ap("La Plata, La Plata"), criteria) is False
        assert matches(self._ap("Cochera céntrica La Plata"), criteria) is False

    def test_single_family_is_unknown(self, criteria):
        """Streets from one family only can't pin down the block -> excluded."""
        assert matches(self._ap("38 y 39"), criteria) is False
        assert matches(self._ap("Calle 40"), criteria) is False
