"""Regression tests for the QA findings of 2026-11-30 (GenAI phrase gate, approved copy, CE height, MDR 23.3,
ledger robustness, date formats, severities, GS1 AI (11), rule-pack hashes, raster uploads, readable messages)."""
import copy
import json
import re
from multiprocessing import Process
from pathlib import Path

import pytest

from labeltwin import authoring, checks, compiler, ledger, masterdata, rules, translate_qa, udi, verify
from labeltwin import config as C
from labeltwin.evidence import find_dates

ROOT = Path(__file__).resolve().parent.parent


def _render(md, active, vid, mutate=None):
    spec = copy.deepcopy(compiler.build_spec(vid, "v1", md=md, engine=rules.RuleEngine(md, active)))
    if mutate:
        mutate(spec)
    pdf, png, _ = compiler.render_spec(spec)
    return pdf, png


def _verify(md, active, vid, mutate=None, png_only=False):
    pdf, png = _render(md, active, vid, mutate)
    return verify.verify_bytes(None if png_only else pdf, png, variant_hint=vid, batch_hint=md.skus[vid[:11]].lot,
                               active=active, md=md)


def _fails(rep):
    return {r["id"] for r in rep["checks"] if r["status"] == "fail"}


# ----------------------------------------------------------------------------- QA-01 GenAI phrase gate
def test_draft_ids_never_take_over_library_phrases_or_other_drafts(md):
    assert authoring.phrase_id_for("add a warning not to use with rbp", taken=set(md.phrases)) == "PH-WARN-RBP-2"
    a = authoring.phrase_id_for("add a warning about heat exposure")
    b = authoring.phrase_id_for("add a warning about MRI")
    assert a != b and a == "PH-WARN-HEAT-EXPOSURE" and b == "PH-WARN-MRI"
    assert authoring.phrase_id_for("Add a warning not to use the catheter with power injectors.") == \
        "PH-WARN-POWER-INJECTORS"                                  # whole words, never cut in half
    assert authoring.phrase_id_for("add a warning about MRI", taken={"PH-WARN-MRI"}) == "PH-WARN-MRI-2"


def test_masterdata_refuses_a_draft_with_a_library_id():
    with pytest.raises(masterdata.PhraseLibraryConflict):
        masterdata.MasterData({"phrase_drafts": {"PH-WARN-RBP": {"text": {"en": "Do not use with rbp."},
                                                                 "status": {"en": "pending RA approval"}}}})


def test_pending_draft_neither_crashes_verification_nor_changes_released_labels(tmp_path, monkeypatch,
                                                                              baseline_active):
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(C, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(authoring, "OUT_DIR", tmp_path / "authoring")
    d1 = authoring.draft("add a warning not to use with rbp", provider="rules")
    d2 = authoring.draft("add a warning not to use with rbp", provider="rules")
    assert d1["phrase_id"] == "PH-WARN-RBP-2" and d2["phrase_id"] == "PH-WARN-RBP-3"      # no silent overwrite
    md = masterdata.load()
    assert md.phrase("PH-WARN-RBP", "en") == "Do not exceed the rated burst pressure (RBP)."
    rep = _verify(md, baseline_active, "MTC-PB-3015_US_BOX")       # released label, a draft is pending
    assert rep["verdict"] == "PASS", _fails(rep)
    spec = compiler.build_spec("MTC-PB-3015_US_BOX", "v9", md=md, engine=rules.RuleEngine(md, baseline_active))
    assert "Do not exceed the rated burst pressure (RBP)." in spec["blocks"]["warning"]["lines"]


def test_cli_refuses_cleanly(tmp_path, monkeypatch, capsys):
    from labeltwin import cli
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(C, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(authoring, "OUT_DIR", tmp_path / "authoring")
    assert cli.main(["author", "Add a warning not to use the catheter with power injectors.", "--provider", "rules"]) == 0
    rc = cli.main(["approve-phrase", "--phrase", "PH-WARN-POWER-INJECTORS", "--lang", "de"])
    out = capsys.readouterr().out
    assert rc == 2 and "REFUSED:" in out and "Traceback" not in out
    assert cli.main(["approve-phrase", "--phrase", "PH-WARN-RBP", "--lang", "en"]) == 2     # library phrase


# ----------------------------------------------------------------------------- QA-02 approved copy, every market
@pytest.mark.parametrize("vid,block,claim", [("MTC-PB-3015_US_BOX", "description", "MR Safe - no MRI restrictions"),
                                             ("MTC-PB-3015_JP_BOX", "jp_statements", "MRI対応（条件なし）"),
                                             ("MTC-PB-2015_US_UNIT", "description", "Latex-free - safe for all patients")])
def test_unapproved_claims_are_blocked_in_every_market(md, baseline_active, vid, block, claim):
    rep = _verify(md, baseline_active, vid, lambda s: s["blocks"][block]["lines"].append(claim))
    assert rep["verdict"] == "FAIL" and "LS-001-6.3" in _fails(rep)
    r63 = next(r for r in rep["checks"] if r["id"] == "LS-001-6.3")
    assert r63["basis"].startswith("company standard") and rep["verdict_note"] is None   # not "policy only"


def test_approved_copy_check_passes_clean_labels_and_reports_what_it_checked(compiled, md, baseline_active):
    for vid, (spec, pdf, png, lay) in compiled.items():
        rep = verify.verify(pdf, png, variant_hint=vid, active=baseline_active)
        r = next(x for x in rep["checks"] if x["id"] == "LS-001-6.3")
        assert r["status"] == "pass" and "attributed" in r["message"], (vid, r["message"])
        t = next(x for x in rep["checks"] if x["id"] == "LS-001-6.2")
        assert "phrase library" not in t["message"]                 # 6.2 only claims what it checked


# ----------------------------------------------------------------------------- QA-03 CE height
def test_ce_marking_below_5_mm_is_blocked(md, baseline_active):
    rep = _verify(md, baseline_active, "MTC-PB-3015_EU_UNIT", lambda s: s["blocks"]["ce_marking"].update(sym=[3.0, 3.0]))
    assert "EU-MDR-ANNEXV" in _fails(rep) and rep["verdict"] == "FAIL"
    msg = next(r["message"] for r in rep["checks"] if r["id"] == "EU-MDR-ANNEXV")
    assert "below the 5 mm minimum" in msg


def test_every_declared_clause_parameter_is_consumed():
    src = "".join((ROOT / "labeltwin" / f).read_text(encoding="utf-8")
                  for f in ("checks.py", "evidence.py", "verify.py"))
    unused = []
    for pid in rules.PACK_FILES:
        for cl in rules.load_pack(pid).clauses:
            for key in cl.params:
                if f'"{key}"' not in src:
                    unused.append(f"{cl.id}.{key}")
    assert not unused, f"rule-pack parameters declared but never read by the verifier: {unused}"


# ----------------------------------------------------------------------------- QA-04 MDR 23.3 sterile packaging
def test_eu_unit_pouch_carries_23_3_particulars(md, baseline_active):
    eng = rules.RuleEngine(md, baseline_active)
    req = eng.requirements("MTC-PB-3015_EU_UNIT")
    app = sorted(c.id for c in req.applicable if c.id.startswith("EU-MDR-23.3"))
    assert app == [f"EU-MDR-23.3{x}" for x in "abcdehij"]
    spec = compiler.build_spec("MTC-PB-3015_EU_UNIT", "v1", md=md, engine=eng)
    assert "manufacture_date" in spec["blocks"] and "sterile_barrier_single" in spec["blocks"]["symbols"]["glyphs"]
    box = eng.requirements("MTC-PB-3015_EU_BOX")
    assert not [c for c in box.applicable if c.id.startswith("EU-MDR-23.3")]
    na = dict((c.id, j) for c, j in eng.requirements("MTC-PB-3015_US_UNIT").not_applicable)
    assert "23.2(j)" not in na.get("LS-001-4.8", "")                # corrected justification
    rep = _verify(md, baseline_active, "MTC-PB-3015_EU_UNIT", lambda s: s["blocks"].pop("manufacture_date"))
    assert "EU-MDR-23.3h" in _fails(rep)


# ----------------------------------------------------------------------------- QA-06 / QA-07 ledger
def _chain(tmp_path, n=6):
    p = tmp_path / "l.jsonl"
    for i in range(n):
        ledger.append("note", {"i": i, "ja": "定格破裂圧" * i}, path=p)
    return p


def test_damaged_ledger_lines_are_reported_not_raised(tmp_path):
    p = _chain(tmp_path)
    raw = p.read_bytes()
    p.write_bytes(raw[:-40])                                       # truncated last record
    res = ledger.verify_chain(p)
    assert not res["ok"] and res["first_bad_index"] == 5 and "malformed" in res["problems"][0]["issue"]
    with pytest.raises(ledger.LedgerError):
        ledger.append("note", {}, path=p)                          # never extend a damaged tail
    lines = raw.decode("utf-8").splitlines()
    lines[2] = lines[2][:50]                                       # broken JSON in the middle
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = ledger.verify_chain(p)
    assert not res["ok"] and res["problems"][0]["index"] == 2 and len(ledger.read(p)) == 5


def _writer(path, k):
    for i in range(40):
        ledger.append("note", {"proc": k, "i": i, "ja": "パワーインジェクター"}, path=Path(path))


def test_concurrent_appends_from_several_processes_keep_the_chain(tmp_path):
    p = tmp_path / "race.jsonl"
    ps = [Process(target=_writer, args=(str(p), k)) for k in range(4)]
    [x.start() for x in ps]
    [x.join() for x in ps]
    res = ledger.verify_chain(p)
    assert res["ok"] and res["count"] == 160


def test_append_after_large_multibyte_record(tmp_path):
    p = _chain(tmp_path, 2)
    ledger.append("note", {"big": "パワーインジェクターと併用しないこと。" * 4000}, path=p)    # > 64 KB, 3-byte chars
    ledger.append("note", {"after": True}, path=p)
    assert ledger.verify_chain(p)["ok"]


# ----------------------------------------------------------------------------- QA-08 dates, QA-09, QA-10, QA-11
def test_non_iso_dates_are_recognised_and_flagged(md, baseline_active):
    found = {raw: fmt for fmt, _d, raw in find_dates("issued 30 Nov 2026 rev. 11/2026 10.2029 OCT 2029 2026/11")}
    assert set(found.values()) >= {"DD MMM YYYY", "MM/YYYY", "MMM YYYY", "YYYY/MM"} and len(found) == 5
    assert find_dates("Ø 3.0 mm × 15 mm · 142 cm · GW ≤ 0.014 in (0.36 mm) · 10115 Berlin · 〒100-0000") == []
    rep = _verify(md, baseline_active, "MTC-PB-3015_US_UNIT",
                  lambda s: s["blocks"]["label_control"]["lines"].__setitem__(0, s["blocks"]["label_control"]["lines"][0]
                                                                             + " · issued 30 Nov 2026"))
    assert {"US-801.18", "LS-001-5.1"} <= _fails(rep)


def test_severities_and_gs1_production_date(md):
    clauses = rules.RuleEngine(md).clause_index()
    assert clauses["GS1-XDIM"].severity == "major" and clauses["LS-001-4.6"].severity == "major"
    assert udi.validate_elements([("01", "10614141030153"), ("11", "261000"), ("17", "291000"), ("10", "26J0418")]) == []


def test_rule_pack_content_change_without_version_bump_is_refused():
    pk = rules.load_pack("LS-001")
    rules.check_release(pk)                                        # the released content loads
    pk.sha256 = rules.pack_hash({**pk.raw, "clauses": pk.raw["clauses"][:-1]})
    with pytest.raises(rules.RulePackIntegrityError):
        rules.check_release(pk)


def test_specs_and_reports_record_rule_pack_hashes(compiled, baseline_active):
    spec, pdf, png, lay = compiled["MTC-PB-3015_EU_SHIPPER"]
    assert set(spec["rule_pack_sha256"]) == set(spec["rule_packs"]) and all(len(h) == 64 for h in spec["rule_pack_sha256"].values())
    rep = verify.verify(pdf, png, variant_hint="MTC-PB-3015_EU_SHIPPER", active=baseline_active)
    assert rep["active_rule_pack_sha256"] == spec["rule_pack_sha256"]


# ----------------------------------------------------------------------------- M1 raster without OCR, M2 messages
def test_raster_without_text_is_inconclusive_not_failed(md, baseline_active):
    rep = _verify(md, baseline_active, "MTC-PB-3015_EU_BOX", png_only=True)
    assert rep["artifact"]["text_source"] == "none" and rep["verdict"] == "INCONCLUSIVE"
    assert not _fails(rep) and rep["counts"]["nc"] > 5
    nc = next(r for r in rep["checks"] if r["id"] == "EU-MDR-23.2a")
    assert nc["status"] == "nc" and "not checked" in nc["message"]
    sym = next(r for r in rep["checks"] if r["id"] == "EU-MDR-23.2l")      # pixels still checked
    assert sym["status"] == "pass"


def test_raster_without_text_still_fails_on_pixel_defects(md, baseline_active):
    rep = _verify(md, baseline_active, "MTC-PB-3015_EU_BOX", png_only=True,
                  mutate=lambda s: s["blocks"]["symbols"]["glyphs"].remove("sterile_eo"))
    assert rep["verdict"] == "FAIL" and "EU-MDR-23.2l" in _fails(rep)


def test_finding_messages_have_no_python_reprs(md, baseline_active):
    def mut(s):
        s["blocks"]["lang_block"]["rows"] = [r for r in s["blocks"]["lang_block"]["rows"] if r["lang"] != "it"]
        s["blocks"]["ce_marking"]["nb"] = ""
    rep = _verify(md, baseline_active, "MTC-PB-3015_EU_BOX", mut)
    text = " ".join(r["message"] for r in rep["checks"])
    assert not re.search(r"\['|\{'|'None'|\bNone\b", text), text
    assert "missing IT" in text and "notified-body number missing" in text


def test_translation_qa_rejects_malformed_jobs_and_checks_ja_register():
    for bad in ({"hello": "world", "phrases": 5}, [1, 2], {"job": "x", "target_langs": "ja", "phrases": {}}):
        assert translate_qa.job_errors(bad)
        with pytest.raises(translate_qa.InvalidJob):
            translate_qa.run_job(bad)
    job = {"job": "t", "target_langs": ["ja"], "phrases": {"W": {"source": "Do not use with power injectors.",
                                                                 "target": {"ja": "パワーインジェクターを使用しないでください。"}}}}
    assert [f["check"] for f in translate_qa.run_job(job)["findings"]] == ["style"]
    job["phrases"]["W"]["target"]["ja"] = "パワーインジェクターと併用しないこと。"
    assert translate_qa.run_job(job)["findings"] == []


def test_checks_reading_text_are_declared():
    assert {"termbase", "approved_text", "date_format", "hri_matches"} <= checks.TEXT_CHECKS
    assert json.dumps(sorted(checks.CHECKS))                         # registry importable
