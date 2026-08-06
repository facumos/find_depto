"""
Tests for address extraction functions in scrappers.

These tests verify that La Plata style addresses are correctly extracted
from listing text, including various formats like:
- "3 Nº 246 E/ 36 y 37" (street + door number + entre calles)
- "60 n422" (street + door number)
- "60/ 4 y 5" (street slash format)
- "40 e/ 14 y 15" (street + entre calles)
"""

import pytest
from scrappers.inmobusqueda import extract_address as inmobusqueda_extract
from scrappers.argenprop import extract_address as argenprop_extract
from scrappers.zonaprop import extract_address as zonaprop_extract
from scrappers.mercadolibre import extract_address as mercadolibre_extract
from location_filter import extract_street_and_house_number


class TestInmobusquedaExtractAddress:
    """Tests for inmobusqueda address extraction."""

    def test_full_address_with_entre_calles(self):
        """Test: 3 Nº 246 E/ 36 y 37"""
        text = "Departamento en alquiler 3 Nº 246 E/ 36 y 37 La Plata"
        result = inmobusqueda_extract(text)
        assert "3" in result
        assert "246" in result
        assert "36" in result
        assert "37" in result

    def test_street_with_door_number(self):
        """Test: 60 N° 422"""
        text = "Alquiler 60 N° 422 La Plata casco urbano"
        result = inmobusqueda_extract(text)
        assert "60" in result
        assert "422" in result

    def test_street_entre_calles_simple(self):
        """Test: 40 e/ 14 y 15"""
        text = "Depto 2 amb 40 e/ 14 y 15"
        result = inmobusqueda_extract(text)
        assert "40" in result
        assert "14" in result
        assert "15" in result

    def test_street_slash_format(self):
        """Test: 60/ 4 y 5"""
        text = "Alquiler en 60/ 4 y 5 La Plata"
        result = inmobusqueda_extract(text)
        assert "60" in result
        assert "4" in result
        assert "5" in result

    def test_two_streets_intersection(self):
        """Test: 7 y 45"""
        text = "Departamento 7 y 45 centro"
        result = inmobusqueda_extract(text)
        assert "7" in result
        assert "45" in result

    def test_calle_format(self):
        """Test: calle 7"""
        text = "Ubicado en calle 7 entre 50 y 51"
        result = inmobusqueda_extract(text)
        assert "7" in result.lower() or "calle" in result.lower()

    def test_diagonal_street(self):
        """Test: diagonal 73"""
        text = "Departamento sobre diagonal 73 y 5"
        result = inmobusqueda_extract(text)
        assert "diagonal" in result.lower() or "73" in result

    def test_empty_text(self):
        """Test empty input returns empty string."""
        assert inmobusqueda_extract("") == ""
        assert inmobusqueda_extract(None) == ""

    def test_no_address_found(self):
        """Test text without address pattern."""
        text = "Hermoso departamento luminoso con balcón"
        result = inmobusqueda_extract(text)
        assert result == ""


class TestArgenpropExtractAddress:
    """Tests for argenprop address extraction."""

    def test_slash_format(self):
        """Test: 60/ 4 y 5 - the failing case mentioned by user"""
        text = "60/ 4 y 5 La Plata"
        result = argenprop_extract(text)
        assert "60" in result
        assert "4" in result
        assert "5" in result

    def test_full_address_with_entre_calles(self):
        """Test: 3 Nº 246 E/ 36 y 37"""
        text = "3 Nº 246 E/ 36 y 37"
        result = argenprop_extract(text)
        assert "3" in result
        assert "246" in result

    def test_street_with_door_number(self):
        """Test: 60 N° 422"""
        text = "60 N° 422 La Plata"
        result = argenprop_extract(text)
        assert "60" in result
        assert "422" in result

    def test_simple_entre_calles(self):
        """Test: 40 e/ 14 y 15"""
        text = "40 e/ 14 y 15"
        result = argenprop_extract(text)
        assert "40" in result
        assert "14" in result
        assert "15" in result


class TestZonapropExtractAddress:
    """Tests for zonaprop address extraction."""

    def test_street_with_n_number(self):
        """Test: 60 n422 - the failing case mentioned by user"""
        text = "60 n422"
        result = zonaprop_extract(text)
        assert "60" in result
        assert "422" in result

    def test_street_with_N_uppercase(self):
        """Test: 60 N 422"""
        text = "60 N 422"
        result = zonaprop_extract(text)
        assert "60" in result
        assert "422" in result

    def test_street_with_numero_symbol(self):
        """Test: 60 N° 422"""
        text = "60 N° 422"
        result = zonaprop_extract(text)
        assert "60" in result
        assert "422" in result

    def test_full_address_with_entre_calles(self):
        """Test: 3 Nº 246 E/ 36 y 37"""
        text = "3 Nº 246 E/ 36 y 37"
        result = zonaprop_extract(text)
        assert "3" in result
        assert "246" in result

    def test_simple_entre_calles(self):
        """Test: 40 e/ 14 y 15"""
        text = "40 e/ 14 y 15"
        result = zonaprop_extract(text)
        assert "40" in result
        assert "14" in result

    def test_slash_format(self):
        """Test: 60/ 4 y 5"""
        text = "60/ 4 y 5"
        result = zonaprop_extract(text)
        assert "60" in result
        assert "4" in result
        assert "5" in result


class TestMercadolibreExtractAddress:
    """Tests for mercadolibre address extraction."""

    def test_street_with_n_number(self):
        """Test: 60 n422"""
        text = "60 n422"
        result = mercadolibre_extract(text)
        assert "60" in result
        assert "422" in result

    def test_street_with_N_uppercase(self):
        """Test: 60 N 422"""
        text = "60 N 422"
        result = mercadolibre_extract(text)
        assert "60" in result
        assert "422" in result

    def test_street_with_numero_symbol(self):
        """Test: 60 N° 422"""
        text = "60 N° 422"
        result = mercadolibre_extract(text)
        assert "60" in result
        assert "422" in result

    def test_full_address_with_entre_calles(self):
        """Test: 3 Nº 246 E/ 36 y 37"""
        text = "3 Nº 246 E/ 36 y 37"
        result = mercadolibre_extract(text)
        assert "3" in result
        assert "246" in result

    def test_simple_entre_calles(self):
        """Test: 40 e/ 14 y 15"""
        text = "40 e/ 14 y 15"
        result = mercadolibre_extract(text)
        assert "40" in result
        assert "14" in result

    def test_slash_format(self):
        """Test: 60/ 4 y 5"""
        text = "60/ 4 y 5"
        result = mercadolibre_extract(text)
        assert "60" in result
        assert "4" in result
        assert "5" in result


class TestRealWorldCases:
    """
    Tests based on real cases mentioned by the user.
    These are the specific cases that were failing.
    """

    def test_inmobusqueda_case(self):
        """
        Real case: inmobusqueda read "46 e/ 36 y 37"
        when the address was "3 Nº 246 E/ 36 y 37"
        """
        text = "Departamento en alquiler 3 Nº 246 E/ 36 y 37 La Plata 2 ambientes"
        result = inmobusqueda_extract(text)
        # Should NOT match "46 e/ 36 y 37" (incorrect partial match)
        # Should match the full address starting with "3"
        assert result.startswith("3") or "3 N" in result or "3 n" in result

    def test_argenprop_case(self):
        """
        Real case: argenprop read "4 y 5"
        when the address was "60/ 4 y 5"
        """
        text = "60/ 4 y 5"
        result = argenprop_extract(text)
        # Should include "60", not just "4 y 5"
        assert "60" in result

    def test_zonaprop_case(self):
        """
        Real case: zonaprop couldn't extract address
        when it was "60 n422"
        """
        text = "60 n422"
        result = zonaprop_extract(text)
        # Should extract the address
        assert result != ""
        assert "60" in result
        assert "422" in result

    def test_entre_calles_with_door_number_at_end(self):
        """
        Real case: "53 e/ 4 y 5 400" was being parsed as street 5
        when the main street should be 53 with door number 400.
        """
        text = "53 e/ 4 y 5 400"
        for extract_fn in [inmobusqueda_extract, argenprop_extract, zonaprop_extract, mercadolibre_extract]:
            result = extract_fn(text)
            # Should capture the full address including door number
            assert "53" in result
            assert "400" in result
            # Should NOT start with "5" (incorrect parsing)
            assert not result.startswith("5 ")


class TestLocationFilterParsing:
    """Tests for location_filter.extract_street_and_house_number."""

    def test_entre_calles_with_door_number_at_end(self):
        """Test: 53 e/ 4 y 5 400 -> street 53 with door 400"""
        result = extract_street_and_house_number("53 e/ 4 y 5 400")
        streets = {s[0]: s[1] for s in result}
        assert 53 in streets
        assert streets[53] == 400
        # Cross streets should have no house number
        assert 4 in streets
        assert streets[4] is None
        assert 5 in streets
        assert streets[5] is None

    def test_street_with_numero_symbol(self):
        """Test: 3 Nº 246 E/ 36 y 37 -> street 3 with door 246"""
        result = extract_street_and_house_number("3 Nº 246 E/ 36 y 37")
        streets = {s[0]: s[1] for s in result}
        assert 3 in streets
        assert streets[3] == 246

    def test_street_with_n_lowercase(self):
        """Test: 60 n422 -> street 60 with door 422"""
        result = extract_street_and_house_number("60 n422")
        streets = {s[0]: s[1] for s in result}
        assert 60 in streets
        assert streets[60] == 422

    def test_simple_entre_calles(self):
        """Test: 40 e/ 14 y 15 -> streets 40, 14, 15 with no door numbers"""
        result = extract_street_and_house_number("40 e/ 14 y 15")
        streets = {s[0]: s[1] for s in result}
        assert 40 in streets
        assert 14 in streets
        assert 15 in streets
        # All should have no house number
        for street in [40, 14, 15]:
            assert streets[street] is None

    def test_should_not_parse_y_5_400_as_street_5(self):
        """
        Regression test: "53 e/ 4 y 5 400" should NOT parse "5 400" as street 5 door 400.
        The main street is 53, not 5.
        """
        result = extract_street_and_house_number("53 e/ 4 y 5 400")
        # Find the street with door number 400
        street_with_400 = [s for s in result if s[1] == 400]
        assert len(street_with_400) == 1
        assert street_with_400[0][0] == 53  # Main street is 53, NOT 5

    def test_diagonal_corner_address(self):
        """
        Test: "Diagonal 79 Esq. 55 1000" should parse as diagonal 79 with door 1000.
        The main street is diagonal 79, NOT calle 55.
        """
        result = extract_street_and_house_number("Diagonal 79 Esq. 55 1000")
        streets = {s[0]: (s[1], s[2]) for s in result}

        # Diagonal 79 should have house number 1000
        assert 79 in streets
        assert streets[79][0] == 1000
        assert streets[79][1] == 'diagonal'

        # Calle 55 should be a cross street (no house number)
        assert 55 in streets
        assert streets[55][0] is None
        assert streets[55][1] == 'calle'


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    # All extract functions to test
    ALL_EXTRACTORS = [inmobusqueda_extract, argenprop_extract, zonaprop_extract, mercadolibre_extract]

    def test_three_digit_street_number(self):
        """Test streets with 3 digit numbers (like 115, 120)."""
        text = "115 e/ 66 y 67"
        for extract_fn in self.ALL_EXTRACTORS:
            assert "115" in extract_fn(text)

    def test_high_street_numbers_la_plata(self):
        """Test high street numbers valid in La Plata (up to ~530)."""
        cases = [
            ("520 e/ 25 y 26", "520"),      # Near the limit
            ("137 N° 1234", "137"),          # 3-digit street with door number
            ("44 e/ 135 y 136", "135"),      # Entre-calles with 3 digits
            ("472 e/ 18 y 19", "472"),       # Another high number
        ]
        for text, expected_street in cases:
            for extract_fn in self.ALL_EXTRACTORS:
                result = extract_fn(text)
                assert expected_street in result, f"Failed for {text} with {extract_fn.__module__}"

    def test_four_digit_door_number(self):
        """Test door numbers with 4 digits."""
        text = "7 N° 1234 e/ 60 y 61"
        for extract_fn in self.ALL_EXTRACTORS:
            result = extract_fn(text)
            assert "1234" in result

    def test_mixed_case_entre(self):
        """Test various cases of 'entre' keyword."""
        cases = [
            "40 E/ 14 y 15",
            "40 e/ 14 y 15",
            "40 entre 14 y 15",
            "40 ENTRE 14 y 15",
        ]
        for text in cases:
            for extract_fn in self.ALL_EXTRACTORS:
                result = extract_fn(text)
                assert "40" in result, f"Failed for: {text}"

    def test_avenida_format(self):
        """Test avenida addresses."""
        text = "Av. 7 N° 1234"
        for extract_fn in self.ALL_EXTRACTORS:
            result = extract_fn(text)
            assert result != ""

    def test_with_noise_text(self):
        """Test extraction with lots of surrounding text."""
        text = """
        Hermoso departamento de 2 ambientes en alquiler.
        Ubicación: 60 N° 422 entre 4 y 5, La Plata.
        Precio: $350.000 + expensas $50.000
        Superficie: 45 m²
        """
        for extract_fn in self.ALL_EXTRACTORS:
            result = extract_fn(text)
            assert "60" in result
            assert "422" in result
