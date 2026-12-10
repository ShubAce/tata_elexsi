"""llm.run_json times the model call on its own and stores it in the result: ``call_s`` is the call whose answer was
accepted, ``attempt_s`` a call whose answer was not used (it failed, or the checks rejected it), ``latency_s`` the whole
task. Schema validation, the task's rule checks and the rules fallback are never model time. The times travel in
:meth:`LLMCall.provenance`, so every engine writer stores them (drafts file, ledger).

Fake providers only (conftest seals llm.py: no request leaves it). Times are checked by what they include and leave
out (sleeps of a few tenths of a second), never by a tight upper bound, so a busy machine cannot fail them."""
import json
import time

from labeltwin import authoring, ledger, llm
from labeltwin import config as C

SCHEMA = {"type": "object", "required": ["x"], "properties": {"x": {"type": "integer"}}, "additionalProperties": False}


def _ollama(monkeypatch, answer, delay: float) -> None:
    """A local model that answers ``answer`` after ``delay`` s, through the real _call_ollama (only HTTP is faked)."""
    monkeypatch.setattr(llm, "ollama_tags", lambda timeout=3.0, url=None: ["gemma4:12b"])

    def http(url, payload, timeout, headers=None):
        assert url.endswith("/api/chat"), url
        time.sleep(delay)
        return {"message": {"content": json.dumps(answer)}, "model": "gemma4:12b"}
    monkeypatch.setattr(llm, "_http_json", http)


def _checks(errors: list[str], delay: float):
    def check(data):
        time.sleep(delay)
        return list(errors)
    return check


def test_accepted_answer_stores_the_model_call(monkeypatch):
    _ollama(monkeypatch, {"x": 5}, 0.3)
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, check_fn=_checks([], 0.4), provider="ollama")
    assert r.provider == "ollama" and r.data == {"x": 5} and r.fallback_reason is None
    assert r.call_s >= 0.29 and r.attempt_s is None                 # the model call ...
    assert r.latency_s - r.call_s >= 0.38                            # ... without the 0.4 s of rule checks after it
    prov = r.provenance()
    assert prov["call_s"] == r.call_s and prov["attempt_s"] is None and prov["latency_s"] == r.latency_s
    assert "data" not in prov and json.loads(json.dumps(prov)) == prov   # plain JSON for the ledger


def test_rejected_answer_is_the_attempt_and_the_rules_answer(monkeypatch):
    _ollama(monkeypatch, {"x": 99}, 0.3)
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, check_fn=_checks(["99 is invented"], 0.2),
                     provider="ollama")
    assert r.provider == "rules" and r.data == {"x": 1} and "rule checks rejected" in r.fallback_reason
    assert r.call_s is None                                          # no model call is behind the rules' answer
    assert r.attempt_s >= 0.29 and r.latency_s - r.attempt_s >= 0.38   # checks of both answers: not the attempt
    _ollama(monkeypatch, "not an object", 0.25)                      # the schema rejects the answer: an attempt too
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="ollama")
    assert r.provider == "rules" and "schema validation failed" in r.fallback_reason
    assert r.call_s is None and r.attempt_s >= 0.24


def test_failed_call_is_the_attempt(monkeypatch):
    """A model call that fails (here: no answer in time) still took its time - the 'LLM attempt N s' pill."""
    monkeypatch.setattr(llm, "ollama_tags", lambda timeout=3.0, url=None: ["gemma4:12b"])

    def no_answer(url, payload, timeout, headers=None):
        time.sleep(0.25)
        raise TimeoutError("timed out")
    monkeypatch.setattr(llm, "_http_json", no_answer)
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="ollama")
    assert r.provider == "rules" and "timed out" in r.fallback_reason
    assert r.call_s is None and r.attempt_s >= 0.24


def test_no_model_call_no_model_time(monkeypatch):
    monkeypatch.setattr(llm, "ollama_tags", lambda timeout=3.0, url=None: None)          # Ollama is not running
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="ollama")
    assert r.provider == "rules" and "not reachable" in r.fallback_reason
    assert r.call_s is None and r.attempt_s is None
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="rules")
    assert r.provider == "rules" and r.fallback_reason is None and r.call_s is None and r.attempt_s is None
    monkeypatch.setenv("LABELTWIN_GEMINI", "off")                                         # Gemini is never called
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="gemini")
    assert r.provider == "rules" and "switched off" in r.fallback_reason
    assert r.call_s is None and 0 <= r.attempt_s < 1.0        # refused at once, before any request (no network)


def test_stored_provenance_carries_the_model_call(tmp_path, monkeypatch):
    """An engine writer (the GenAI draft) stores the model-call time with its provenance: in the drafts file and in
    the ledger record, the same value as the result's - nothing is measured or kept by the API process."""
    monkeypatch.setattr(C, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(C, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(authoring, "OUT_DIR", tmp_path / "authoring")
    req = "Add a warning not to use the catheter with power injectors."
    _ollama(monkeypatch, {**authoring.rules_draft(req), "rationale": "fake local model (test)"}, 0.3)
    d = authoring.draft(req, provider="ollama")
    assert d["llm"]["provider"] == "ollama" and d["llm"]["fallback_reason"] is None, d["llm"]
    assert d["llm"]["call_s"] >= 0.29 and d["llm"]["attempt_s"] is None
    assert d["llm"]["latency_s"] >= d["llm"]["call_s"]
    rec = [x for x in ledger.read(tmp_path / "ledger.jsonl") if x["event"] == "phrase_drafted"][-1]
    assert rec["payload"]["llm"]["call_s"] == d["llm"]["call_s"] and rec["payload"]["llm"]["model"] == "gemma4:12b"
    stored = authoring._drafts()["phrases"][d["phrase_id"]]
    assert stored["llm"]["call_s"] == d["llm"]["call_s"]
