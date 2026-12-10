"""LLM abstraction (schema + rules + fallback), Translation QA, Prompt-to-Label, Reg-Watch."""
import os

from labeltwin import config as C
from labeltwin import llm, prompt, regwatch, translate_qa

SCHEMA = {"type": "object", "required": ["x"], "properties": {"x": {"type": "integer"}}, "additionalProperties": False}


def test_schema_validation():
    assert llm.validate({"x": 1}, SCHEMA) == []
    assert llm.validate({"x": "1"}, SCHEMA) and llm.validate({"y": 1}, SCHEMA)


def test_dead_ollama_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(llm, "OLLAMA_URL", "http://127.0.0.1:9")
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 7}, provider="ollama", timeout=2)
    assert r.provider == "rules" and r.data == {"x": 7} and "not reachable" in r.fallback_reason


def test_gemini_never_called_without_key(monkeypatch):
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "LABELTWIN_GEMINI"):
        monkeypatch.delenv(name, raising=False)
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="gemini")
    assert r.provider == "rules" and "GEMINI_API_KEY" in r.fallback_reason
    monkeypatch.setenv("GEMINI_API_KEY", "TEST-KEY-not-a-real-key")       # a key, but Gemini switched off
    monkeypatch.setenv("LABELTWIN_GEMINI", "off")
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="gemini")
    assert r.provider == "rules" and r.fallback_reason == "Gemini auth: Gemini switched off (LABELTWIN_GEMINI=off) — Gemini is never called"
    assert llm.default_provider() == "rules" and not llm.gemini_usable()


def test_llm_output_rejected_by_rules_or_schema(monkeypatch):
    monkeypatch.setattr(llm, "ollama_tags", lambda timeout=3.0, url=None: ["gemma4:12b"])
    monkeypatch.setattr(llm, "_call_ollama", lambda *a, **k: ('{"x": 99}', "gemma4:12b"))
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, check_fn=lambda d: ["99 is invented"], provider="ollama")
    assert r.provider == "rules" and r.data == {"x": 1} and "rule checks rejected" in r.fallback_reason
    monkeypatch.setattr(llm, "_call_ollama", lambda *a, **k: ('{"x": "nine"}', "gemma4:12b"))
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="ollama")
    assert r.provider == "rules" and "schema validation failed" in r.fallback_reason
    monkeypatch.setattr(llm, "_call_ollama", lambda *a, **k: ('{"x": 5}', "gemma4:12b"))
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="ollama")
    assert r.provider == "ollama" and r.data == {"x": 5} and r.used_llm


def test_translation_qa_finds_exactly_the_seeded_issues():
    r = translate_qa.run_file(C.DATA / "demo_translations" / "TJ-2026-031_returned.yaml")
    got = sorted((f["phrase_id"], f["lang"], f["check"]) for f in r["findings"])
    assert got == sorted([("PH-WARN-RBP", "de", "termbase"), ("PH-WARN-RBP", "it", "missing"),
                          ("PH-WARN-RBP", "es", "untranslated"), ("PH-PRESSURE-LINE", "de", "placeholder"),
                          ("PH-PRESSURE-LINE", "fr", "placeholder"), ("PH-PRESSURE-LINE", "fr", "number_format"),
                          ("PH-PRESSURE-LINE", "fr", "number_format"), ("PH-DEV-DESC", "es", "termbase"),
                          ("PH-SYM-5.2.8", "ja", "overflow"), ("PH-SYM-5.1.4", "ja", "termbase")])
    assert r["verdict"].startswith("BLOCKED")
    ok = translate_qa.run_file(C.DATA / "demo_translations" / "TJ-2026-031_corrected.yaml")
    assert ok["verdict"] == "PASS" and ok["findings"] == []


def test_prompt_requires_an_approved_matching_change_order():
    d = lambda t: prompt.decide(prompt.rules_parse(t))  # noqa: E731
    r = d("Extend the shelf life to 60 months")
    assert not r["accepted"] and "validated design data" in r["reason"] and "CO-0002" in r["reason"]
    assert "does not match" in d("Implement approved change CO-0002: extend shelf life from 36 to 72 months")["reason"]
    assert "IN REVIEW" in d("Implement change CO-0004: boxes per shipper from 10 to 12")["reason"]
    assert "not in the QMS" in d("Implement approved change CO-0009: extend shelf life from 36 to 60 months")["reason"]
    ok = d("Implement approved change CO-0002: extend shelf life from 36 to 60 months")
    assert ok["accepted"] and ok["change_request"]["change_id"] == "C2"


def test_prompt_rules_reject_invented_values():
    text = "Implement approved change CO-0002: extend shelf life from 36 to 60 months"
    good = prompt.rules_parse(text)
    assert prompt.parse_checks(good, text) == []
    bad = dict(good, change_order="CO-0007", to_value=72.0)
    errs = prompt.parse_checks(bad, text)
    assert any("CO-0007" in e for e in errs) and any("72" in e for e in errs)


def test_regwatch_rules_deltas_and_grounding():
    kinds = {n["id"]: regwatch.rules_delta(n)["change_type"] for n in regwatch.list_notices()}
    assert kinds == {"RW-001": "symbol_version_change", "RW-002": "no_label_impact", "RW-003": "process_requirement",
                     "RW-004": "rule_change"}
    n = regwatch.get_notice("RW-001")
    d = regwatch.rules_delta(n)
    assert d["glyph_change"] == {"from": "EC REP", "to": "EU REP"} and d["transition_end"] == "2031-06-16"
    assert regwatch.check_delta(d, n) == []
    assert regwatch.resolve_target(d)["to_pack"] == "ISO15223-1:2021+A1:2025"
    bad = dict(d, label_content_impact=False, glyph_change={"from": "EC REP", "to": "XX REP (Generic)"})
    errs = regwatch.check_delta(bad, n)
    assert any("ungrounded" in e for e in errs) and any("label-content impact" in e for e in errs)


def test_tests_do_not_use_an_llm():
    assert os.environ.get("LABELTWIN_LLM") == "rules" and llm.default_provider() == "rules"
