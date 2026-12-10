"""System routes: sidebar state, file serving guard, demo reset as a background job."""


def test_state(client):
    s = client.get("/api/system/state").json()
    assert s["eu_label"].startswith("2021") and s["eu_label_pending"] is None      # released pack; nothing pending
    assert [c["status"] for c in s["changes"]] == ["open", "open", "open"]
    assert s["ledger"]["ok"] is True and s["ledger"]["count"] > 0
    assert {p["id"] for p in s["providers"]} >= {"ollama", "rules"}


def test_files_guard(client):
    assert client.get("/files/proj/labeltwin/config.py").status_code == 404
    assert client.get("/files/out/../labeltwin/config.py").status_code == 404


def test_reset_job(client, wait):
    job = client.post("/api/system/reset").json()
    assert job["status"] == "running"
    assert client.post("/api/system/reset").status_code == 409          # one writer at a time
    done = wait(client, job)
    assert done["status"] == "done", done
    assert done["result"]["compiled"] == 45


def test_reset_waits_for_the_cache_warm_up_and_stops_it(client, monkeypatch):
    """A demo reset deletes out/labels, out/graph, ...; on Windows a file another process holds open cannot be deleted.
    So the reset waits for the warm-up step in flight, no warm-up step starts while the reset starts or runs, and an
    interrupted warm-up pass does not count as warm (the API warms again after the job)."""
    import threading

    import pytest

    from api import core, jobs, main
    order, in_step, release = [], threading.Event(), threading.Event()

    def step_in_flight():
        with core.warm_step():
            in_step.set()
            release.wait(5)
            order.append("warm-up step ended")

    def fake_start_cli(job_name, arg=None, label=None, timeout=600.0):
        order.append(f"{job_name} job started")
        with pytest.raises(core.WarmupStopped):          # no new warm-up step while the job starts
            with core.warm_step():
                pass
        return {"id": "job-test", "status": "running"}
    monkeypatch.setattr(jobs, "start_cli", fake_start_cli)
    t = threading.Thread(target=step_in_flight)
    t.start()
    assert in_step.wait(5)
    threading.Timer(0.3, release.set).start()
    r = client.post("/api/system/reset")
    t.join(5)
    assert r.status_code == 200, r.text
    assert order == ["warm-up step ended", "reset job started"]

    class Running:                                       # an engine job is running: every warm-up step is refused
        status = "running"

        def view(self):
            return {"id": "job-test", "status": "running"}
    monkeypatch.setitem(jobs._BUSY, "job", Running())
    assert core.engine_job_running()
    before = dict(main._WARM)
    with pytest.raises(core.WarmupStopped):
        main._warm_once(all_pages=False)
    assert main._WARM == before


def test_llm_choice_without_gemini(client):
    """Gemini is off in the test suite (LABELTWIN_GEMINI=off): it is not offered and cannot be chosen."""
    s = client.get("/api/system/state").json()
    assert s["gemini"]["configured"] is False and "gemini" not in {p["id"] for p in s["providers"]}
    assert client.post("/api/system/llm", json={"gemini_model": "gemini-3.5-flash-lite"}).status_code == 409
    assert client.post("/api/system/llm", json={"provider": "gemini"}).status_code == 400
    assert client.post("/api/system/llm", json={"provider": "nope"}).status_code == 400
    r = client.post("/api/system/llm", json={"provider": "rules"})
    assert r.status_code == 200 and r.json()["default_provider"] == "rules"
    assert client.post("/api/system/llm/probe").status_code == 409


def test_llm_choice_before_first_model_check(client, monkeypatch, tmp_path):
    """A key is configured but its models were not checked yet: catalog models can be chosen, unknown ones cannot.
    No network: choosing only reads and writes the settings file (the key is fake)."""
    from labeltwin import llm
    monkeypatch.delenv("LABELTWIN_GEMINI", raising=False)
    monkeypatch.delenv("LABELTWIN_LLM", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "TEST-KEY-not-a-real-key")
    monkeypatch.setattr(llm, "_ENV_FILES", ())
    monkeypatch.setattr(llm, "GEMINI_PROBE_PATH", tmp_path / "gemini_probe.json")
    monkeypatch.setattr(llm, "SETTINGS_PATH", tmp_path / "settings.json")
    s = client.get("/api/system/state").json()
    assert s["gemini"]["configured"] and s["gemini"]["models"] == [] and s["default_provider"] == "gemini"
    r = client.post("/api/system/llm", json={"provider": "gemini", "gemini_model": "gemini-3.6-flash"})
    assert r.status_code == 200 and r.json()["gemini"]["model"] == "gemini-3.6-flash"
    assert client.post("/api/system/llm", json={"gemini_model": "gemini-0-nope"}).status_code == 400
    assert "TEST-KEY" not in client.get("/api/system/state").text


# ----------------------------------------------------------------------------- Gemini model check over the API
FAKE_GOOGLE_KEY = "AIzaSyFAKE-test-key-000000000000000000"     # Google's key format, but not a key


def _fake_gemini(monkeypatch, tmp_path, list_answer, reset_lock=True):
    """A configured (fake) key, LLM files in tmp_path, and a fake Google whose model list gives ``list_answer``
    (an exception is raised); model requests answer the check task correctly. No network. ``reset_lock=False`` keeps
    the one-minute re-check wait the previous check set (to test it)."""
    import io
    import json
    import urllib.error

    from api.routes import system
    from labeltwin import llm
    for name in ("LABELTWIN_GEMINI", "LABELTWIN_LLM", "GEMINI_MODEL", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GOOGLE_KEY)
    monkeypatch.setattr(llm, "GEMINI_PROBE_PATH", tmp_path / "gemini_probe.json")
    monkeypatch.setattr(llm, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(llm, "PROBE_PATH", tmp_path / "probe.json")
    if reset_lock:
        monkeypatch.setitem(system._PROBE, "t", 0.0)
    good = {"candidates": [{"content": {"parts": [{"text": json.dumps(
        {"change_order": "CO-0002", "field": "shelf_life", "from_value": 36, "to_value": 60, "unit": "months"})}]},
        "finishReason": "STOP"}], "modelVersion": "gemini-3.5-flash-lite"}

    def fake(url, payload, timeout, headers=None):
        assert url.startswith("https://generativelanguage.googleapis.com/") and headers == {"x-goog-api-key": FAKE_GOOGLE_KEY}
        if "/models?pageSize" in url:
            if isinstance(list_answer, BaseException):
                raise list_answer
            return list_answer
        return good
    monkeypatch.setattr(llm, "_http_json", fake)

    def suspended():
        body = {"error": {"code": 403, "status": "PERMISSION_DENIED",
                          "message": f"Permission denied: Consumer 'api_key:{FAKE_GOOGLE_KEY}' has been suspended.",
                          "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "CONSUMER_SUSPENDED",
                                       "domain": "googleapis.com", "metadata": {"consumer": f"api_key:{FAKE_GOOGLE_KEY}"}}]}}
        return urllib.error.HTTPError("https://generativelanguage.googleapis.com/v1beta/models", 403, "Forbidden", {},
                                      io.BytesIO(json.dumps(body).encode()))
    return suspended


def test_recheck_never_shows_the_key(client, monkeypatch, tmp_path):
    """E1: Google echoes the key in its 403 CONSUMER_SUSPENDED text: the re-check answer, /state, the probe file and
    the API log line carry "[key]" or a fixed text instead. A check that never reached the models can be repeated."""
    from api import main
    from labeltwin import llm
    suspended = _fake_gemini(monkeypatch, tmp_path, None)
    _fake_gemini(monkeypatch, tmp_path, suspended())
    r = client.post("/api/system/llm/probe")
    assert r.status_code == 200 and FAKE_GOOGLE_KEY not in r.text
    g = r.json()["gemini"]
    assert g["probe_error"].startswith("auth: the API key was rejected (HTTP 403, CONSUMER_SUSPENDED)")
    assert FAKE_GOOGLE_KEY not in client.get("/api/system/state").text
    assert FAKE_GOOGLE_KEY not in llm.GEMINI_PROBE_PATH.read_text(encoding="utf-8")
    _fake_gemini(monkeypatch, tmp_path, suspended(), reset_lock=False)
    assert client.post("/api/system/llm/probe").status_code == 200      # no 60-s wait: no model was asked
    line = main._gemini_probe_job()
    assert line.startswith("[api] Gemini models usable on this key: none (auth:") and FAKE_GOOGLE_KEY not in line

    def boom(**_kw):
        raise RuntimeError(f"unexpected answer for key={FAKE_GOOGLE_KEY}")
    monkeypatch.setattr(llm, "probe_gemini", boom)
    line = main._gemini_probe_job()
    assert line == "[api] Gemini probe skipped: RuntimeError: unexpected answer for key=[key]"
    r = client.post("/api/system/llm/probe")
    assert r.status_code == 502 and FAKE_GOOGLE_KEY not in r.text and "[key]" in r.text


def test_recheck_survives_a_dropped_connection(client, monkeypatch, tmp_path):
    """E4: the connection drops during the model list: 200 with probe_error "network: ...", not an HTTP 500, and
    the next re-check is allowed at once. A check that reached the models starts the one-minute wait."""
    _fake_gemini(monkeypatch, tmp_path, ConnectionResetError(10054, "An existing connection was forcibly closed"))
    r = client.post("/api/system/llm/probe")
    assert r.status_code == 200, r.text
    assert r.json()["gemini"]["probe_error"] == "network: connection to Google dropped (ConnectionResetError)"
    listed = {"models": [{"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]}]}
    _fake_gemini(monkeypatch, tmp_path, listed, reset_lock=False)
    r = client.post("/api/system/llm/probe")
    assert r.status_code == 200, r.text
    g = r.json()["gemini"]
    assert g["probe_error"] is None and [m["id"] for m in g["models"] if m["ok"]] == ["gemini-3.5-flash-lite"]
    assert client.post("/api/system/llm/probe").status_code == 429


def test_recheck_whose_every_connection_dropped_can_be_repeated(client, monkeypatch, tmp_path):
    """E4: the model list came, then every model's connection dropped: the rows say "network", and the next re-check
    is allowed at once (Google answered nothing, so no quota was used); a check Google answered starts the wait."""
    from labeltwin import llm
    listed = {"models": [{"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]}
                         for m in ("gemini-3.5-flash-lite", "gemini-3.6-flash")]}
    _fake_gemini(monkeypatch, tmp_path, listed)
    google = llm._http_json

    def dropped(url, payload, timeout, headers=None):
        if "/models?pageSize" in url:
            return google(url, payload, timeout, headers)
        raise ConnectionAbortedError(10053, "An established connection was aborted")
    monkeypatch.setattr(llm, "_http_json", dropped)
    r = client.post("/api/system/llm/probe")
    assert r.status_code == 200, r.text
    assert {m["kind"] for m in r.json()["gemini"]["models"]} == {"network"}
    _fake_gemini(monkeypatch, tmp_path, listed, reset_lock=False)      # the connection is back
    r = client.post("/api/system/llm/probe")
    assert r.status_code == 200, r.text
    assert all(m["ok"] for m in r.json()["gemini"]["models"])
    assert client.post("/api/system/llm/probe").status_code == 429


def test_switched_off_gemini_says_so(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "TEST-KEY-not-a-real-key")
    monkeypatch.setenv("LABELTWIN_GEMINI", "off")
    r = client.post("/api/system/llm/probe")
    assert r.status_code == 409 and "LABELTWIN_GEMINI=off" in r.json()["detail"]
    s = client.get("/api/system/state").json()
    assert s["gemini"]["switched_off"] is True and s["gemini"]["configured"] is False
    assert "TEST-KEY" not in client.get("/api/system/state").text


def test_provenance_pills_name_the_model_and_the_reason():
    """E12: the fallback pill names the model that was asked; the latency pill says it is the model's time."""
    from api import core
    base = {"task": "regwatch", "requested": "gemini", "provider": "rules", "model": "deterministic rules",
            "latency_s": 30.09, "schema_valid": True, "rule_errors": []}
    texts = lambda prov: [p["text"] for p in core.provenance(prov)["pills"]]  # noqa: E731
    t = texts({**base, "fallback_reason": "Gemini timeout: no answer within 30 s", "attempted_model": "gemini-3.6-flash"})
    assert t[:3] == ["LLM: deterministic rules (fallback)", "Gemini 3.6 Flash (cloud) not used: no answer within 30 s",
                     "LLM attempt 30.09 s"]
    assert texts({**base, "fallback_reason": "Gemini timeout: no answer within 30 s"})[1] == \
        "Gemini (cloud) not used: no answer within 30 s"                       # a record made before the model was kept
    long_ = ("Gemini server: Google server error (HTTP 503) — This model is currently experiencing high demand. "
             "Spikes in demand are usually temporary. Please try again later.")
    assert texts({**base, "fallback_reason": long_, "attempted_model": "gemini-3.5-flash-lite"})[1] == \
        "Gemini 3.5 Flash-Lite (cloud) not used: Google server error (HTTP 503)"
    rule = "rule checks rejected the LLM output: duplicates existing phrase PH-WARN-POWER-INJECTORS"
    assert texts({**base, "fallback_reason": rule, "attempted_model": "gemini-3.5-flash-lite"})[1] == \
        "Gemini 3.5 Flash-Lite (cloud) not used: rule checks rejected the LLM output"
    assert texts({**base, "requested": "ollama", "attempted_model": "gemma4:12b",
                  "fallback_reason": "Ollama server not reachable at http://127.0.0.1:11434"})[1] == \
        "Gemma 4 12B (local) not used: Ollama server not reachable at http://127.0.0.1:11434"
    ok = texts({**base, "provider": "gemini", "model": "gemini-3.5-flash-lite", "latency_s": 1.78})
    assert ok[:2] == ["LLM: Gemini 3.5 Flash-Lite · Gemini API (cloud)", "model 1.78 s"]
