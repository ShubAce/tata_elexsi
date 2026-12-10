"""Blind Verify agent: clean labels pass, seeded defects are caught, blindness is structural."""
import copy
import json
import re
import shutil
from pathlib import Path

from labeltwin import compiler, rules, verify


def _verify_copy(tmp_path, pdf, png, vid, active):
    """Copy ONLY the artifact to an empty folder - no spec, no BOM anywhere near it."""
    d = tmp_path / "blind"
    d.mkdir(exist_ok=True)
    shutil.copy(pdf, d / "label.pdf")
    shutil.copy(png, d / "label.png")
    return verify.verify(d / "label.pdf", d / "label.png", variant_hint=vid, active=active)


def _fails(rep):
    return {r["id"] for r in rep["checks"] if r["status"] == "fail"}


def test_clean_sample_labels_pass(compiled, baseline_active, tmp_path):
    for vid, (spec, pdf, png, lay) in compiled.items():
        rep = _verify_copy(tmp_path, pdf, png, vid, baseline_active)
        assert rep["verdict"] == "PASS", (vid, [(r["id"], r["message"]) for r in rep["checks"] if r["status"] != "pass"
                                                and r["status"] != "na"])
        if vid.split("_")[1] == "EU":
            assert rep["mdr_23_2"] == {"applicable": 12, "applicable_passed": 12, "not_applicable_justified": 7}
            unit = vid.endswith("_UNIT")              # 23.3 = particulars on the sterile packaging (unit pouch)
            assert rep["mdr_23_3"] == ({"applicable": 8, "applicable_passed": 8, "not_applicable_justified": 2} if unit
                                       else {"applicable": 0, "applicable_passed": 0, "not_applicable_justified": 10})


def test_identification_without_hint(compiled, baseline_active):
    spec, pdf, png, lay = compiled["MTC-PB-3015_JP_UNIT"]
    rep = verify.verify(pdf, png, variant_hint=None, active=baseline_active)
    assert rep["variant_id"] == "MTC-PB-3015_JP_UNIT" and rep["identified_by"] == "label control number"


def test_verifier_is_structurally_blind():
    src = Path(verify.__file__).read_text(encoding="utf-8")
    for mod in ("evidence", "checks", "vision", "artifact"):
        src += (Path(verify.__file__).parent / f"{mod}.py").read_text(encoding="utf-8")
    imports = re.findall(r"^\s*(?:from|import)\s+([\w.]+)(?:\s+import\s+([\w, ]+))?", src, re.M)
    flat = " ".join(" ".join(i) for i in imports)
    for forbidden in ("compiler", "pipeline", "layout", "blocks", "typeset", "render"):
        assert forbidden not in flat, forbidden
    assert "label_bom" not in src and "spec.json" not in src


def _render_mutated(tmp_path, md, active, vid, mutate):
    spec = compiler.build_spec(vid, "v1", md=md, engine=rules.RuleEngine(md, active))
    spec = copy.deepcopy(spec)
    mutate(spec)
    pdf, png, _ = compiler.render_spec(spec)
    (tmp_path / "m.pdf").write_bytes(pdf)
    (tmp_path / "m.png").write_bytes(png)
    return verify.verify(tmp_path / "m.pdf", tmp_path / "m.png", variant_hint=vid, active=active)


def test_detects_gtin_check_digit_error(tmp_path, md, baseline_active):
    def mut(s):
        b = s["blocks"]["udi_carrier"]
        b["gs1"][0][1] = b["gs1"][0][1][:-1] + "9"
        b["nocheck"] = True
    rep = _render_mutated(tmp_path, md, baseline_active, "MTC-PB-3015_EU_UNIT", mut)
    assert rep["verdict"] == "FAIL" and {"GS1-GTIN-CD", "UDI-MASTER"} <= _fails(rep)


def test_detects_hri_mismatch_and_wrong_date_format(tmp_path, md, baseline_active):
    def mut(s):
        s["blocks"]["udi_carrier"]["hri_lines"][-1] = "(10)26J0481"
        s["blocks"]["use_by_date"]["value"] = "10/12/2029"
    rep = _render_mutated(tmp_path, md, baseline_active, "MTC-PB-2015_US_BOX", mut)
    assert {"GS1-HRI", "US-801.18", "LS-001-5.1"} <= _fails(rep)


def test_detects_missing_language_and_termbase_violation(tmp_path, md, baseline_active):
    def mut(s):
        rows = s["blocks"]["lang_block"]["rows"]
        s["blocks"]["lang_block"]["rows"] = [r for r in rows if r["lang"] != "it"]
        for r in s["blocks"]["lang_block"]["rows"]:
            if r["lang"] == "de":
                r["lines"] = [l.replace("Ballonkatheter", "Ballon-Katheter") for l in r["lines"]]
    rep = _render_mutated(tmp_path, md, baseline_active, "MTC-PB-4015_EU_BOX", mut)
    # a missing language block is a language-coverage finding (Art. 10(11), LS-001 4.1, RC-003) - the 23.2(b)
    # identification details are still on the label in the other languages
    assert {"EU-MDR-ART10.11", "LS-001-4.1", "QMS-RC-003", "LS-001-6.2", "LS-001-6.3"} <= _fails(rep)
    assert "EU-MDR-23.2b" not in _fails(rep)


def test_outdated_authorised_rep_symbol_is_policy_not_regulatory(compiled, baseline_active):
    """EC REP under the adopted A1:2025 pack: legally acceptable until 2031-06-16 (MDR 23.2(d) passes; the reference
    of EN ISO 15223-1:2021 is withdrawn from 2031-06-17 - Implementing Decision (EU) 2026/1231 as corrected),
    but company policy LS-001 6.1 blocks it for new label versions - and says so."""
    active = json.loads(json.dumps(baseline_active))
    active["symbol_pack"]["EU"] = "ISO15223-1:2021+A1:2025"
    spec, pdf, png, lay = compiled["MTC-PB-3015_EU_SHIPPER"]        # rendered with EC REP (2021 pack)
    rep = verify.verify(pdf, png, variant_hint="MTC-PB-3015_EU_SHIPPER", active=active)
    assert _fails(rep) == {"LS-001-6.1"}
    d = next(r for r in rep["checks"] if r["id"] == "EU-MDR-23.2d")
    assert d["status"] == "pass" and "2031-06-16" in d["message"] and "2031-06-15" not in d["message"]
    pol = next(r for r in rep["checks"] if r["id"] == "LS-001-6.1")
    assert pol["basis"] == "company policy" and "not a regulatory non-compliance" in pol["message"]
    assert rep["verdict"] == "FAIL" and rep["verdict_note"].startswith("blocked by company policy only")


def test_detects_layout_defects(tmp_path, md, baseline_active):
    rep = _render_mutated(tmp_path, md, baseline_active, "MTC-PB-2515_US_UNIT",
                          lambda s: s["blocks"]["label_control"].__setitem__("offset_mm", [3.5, 2.6]))
    assert "LS-001-7.1" in _fails(rep)
    rep = _render_mutated(tmp_path, md, baseline_active, "MTC-PB-2515_EU_UNIT",
                          lambda s: s["blocks"]["ce_marking"].__setitem__("offset_mm", [-12.5, 0]))
    assert "LS-001-7.2" in _fails(rep)
