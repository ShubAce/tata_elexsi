"""Seeded-defect evaluation machinery (statistics, seeder, scorer, blindness) and the GenAI phrase gate."""
import json
import re
from pathlib import Path

import pytest

from labeltwin import authoring, compiler, ledger, llm, masterdata, verify
from labeltwin import config as C
from labeltwin.eval import runner, scorer, seeder
from labeltwin.eval.stats import cp_lower, cp_upper, min_n_zero_miss


def test_clopper_pearson_known_values():
    assert abs(cp_lower(600, 600) - 0.05 ** (1 / 600)) < 1e-9
    assert abs(cp_upper(0, 270) - (1 - 0.05 ** (1 / 270))) < 1e-9
    assert min_n_zero_miss(0.995) == 598
    assert cp_lower(0, 10) == 0.0 and cp_upper(10, 10) == 1.0


def test_verifier_never_imports_the_seeder_or_reads_ground_truth():
    base = Path(verify.__file__).parent
    src = "".join((base / f).read_text(encoding="utf-8") for f in
                  ("verify.py", "checks.py", "evidence.py", "vision.py", "artifact.py"))
    imports = " ".join(" ".join(m) for m in re.findall(r"^\s*(?:from|import)\s+([\w.]+)(?:\s+import\s+([\w, ]+))?",
                                                       src, re.M))
    assert "eval" not in imports and "seeder" not in imports
    assert "ground_truth" not in src and "MUTATORS" not in src


def test_plan_is_deterministic_and_sized():
    md = masterdata.load({})
    a = seeder.plan(md, 7, per_class=6, clean_lots=1)
    assert a == seeder.plan(md, 7, per_class=6, clean_lots=1)
    per = {}
    for c in a:
        per[c["defect"]] = per.get(c["defect"], 0) + 1
    assert per[None] == 45 and all(per[k] == 6 for k in seeder.CLASSES)
    assert all(c["variant_id"].split("_")[1] == "EU" for c in a if c["defect"] in ("D06", "D08"))


@pytest.mark.parametrize("cls", ["D01", "D07", "D10", "H01"])
def test_seeded_defects_are_caught_blind(cls):
    md = masterdata.load({})
    case = next(c for c in seeder.plan(md, 11, per_class=3, clean_lots=1, classes=[cls]) if c["defect"] == cls)
    gt, vr = runner._work(case)
    assert gt["seed_ok"] and gt["mutation"]
    assert vr["verdict"] == "FAIL" and set(vr["failed"]) & set(gt["expected"]), (gt["mutation"], vr["messages"])


def test_scorer_counts_and_false_alarms(tmp_path):
    gt = [{"case_id": "A", "defect": "D01", "expected": ["GS1-GTIN-CD"], "variant_id": "v", "lot": "l", "mutation": {}},
          {"case_id": "B", "defect": "D01", "expected": ["GS1-GTIN-CD"], "variant_id": "v", "lot": "l", "mutation": {}},
          {"case_id": "C", "defect": None, "variant_id": "v", "lot": "l"}]
    rp = [{"case_id": "A", "verdict": "FAIL", "failed": ["GS1-GTIN-CD"], "messages": {}},
          {"case_id": "B", "verdict": "PASS", "failed": [], "messages": {}},
          {"case_id": "C", "verdict": "FAIL", "failed": ["X"], "messages": {}}]
    for name, rows in (("g.jsonl", gt), ("r.jsonl", rp)):
        (tmp_path / name).write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    s = scorer.score(tmp_path / "g.jsonl", tmp_path / "r.jsonl")
    d01 = next(r for r in s["per_class"] if r["class"] == "D01")
    assert (d01["n"], d01["caught"], d01["n_misses"]) == (2, 1, 1)
    assert s["clean"]["false_alarms"] == 1 and s["clean"]["n_clean"] == 1 and not s["gate"]["passed"]


def test_genai_phrase_is_pending_until_approved(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(C, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(authoring, "OUT_DIR", tmp_path / "authoring")
    d = authoring.draft("Add a warning not to use the catheter with power injectors.", provider="rules")
    pid = d["phrase_id"]
    assert d["text"]["en"] == "Do not use with power injectors." and d["status"]["en"] == "pending RA approval"
    r = authoring.preview(pid, "MTC-PB-3015_US_BOX")
    assert not r["compiled"] and "PENDING RA APPROVAL" in r["reason"]
    with pytest.raises(PermissionError):
        authoring.approve_translation(pid, "de")
    authoring.approve_source(pid)
    r = authoring.preview(pid, "MTC-PB-3015_US_BOX")
    assert r["compiled"] and r["verdict"] == "PASS"
    r = authoring.preview(pid, "MTC-PB-3015_JP_BOX")
    assert not r["compiled"] and r["blocked_by"] == "approval" and "PENDING LINGUIST APPROVAL" in r["reason"]
    for lg in ("de", "fr", "it", "es", "ja"):
        authoring.approve_translation(pid, lg)
    r = authoring.preview(pid, "MTC-PB-3015_JP_BOX")
    assert r["compiled"] and r["verdict"] == "PASS", r
    r = authoring.preview(pid, "MTC-PB-3015_EU_BOX")        # 5 languages x 3 lines no longer fit 150 x 90 mm
    assert not r["compiled"] and r["blocked_by"] == "layout" and "never overflows" in r["reason"]
    events = [x["event"] for x in ledger.read(tmp_path / "ledger.jsonl")]
    assert events.count("approved") == 6 and "phrase_drafted" in events and ledger.verify_chain(
        tmp_path / "ledger.jsonl")["ok"]
    with pytest.raises(compiler.CompileError):
        compiler.build_spec("MTC-PB-3015_US_UNIT", "v1", extra_warnings=[pid])


def test_drafted_title_is_sentence_case(tmp_path, monkeypatch):
    """A model may answer with a Title Case title: a NEW draft stores it in sentence case (the Studio's style); acronyms,
    tokens with digits and language / place names keep their capitals."""
    sc = authoring.sentence_case
    assert sc("Power Injector Prohibition Warning") == "Power injector prohibition warning"
    assert sc("Do Not Exceed The RBP In MRI Suites") == "Do not exceed the RBP in MRI suites"
    assert sc("Consult The IFU Before EU And US Use") == "Consult the IFU before EU and US use"
    assert sc("Use Only With 0.014 In Guidewires") == "Use only with 0.014 in guidewires"
    assert sc("Single-Use Device: Do Not Re-Sterilize") == "Single-use device: do not re-sterilize"
    assert sc("German And Japanese Translations") == "German and Japanese translations"
    assert sc("Symbol 5.1.2 (EC REP) Changes") == "Symbol 5.1.2 (EC REP) changes"
    assert sc("power injector warning") == "Power injector warning"
    assert sc("Warning — do not use with power injectors") == "Warning — do not use with power injectors"

    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(C, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(authoring, "OUT_DIR", tmp_path / "authoring")
    req = "Add a warning not to use the catheter with power injectors."
    answer = {**authoring.rules_draft(req), "title": "Power Injector Prohibition Warning", "rationale": "model draft"}
    monkeypatch.setattr(llm, "ollama_tags", lambda timeout=3.0, url=None: ["gemma4:12b"])
    monkeypatch.setattr(llm, "_call_ollama", lambda *a, **k: (json.dumps(answer), "gemma4:12b"))
    d = authoring.draft(req, provider="ollama")
    assert d["llm"]["provider"] == "ollama" and d["llm"]["fallback_reason"] is None, d["llm"]
    assert d["title"] == "Power injector prohibition warning" and d["text"]["en"] == "Do not use with power injectors."
    rec = [x for x in ledger.read(tmp_path / "ledger.jsonl") if x["event"] == "phrase_drafted"][-1]
    assert rec["actor"]["id"] == "Author agent (ollama)"          # the stored actor id is unchanged (display maps it)
