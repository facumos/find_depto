"""Tests for the address resolver (offline parts: slug parsing + candidates)."""

from address_resolver import slug_text, _candidate
from location_filter import zone_verdict


class TestSlugText:
    def test_zonaprop_slug_with_address(self):
        url = ("https://www.zonaprop.com.ar/propiedades/clasificado/"
               "alclgain-alquiler-av-13-entre-63-y-64-59123456.html?n_src=Listado")
        assert "av 13 entre 63 y 64" in slug_text(url)

    def test_listing_id_stripped(self):
        url = ("https://www.zonaprop.com.ar/propiedades/clasificado/"
               "alclgain-cochera-en-alquiler-12-m-sup2-por-38-y-119-55011165.html")
        text = slug_text(url)
        assert "55011165" not in text
        assert "38 y 119" in text

    def test_argenprop_slug(self):
        url = "https://www.argenprop.com/cochera-en-alquiler-en-la-plata--19342099"
        assert "cochera en alquiler en la plata" in slug_text(url)


class TestCandidate:
    def test_out_of_zone_slug_resolves_out(self):
        cand = _candidate("alclgain alquiler av 13 entre 63 y 64")
        assert cand is not None
        assert zone_verdict(cand) == 'out'

    def test_truncated_card_address_resolves_out_via_slug(self):
        # The card said "38 y 39" but the slug reveals "38 y 119" (el Bosque)
        cand = _candidate("alclgain cochera en alquiler 12 m sup2 por 38 y 119")
        assert cand is not None
        assert zone_verdict(cand) == 'out'

    def test_in_zone_address(self):
        cand = _candidate("cochera en 40 e/ 5 y 6")
        assert cand is not None
        assert zone_verdict(cand) == 'in'

    def test_plaza_reference_in_description(self):
        cand = _candidate("Cochera amplia y cubierta, cerca de Plaza Rocha. Sin expensas.")
        assert cand is not None
        assert zone_verdict(cand) == 'out'

    def test_no_information(self):
        assert _candidate("cochera en alquiler en la plata") is None
        assert _candidate("") is None
