"""Rule packs: applicability (regulations as code), safe expressions, symbol-pack versions."""
import pytest

from labeltwin import rules


def test_eu_mdr_23_2_applicability(md, baseline_active):
    eng = rules.RuleEngine(md, baseline_active)
    req = eng.requirements("MTC-PB-3015_EU_UNIT")
    app = sorted(c.id[-1] for c in req.applicable if c.id.startswith("EU-MDR-23.2"))
    na = {c.id[-1]: j for c, j in req.not_applicable if c.id.startswith("EU-MDR-23.2")}
    assert app == sorted("abcdghiklmnq") and len(app) == 12
    assert sorted(na) == sorted("efjoprs") and len(na) == 7
    assert all(len(j) > 20 for j in na.values())                     # written justification for every N/A


def test_market_specific_requirements(md, baseline_active):
    eng = rules.RuleEngine(md, baseline_active)
    us = eng.requirements("MTC-PB-3015_US_BOX").elements
    jp = eng.requirements("MTC-PB-3015_JP_UNIT").elements
    eu = eng.requirements("MTC-PB-3015_EU_SHIPPER").elements
    assert "rx_only" in us and "authorised_rep" not in us
    assert {"jp_mah", "jp_approval_number", "jp_classification"} <= set(jp)
    assert {"authorised_rep", "ce_marking"} <= set(eu)
    assert "warning_rbp" in us                                         # QMS RC-003 requires it on BOX
    assert "warning_rbp" not in eu                                     # ...but not on the shipper


def test_safe_eval_rejects_code():
    ctx = {"plm": {"sterile": True}, "x": 1}
    assert rules.safe_eval("plm.sterile and not plm.missing", ctx) is True
    assert rules.safe_eval("x in [1, 2]", ctx) is True
    with pytest.raises(ValueError):
        rules.safe_eval("__import__('os').system('echo hi')", ctx)


def test_symbol_pack_versions():
    sp = rules.load_symbol_packs()
    old = rules.resolve_symbol(sp, "ISO15223-1:2021", "5.1.2")
    new = rules.resolve_symbol(sp, "ISO15223-1:2021+A1:2025", "5.1.2")
    lot = rules.resolve_symbol(sp, "ISO15223-1:2021+A1:2025", "5.1.5")
    assert old["glyph"] == "ec_rep" and new["glyph"] == "eu_rep"
    assert new["defined_in"] == "ISO15223-1:2021+A1:2025" and lot["defined_in"] == "ISO15223-1:2021"
