"""Prompt-to-Label routes: decisions against the QMS register (accepted and every kind of refusal), change C2
end to end (implement job -> result -> RA/QA release), GenAI phrase drafting with approvals and previews.

The sandbox uses the deterministic rules provider (LABELTWIN_LLM=rules): no LLM is called."""
from __future__ import annotations

import pytest

EX = {
    "no_co": "Extend the shelf life of the PTCA balloon catheter to 60 months",
    "ok": "Implement approved change CO-0002: extend shelf life from 36 to 60 months",
    "wrong": "Implement approved change CO-0002: extend shelf life from 36 to 72 months",
    "review": "Implement CO-0004: change the shipper quantity from 10 to 12 boxes",
    "narrow": "Implement approved change CO-0002: extend shelf life from 36 to 60 months for MTC-PB-3015 only",
    "unknown": "Implement CO-0009: extend shelf life from 36 to 60 months",
    "unsupported": "Make the logo bigger",
}


@pytest.fixture(scope="module", autouse=True)
def _restore_baseline(client, wait):
    """These tests implement and release C2 in the session sandbox: rebuild the baseline afterwards so other test
    modules (e.g. test_system: C1-C3 open) see the demo state they expect."""
    yield
    job = client.post("/api/system/reset")
    if job.status_code == 200:
        wait(client, job.json())


def interpret(client, wait, text: str, provider: str = "rules") -> dict:
    job = client.post("/api/prompt/interpret", json={"text": text, "provider": provider})
    assert job.status_code == 200, job.text
    done = wait(client, job.json())
    assert done["status"] == "done", done
    return done


def gate(decision: dict) -> list[tuple[str, str]]:
    return [(s["key"], s["status"]) for s in decision["gate"]]


def test_overview_shape(client):
    r = client.get("/api/prompt/overview")
    assert r.status_code == 200
    o = r.json()
    assert len(o["examples"]) == 5 and all(e["text"] and e["label"] for e in o["examples"])
    reg = {c["id"]: c for c in o["register"]}
    assert reg["CO-0002"]["status"] == "APPROVED" and reg["CO-0002"]["tone"] == "pass"
    assert reg["CO-0004"]["status"] == "IN REVIEW" and reg["CO-0002"]["change_id"] == "C2"
    assert "shelf_life_months" in reg["CO-0002"]["scope_text"]
    assert o["total_variants"] == 45
    assert o["c2"]["change_order"]["id"] == "CO-0002" and o["c2"]["change_order"]["effective_from"] == "2026-12-01"
    assert o["c2"]["status"] in ("locked", "ready", "implemented", "released")


def test_refused_without_change_order_job(client, wait):
    done = interpret(client, wait, EX["no_co"])
    assert done["kind"] == "prompt-interpret"
    assert any(r["event"] == "rejected" for r in done["records"])        # every refusal is written to the ledger
    d = done["result"]
    assert d["accepted"] is False and d["refusal"] == "no_change_order"
    assert d["headline"] == "No change order referenced"
    assert gate(d) == [("intent", "pass"), ("co_ref", "fail"), ("register", "skip"), ("approved", "skip"),
                       ("scope", "skip")]
    assert d["suggestion"] == EX["ok"]                                    # the engine's own suggested wording
    keys = {s["key"]: d["prompt"][s["start"]:s["end"]] for s in d["spans"]}
    assert keys == {"field": "shelf life", "to_value": "60"}
    assert d["provenance"]["provider"] == "rules" and d["provenance"]["pills"]
    assert d["impact"] is None and d["change_request"] is None
    assert d["scope_check"] is None                                       # no change order to compare against
    # stored and listed in the decision log, raw record readable
    o = client.get("/api/prompt/overview").json()
    assert o["decisions"][0]["id"] == d["id"]
    assert o["stops"]["co_ref"] >= 1 and sum(o["stops"].values()) == o["decision_count"]
    raw = client.get(f"/api/prompt/decisions/{d['id']}").json()
    assert raw["prompt"] == EX["no_co"] and raw["refusal"] == "no_change_order"


@pytest.mark.parametrize("key,refusal,failed,headline", [
    ("wrong", "scope_mismatch", "scope", "Outside the scope approved in CO-0002"),
    ("narrow", "scope_mismatch", "scope", "Outside the scope approved in CO-0002"),
    ("review", "co_not_approved", "approved", "CO-0004 is IN REVIEW, not APPROVED"),
    ("unknown", "unknown_co", "register", "CO-0009 is not in the QMS register"),
    ("unsupported", None, "intent", "Not understood as a supported label change"),
])
def test_refusals_stop_at_the_right_gate(client, wait, key, refusal, failed, headline):
    d = interpret(client, wait, EX[key])["result"]
    assert d["accepted"] is False and d["refusal"] == refusal and d["headline"] == headline
    st = dict(gate(d))
    assert st[failed] == "fail"
    order = [k for k, _ in gate(d)]
    assert all(st[k] == "pass" for k in order[:order.index(failed)])
    assert all(st[k] == "skip" for k in order[order.index(failed) + 1:])
    fail_step = next(s for s in d["gate"] if s["status"] == "fail")
    assert fail_step["detail"]
    sc = d["scope_check"]
    if key == "wrong":
        assert "72" in fail_step["detail"] and "60" in fail_step["detail"]
        rows = {r["key"]: r for r in sc["rows"]}
        assert sc["reached"] is True and sc["change_order"] == "CO-0002"
        assert rows["to"]["status"] == "mismatch" and rows["to"]["request"] == "72 months"
        assert rows["to"]["approved"] == "60 months" and rows["from"]["status"] == "match"
        assert d["suggestion"] == EX["ok"]                                # the wording that matches the approval
    if key == "narrow":
        assert "MTC-PB-3015" in fail_step["detail"]
        assert any(s["key"] == "skus" for s in d["spans"])
        rows = {r["key"]: r for r in sc["rows"]}
        assert rows["skus"]["status"] == "mismatch" and rows["skus"]["approved"] == "all SKUs"
        assert [r["key"] for r in sc["rows"] if r["status"] == "mismatch"] == ["skus"]
    if key == "review":
        assert sc["change_order"] == "CO-0004" and sc["reached"] is False and d["suggestion"] is None
    if key in ("unknown", "unsupported"):
        assert sc is None


def test_validation_errors(client):
    assert client.post("/api/prompt/interpret", json={"text": "   "}).status_code == 422
    assert client.post("/api/prompt/interpret", json={"text": "x" * 700}).status_code == 422
    assert client.get("/api/prompt/decisions/prompt_19990101-000000-000").status_code == 404
    assert client.get("/api/prompt/decisions/..%2Fstate%2Fchanges").status_code == 404
    assert client.post("/api/prompt/implement", json={"decision_id": "nope"}).status_code == 404
    assert client.post("/api/prompt/draft", json={"request": ""}).status_code == 422


def test_unknown_provider_falls_back_to_default(client, wait):
    d = interpret(client, wait, EX["review"], provider="no-such-model")["result"]
    assert d["provenance"]["provider"] == "rules"


def test_c2_end_to_end(client, wait):
    """Accepted request -> implement C2 (child-process job) -> result with proofs -> RA + QA release."""
    refused = interpret(client, wait, EX["wrong"])["result"]
    r = client.post("/api/prompt/implement", json={"decision_id": refused["id"]})
    assert r.status_code == 409 and r.json()["detail"]["refused"] is True     # only an accepted request

    d = interpret(client, wait, EX["ok"])["result"]
    assert d["accepted"] is True and d["refusal"] is None
    assert all(s == "pass" for _, s in gate(d))
    assert d["change_request"]["change_id"] == "C2" and d["change_order"] == "CO-0002"
    imp = d["impact"]
    assert imp["variant_count"] == 45 and imp["total_variants"] == 45
    assert imp["by_market"] == {"EU": 15, "JP": 15, "US": 15}
    assert imp["artwork_change"] is False and imp["variable_data_only"] is True and imp["udi_di_change"] is False
    spans = {s["key"]: d["prompt"][s["start"]:s["end"]] for s in d["spans"]}
    assert spans == {"change_order": "CO-0002", "field": "shelf life", "from_value": "36", "to_value": "60"}
    sc = d["scope_check"]                                                  # every engine check locks green
    assert sc["reached"] is True and sc["status"] == "APPROVED"
    assert [r["key"] for r in sc["rows"]] == ["kind", "field", "from", "to", "skus", "market"]
    assert all(r["status"] == "match" for r in sc["rows"])

    o = client.get("/api/prompt/overview").json()
    assert o["c2"]["status"] == "ready" and o["c2"]["candidate"] == d["id"]

    job = client.post("/api/prompt/implement", json={"decision_id": d["id"]})
    assert job.status_code == 200, job.text
    assert job.json()["status"] == "running"
    assert client.post("/api/prompt/interpret", json={"text": EX["ok"]}).status_code == 409   # one writer at a time
    done = wait(client, job.json())
    assert done["status"] == "done", done
    assert done["result"]["ok"] is True and "No template/artwork change" in done["result"]["outcome"]
    events = {r["event"] for r in done["records"]}
    assert {"change_proposed", "impact_assessed", "verify", "change_implemented"} <= events
    assert any(p["event"] == "verify" for p in done["progress"])

    o = client.get("/api/prompt/overview").json()
    c2 = o["c2"]
    assert c2["status"] == "implemented" and c2["implemented_by"] == d["id"]
    res = c2["result"]
    st = res["stats"]
    assert st["artwork_versions_created"] == 0 and st["proofs"] == 45
    assert st["verdicts_after"] == {"PASS": 45} and st["stale_36_month_proofs_blocked"] == 45
    assert len(res["rows"]) == 45 and res["lcr"]["record_id"] == "LCR-C2"
    row = next(x for x in res["rows"] if x["variant_id"] == "MTC-PB-3015_US_BOX")
    assert row["expiry_before"] < row["expiry_after"] and row["stale_proof_verdict"] == "FAIL"
    assert row["changes"] and row["before_url"] and row["after_url"]
    img = client.get(row["after_url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    dec = next(x for x in o["decisions"] if x["id"] == d["id"])
    assert dec["implemented"]["record_id"] == "LCR-C2"

    again = client.post("/api/prompt/implement", json={"decision_id": d["id"]})
    assert again.status_code == 409 and "already implemented" in again.json()["detail"]["message"]

    rel = client.post("/api/prompt/release")
    assert rel.status_code == 200, rel.text
    assert rel.json()["status"].startswith("approved")
    assert {s["role"] for s in rel.json()["signatures"]} == {"Regulatory Affairs", "Quality Assurance"}
    c2 = client.get("/api/prompt/overview").json()["c2"]
    assert c2["status"] == "released" and c2["released"]["hash"] and len(c2["signatures"]) == 2
    again = client.post("/api/prompt/release")                                 # already released
    assert again.status_code == 409 and "already approved" in again.json()["detail"]["message"]


def test_genai_draft_approvals_and_previews(client, wait):
    job = client.post("/api/prompt/draft", json={"request": "Add a warning not to use the catheter with power injectors.",
                                                 "provider": "rules"})
    assert job.status_code == 200, job.text
    done = wait(client, job.json())
    assert done["status"] == "done", done
    dr = done["result"]
    pid = dr["phrase_id"]
    assert pid.startswith("PH-WARN-POWER-INJECTORS")
    assert [x["lang"] for x in dr["languages"]] == ["en", "de", "fr", "it", "es", "ja"]
    assert all(not x["approved"] and x["status"].startswith("pending") for x in dr["languages"])
    assert dr["languages"][0]["text"] == "Do not use with power injectors."
    assert dr["provenance"]["provider"] == "rules" and dr["drafted_at"]
    assert any(r["event"] == "phrase_drafted" for r in done["records"])
    listed = client.get("/api/prompt/drafts").json()
    assert listed["drafts"][0]["phrase_id"] == pid and len(listed["previews"]) == 3

    def preview(vid: str) -> dict:
        j = client.post(f"/api/prompt/drafts/{pid}/preview", json={"variant": vid})
        assert j.status_code == 200, j.text
        v = wait(client, j.json())
        assert v["status"] == "done", v
        return v["result"]

    p = preview("MTC-PB-3015_US_BOX")                         # nothing prints before approval
    assert p["compiled"] is False and p["blocked_by"] == "approval"
    assert "only approved phrases can be compiled" in p["reason"]

    r = client.post(f"/api/prompt/drafts/{pid}/approve", json={"lang": "de"})
    assert r.status_code == 409 and "RA-approved" in r.json()["detail"]["message"]
    r = client.post(f"/api/prompt/drafts/{pid}/approve", json={"lang": "en"})
    assert r.status_code == 200 and r.json()["source_approved"] is True
    assert r.json()["languages"][0]["sha256"]
    assert client.post(f"/api/prompt/drafts/{pid}/approve", json={"lang": "en"}).status_code == 409
    for lg in ("de", "fr", "it", "es", "ja"):
        r = client.post(f"/api/prompt/drafts/{pid}/approve", json={"lang": lg})
        assert r.status_code == 200, r.text
    v = r.json()
    assert v["fully_approved"] is True and len(v["signatures"]) == 6
    assert client.post(f"/api/prompt/drafts/{pid}/approve", json={"lang": "xx"}).status_code == 422
    assert client.post("/api/prompt/drafts/PH-NOPE/approve", json={"lang": "en"}).status_code == 404

    p = preview("MTC-PB-3015_US_BOX")
    assert p["compiled"] is True and p["verdict"] == "PASS" and p["png_url"]
    assert client.get(p["png_url"]).status_code == 200
    p = preview("MTC-PB-3015_EU_BOX")                          # text never overflows: the layout engine refuses
    assert p["compiled"] is False and p["blocked_by"] == "layout"
    assert client.post(f"/api/prompt/drafts/{pid}/preview", json={"variant": "MTC-PB-3015_US_UNIT"}).status_code == 422

    d = next(x for x in client.get("/api/prompt/drafts").json()["drafts"] if x["phrase_id"] == pid)
    pv = {x["variant_id"]: x for x in d["previews"]}
    assert pv["MTC-PB-3015_US_BOX"]["compiled"] is True and pv["MTC-PB-3015_EU_BOX"]["blocked_by"] == "layout"


def test_provenance_pill_is_the_model_call():
    """The time pills name the model call that llm.run_json stores with the result: 'model N s' is the call whose
    answer was used (call_s, the span the model menu reports as the model's last task), 'LLM attempt N s' the call whose
    answer was not (attempt_s: the rules answered, call_s is None). A result stored before these were recorded shows
    its task time (latency_s). Nothing is measured by the API process. The local model reads 'Gemma 4 12B'; the data
    keeps its id."""
    from api import core
    from labeltwin import llm
    base = {"task": "t", "requested": "gemini", "provider": "gemini", "model": "gemini-3.5-flash-lite",
            "latency_s": 1.47, "schema_valid": True, "rule_errors": [], "fallback_reason": None, "raw_excerpt": "{}",
            "attempted_model": "gemini-3.5-flash-lite"}
    texts = lambda p: [x["text"] for x in p["pills"]]  # noqa: E731
    p = core.provenance(base)                                                  # stored before call_s was recorded
    assert "model 1.47 s" in texts(p) and p["call_s"] is None
    p = core.provenance({**base, "call_s": 1.32, "attempt_s": None})
    assert "model 1.32 s" in texts(p) and p["latency_s"] == 1.47 and p["call_s"] == 1.32
    fb = {**base, "provider": "rules", "model": "deterministic rules", "latency_s": 30.2,
          "fallback_reason": "Gemini timeout: no answer within 30 s"}
    p = core.provenance({**fb, "call_s": None, "attempt_s": 30.01})          # the rules answered after the attempt
    assert texts(p)[:3] == ["LLM: deterministic rules (fallback)",
                            "Gemini 3.5 Flash-Lite (cloud) not used: no answer within 30 s", "LLM attempt 30.01 s"]
    assert p["call_s"] is None and p["attempt_s"] == 30.01 and not any(t.startswith("model ") for t in texts(p))
    assert "LLM attempt 30.2 s" in texts(core.provenance(fb))                # stored before attempt_s was recorded
    # should a task ever fall back to a second model: the attempt keeps its own time, the model pill the answer's
    two = core.provenance({**fb, "provider": "ollama", "model": "gemma4:12b", "latency_s": 42.7, "call_s": 12.4,
                           "attempt_s": 30.01})
    assert texts(two)[:4] == ["LLM: Gemma 4 12B · local Ollama",
                              "Gemini 3.5 Flash-Lite (cloud) not used: no answer within 30 s", "LLM attempt 30.01 s",
                              "model 12.4 s"]
    local = core.provenance({**base, "requested": "ollama", "provider": "ollama", "model": "gemma4:12b",
                             "attempted_model": "gemma4:12b", "latency_s": 10.3, "call_s": 9.8})
    assert texts(local)[:2] == ["LLM: Gemma 4 12B · local Ollama", "model 9.8 s"] and local["model"] == "gemma4:12b"
    assert local["who"] == "Gemma 4 12B · local Ollama"
    assert {p["id"]: p["label"] for p in core.providers()}["ollama"] == "Gemma 4 12B (local)"   # the Studio's menus
    assert not hasattr(core, "install_call_timer")                           # the API's interim timer is gone ...
    assert not any(hasattr(getattr(llm, f), "__wrapped__") for f in ("run_json", "_call_gemini", "_call_ollama"))


def test_draft_pill_times_the_model_call_not_the_checks(client, wait, monkeypatch):
    """GenAI draft with a (fake) local model that answers in 0.4 s and draft rule checks that take 0.5 s: the pill shows
    the model call only, the draft's total stays separate. The engine stores that time with the draft's provenance
    (call_s in the drafts file and in the ledger record): the API only reads it. The pill names the model as the
    Studio does ('Gemma 4 12B · local Ollama'), the data keeps 'gemma4:12b'. The model's Title Case title is stored
    in sentence case, and the ledger's actor reads 'Author agent · Gemma 4 12B (local)' (the stored actor id is
    unchanged)."""
    import json
    import time

    from labeltwin import authoring, llm
    req = "Add a warning not to use the catheter with power injectors."
    answer = {"title": "Power Injector Prohibition Warning", "hazard": "use with power injectors outside the rating",
              "en": "Never use with power injectors.", "translations": authoring.rules_draft(req)["translations"],
              "rationale": "fake local model (test)"}

    def ollama(url, payload, timeout, headers=None):
        assert url.endswith("/api/chat"), url
        time.sleep(0.4)
        return {"message": {"content": json.dumps(answer)}, "model": "gemma4:12b"}
    real_checks = authoring.draft_checks

    def slow_checks(*a, **k):
        time.sleep(0.5)
        return real_checks(*a, **k)
    monkeypatch.setattr(llm, "ollama_tags", lambda timeout=3.0, url=None: ["gemma4:12b"])
    monkeypatch.setattr(llm, "_http_json", ollama)
    monkeypatch.setattr(authoring, "draft_checks", slow_checks)
    job = client.post("/api/prompt/draft", json={"request": req, "provider": "ollama"})
    assert job.status_code == 200, job.text
    done = wait(client, job.json())
    assert done["status"] == "done", done
    dr = done["result"]
    prov = dr["provenance"]
    assert prov["provider"] == "ollama" and prov["fallback_reason"] is None, prov
    assert prov["call_s"] >= 0.4 and prov["latency_s"] >= prov["call_s"] + 0.45        # the checks are not model time
    assert prov["attempt_s"] is None and prov["model"] == "gemma4:12b"
    texts = [p["text"] for p in prov["pills"]]
    assert texts[:2] == ["LLM: Gemma 4 12B · local Ollama", f"model {prov['call_s']} s"]
    assert f"model {prov['latency_s']} s" not in texts
    assert dr["machine_s"] >= prov["latency_s"]                                          # the draft's own total
    assert dr["title"] == "Power injector prohibition warning"
    assert next(r for r in done["records"] if r["event"] == "phrase_drafted")["actor"] == \
        "Author agent · Gemma 4 12B (local)"
    blocks = client.get("/api/audit-trail/records").json()["records"]
    b = next(x for x in reversed(blocks) if x["event"] == "phrase_drafted" and x["subject"] == dr["phrase_id"])
    assert b["actor"] == "Author agent · Gemma 4 12B (local)" and b["actor_short"] == "Author agent"
    stored = client.get(f"/api/audit-trail/records/{b['seq']}").json()["record"]
    assert stored["actor"]["id"] == "Author agent (ollama)"
    assert stored["payload"]["llm"]["call_s"] == prov["call_s"]                         # stored by the engine ...
    assert stored["payload"]["llm"]["model"] == "gemma4:12b"                             # ... with the model id
    again = next(x for x in client.get("/api/prompt/drafts").json()["drafts"] if x["phrase_id"] == dr["phrase_id"])
    assert again["provenance"]["call_s"] == prov["call_s"]                               # the stored draft, read back
