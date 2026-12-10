"""Gemini provider: key from .env, request shape per model family, error mapping, fallback, no key leaks,
model check vs later language tasks, atomic settings.

Every test fakes the HTTP layer (``llm._http_json``): the suite never calls Google, whatever key web/.env holds
(conftest also seals llm.py: no .env file is read, any unfaked request fails like a dead server, DNS is blocked).
The fake Google errors use Google's real shapes (google.rpc ErrorInfo / QuotaFailure / RetryInfo).
"""
import http.client
import http.server
import io
import json
import threading
import time
import urllib.error

import pytest

from labeltwin import llm, prompt

SCHEMA = {"type": "object", "required": ["x"], "properties": {"x": {"type": "integer"}}, "additionalProperties": False}
KEY = "TEST-KEY-not-a-real-key-0123456789"
FAKE_GOOGLE_KEY = "AIzaSyFAKE-test-key-000000000000000000"     # Google's key format, but not a key
REAL_HTTP_JSON = llm._http_json                               # taken at import, before conftest seals it
REAL_SLEEP = time.sleep                                       # the gemini fixture makes time.sleep a no-op
GOOD = {"change_order": "CO-0002", "field": "shelf_life", "from_value": 36, "to_value": 60, "unit": "months"}


@pytest.fixture()
def gemini(monkeypatch, tmp_path):
    """Gemini switched on with a fake key; probe + settings files in a temp folder; HTTP calls recorded."""
    monkeypatch.delenv("LABELTWIN_GEMINI", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.setattr(llm, "GEMINI_PROBE_PATH", tmp_path / "gemini_probe.json")
    monkeypatch.setattr(llm, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(llm, "_GEMINI_CAPS", {})
    monkeypatch.setattr(llm, "_GEMINI_NO_SCHEMA", set())
    monkeypatch.setattr(llm, "_GEMINI_SEEN", {})
    monkeypatch.setattr(llm, "_GEMINI_KEY_STATE", {})
    monkeypatch.setattr(llm, "_ENV_FILES", ())          # ignore the real .env files
    monkeypatch.setattr(llm, "_FILE_SEEN", {})
    monkeypatch.setattr(llm, "_FILE_ENV", {})
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    calls = []

    def install(*answers):
        queue = list(answers)

        def fake(url, payload, timeout, headers=None):
            calls.append({"url": url, "payload": json.loads(json.dumps(payload)) if payload else None, "headers": headers})
            a = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(a, BaseException):
                raise a
            return a
        monkeypatch.setattr(llm, "_http_json", fake)
        return calls
    return install


def per_model(monkeypatch, answers: dict, listed=None, list_error=None, key=KEY, log=None):
    """Fake Google per model id: a response, an exception, or a list of those (consumed in order, the last repeats)."""
    queues = {m: list(v) if isinstance(v, list) else [v] for m, v in answers.items()}

    def fake(url, payload, timeout, headers=None):
        assert url.startswith("https://generativelanguage.googleapis.com/") and headers == {"x-goog-api-key": key}
        if "/models?pageSize" in url:
            if list_error is not None:
                raise list_error
            names = listed if listed is not None else list(answers)
            return {"models": [{"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]} for m in names]}
        model = url.split("/models/")[1].split(":")[0]
        if log is not None:
            log.append(model)
        q = queues[model]
        a = q.pop(0) if len(q) > 1 else q[0]
        if callable(a) and not isinstance(a, BaseException):
            a = a()
        if isinstance(a, BaseException):
            raise a
        return a
    monkeypatch.setattr(llm, "_http_json", fake)


def ok_answer(text, version="gemini-3.5-flash-lite"):
    if not isinstance(text, str):
        text = json.dumps(text)
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}], "modelVersion": version}


def http_error(code, message, details=None, status=""):
    body = json.dumps({"error": {"code": code, "message": message, "status": status, "details": details or []}}).encode()
    return urllib.error.HTTPError("https://generativelanguage.googleapis.com/x", code, message, {}, io.BytesIO(body))


# Google's real error bodies (shapes as returned by generativelanguage.googleapis.com v1beta)
def invalid_key():
    return http_error(400, "API key not valid. Please pass a valid API key.", status="INVALID_ARGUMENT", details=[
        {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "API_KEY_INVALID", "domain": "googleapis.com",
         "metadata": {"service": "generativelanguage.googleapis.com"}},
        {"@type": "type.googleapis.com/google.rpc.LocalizedMessage", "locale": "en-US",
         "message": "API key not valid. Please pass a valid API key."}])


def expired_key():
    return http_error(400, "API key expired. Please renew the API key.", status="INVALID_ARGUMENT", details=[
        {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "API_KEY_EXPIRED", "domain": "googleapis.com",
         "metadata": {"service": "generativelanguage.googleapis.com"}}])


def suspended(key):
    return http_error(403, f"Permission denied: Consumer 'api_key:{key}' has been suspended.", status="PERMISSION_DENIED",
                      details=[{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "CONSUMER_SUSPENDED",
                                "domain": "googleapis.com",
                                "metadata": {"consumer": f"api_key:{key}", "service": "generativelanguage.googleapis.com"}}])


def quota_429(model, limit, retry="9s"):
    """Free-tier quota error. Google leaves out quotaValue when the limit is 0 (proto3 JSON drops zero values)."""
    v = {"quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
         "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
         "quotaDimensions": {"location": "global", "model": model}}
    if limit:
        v["quotaValue"] = str(limit)
    msg = ("You exceeded your current quota, please check your plan and billing details. For more information on this "
           "error, head to: https://ai.google.dev/gemini-api/docs/rate-limits.\n* Quota exceeded for metric: "
           f"generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: {limit}, model: {model}\n"
           f"Please retry in {retry}.")
    return http_error(429, msg, status="RESOURCE_EXHAUSTED", details=[
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [v]},
        {"@type": "type.googleapis.com/google.rpc.Help", "links": [{"description": "Learn more about Gemini API quotas",
                                                                     "url": "https://ai.google.dev/gemini-api/docs/rate-limits"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry}])


def rate_429(retry="40s"):
    return http_error(429, "Resource has been exhausted (e.g. check quota).", status="RESOURCE_EXHAUSTED", details=[
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [
            {"quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
             "quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "quotaValue": "15"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry}])


def busy_503():
    return http_error(503, "This model is currently experiencing high demand. Spikes in demand are usually temporary. "
                           "Please try again later.", status="UNAVAILABLE")


def row(model):
    return next(r for r in llm.gemini_status()["models"] if r["id"] == model)


# ----------------------------------------------------------------------------- key from .env files
def test_key_from_env_files(monkeypatch, tmp_path):
    root, web = tmp_path / ".env", tmp_path / "web" / ".env"
    web.parent.mkdir()
    monkeypatch.setattr(llm, "_ENV_FILES", (root, web))
    monkeypatch.setattr(llm, "_FILE_SEEN", {})
    monkeypatch.setattr(llm, "_FILE_ENV", {})
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "LABELTWIN_GEMINI", "GEMINI_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert llm.gemini_key() is None
    web.write_text('# Studio\nGEMINI_API_KEY="web-key"  \nOTHER=1\n', encoding="utf-8")
    assert llm.gemini_key() == "web-key"
    root.write_text("export GEMINI_API_KEY=root-key # comment\nGEMINI_MODEL=gemini-3.6-flash\n", encoding="utf-8")
    assert llm.gemini_key() == "root-key"                 # the project-root .env wins over web/.env
    assert llm._env("GEMINI_MODEL") == "gemini-3.6-flash"
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    assert llm.gemini_key() == "env-key"                  # the environment wins over files
    monkeypatch.setenv("LABELTWIN_GEMINI", "off")
    assert llm.gemini_key() is None and not llm.gemini_configured() and llm.gemini_switched_off()
    assert llm.gemini_status()["switched_off"] is True


def test_suite_never_reads_the_real_env_files():
    """conftest seals llm.py for every test: no .env file is read and any unfaked request fails without a socket."""
    assert llm._ENV_FILES == () and llm._read_env_files() == {}
    with pytest.raises(urllib.error.URLError, match="blocked"):
        llm._http_json(llm.GEMINI_API + "/models", None, 1, headers={"x-goog-api-key": "x"})


def test_switched_off_never_opens_the_env_files(monkeypatch, tmp_path):
    """LABELTWIN_GEMINI=off: a language task asked for Gemini falls back to the rules without even reading .env, so
    the key never enters the process (it did before: the model lookup read GEMINI_MODEL from the same file)."""
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=file-key-not-a-real-key\nGEMINI_MODEL=gemini-3.6-flash\n", encoding="utf-8")
    monkeypatch.setattr(llm, "_ENV_FILES", (env,))
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LABELTWIN_GEMINI", "off")
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="gemini")
    assert r.provider == "rules" and "switched off" in r.fallback_reason
    assert llm._FILE_ENV == {} and llm._FILE_SEEN == {}                  # the file was not opened
    monkeypatch.delenv("LABELTWIN_GEMINI")
    assert llm.gemini_key() == "file-key-not-a-real-key"                # switched on: the same file is read


# ----------------------------------------------------------------------------- request shape
def test_payload_per_model_family():
    p = llm._gemini_payload("gemini-2.5-flash", "SYS", "PROMPT", SCHEMA, {})
    g = p["generationConfig"]
    assert g["thinkingConfig"] == {"thinkingBudget": 0} and g["temperature"] == 0
    assert g["responseMimeType"] == "application/json" and g["responseJsonSchema"] == SCHEMA
    assert p["systemInstruction"]["parts"][0]["text"] == "SYS"
    p = llm._gemini_payload("gemini-3.5-flash-lite", "SYS", "PROMPT", SCHEMA, {})
    assert p["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert "temperature" not in p["generationConfig"]     # Gemini 3 keeps its default temperature
    p = llm._gemini_payload("gemma-4-31b-it", "SYS", "PROMPT", SCHEMA, {})
    assert "systemInstruction" not in p and p["contents"][0]["parts"][0]["text"].startswith("SYS\n\nPROMPT")
    assert "thinkingConfig" not in p["generationConfig"]
    p = llm._gemini_payload("gemini-2.5-flash", "SYS", "PROMPT", SCHEMA, {"schema": False, "thinking": False})
    assert "responseJsonSchema" not in p["generationConfig"] and "thinkingConfig" not in p["generationConfig"]
    assert json.dumps(SCHEMA) in p["contents"][0]["parts"][0]["text"]


def test_null_enum_rewritten_for_gemini_only():
    sch = llm._gemini_schema(prompt.CR_SCHEMA)
    market = sch["properties"]["market"]
    assert market["anyOf"] == [{"type": "string", "enum": ["EU", "US", "JP"]}, {"type": "null"}]
    assert prompt.CR_SCHEMA["properties"]["market"] == {"enum": ["EU", "US", "JP", None]}   # original untouched
    assert sch["properties"]["intent"] == prompt.CR_SCHEMA["properties"]["intent"]           # no null: unchanged


def test_display_name_only_strips_version_suffixes():
    assert llm.gemini_display_name("gemini-3.5-flash-lite") == "Gemini 3.5 Flash-Lite"
    assert llm.gemini_display_name("models/gemini-2.5-flash-001") == "Gemini 2.5 Flash"
    assert llm.gemini_display_name("gemini-3-flash-preview-12-2025") == "Gemini 3 Flash"
    assert llm.gemini_display_name("gemini-3.5-flash-lite-preview-09-2026") == "Gemini 3.5 Flash-Lite"
    assert llm.gemini_display_name("gemini-3.6-flash-latest") == "Gemini 3.6 Flash"
    assert llm.gemini_display_name("gemini-2.5-flash-lite") == "gemini-2.5-flash-lite"      # not "Gemini 2.5 Flash"
    assert llm.gemini_display_name("gemini-3.6-flash-image") == "gemini-3.6-flash-image"
    assert llm.gemini_display_name(None) == "Gemini"


# ----------------------------------------------------------------------------- calls, retries, errors
def test_successful_call_uses_header_key_and_serving_model(gemini):
    calls = gemini(ok_answer('{"x": 5}'))
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="gemini:gemini-2.5-flash")
    assert r.provider == "gemini" and r.data == {"x": 5} and r.model == "gemini-3.5-flash-lite"   # the serving model
    assert r.attempted_model == "gemini-2.5-flash" and r.provenance()["attempted_model"] == "gemini-2.5-flash"
    assert calls[0]["headers"] == {"x-goog-api-key": KEY} and KEY not in calls[0]["url"]
    assert "gemini-2.5-flash:generateContent" in calls[0]["url"]
    assert KEY not in json.dumps(r.provenance())


def test_rejected_features_are_dropped_and_retried(gemini):
    calls = gemini(http_error(400, "Thinking level MINIMAL is not supported for this model.", status="INVALID_ARGUMENT"),
                   http_error(400, "Invalid JSON payload received. Unknown name \"anyOf\" at 'generation_config.response_json_schema'",
                              status="INVALID_ARGUMENT"),
                   ok_answer('{"x": 3}'))
    text, _model = llm._call_gemini("s", "p", SCHEMA, 10, model="gemini-3.8-flash")
    assert json.loads(text) == {"x": 3} and len(calls) == 3
    assert "thinkingConfig" not in calls[1]["payload"]["generationConfig"]
    assert "responseJsonSchema" not in calls[2]["payload"]["generationConfig"]
    assert json.dumps(SCHEMA) in calls[2]["payload"]["contents"][0]["parts"][0]["text"]


@pytest.mark.parametrize("err, kind, says", [
    (quota_429("gemini-3.5-flash-lite", 20), "quota", "daily free-tier quota used up"),
    (quota_429("gemini-3.1-pro", 0, retry="33s"), "quota", "no free-tier quota"),
    (http_error(404, "models/gemini-2.5-pro is not found for API version v1beta, or is not supported for generateContent.",
                status="NOT_FOUND"), "retired", "not available"),
    (invalid_key(), "auth", "API key was rejected"),
    (expired_key(), "auth", "expired"),
    (suspended(KEY), "auth", "API key was rejected (HTTP 403, CONSUMER_SUSPENDED)"),
    (busy_503(), "server", "Google server error (HTTP 503)"),
    (http_error(500, "Internal error encountered.", status="INTERNAL"), "server", "Google server error (HTTP 500)"),
    (TimeoutError("timed out"), "timeout", "no answer within 30 s"),
    (ConnectionAbortedError(10053, "An established connection was aborted"), "network", "connection to Google dropped"),
    (http.client.RemoteDisconnected("Remote end closed connection without response"), "network", "dropped"),
    (http.client.IncompleteRead(b"{\"candi"), "network", "dropped"),
    (urllib.error.URLError(OSError(11001, "getaddrinfo failed")), "network", "not reachable"),
])
def test_errors_fall_back_to_rules_with_a_clear_reason(gemini, err, kind, says):
    gemini(err)
    r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="gemini")
    assert r.provider == "rules" and r.data == {"x": 1} and r.requested == "gemini"
    assert r.fallback_reason.startswith(f"Gemini {kind}:"), r.fallback_reason
    assert says in r.fallback_reason, r.fallback_reason
    assert r.attempted_model == llm.GEMINI_FALLBACK_MODEL          # the model that was asked is named
    assert KEY not in r.fallback_reason and KEY not in json.dumps(r.provenance())
    st = llm.gemini_status()
    assert KEY not in json.dumps(st)


def test_short_rate_limit_waits_once_then_succeeds(gemini):
    calls = gemini(http_error(429, "Rate limit", [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "1s"}]),
                   ok_answer('{"x": 2}'))
    text, _ = llm._call_gemini("s", "p", SCHEMA, 15, model="gemini-3.5-flash-lite")
    assert json.loads(text) == {"x": 2} and len(calls) == 2


def test_long_rate_limit_is_not_waited_for(gemini):
    calls = gemini(rate_429("40s"))
    with pytest.raises(llm.GeminiError) as e:
        llm._call_gemini("s", "p", SCHEMA, 15, model="gemini-3.5-flash-lite")
    assert e.value.kind == "rate" and len(calls) == 1 and e.value.retry_after == 40.0
    assert "free again in 40 s" in str(e.value)


def test_thoughts_are_ignored_and_cut_off_answers_rejected(gemini):
    gemini({"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": '{"x": 4}'}]},
                            "finishReason": "STOP"}]})
    assert json.loads(llm._call_gemini("s", "p", SCHEMA, 10, model="gemini-3.6-flash")[0]) == {"x": 4}
    gemini({"candidates": [{"content": {"parts": [{"text": '{"x": '}]}, "finishReason": "MAX_TOKENS"}]})
    with pytest.raises(llm.GeminiError) as e:
        llm._call_gemini("s", "p", SCHEMA, 10, model="gemini-3.6-flash")
    assert e.value.kind == "incomplete"


# ----------------------------------------------------------------------------- the key never leaks (E1)
def test_key_echoed_by_google_never_reaches_file_state_reason_or_log(gemini, monkeypatch):
    """Google's 403 CONSUMER_SUSPENDED text echoes the key ("Consumer 'api_key:AIza...'"): it is scrubbed before it is
    stored (gemini_probe.json), returned (gemini_status / probe_error), recorded (fallback_reason, ledger) or logged."""
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GOOGLE_KEY)
    per_model(monkeypatch, {}, list_error=suspended(FAKE_GOOGLE_KEY), key=FAKE_GOOGLE_KEY)
    res = llm.probe_gemini(timeout_s=5)
    file_text = llm.GEMINI_PROBE_PATH.read_text(encoding="utf-8")
    st = llm.gemini_status()
    assert res["error"].startswith("auth: the API key was rejected (HTTP 403, CONSUMER_SUSPENDED)"), res["error"]
    assert FAKE_GOOGLE_KEY not in file_text and FAKE_GOOGLE_KEY not in json.dumps(st)
    assert st["probe_error"].startswith("auth:") and not llm.gemini_usable()
    log_line = f"[api] Gemini models usable on this key: none ({res['error']})"
    assert FAKE_GOOGLE_KEY not in llm.scrub_secret(log_line)
    # the same text on a language task, and in a 400 / 5xx message, which _call_gemini copies into its reason
    for err in (suspended(FAKE_GOOGLE_KEY),
                http_error(400, f"Invalid value at 'contents' for consumer api_key:{FAKE_GOOGLE_KEY}", status="INVALID_ARGUMENT"),
                http_error(503, f"Backend error for key={FAKE_GOOGLE_KEY}", status="UNAVAILABLE")):
        per_model(monkeypatch, {"gemini-3.5-flash-lite": err}, key=FAKE_GOOGLE_KEY)
        r = llm.run_json("t", "s", "p", SCHEMA, lambda: {"x": 1}, provider="gemini:gemini-3.5-flash-lite")
        assert r.provider == "rules" and FAKE_GOOGLE_KEY not in json.dumps(r.provenance()), r.fallback_reason
        assert FAKE_GOOGLE_KEY not in json.dumps(llm.gemini_status())
    # an old probe file written before the fix: the key is removed when it is shown
    llm.C.write_json(llm.GEMINI_PROBE_PATH, {"ts": "2026-12-07T04:47:00Z", "key_id": llm.gemini_key_id(), "models": [],
                                             "error": f"auth: models.list failed: HTTP 403 Consumer 'api_key:{FAKE_GOOGLE_KEY}'"})
    assert FAKE_GOOGLE_KEY not in json.dumps(llm.gemini_status())
    assert llm.scrub_secret(f"x {FAKE_GOOGLE_KEY} y") == "x [key] y"


def test_probe_file_stays_valid_json_whatever_google_quotes(gemini, monkeypatch):
    """Every string of the check result is scrubbed on its own (not the serialized file): quotes and backslashes
    around an echoed key cannot break the JSON, and the key is gone."""
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GOOGLE_KEY)
    msg = f'Invalid payload: unknown name "x" for consumer \\"api_key:{FAKE_GOOGLE_KEY}\\" at \'contents\''
    per_model(monkeypatch, {"gemini-3.5-flash-lite": http_error(400, msg, status="INVALID_ARGUMENT")}, key=FAKE_GOOGLE_KEY)
    res = llm.probe_gemini(timeout_s=5)
    text = llm.GEMINI_PROBE_PATH.read_text(encoding="utf-8")
    assert FAKE_GOOGLE_KEY not in text and json.loads(text)["models"][0]["kind"] == "bad_request"
    assert "[key]" in res["models"][0]["error"] and FAKE_GOOGLE_KEY not in json.dumps(llm.gemini_status())
    assert llm._scrub_obj({"a": [f"key={FAKE_GOOGLE_KEY}", 1, None], FAKE_GOOGLE_KEY: True}) == \
        {"a": ["key=[key]", 1, None], "[key]": True}


def test_key_is_not_sent_after_a_redirect():
    """A keyed request does not follow a redirect (urllib would re-send x-goog-api-key to the new host). Loopback only."""
    seen = {}

    class Other(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen["key_at_other_host"] = self.headers.get("x-goog-api-key")
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a):
            pass
    other = http.server.HTTPServer(("127.0.0.1", 0), Other)

    class Api(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{other.server_port}/collect")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass
    api = http.server.HTTPServer(("127.0.0.1", 0), Api)
    for s in (api, other):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            REAL_HTTP_JSON(f"http://127.0.0.1:{api.server_port}/v1beta/models/m:generateContent", {"x": 1}, 5,
                           headers={"x-goog-api-key": "local-dummy"})
        assert e.value.code == 302 and "key_at_other_host" not in seen
    finally:
        api.shutdown()
        other.shutdown()


# ----------------------------------------------------------------------------- probe, status, selection
def test_probe_status_and_selection(gemini, monkeypatch):
    good = ok_answer(GOOD)
    models_list = {"models": [{"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]}
                              for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-3.1-pro-preview")]}

    def fake(url, payload, timeout, headers=None):
        assert headers == {"x-goog-api-key": KEY}
        if url.endswith("pageSize=1000"):
            return models_list
        if "gemini-3.1-pro-preview" in url:
            raise quota_429("gemini-3.1-pro", 0, retry="33s")
        return good          # gemini-2.5-flash is answered by gemini-3.5-flash-lite (modelVersion)
    monkeypatch.setattr(llm, "_http_json", fake)
    res = llm.probe_gemini(timeout_s=5)
    rows = {r["id"]: r for r in res["models"]}
    assert rows["gemini-3.5-flash-lite"]["ok"] and rows["gemini-2.5-flash"]["ok"]
    assert rows["gemini-3.1-pro-preview"]["kind"] == "quota"
    assert rows["gemini-3.1-pro-preview"]["error"] == "no free-tier quota for this model on this key"   # limit 0
    assert llm.selected_gemini_model() == "gemini-3.5-flash-lite"      # first usable model in catalog order
    st = llm.gemini_status()
    alias = {r["id"]: r for r in st["models"]}["gemini-2.5-flash"]
    assert alias["served_by"] == "gemini-3.5-flash-lite" and alias["alias"] is True
    assert all({"id", "label", "ok", "kind", "error", "latency_s", "alias", "check_ok"} <= set(r) for r in st["models"])
    assert all("t" not in r and not any(k.startswith("_") for k in r) for r in st["models"])
    llm.write_settings(gemini_model="gemini-2.5-flash", default_provider="gemini")
    assert llm.selected_gemini_model() == "gemini-2.5-flash"
    assert llm.default_provider() in ("rules", "gemini")               # LABELTWIN_LLM=rules (conftest) wins
    assert KEY not in json.dumps(st) and KEY not in json.dumps(llm.read_settings())


def test_default_provider_prefers_working_gemini(gemini, monkeypatch, tmp_path):
    """No env override and no Studio choice: Gemini is the default while its key works, else the Ollama probe's pick."""
    monkeypatch.delenv("LABELTWIN_LLM", raising=False)
    monkeypatch.setattr(llm, "PROBE_PATH", tmp_path / "probe.json")
    llm.C.write_json(llm.PROBE_PATH, {"recommended_default": "ollama"})
    assert llm.gemini_usable() and llm.default_provider() == "gemini"          # not checked yet: assume it works
    llm.C.write_json(llm.GEMINI_PROBE_PATH, {"key_id": llm.gemini_key_id(), "error": "auth: API key not valid",
                                             "models": []})
    assert not llm.gemini_usable() and llm.default_provider() == "ollama"
    llm.write_settings(default_provider="rules")                                   # an explicit choice wins
    assert llm.default_provider() == "rules"
    llm.write_settings(default_provider="gemini")                                  # ... but not a rejected key
    assert llm.gemini_key_rejected() and llm.default_provider() == "ollama"
    monkeypatch.setenv("LABELTWIN_GEMINI", "off")
    assert llm.default_provider() == "ollama"                                      # never Gemini without a key


def test_ollama_recommended_gemini_but_gemini_does_not_work(gemini, monkeypatch, tmp_path):
    """E7: llm-probe recommended Gemini (Ollama failed then), now every Gemini model is out of quota: local Gemma when
    Ollama answers, else rules - never Gemini."""
    monkeypatch.delenv("LABELTWIN_LLM", raising=False)
    monkeypatch.setattr(llm, "PROBE_PATH", tmp_path / "probe.json")
    llm.C.write_json(llm.PROBE_PATH, {"recommended_default": "gemini", "server_up": False})
    per_model(monkeypatch, {"gemini-3.5-flash-lite": quota_429("gemini-3.5-flash-lite", 20),
                            "gemini-3.6-flash": quota_429("gemini-3.6-flash", 20)})
    llm.probe_gemini(timeout_s=5)
    assert not llm.gemini_usable()
    monkeypatch.setattr(llm, "_ollama_answers", lambda: False)
    assert llm.default_provider() == "rules"
    monkeypatch.setattr(llm, "_ollama_answers", lambda: True)
    assert llm.default_provider() == "ollama"


def test_probe_decision_matches_its_recommendation(gemini, monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "PROBE_PATH", tmp_path / "probe.json")
    monkeypatch.setattr(llm, "ollama_tags", lambda timeout=5.0, url=None: None)
    res = llm.probe(start_server=False)                       # Ollama down, Gemini key configured, not checked yet
    assert res["recommended_default"] == "gemini" and res["decision"].startswith("Gemini API (cloud) as default")
    monkeypatch.setenv("LABELTWIN_GEMINI", "off")
    res = llm.probe(start_server=False)
    assert res["recommended_default"] == "rules" and "'rules' provider as default" in res["decision"]


def test_probe_of_another_key_is_ignored(gemini):
    """A model check made with a different key is stale and its rows are not shown; the key is never stored."""
    llm.C.write_json(llm.GEMINI_PROBE_PATH, {"ts": "2099-01-01T00:00:00Z", "key_id": "0123456789",
                                             "models": [{"id": "gemini-3.6-flash", "ok": True, "latency_s": 1.0}]})
    assert llm.gemini_probe_stale() and llm.gemini_status()["models"] == [] and llm.gemini_usable()
    assert llm.selected_gemini_model() == llm.GEMINI_FALLBACK_MODEL
    kid = llm.gemini_key_id()
    assert kid and len(kid) == 10 and kid not in KEY


# ----------------------------------------------------------------------------- the check vs later language tasks (E2, E3, E6)
def test_wrong_answers_are_not_usable(gemini, monkeypatch):
    """A model that answers the check wrongly (or not as JSON) is not usable - also within the same API process."""
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer({**GOOD, "from_value": 30}),
                            "gemini-3.6-flash": ok_answer(GOOD, "gemini-3.6-flash")})
    llm.probe_gemini(timeout_s=5)
    assert row("gemini-3.5-flash-lite")["ok"] is False and row("gemini-3.5-flash-lite")["kind"] == "wrong"
    assert llm.selected_gemini_model() == "gemini-3.6-flash"
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer({**GOOD, "to_value": 72}),
                            "gemini-3.6-flash": ok_answer("Sure! Here is the JSON you asked for", "gemini-3.6-flash")})
    llm.probe_gemini(timeout_s=5)
    assert {r["kind"] for r in llm.gemini_status()["models"]} == {"wrong"}
    assert not llm.gemini_usable()


def test_recheck_can_mark_a_model_failed(gemini, monkeypatch):
    """E2: a model that answered a language task earlier in this process fails a later re-check: the check wins."""
    per_model(monkeypatch, {"gemini-3.6-flash": ok_answer(GOOD, "gemini-3.6-flash")})
    llm.probe_gemini(timeout_s=5)
    r = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider="gemini:gemini-3.6-flash")
    assert r.provider == "gemini" and row("gemini-3.6-flash")["ok"]
    per_model(monkeypatch, {"gemini-3.6-flash": [busy_503(), busy_503()]})
    llm.probe_gemini(timeout_s=5)                                   # "Re-check": the model is down now
    st = row("gemini-3.6-flash")
    assert st["ok"] is False and st["kind"] == "server" and st["error"].startswith("Google server error (HTTP 503)")
    assert st["last_ok"] is True                                   # the earlier task is still reported, as last_*
    per_model(monkeypatch, {"gemini-3.6-flash": quota_429("gemini-3.6-flash", 20)})
    llm.probe_gemini(timeout_s=5)
    assert row("gemini-3.6-flash")["kind"] == "quota" and "used up" in row("gemini-3.6-flash")["error"]


def test_check_latency_is_kept_and_tasks_add_last_s(gemini, monkeypatch):
    """E3: latency_s is the CHECK latency (FASTEST, estimates); a language task adds last_s / last_at only."""
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD), "gemini-3.1-flash-lite": ok_answer(GOOD, "gemini-3.1-flash-lite")})
    llm.probe_gemini(timeout_s=5)
    data = json.loads(llm.GEMINI_PROBE_PATH.read_text(encoding="utf-8"))
    data["models"] = [dict(r, latency_s=0.9 if r["id"] == "gemini-3.5-flash-lite" else 1.4) for r in data["models"]]
    llm.C.write_json(llm.GEMINI_PROBE_PATH, data)

    def slow(m):
        def f():
            REAL_SLEEP(0.25)
            return ok_answer(GOOD, m)
        return f
    per_model(monkeypatch, {"gemini-3.5-flash-lite": slow("gemini-3.5-flash-lite")})
    r = llm.run_json("explain", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider="gemini")
    assert r.provider == "gemini"
    lite = row("gemini-3.5-flash-lite")
    assert lite["latency_s"] == 0.9 and lite["last_s"] >= 0.2 and lite["last_at"] and lite["last_ok"] is True
    assert llm.selected_gemini_model() == "gemini-3.5-flash-lite"
    assert r.call_s == lite["last_s"] and r.attempt_s is None     # the result stores the span the menu reports


def test_call_s_is_the_model_call_the_menu_reports(gemini, monkeypatch):
    """run_json stores the model call's own time with the result: for an accepted answer ``call_s`` is the very span
    the model menu reports as the model's last task (``last_s``); an answer the checks reject, or a call that fails,
    is ``attempt_s`` (the "LLM attempt N s" pill) and ``call_s`` stays None - the rules answered."""
    def slow(answer, s=0.25):
        def f():
            REAL_SLEEP(s)
            return answer
        return f
    lite = "gemini-3.5-flash-lite"
    per_model(monkeypatch, {lite: slow(ok_answer(GOOD))})
    r = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider=f"gemini:{lite}")
    seen = llm._GEMINI_SEEN[lite]
    assert r.provider == "gemini" and r.call_s >= 0.24 and r.attempt_s is None
    assert seen["ok"] is True and seen["latency_s"] == r.call_s == r.provenance()["call_s"]
    per_model(monkeypatch, {lite: slow(ok_answer({**GOOD, "to_value": "sixty"}))})        # the schema rejects it
    r = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider=f"gemini:{lite}")
    seen = llm._GEMINI_SEEN[lite]
    assert r.provider == "rules" and r.fallback_reason.startswith("schema validation failed") and r.call_s is None
    assert seen["kind"] == "wrong" and r.attempt_s == seen["latency_s"] and r.attempt_s >= 0.24
    per_model(monkeypatch, {lite: slow(TimeoutError("timed out"))})                         # no answer at all
    r = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider=f"gemini:{lite}")
    seen = llm._GEMINI_SEEN[lite]
    assert r.provider == "rules" and r.fallback_reason.startswith("Gemini timeout:") and r.call_s is None
    assert seen["kind"] == "timeout" and r.attempt_s == seen["latency_s"] and r.attempt_s >= 0.24
    assert r.provenance()["attempt_s"] == r.attempt_s and KEY not in json.dumps(r.provenance())


def test_transient_failures_expire_and_never_flip_the_default(gemini, monkeypatch, tmp_path):
    """E6: one rate limit (or timeout) does not take the only usable model out of use: gemini_usable() and the
    default provider stay; the row says so only until retry_at, then the check counts again."""
    monkeypatch.delenv("LABELTWIN_LLM", raising=False)
    monkeypatch.setattr(llm, "PROBE_PATH", tmp_path / "probe.json")
    calls: list[str] = []
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD)}, log=calls)
    llm.probe_gemini(timeout_s=5)
    assert llm.default_provider() == "gemini"
    per_model(monkeypatch, {"gemini-3.5-flash-lite": [rate_429("40s"), ok_answer(GOOD)]}, log=calls)
    r = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD)
    assert r.provider == "rules" and r.fallback_reason.startswith("Gemini rate:")
    st = row("gemini-3.5-flash-lite")
    assert st["ok"] is False and st["kind"] == "rate" and st["retry_at"] and st["latency_s"] is not None
    seen = llm._GEMINI_SEEN["gemini-3.5-flash-lite"]
    assert 35 <= seen["retry_after"] - seen["t"] <= 45                  # Google's retryDelay (40 s)
    assert llm.gemini_usable() and llm.default_provider() == "gemini"   # a transient kind never flips the default
    assert llm.selected_gemini_model() == "gemini-3.5-flash-lite"
    n = len(calls)
    r2 = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD)    # the next task still tries the model
    assert r2.provider == "gemini" and len(calls) == n + 1 and row("gemini-3.5-flash-lite")["ok"] is True
    per_model(monkeypatch, {"gemini-3.5-flash-lite": TimeoutError("timed out")})
    llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD)
    seen = llm._GEMINI_SEEN["gemini-3.5-flash-lite"]
    assert row("gemini-3.5-flash-lite")["kind"] == "timeout" and 295 <= seen["retry_after"] - seen["t"] <= 305
    seen["retry_after"] = time.time() - 1                               # five minutes later
    assert row("gemini-3.5-flash-lite")["ok"] is True and "retry_at" not in row("gemini-3.5-flash-lite")


def test_short_lived_failures_of_the_check_lapse(gemini, monkeypatch, tmp_path):
    """E6: a check that found every model busy (HTTP 503) or rate-limited keeps Gemini out of the default only until
    retry_at (rate: Google's retryDelay, server: 5 min). After that the check's finding is still shown, but Gemini is
    usable again and the automatic default comes back without a re-check."""
    monkeypatch.delenv("LABELTWIN_LLM", raising=False)
    monkeypatch.setattr(llm, "PROBE_PATH", tmp_path / "probe.json")
    llm.C.write_json(llm.PROBE_PATH, {"recommended_default": "ollama"})
    per_model(monkeypatch, {"gemini-3.5-flash-lite": busy_503(), "gemini-3.6-flash": rate_429("40s")})
    llm.probe_gemini(timeout_s=5)
    lite, flash = row("gemini-3.5-flash-lite"), row("gemini-3.6-flash")
    assert lite["kind"] == "server" and lite["retry_at"] and flash["kind"] == "rate" and flash["retry_at"]
    assert not llm.gemini_usable() and llm.default_provider() == "ollama"
    assert "retry_s" not in flash and "t" not in flash
    real_now = llm._now
    monkeypatch.setattr(llm, "_now", lambda: real_now() + 45)        # Google's 40 s have passed: 3.6 Flash may answer
    assert "retry_at" not in row("gemini-3.6-flash") and row("gemini-3.6-flash")["kind"] == "rate"
    assert row("gemini-3.5-flash-lite")["retry_at"] and llm.gemini_usable() and llm.default_provider() == "gemini"
    monkeypatch.setattr(llm, "_now", lambda: real_now() + 301)       # five minutes: the 503 no longer counts either
    assert all("retry_at" not in r and r["ok"] is False for r in llm.gemini_status()["models"])
    assert llm.selected_gemini_model() == llm.GEMINI_FALLBACK_MODEL    # the automatic choice still needs a passed check


def test_model_that_failed_the_check_but_answers_shows_no_check_speed(gemini, monkeypatch):
    """A model whose check got no answer (HTTP 503) answers a later task: usable now, but its latency_s is None - the
    check measured no speed, and a task's time never stands in for it (FASTEST, estimates)."""
    per_model(monkeypatch, {"gemini-3.5-flash-lite": busy_503(), "gemini-3.6-flash": ok_answer(GOOD, "gemini-3.6-flash")})
    llm.probe_gemini(timeout_s=5)
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD)})
    r = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider="gemini:gemini-3.5-flash-lite")
    lite = row("gemini-3.5-flash-lite")
    assert r.provider == "gemini" and lite["ok"] is True and lite["check_ok"] is False and lite["kind"] is None
    assert lite["latency_s"] is None and lite["last_s"] is not None and "retry_at" not in lite
    assert llm.selected_gemini_model() == "gemini-3.6-flash"         # the automatic choice still needs a passed check


def test_lasting_failures_of_a_task_demote_until_a_newer_answer(gemini, monkeypatch):
    """A daily quota used up during the demo moves the automatic choice to the next model; an answer brings it back."""
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD), "gemini-3.6-flash": ok_answer(GOOD, "gemini-3.6-flash")})
    llm.probe_gemini(timeout_s=5)
    assert llm.selected_gemini_model() == "gemini-3.5-flash-lite"
    per_model(monkeypatch, {"gemini-3.5-flash-lite": quota_429("gemini-3.5-flash-lite", 20)})
    llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider="gemini")
    assert row("gemini-3.5-flash-lite")["kind"] == "quota" and llm.selected_gemini_model() == "gemini-3.6-flash"
    assert llm.gemini_usable()
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD)})
    llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider="gemini:gemini-3.5-flash-lite")
    assert row("gemini-3.5-flash-lite")["ok"] is True and llm.selected_gemini_model() == "gemini-3.5-flash-lite"


def test_invalid_key_on_a_task_is_auth_and_reaches_the_status(gemini, monkeypatch, tmp_path):
    """E5: the key passed the check, then Google answers 400 API_KEY_INVALID: kind auth, the menu says "key rejected"
    (probe_error "auth: ..."), Gemini is not usable and the default leaves it."""
    monkeypatch.delenv("LABELTWIN_LLM", raising=False)
    monkeypatch.setattr(llm, "PROBE_PATH", tmp_path / "probe.json")
    llm.C.write_json(llm.PROBE_PATH, {"recommended_default": "ollama"})
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD), "gemini-3.6-flash": ok_answer(GOOD, "gemini-3.6-flash")})
    llm.probe_gemini(timeout_s=5)
    llm.write_settings(default_provider="gemini")
    assert llm.default_provider() == "gemini"
    per_model(monkeypatch, {"gemini-3.5-flash-lite": invalid_key()})
    r = llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD)
    assert r.fallback_reason == "Gemini auth: the API key was rejected (check GEMINI_API_KEY)"
    st = llm.gemini_status()
    assert st["probe_error"].startswith("auth:") and all(m["kind"] == "auth" for m in st["models"])
    assert llm.gemini_key_rejected() and not llm.gemini_usable() and llm.default_provider() == "ollama"
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD)})          # the key works again (e.g. restored)
    llm.run_json("t", "s", "p", llm.PROBE_SCHEMA, lambda: GOOD, provider="gemini")
    assert not llm.gemini_key_rejected() and llm.gemini_usable() and llm.gemini_status()["probe_error"] is None


# ----------------------------------------------------------------------------- a check that loses its connection (E4, E11)
def test_dropped_connection_does_not_abort_the_check(gemini, monkeypatch):
    """E4: one model's connection drops (no URLError): that row says network, the others are checked, the file is
    written; a dropped model list is recorded too."""
    per_model(monkeypatch, {"gemini-3.5-flash-lite": ok_answer(GOOD),
                            "gemini-3.6-flash": http.client.RemoteDisconnected("Remote end closed connection without response"),
                            "gemini-3.1-flash-lite": ConnectionAbortedError(10053, "aborted"),
                            "gemini-3-flash-preview": http.client.IncompleteRead(b"{")})
    res = llm.probe_gemini(timeout_s=5)
    rows = {r["id"]: r for r in res["models"]}
    assert rows["gemini-3.5-flash-lite"]["ok"] and llm.GEMINI_PROBE_PATH.exists()
    assert {rows[m]["kind"] for m in ("gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-3-flash-preview")} == {"network"}
    per_model(monkeypatch, {}, list_error=ConnectionResetError(10054, "reset"))
    res = llm.probe_gemini(timeout_s=5)
    assert res["error"].startswith("network:") and json.loads(llm.GEMINI_PROBE_PATH.read_text(encoding="utf-8"))["error"]


def test_models_are_checked_in_parallel_under_one_deadline(gemini, monkeypatch):
    """E11: every catalog model at once - a check takes about one model's time, not one per wave of models; a model
    that hangs is cut off at one overall deadline (timeout + 5 s) and counts as a timeout."""
    def slow(m, s):
        def f():
            REAL_SLEEP(s)
            return ok_answer(GOOD, m)
        return f
    ids = [m for m, _n, _x in llm.GEMINI_CATALOG]
    per_model(monkeypatch, {m: slow(m, 0.6) for m in ids})
    t0 = time.perf_counter()
    res = llm.probe_gemini(timeout_s=5)
    took = time.perf_counter() - t0
    assert len(res["models"]) == len(ids) and all(r["ok"] for r in res["models"])
    assert took < 1.5, took                 # 11 models x 0.6 s: 6.6 s one by one, 1.8 s in waves of four
    per_model(monkeypatch, {**{m: slow(m, 0.3) for m in ids}, "gemini-3.8-flash": slow("gemini-3.8-flash", 7.5)})
    t0 = time.perf_counter()
    res = llm.probe_gemini(timeout_s=0.8)
    took = time.perf_counter() - t0
    rows = {r["id"]: r for r in res["models"]}
    assert 5.5 < took < 7.0, took
    assert rows["gemini-3.8-flash"]["kind"] == "timeout" and rows["gemini-3.8-flash"]["error"] == "no answer within 1 s"
    assert sum(1 for r in rows.values() if r["ok"]) == len(ids) - 1


# ----------------------------------------------------------------------------- settings file (E10)
def test_settings_survive_concurrent_writes_and_reads(gemini, monkeypatch):
    """The choice is never lost to a reader while another request saves it (atomic replace + one writer at a time)."""
    monkeypatch.setattr(llm.time, "sleep", REAL_SLEEP)      # write_json waits a moment when Windows blocks the replace
    llm.write_settings(default_provider="ollama", gemini_model="gemini-3.6-flash")
    stop, lost = threading.Event(), []

    def writer():
        while not stop.is_set():
            llm.write_settings(default_provider="ollama", gemini_model="gemini-3.6-flash")
    threads = [threading.Thread(target=writer) for _ in range(2)]
    for t in threads:
        t.start()
    try:
        for _ in range(400):
            s = llm.read_settings()
            if s.get("default_provider") != "ollama" or s.get("gemini_model") != "gemini-3.6-flash":
                lost.append(s)
    finally:
        stop.set()
        for t in threads:
            t.join()
    assert lost == []
    assert not list(llm.SETTINGS_PATH.parent.glob(".settings.json.*.tmp"))       # no temporary file left behind


def test_concurrent_probe_waits_instead_of_checking_twice(gemini, monkeypatch):
    started, release, calls = threading.Event(), threading.Event(), []

    def slow(timeout_s, models):
        calls.append(1)
        started.set()
        release.wait(5)
        res = {"ts": "now", "key_id": llm.gemini_key_id(), "models": [{"id": "gemini-3.6-flash", "ok": True}]}
        llm.C.write_json(llm.GEMINI_PROBE_PATH, res)
        return res
    class SpyLock:                      # a Lock that signals when a second check finds it taken
        def __init__(self):
            self.lock, self.contended = threading.Lock(), threading.Event()

        def acquire(self, blocking=True):
            got = self.lock.acquire(blocking)
            if not got:
                self.contended.set()
            return got

        def release(self):
            self.lock.release()

        def locked(self):
            return self.lock.locked()

        def __enter__(self):
            self.lock.acquire()

        def __exit__(self, *exc):
            self.lock.release()
    spy = SpyLock()
    monkeypatch.setattr(llm, "_PROBING", spy)
    monkeypatch.setattr(llm, "_probe_gemini", slow)
    first = threading.Thread(target=llm.probe_gemini)
    first.start()
    assert started.wait(5) and llm.gemini_status()["probing"] is True
    out = {}
    second = threading.Thread(target=lambda: out.setdefault("r", llm.probe_gemini()))
    second.start()
    assert spy.contended.wait(5)        # the second check is now waiting for the first
    release.set()
    first.join(5)
    second.join(5)
    assert len(calls) == 1 and out["r"]["models"][0]["id"] == "gemini-3.6-flash"
    assert llm.gemini_status()["probing"] is False
