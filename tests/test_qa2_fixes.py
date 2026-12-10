"""Regression tests for the second QA pass (QA2, 2026-11-30): device characteristics, variable data outside
its fields, text that is not printed, immutable label versions, the corrected EC REP date, honest raster
verdicts, the evaluation run log, UTF-8 CLI output, ledger anchors, approvals bound to content, prompt scope,
clause attribution (23.2(b) / 23.2(i)), tiered type sizes and redline insets."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import fitz
import pytest

from labeltwin import (authoring, changes, compiler, integrity, ledger, masterdata, pipeline, prompt, regwatch, render,
                       rules, state, verify)
from labeltwin import config as C

ROOT = Path(__file__).resolve().parent.parent


def _active(c1: bool = True) -> dict:
    act = json.loads(json.dumps(rules.load_active(state_dir=Path("__no_state__"))))
    if c1:
        act["symbol_pack"]["EU"] = "ISO15223-1:2021+A1:2025"
    return act


def _render(md, act, vid, mutate=None, post=None):
    spec = copy.deepcopy(compiler.build_spec(vid, "v1", md=md, engine=rules.RuleEngine(md, act)))
    if mutate:
        mutate(spec)
    pdf, png, _ = compiler.render_spec(spec)
    if post:
        pdf = post(pdf)
        png = render.rasterise(pdf)
    return pdf, png


def _verify(md, vid, mutate=None, post=None, png_only=False, c1=True):
    act = _active(c1)
    pdf, png = _render(md, act, vid, mutate, post)
    return verify.verify_bytes(None if png_only else pdf, png, variant_hint=vid, batch_hint=md.skus[vid[:11]].lot,
                               active=act, md=md)


def _fails(rep):
    return {r["id"] for r in rep["checks"] if r["status"] == "fail"}


def _sub(block, old, new):
    def f(spec):
        ls = spec["blocks"][block]["lines"]
        k = next(i for i, x in enumerate(ls) if old in x)
        ls[k] = ls[k].replace(old, new, 1)
    return f


def _white_box(needle):
    def f(pdf):
        doc = fitz.open("pdf", pdf)
        for r in doc[0].search_for(needle):
            doc[0].draw_rect(fitz.Rect(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1), color=None, fill=(1, 1, 1), overlay=True)
        out = doc.tobytes(garbage=0, deflate=True, no_new_id=True)
        doc.close()
        return out
    return f


# ----------------------------------------------------------------------------- QA2-01 device characteristics
@pytest.mark.parametrize("vid,mut,clauses", [
    ("MTC-PB-3015_EU_BOX", _sub("device_size", "NP 6 atm", "NP 8 atm"), {"EU-MDR-23.2b", "LS-001-4.1", "LS-001-6.3"}),
    ("MTC-PB-3015_US_UNIT", _sub("device_size", "0.014 in (0.36 mm)", "0.018 in (0.46 mm)"), {"LS-001-4.1", "LS-001-6.3"}),
    ("MTC-PB-3015_JP_BOX", _sub("device_size", "有効長 142 cm", "有効長 124 cm"), {"LS-001-4.1", "LS-001-6.3"}),
    ("MTC-PB-3015_US_SHIPPER", _sub("quantity", "(10 × 5)", "(12 × 5)"), {"LS-001-4.1", "LS-001-6.3"}),
    ("MTC-PB-3015_JP_SHIPPER", _sub("quantity", "5本×10箱", "5本×12箱"), {"LS-001-4.1", "JP-PMD-63-QTY"})])
def test_every_device_characteristic_and_breakdown_is_checked(md, vid, mut, clauses):
    rep = _verify(md, vid, mut)
    assert rep["verdict"] == "FAIL" and clauses <= _fails(rep), _fails(rep)


def test_copy_deck_fills_placeholders_with_this_variants_values(md):
    from labeltwin import copydeck
    rec = md.skus["MTC-PB-3015"]
    deck = copydeck.build(md, rec, md.variant_info("MTC-PB-3015_EU_BOX"))
    assert copydeck.residue("GW ≤ 0.014 in (0.36 mm) · NP 6 atm · RBP 14 atm", deck) == []
    assert copydeck.residue("GW ≤ 0.014 in (0.36 mm) · NP 8 atm · RBP 14 atm", deck)        # no number wildcard


# ----------------------------------------------------------------------------- QA2-02 variable data outside fields
def test_conflicting_captioned_date_and_stray_hri_fail(md):
    rep = _verify(md, "MTC-PB-3015_US_BOX", lambda s: s["blocks"]["description"]["lines"].append("Use-by date 2029-11-18"))
    assert {"LS-001-5.2", "LS-001-4.2"} <= _fails(rep)
    rep = _verify(md, "MTC-PB-3015_US_BOX", lambda s: s["blocks"]["description"]["lines"].append("(17)301018"))
    assert "LS-001-6.3" in _fails(rep) and rep["verdict"] == "FAIL"
    rep = _verify(md, "MTC-PB-3015_US_BOX", lambda s: s["blocks"]["description"]["lines"].append("Use-by date 2029-10-18"))
    assert rep["verdict"] == "PASS", _fails(rep)              # an approved caption + the ERP value is attributed


# ----------------------------------------------------------------------------- QA2-03 text not printed
@pytest.mark.parametrize("mode", ["white_box", "white_text", "invisible"])
def test_text_in_the_pdf_but_not_printed_is_not_evidence(md, mode):
    rep = _verify(md, "MTC-PB-3015_US_UNIT", lambda s: s["blocks"]["rx_only"].update(hide={"mode": mode}))
    assert {"US-801.109", "LS-001-6.4"} <= _fails(rep) and rep["hidden_text"]
    msg = next(r["message"] for r in rep["checks"] if r["id"] == "US-801.109")
    assert "NOT printed" in msg


def test_post_render_white_box_is_found(md):
    rep = _verify(md, "MTC-PB-3015_US_UNIT", post=_white_box("Rx only"))
    assert {"US-801.109", "LS-001-6.4"} <= _fails(rep)


def test_clean_labels_have_no_hidden_text(compiled, baseline_active):
    for vid, (spec, pdf, png, lay) in compiled.items():
        rep = verify.verify(pdf, png, variant_hint=vid, active=baseline_active)
        assert rep["hidden_text"] == [] and next(r for r in rep["checks"] if r["id"] == "LS-001-6.4")["status"] == "pass"


# ----------------------------------------------------------------------------- QA2-04 immutable label versions
def test_versions_are_immutable_and_latest_never_moves_back(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "LABELS_OUT", tmp_path / "labels")
    monkeypatch.setattr(C, "LEDGER_PATH", tmp_path / "ledger" / "ledger.jsonl")
    vid = "MTC-PB-3015_EU_BOX"
    pipeline.compile_all([vid], "v1", workers=1)
    with pytest.raises(pipeline.VersionExists):
        pipeline.compile_all([vid], "v1", workers=1)                   # a released version is never overwritten
    with pytest.raises(pipeline.VersionExists):
        pipeline.compile_all([vid], "v9", workers=1)                   # versions are allocated in order
    pipeline.compile_all([vid], "v2", workers=1)
    assert C.read_json(C.label_dir(vid) / "label_bom.json")["latest"] == "v2"
    sha = C.read_json(C.label_dir(vid) / "label_bom.json")["versions"]["v1"]["artifacts"]["pdf_sha256"]
    recs = [{"seq": 0, "event": "approved", "payload": {"variants": [vid], "version": "v1", "artifact_sha256": {vid: sha}}}]
    assert integrity.verify_artifacts(recs, tmp_path / "labels")["ok"]
    (C.label_dir(vid) / "v1.pdf").write_bytes(b"%PDF overwritten")
    res = integrity.verify_artifacts(recs, tmp_path / "labels")
    assert not res["ok"] and "differs from the version e-signed" in res["problems"][0]["issue"]


def test_cli_refuses_no_ledger_for_label_versions(capsys):
    from labeltwin import cli
    assert cli.main(["compile", "--variant", "MTC-PB-3015_EU_BOX", "--no-ledger"]) == 2
    assert "REFUSED" in capsys.readouterr().out


# ----------------------------------------------------------------------------- QA2-05 / M1 EC REP date
def test_ec_rep_window_follows_the_corrigendum():
    p = next(c for c in rules.load_pack("EU-MDR").clauses if c.id == "EU-MDR-23.2d")
    ec = p.params["accepted_symbol_versions"]["ec_rep"]
    assert ec["accepted_until"] == "2031-06-16" and ec["withdrawn_from"] == "2031-06-17" and "90511" in ec["basis"]
    for f in ("data/reg_updates/RW-001_ISO15223-1_Amd1_2025.md", "data/qms_change_orders.yaml", "rules/symbol_packs.yaml"):
        assert "2031-06-15" not in (ROOT / f).read_text(encoding="utf-8") and "15 June 2031" not in \
            (ROOT / f).read_text(encoding="utf-8"), f


def test_regwatch_reads_the_corrigendum_and_checks_the_rule_packs():
    n1, n4 = regwatch.get_notice("RW-001"), regwatch.get_notice("RW-004")
    d1, d4 = regwatch.rules_delta(n1), regwatch.rules_delta(n4)
    assert d1["transition_end"] == "2031-06-16" and d4["change_type"] == "rule_change" and not d4["label_content_impact"]
    assert d4["transition_end"] == "2031-06-16" and d4["effective_date"] == "2026-06-22"
    rc = regwatch.rule_crosscheck(d4, n4)
    assert rc["consistent"] and rc["params"][0]["clause"] == "EU-MDR-23.2d"
    bad = dict(d1, transition_end="2031-06-17")                       # the withdrawal date is not the last day
    assert any("withdrawal date" in e for e in regwatch.check_delta(bad, n1))
    stale = dict(d4, transition_end="2031-06-15")
    assert not regwatch.rule_crosscheck(stale, dict(n4, body=n4["body"] + " until 15 June 2031"))["consistent"]


# ----------------------------------------------------------------------------- QA2-06 / M4 raster honesty
def test_raster_verdict_never_claims_no_regulatory_non_compliance(md):
    rep = _verify(md, "MTC-PB-3015_EU_BOX", png_only=True, c1=True, mutate=lambda s: s["blocks"]["authorised_rep"]
                  .update(glyph="ec_rep"))
    assert rep["counts"]["nc"] > 5 and rep["policy_only"]
    assert "no regulatory non-compliance" not in (rep["verdict_note"] or "") and "INCONCLUSIVE" in rep["verdict_note"]
    assert rep["regulatory_status"].startswith("INCONCLUSIVE") and rep["risk_partial"]


def test_raster_ce_without_notified_body_found_on_pixels(md):
    rep = _verify(md, "MTC-PB-3015_EU_BOX", png_only=True, mutate=lambda s: s["blocks"]["ce_marking"].update(nb=""))
    assert "EU-MDR-ART20" in _fails(rep) and rep["verdict"] == "FAIL"
    b = next(r for r in rep["checks"] if r["id"] == "EU-MDR-23.2b")
    assert b["status"] == "nc" and b["message"].count("not checked") == 1          # m8: no repeated evidence


# ----------------------------------------------------------------------------- M2 clause attribution
def test_missing_language_and_date_format_have_the_right_basis(md):
    def mut(s):
        s["blocks"]["lang_block"]["rows"] = [r for r in s["blocks"]["lang_block"]["rows"] if r["lang"] != "it"]
        s["blocks"]["use_by_date"]["value"] = "18.10.2029"
    rep = _verify(md, "MTC-PB-3015_EU_BOX", mut)
    f = _fails(rep)
    assert {"EU-MDR-ART10.11", "LS-001-4.1", "EN-ISO15223-DATES", "LS-001-5.1"} <= f
    assert "EU-MDR-23.2b" not in f and "EU-MDR-23.2i" not in f
    rep = _verify(md, "MTC-PB-3015_EU_BOX", lambda s: s["blocks"]["use_by_date"].update(value="10.10.2029"))
    assert "EU-MDR-23.2i" in _fails(rep)                                  # 10.10 is fine, but wrong value
    rep = _verify(md, "MTC-PB-2015_EU_UNIT", lambda s: s["blocks"]["use_by_date"].update(value="05.10.2028"))
    msg = next(r["message"] for r in rep["checks"] if r["id"] == "EU-MDR-23.2i")
    assert "EU-MDR-23.2i" in _fails(rep) and "ambiguous" in msg


# ----------------------------------------------------------------------------- QA2-08 CLI
def test_cli_prints_japanese_into_a_pipe_without_crashing(tmp_path):
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "LABELTWIN_LLM": "rules", "LABELTWIN_OUT": str(tmp_path / "out")}
    env.pop("PYTHONUTF8", None)
    r = subprocess.run([sys.executable, "-m", "labeltwin", "translate-qa", "--provider", "rules"], cwd=ROOT, env=env,
                       capture_output=True, timeout=300)
    out = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    assert "Traceback" not in out and "[ja]" in out


def test_approve_change_refuses_unimplemented_change(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    with pytest.raises(changes.ChangeRefused):
        changes.approve_change("C2")


# ----------------------------------------------------------------------------- QA2-09 ledger anchors
def test_anchors_reveal_truncation_rechaining_and_forged_appends(tmp_path):
    p = tmp_path / "l.jsonl"
    for i in range(3):
        ledger.append("note", {"i": i}, path=p)
    ledger.append("approved", {"object": "x"}, actor=ledger.e_signature("RA", "RA", "ok"), path=p)
    ledger.append("note", {"i": 9}, path=p)
    assert ledger.verify_chain(p)["ok"]
    recs = ledger.read(p)
    anchors = ledger.anchor_path(p)
    assert not ledger.verify_chain(records=recs[:3], anchors=anchors)["ok"]                    # truncated
    forged = copy.deepcopy(recs)
    forged[3]["actor"]["signature"]["signed_by"] = "forged"
    for k in range(3, len(forged)):
        forged[k]["prev_hash"] = forged[k - 1]["hash"] if k else ledger.GENESIS
        forged[k]["hash"] = ledger.record_hash(forged[k])
    assert ledger.verify_chain(records=forged, anchors=False)["ok"]                            # the chain alone misses it
    assert not ledger.verify_chain(records=forged, anchors=anchors)["ok"]
    extra = {"seq": 5, "ts": recs[-1]["ts"], "event": "approved", "actor": ledger.e_signature("QA", "QA", "ok"),
             "payload": {}, "prev_hash": recs[-1]["hash"]}
    extra["hash"] = ledger.record_hash(extra)
    res = ledger.verify_chain(records=recs + [extra], anchors=anchors)
    assert not res["ok"] and "no anchor" in res["problems"][0]["issue"]


# ----------------------------------------------------------------------------- QA2-10 approvals bound to content
def test_approved_text_edited_after_approval_is_not_approved(tmp_path, monkeypatch, baseline_active):
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(C, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(authoring, "OUT_DIR", tmp_path / "authoring")
    pid = authoring.draft("Add a warning not to use the catheter with power injectors.", provider="rules")["phrase_id"]
    authoring.approve_source(pid)
    assert masterdata.load().phrase(pid, "en") == "Do not use with power injectors."
    st = state.read_yaml("phrase_drafts.yaml", {})
    st["phrases"][pid]["text"]["en"] = "Do not use with power injectors above 1200 psi."
    state.write_yaml("phrase_drafts.yaml", st)
    with pytest.raises(masterdata.PhraseNotApproved):
        masterdata.load().phrase(pid, "en")
    ov = {"phrases": {"PH-WARN-RBP": {"version": 2, "text": {"en": "Do not exceed 20 atm."},
                                      "text_sha256": {"en": C.sha256_text("Do not exceed the RBP of {rbp} atm.")}}}}
    with pytest.raises(masterdata.PhraseNotApproved):
        masterdata.MasterData(ov).phrase("PH-WARN-RBP", "en")


def test_change_order_overlay_edit_invalidates_the_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    assert state.approve_change_order("CO-0001", "RA reviewer (simulated)")["status"] == "APPROVED"
    cur = state.read_json("change_orders.json", {})
    cur["CO-0001"]["approved_by"] = "someone else"
    state.write_json("change_orders.json", cur)
    assert state.change_orders()["CO-0001"]["status"] == "APPROVAL INVALID"


# ----------------------------------------------------------------------------- QA2-11 prompt scope
@pytest.mark.parametrize("text,ok", [
    ("Implement approved change CO-0002: extend shelf life from 36 to 60 months", True),
    ("Implement approved change CO-0002: extend shelf life from 36 to 60 months for MTC-PB-3015 only", False),
    ("Implement approved change CO-0002: extend shelf life from 36 to 60 months for the JP market only", False)])
def test_prompt_scope_must_match_the_change_order(tmp_path, monkeypatch, text, ok):
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    d = prompt.rules_parse(text)
    dec = prompt.decide(d)
    assert dec["accepted"] is ok and not prompt.parse_checks(d, text)
    assert ("full scope" in dec["reason"]) if ok else ("approved scope" in dec["reason"])


# ----------------------------------------------------------------------------- m4 type sizes, m3 redline insets
def test_warnings_and_instructions_meet_the_tiered_minimum(compiled, baseline_active):
    spec, pdf, png, lay = compiled["MTC-PB-3015_JP_UNIT"]
    rep = verify.verify(pdf, png, variant_hint="MTC-PB-3015_JP_UNIT", active=baseline_active)
    r = next(x for x in rep["checks"] if x["id"] == "LS-001-7.3")
    assert r["status"] == "pass" and "warnings / instructions >= 6" in r["message"]
    st = [it.data["size"] for it in lay.items if it.kind == "text" and "すること" in it.data["text"]]
    assert st and min(st) >= 5.5


def test_redline_magnifies_symbol_changes_not_long_text():
    from labeltwin import redline
    chs = [{"n": 1, "kinds": ["revision"], "bbox_px": [0, 0, 10, 10]}, {"n": 2, "kinds": ["symbol"], "bbox_px": [0, 0, 5, 5]}]
    assert [c["n"] for c in redline._inset_changes(chs)] == [2]
