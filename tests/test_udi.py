"""GS1 / UDI unit tests: check digits, element strings, HRI, encode -> decode round trips."""
import datetime as dt

import numpy as np
import pytest

from labeltwin import masterdata, udi

# Well-known valid GS1 keys from public GS1 / ISO documentation and textbooks.
KNOWN_GOOD = [
    "4006381333931",        # EAN-13 (widely used worked example)
    "036000291452",         # UPC-A / GTIN-12 worked example
    "9780306406157",        # ISBN-13 / GTIN-13 worked example
    "09506000134352",       # GTIN-14 used throughout GS1 Digital Link documentation
    "106141411234567897",   # SSCC example with GS1 US company prefix 0614141
]


@pytest.mark.parametrize("key", KNOWN_GOOD)
def test_known_good_check_digits(key):
    assert udi.gs1_check_digit(key[:-1]) == key[-1]


@pytest.mark.parametrize("key", KNOWN_GOOD[:4])
def test_gtin_validation_rejects_any_wrong_check_digit(key):
    assert udi.gtin_is_valid(key)
    for d in "0123456789":
        if d != key[-1]:
            assert not udi.gtin_is_valid(key[:-1] + d)


def test_dataset_gtins_are_valid_and_structured():
    md = masterdata.load({})
    for rec in md.skus.values():
        g = rec.gtin
        assert all(udi.gtin_is_valid(x) and len(x) == 14 for x in g.values())
        assert (g["UNIT"][0], g["BOX"][0], g["SHIPPER"][0]) == ("0", "1", "5")      # indicator digits
        assert len({x[1:13] for x in g.values()}) == 1                              # same GTIN-13 base
        assert g["UNIT"][1:8] == "0614141"                                          # GS1 example prefix
    assert udi.make_gtin14("0", "0614141", "03015") == "00614141030156"


def test_element_string_round_trip():
    els = udi.build_elements("10614141030153", lot="26J0418", expiry=dt.date(2029, 10, 18),
                             prod_date=dt.date(2026, 10, 18))
    assert [a for a, _ in els] == ["01", "11", "17", "10"]                          # fixed-length first, lot last
    assert udi.to_hri(els) == "(01)10614141030153(11)261018(17)291018(10)26J0418"
    assert udi.to_bracketed(els).startswith("[01]10614141030153[11]")
    assert udi.parse_hri(udi.to_hri(els)) == els
    assert udi.parse_hri("(01)10614141030153 (11)261018\n(17)291018 (10)26J0418") == els
    parsed, errors = udi.parse_raw(udi.to_raw(els))
    assert parsed == els and errors == []
    assert udi.validate_elements(els) == []


def test_variable_length_ai_gets_group_separator():
    els = [("01", "00614141030156"), ("10", "26J0418"), ("17", "291018")]
    raw = udi.to_raw(els)
    assert raw == "010061414103015610" + "26J0418" + udi.GS + "17291018"
    assert udi.parse_raw(raw)[0] == els


def test_validation_catches_errors():
    assert any("check digit" in i or "numeric" in i for i in
               [udi.gtin_issue([("01", "00614141030157")])])
    issues = udi.validate_elements([("01", "0061414103015"), ("17", "291318"), ("10", "LOT#1"), ("99", "x")])
    text = " ".join(issues)
    assert "exactly 14" in text and "YYMMDD" in text and "character set 82" in text and "(99)" in text


def test_yymmdd_parsing():
    assert udi.parse_yymmdd("291018") == dt.date(2029, 10, 18)
    assert udi.parse_yymmdd("290200") == dt.date(2029, 2, 28)          # DD=00 -> last day of month
    assert udi.parse_yymmdd("991231", ref_year=2026) == dt.date(1999, 12, 31)   # GS1 sliding century window


def _raster_dm(mod: np.ndarray, px: int = 5) -> np.ndarray:
    img = np.where(mod, 0, 255).astype(np.uint8)
    return np.pad(np.kron(img, np.ones((px, px), np.uint8)), 6 * px, constant_values=255)


def _raster_128(bars: np.ndarray, px: int = 3, h: int = 90) -> np.ndarray:
    row = np.where(bars, 0, 255).astype(np.uint8)
    img = np.repeat(np.kron(row[None, :], np.ones((1, px), np.uint8)), h, axis=0)
    return np.pad(img, 15 * px, constant_values=255)


def test_datamatrix_encode_decode_round_trip():
    els = udi.build_elements("00614141030156", lot="26J0418", expiry=dt.date(2029, 10, 18))
    mod = udi.encode_modules("GS1_DATAMATRIX", els)
    assert mod.ndim == 2 and mod.shape[0] == mod.shape[1]
    res = udi.decode(_raster_dm(mod))
    assert len(res) == 1
    d = res[0]
    assert d.symbology_identifier == "]d2" and d.elements == els and d.parse_errors == []
    assert d.version == f"{mod.shape[0]}x{mod.shape[1]}"


def test_gs1_128_encode_decode_round_trip():
    els = udi.build_elements("50614141030151", lot="26J0418", expiry=dt.date(2029, 10, 18),
                             prod_date=dt.date(2026, 10, 18))
    bars = udi.encode_modules("GS1_128", els)
    assert bars.ndim == 1 and bars[0] and bars[-1]
    res = udi.decode(_raster_128(bars))
    assert len(res) == 1 and res[0].symbology_identifier == "]C1" and res[0].elements == els


def test_wrong_check_digit_can_be_encoded_for_defect_simulation_and_is_detected():
    els = [("01", "00614141030159"), ("17", "291018"), ("10", "26J0418")]
    mod = udi.encode_modules("GS1_DATAMATRIX", els, nocheck=True)
    d = udi.decode(_raster_dm(mod))[0]
    assert d.elements == els
    assert "expected 6" in udi.gtin_issue(d.elements)
