"""LLM provider abstraction - language understanding only, never a source of truth.

Providers
  ``ollama``  local open-weights model (default ``gemma4:12b``) over HTTP http://127.0.0.1:11434 -
              the *private* LLM of the LabelTwin architecture (no data leaves the machine).
  ``gemini``  Google Gemini API (cloud), used ONLY when a key is configured: ``GEMINI_API_KEY`` (or
              ``GOOGLE_API_KEY``) in the environment or in the project's ``.env`` / ``web/.env`` file. The model is
              chosen in the Studio (stored in ``out/llm/settings.json``), else ``GEMINI_MODEL``, else the fastest
              model that passed the Gemini probe. Plain REST via urllib; the key travels only in the
              ``x-goog-api-key`` header (never re-sent after a redirect) and is never logged, stored or sent to the
              browser: every Gemini error text is scrubbed (:func:`scrub_secret`) because Google echoes the key in
              some errors. ``gemini:<model>`` selects a model for one call (CLI / tests).
  ``rules``   deterministic fallback (regex / templates) - always available.

Every call goes through :func:`run_json`: the provider's answer must parse as JSON, validate
against the task's JSON schema and then pass the task's deterministic rule checks; otherwise the
rules fallback is used and the reason is recorded. Each call returns an :class:`LLMCall` with the
provider actually used, model (and the model that was attempted), the task's latency, the model call's own time and
the fallback reason, which callers write to the ledger (:meth:`LLMCall.provenance`). The demo never blocks on an LLM:
every network call has a timeout.

Gemini model status (:func:`gemini_status`): the last model check (``probe_gemini``, one short request per model)
is the reference - its ``latency_s`` is always the CHECK latency. Later language tasks only add to it: their own
latency (``last_s``), and their outcome when it is newer than the check (an accepted answer makes a model usable;
quota / auth / retired make it unusable until a newer answer or check; rate / timeout / server / network only for a
while - :data:`GEMINI_RETRY_S` - and never change :func:`gemini_usable` or the default provider). Such a short-lived
failure found by the check itself counts for the same while (``retry_at``), then no longer keeps Gemini unusable.
Failure kinds: auth, retired, quota, rate, timeout, server, network, blocked, incomplete, bad_request, and ``wrong``
(answered, but the answer failed the check task or the task's schema / rule checks).
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, NamedTuple

import jsonschema

from . import config as C

PROVIDERS = ("ollama", "gemini", "rules")
OLLAMA_URL = os.environ.get("LABELTWIN_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("LABELTWIN_OLLAMA_MODEL", "gemma4:12b")
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_URL = GEMINI_API + "/models/{model}:generateContent"
PROBE_PATH = C.OUT / "llm" / "probe.json"          # survives demo-reset (environment, not demo state)
GEMINI_PROBE_PATH = C.OUT / "llm" / "gemini_probe.json"
SETTINGS_PATH = C.OUT / "llm" / "settings.json"     # model chosen in the Studio (environment, not demo state)
DEFAULT_TIMEOUT_S = float(os.environ.get("LABELTWIN_LLM_TIMEOUT", "120"))
GEMINI_TIMEOUT_S = float(os.environ.get("LABELTWIN_GEMINI_TIMEOUT", "30"))
SLOW_LIMIT_S = 60.0                                  # slower than this -> keep "rules" as default
GEMINI_PROBE_MAX_AGE_S = 12 * 3600                   # re-probe at most twice a day (free-tier quotas are per day)

# How long a failed language task keeps a Gemini model marked as failing (then the last model check counts again).
# rate: Google's retryDelay when it sends one. quota / auth / retired last until a newer answer or model check.
GEMINI_RETRY_S = {"rate": 60.0, "timeout": 300.0, "server": 300.0, "network": 300.0}
GEMINI_TRANSIENT_KINDS = tuple(GEMINI_RETRY_S)
GEMINI_LASTING_KINDS = ("quota", "auth", "retired")

# Gemini models offered in the Studio, in menu order: (model id, display name, note). Only models the key can see
# (models.list) and that answered the probe correctly are selectable; the rest are listed with the reason.
# Order = preference when nothing is chosen. Google may serve a requested model with another one (measured 7 Dec 2026:
# new keys get gemini-2.5-flash and gemini-flash-lite-latest answered by gemini-3.5-flash-lite, gemini-3.5-flash by
# gemini-3.6-flash); the probe records the serving model and the status hides such duplicates.
GEMINI_CATALOG: tuple[tuple[str, str, str], ...] = (
    ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite", "newest Flash-Lite · light reasoning"),
    ("gemini-3-flash-preview", "Gemini 3 Flash", "preview · balanced"),
    ("gemini-3.6-flash", "Gemini 3.6 Flash", "stronger reasoning"),
    ("gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite", "previous Flash-Lite · light"),
    ("gemini-2.5-flash", "Gemini 2.5 Flash", ""),
    ("gemini-flash-lite-latest", "Gemini Flash-Lite (latest)", "alias"),
    ("gemini-3.5-flash", "Gemini 3.5 Flash", ""),
    ("gemini-3.8-flash", "Gemini 3.8 Flash", "newest Flash"),
    ("gemini-flash-latest", "Gemini Flash (latest)", "alias"),
    ("gemini-3.1-pro-preview", "Gemini 3.1 Pro", "preview; usually needs a paid tier"),
    ("gemma-4-31b-it", "Gemma 4 31B (hosted)", "larger sibling of the local Gemma 4, run by Google"),
)
GEMINI_FALLBACK_MODEL = "gemini-3.5-flash-lite"


@dataclass
class LLMCall:
    """Outcome of one schema-validated LLM task. Times: ``latency_s`` is the whole task (provider check, model call,
    schema validation, the task's rule checks and any fallback to the rules); ``call_s`` is the model call whose answer
    was accepted (None when the rules answered); ``attempt_s`` is a model call whose answer was not used - it failed, or
    its answer failed the schema or rule checks (None when no model was called or its answer was used). Both are the
    span :func:`_note_gemini_call` records: the wall time around ``_call_gemini`` / ``_call_ollama``."""
    task: str
    requested: str
    provider: str                     # provider whose output was accepted
    model: str | None
    latency_s: float
    data: dict | None
    schema_valid: bool
    rule_errors: list[str] = field(default_factory=list)
    fallback_reason: str | None = None
    raw_excerpt: str | None = None
    attempted_model: str | None = None   # the model the requested provider was asked (also when the rules answered)
    call_s: float | None = None          # the model call behind the accepted answer (None: the rules answered)
    attempt_s: float | None = None       # a model call whose answer was not used (failed, or rejected by the checks)

    @property
    def used_llm(self) -> bool:
        return self.provider != "rules"

    def provenance(self) -> dict:
        """Compact record for the ledger / UI ("show provider")."""
        d = asdict(self)
        d.pop("data", None)
        return d


# ----------------------------------------------------------------------------- Gemini key (env or .env file)
_ENV_FILES = (C.ROOT / ".env", C.ROOT / "web" / ".env")
_ENV_NAMES = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL")
_FILE_ENV: dict[str, str] = {}
_FILE_SEEN: dict[str, int | None] = {}
_ENV_LOCK = threading.Lock()


def _read_env_files() -> dict[str, str]:
    """``NAME=value`` lines for the Gemini settings from ``.env`` / ``web/.env`` (re-read when a file changes).
    Only the names in ``_ENV_NAMES`` are taken; nothing is copied into ``os.environ`` and no value is logged.
    With ``LABELTWIN_GEMINI=off`` the files are not even opened (the key never enters this process)."""
    if gemini_switched_off():
        return {}
    with _ENV_LOCK:
        changed = False
        for path in _ENV_FILES:
            try:
                mt: int | None = path.stat().st_mtime_ns
            except OSError:
                mt = None
            if _FILE_SEEN.get(str(path), -1) != mt:
                _FILE_SEEN[str(path)] = mt
                changed = True
        if changed:
            found: dict[str, str] = {}
            for path in _ENV_FILES:           # the project-root .env wins over web/.env
                try:
                    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
                except OSError:
                    continue
                for raw in lines:
                    m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", raw)
                    if not m or m.group(1) not in _ENV_NAMES or m.group(1) in found:
                        continue
                    val = m.group(2)
                    if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
                        val = val[1:-1]
                    else:
                        val = re.split(r"\s+#", val, maxsplit=1)[0].strip()
                    if val:
                        found[m.group(1)] = val
            _FILE_ENV.clear()
            _FILE_ENV.update(found)
        return dict(_FILE_ENV)


def _env(name: str) -> str | None:
    return (os.environ.get(name) or "").strip() or _read_env_files().get(name)


def gemini_switched_off() -> bool:
    """``LABELTWIN_GEMINI=off``: Gemini is never used, whatever key is configured (the test suites set it)."""
    return os.environ.get("LABELTWIN_GEMINI", "").strip().lower() in ("off", "0", "false", "no")


def gemini_key() -> str | None:
    """The Gemini API key, or None. Environment first, then ``.env`` / ``web/.env``. ``LABELTWIN_GEMINI=off``
    disables Gemini whatever is configured (the test suites set it: tests never call a cloud model)."""
    if gemini_switched_off():
        return None
    return _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY")


def gemini_configured() -> bool:
    return bool(gemini_key())


_SECRET_RES = (
    (re.compile(r"(?i)\b(api[_-]?key\s*[:=]\s*)[^\s'\",;)\]}>\[]+"), r"\1[key]"),   # "api_key:AIza..." (403 suspended)
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "[key]"),                                # anything shaped like a Google key
    (re.compile(r"(?i)([?&]key=)[^&\s'\"]+"), r"\1[key]"),                           # "?key=..." in an echoed URL
)


def scrub_secret(text: Any) -> str:
    """``text`` without the Gemini key: the configured key's value and anything shaped like a Google API key become
    ``[key]``. Every Gemini error goes through this (in :class:`GeminiError`) before it is stored, logged or sent to the
    browser - Google echoes the key in some errors (403 CONSUMER_SUSPENDED: "Consumer 'api_key:AIza...' ...")."""
    s = "" if text is None else str(text)
    if not s:
        return s
    key = gemini_key()
    if key and len(key) >= 8:
        s = s.replace(key, "[key]")
    for rx, rep in _SECRET_RES:
        s = rx.sub(rep, s)
    return s


def _scrub_obj(obj: Any) -> Any:
    """:func:`scrub_secret` applied to every string in a JSON-like structure (keys included)."""
    if isinstance(obj, str):
        return scrub_secret(obj)
    if isinstance(obj, dict):
        return {_scrub_obj(k): _scrub_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_scrub_obj(v) for v in obj]
    return obj


# ----------------------------------------------------------------------------- small helpers
_WALL0, _PERF0 = time.time(), time.perf_counter()


def _now() -> float:
    """Epoch seconds with perf_counter resolution. ``time.time()`` moves in 15.6 ms steps on Windows (Python < 3.13):
    too coarse to tell which came last, a model check or a language task right after it."""
    return _WALL0 + (time.perf_counter() - _PERF0)


def _read_json_file(path: Path) -> Any:
    """JSON from ``path``, or None. Retried briefly when the file is being written this very moment: on Windows a file
    being replaced can refuse to open for a few milliseconds, and when the atomic replace keeps failing
    (C.write_json writes in place then) a read can catch it half-written."""
    for attempt in range(4):
        try:
            return C.read_json(path)
        except FileNotFoundError:
            return None
        except (PermissionError, ValueError):
            if attempt < 3:
                C.pause(0.02 * (attempt + 1))
        except OSError:
            return None
    return None


# ----------------------------------------------------------------------------- settings chosen in the Studio
_SETTINGS_LOCK = threading.Lock()


def read_settings() -> dict:
    s = _read_json_file(SETTINGS_PATH)
    return s if isinstance(s, dict) else {}


def write_settings(**changes: Any) -> dict:
    """Merge ``changes`` (``default_provider``, ``gemini_model``) into ``out/llm/settings.json``. One writer at a time
    (read-modify-write under a lock); the file is replaced atomically, so a reader never sees half of it."""
    with _SETTINGS_LOCK:
        s = read_settings()
        s.update({k: v for k, v in changes.items() if v is not None})
        s["updated"] = C.utc_now()
        C.write_json(SETTINGS_PATH, s)
        return s


# ----------------------------------------------------------------------------- provider selection
def read_probe() -> dict | None:
    d = _read_json_file(PROBE_PATH)
    return d if isinstance(d, dict) else None


def default_provider() -> str:
    """``LABELTWIN_LLM`` env var, else the provider last chosen in the Studio, else Gemini when its key works (fastest),
    else the Ollama probe's recommendation (if that was Gemini, which does not work now: local Gemma 4 when Ollama
    answers, else rules), else ``rules``. Gemini is never the default without a key, or with a key Google rejected."""
    env = os.environ.get("LABELTWIN_LLM", "").strip().lower()
    if env in PROVIDERS and (env != "gemini" or gemini_configured()):
        return env
    chosen = str(read_settings().get("default_provider") or "").lower()
    if chosen in PROVIDERS and (chosen != "gemini" or (gemini_configured() and not gemini_key_rejected())):
        return chosen
    if gemini_usable():
        return "gemini"
    rec = (read_probe() or {}).get("recommended_default")
    if rec == "gemini":
        return "ollama" if _ollama_answers() else "rules"
    return rec if rec in PROVIDERS else "rules"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A keyed request never follows a redirect: urllib would re-send the x-goog-api-key header to the new host.
    The 3xx answer becomes an HTTPError instead."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ARG002, PLR0913
        return None


_KEYED_OPENER = urllib.request.build_opener(_NoRedirect())


def _http_json(url: str, payload: dict | None, timeout: float, headers: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    open_ = _KEYED_OPENER.open if headers else urllib.request.urlopen    # headers = the Gemini key
    with open_(req, timeout=timeout) as resp:   # noqa: S310 - fixed local/Google URLs
        return json.loads(resp.read().decode("utf-8"))


def ollama_tags(timeout: float = 5.0, url: str | None = None) -> list[str] | None:
    """Model names served by Ollama, or ``None`` if the server does not answer in time."""
    try:
        return [m["name"] for m in _http_json(f"{url or OLLAMA_URL}/api/tags", None, timeout).get("models", [])]
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return None


_OLLAMA_UP: dict[str, float] = {"t": 0.0, "up": 0.0}


def _ollama_answers() -> bool:
    """Does local Ollama answer with the configured model (1 s timeout, remembered for 15 s)?"""
    now = time.monotonic()
    if not _OLLAMA_UP["t"] or now - _OLLAMA_UP["t"] > 15:
        try:
            tags = ollama_tags(timeout=1.0)
        except Exception:  # noqa: BLE001 - a liveness check never raises
            tags = None
        base = OLLAMA_MODEL.split(":")[0]
        _OLLAMA_UP.update(t=now, up=1.0 if tags and any(t.split(":")[0] == base for t in tags) else 0.0)
    return bool(_OLLAMA_UP["up"])


# ----------------------------------------------------------------------------- provider calls
def _strip_fences(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    return m.group(1) if m else text


def _call_ollama(system: str, prompt: str, schema: dict, timeout: float, url: str | None = None,
                 model: str | None = None) -> tuple[str, str]:
    payload = {"model": model or OLLAMA_MODEL, "stream": False, "format": schema, "keep_alive": "15m",
               "think": False,     # thinking models would spend the token budget on reasoning, not JSON
               "options": {"temperature": 0, "seed": 7, "num_predict": 1200},
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    res = _http_json(f"{url or OLLAMA_URL}/api/chat", payload, timeout)
    return res.get("message", {}).get("content", ""), res.get("model", model or OLLAMA_MODEL)


class GeminiError(RuntimeError):
    """A Gemini call that did not produce an answer. ``kind``: auth, retired, quota, rate, timeout, server, network,
    blocked, incomplete, bad_request. The message never contains the key: it is scrubbed here, where every Gemini
    error passes. ``retry_after``: seconds Google asked to wait before the next request (rate limits), if it said."""

    def __init__(self, kind: str, message: str, retry_after: float | None = None):
        super().__init__(scrub_secret(message))
        self.kind = kind
        self.retry_after = retry_after


_GEMINI_CAPS: dict[str, dict[str, bool]] = {}   # model -> request features it rejected (learned from HTTP 400)
_GEMINI_NO_SCHEMA: set[str] = set()             # "model#schema" pairs whose responseJsonSchema was rejected
_GEMINI_SEEN: dict[str, dict] = {}              # model -> outcome of the last language task on it (see _note_gemini_call)
_GEMINI_KEY_STATE: dict[str, Any] = {}          # did the last language task show that Google accepts / rejects the key?
_GEMINI_LOCK = threading.Lock()
_PROBING = threading.Lock()                     # held while probe_gemini runs (start-up check or "Re-check models")


def _gemini_family(model: str) -> str:
    m = model.lower()
    if m.startswith("gemma"):
        return "gemma"
    if m.startswith("gemini-2.5-pro"):
        return "2-pro"
    if m.startswith("gemini-2"):
        return "2"
    return "3"            # gemini-3.x, gemini-4, gemini-*-latest aliases


def _gemini_schema(node: Any) -> Any:
    """Gemini's constrained decoding treats ``{"enum": [..., null]}`` as "pick one of the strings" and never answers
    null (measured: an unstated market became "US" / "EU"); rewrite it as ``anyOf: [{enum}, {type: null}]``.
    Only the request schema changes: answers are still validated against the task's original schema."""
    if isinstance(node, dict):
        out = {k: _gemini_schema(v) for k, v in node.items()}
        enum = node.get("enum")
        if isinstance(enum, list) and None in enum:
            vals = [v for v in enum if v is not None]
            kinds = sorted({"string" if isinstance(v, str) else "boolean" if isinstance(v, bool)
                            else "integer" if isinstance(v, int) else "number" for v in vals})
            rest = {k: v for k, v in out.items() if k not in ("enum", "type")}
            return {**rest, "anyOf": [{"type": kinds[0] if len(kinds) == 1 else kinds, "enum": vals}, {"type": "null"}]}
        return out
    if isinstance(node, list):
        return [_gemini_schema(v) for v in node]
    return node


def _gemini_payload(model: str, system: str, prompt: str, schema: dict, caps: dict[str, bool]) -> dict:
    fam = _gemini_family(model)
    gen: dict[str, Any] = {"responseMimeType": "application/json", "candidateCount": 1}
    if caps.get("schema", True):
        gen["responseJsonSchema"] = _gemini_schema(schema)   # structured output: decoding constrained to the schema
    else:
        prompt = prompt + "\n\nAnswer with JSON only, matching this JSON schema:\n" + json.dumps(schema)
    if caps.get("thinking", True):
        if fam == "2":
            gen["thinkingConfig"] = {"thinkingBudget": 0}     # extraction needs no reasoning tokens: ~1 s answers
        elif fam == "2-pro":
            gen["thinkingConfig"] = {"thinkingBudget": 128}   # the smallest budget a 2.5 Pro accepts
        elif fam == "3":
            gen["thinkingConfig"] = {"thinkingLevel": "low"}
    if fam != "3":
        gen["temperature"] = 0     # Gemini 3 models are tuned for their default temperature
    payload: dict[str, Any] = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gen}
    if fam != "gemma" and caps.get("system", True):
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    else:
        payload["contents"][0]["parts"][0]["text"] = f"{system}\n\n{prompt}"
    return payload


class _GoogleError(NamedTuple):
    status: int
    message: str             # first line of Google's message, key removed, at most 240 characters
    retry_s: float | None    # RetryInfo.retryDelay (or "Please retry in N s" in the message)
    quota: str | None        # "none" = no free-tier quota (limit 0), "day" = a per-day quota used up, "minute", None
    reason: str | None       # ErrorInfo.reason, e.g. API_KEY_INVALID, API_KEY_EXPIRED, CONSUMER_SUSPENDED


def _gemini_error(exc: urllib.error.HTTPError) -> _GoogleError:
    """Google's error body, read once and scrubbed of the key before anything else sees it."""
    try:
        err = json.loads(exc.read().decode("utf-8", "replace")).get("error", {})
    except (ValueError, OSError, AttributeError, http.client.HTTPException):
        err = {}
    if not isinstance(err, dict):
        err = {}
    full = scrub_secret(err.get("message") or getattr(exc, "reason", "") or "")
    retry: float | None = None
    quota: str | None = None
    reason: str | None = None
    for d in err.get("details") or []:
        if not isinstance(d, dict):
            continue
        t = str(d.get("@type", ""))
        if t.endswith("RetryInfo"):
            m = re.match(r"([\d.]+)s", str(d.get("retryDelay", "")))
            retry = float(m.group(1)) if m else None
        elif t.endswith("QuotaFailure"):
            vs = [v for v in d.get("violations") or [] if isinstance(v, dict)]
            if any(str(v.get("quotaValue", "")).strip() == "0" for v in vs):
                quota = "none"
            elif quota is None:
                quota = "day" if any("PerDay" in str(v.get("quotaId", "")) for v in vs) else "minute"
        elif t.endswith("ErrorInfo") and d.get("reason"):
            reason = str(d["reason"])
    if re.search(r"\blimit:\s*0\b", full):       # proto3 JSON leaves out quotaValue 0; the message still says "limit: 0"
        quota = "none"
    if retry is None:
        m = re.search(r"retry in ([\d.]+)\s*s", full, re.I)
        retry = float(m.group(1)) if m else None
    lines = full.strip().splitlines()
    return _GoogleError(int(getattr(exc, "code", 0) or 0), lines[0][:240] if lines else "", retry, quota, reason)


def _key_problem(g: _GoogleError) -> str | None:
    """An invalid or expired key comes back as HTTP 400 INVALID_ARGUMENT (ErrorInfo reason API_KEY_INVALID /
    API_KEY_EXPIRED), not 401/403: the fixed text to report, or None when the 400 is about something else."""
    low = g.message.lower()
    if g.reason == "API_KEY_EXPIRED" or (low.startswith("api key") and "expired" in low):
        return "the API key has expired (renew GEMINI_API_KEY)"
    if (g.reason or "").startswith("API_KEY") or low.startswith("api key"):
        return "the API key was rejected (check GEMINI_API_KEY)"
    return None


def _call_gemini(system: str, prompt: str, schema: dict, timeout: float, model: str | None = None) -> tuple[str, str]:
    """One structured-output call. Learns per model which request features it rejects (HTTP 400) and retries
    without them; retries once on a short rate-limit wait or a 5xx; raises :class:`GeminiError` otherwise
    (also for a dropped connection). Records nothing: :func:`run_json` and the model check record the outcome."""
    key = gemini_key()
    if not key:
        if gemini_switched_off():
            raise GeminiError("auth", "Gemini switched off (LABELTWIN_GEMINI=off) — Gemini is never called")
        raise GeminiError("auth", "no Gemini API key configured (GEMINI_API_KEY in .env) — Gemini is never called without it")
    model = model or selected_gemini_model()
    deadline = time.perf_counter() + timeout
    retried_wait = False
    schema_key = f"{model}#{hash(json.dumps(schema, sort_keys=True))}"
    for _attempt in range(6):
        caps = dict(_GEMINI_CAPS.setdefault(model, {}))
        caps["schema"] = schema_key not in _GEMINI_NO_SCHEMA
        payload = _gemini_payload(model, system, prompt, schema, caps)
        left = deadline - time.perf_counter()
        if left <= 0.5:
            raise GeminiError("timeout", f"no answer within {timeout:.0f} s")
        try:
            res = _http_json(GEMINI_URL.format(model=model), payload, left, headers={"x-goog-api-key": key})
        except urllib.error.HTTPError as exc:
            g = _gemini_error(exc)
            status, msg, low = g.status, g.message, g.message.lower()
            if status == 400:
                bad_key = _key_problem(g)
                if bad_key:
                    raise GeminiError("auth", bad_key) from None
                if "thinking" in low and caps.get("thinking", True):
                    _GEMINI_CAPS[model]["thinking"] = False
                    continue
                if ("schema" in low or "response_json" in low or "responsejson" in low) and caps["schema"]:
                    _GEMINI_NO_SCHEMA.add(schema_key)     # this schema only: the JSON schema goes into the prompt
                    continue
                if ("system" in low or "developer instruction" in low) and caps.get("system", True):
                    _GEMINI_CAPS[model]["system"] = False
                    continue
                raise GeminiError("bad_request", f"request rejected: {msg}") from None
            if status in (401, 403):
                raise GeminiError("auth", f"the API key was rejected (HTTP {status}{', ' + g.reason if g.reason else ''})"
                                          " — check GEMINI_API_KEY") from None
            if status == 404:
                raise GeminiError("retired", "this model is not available to this key") from None
            if status == 429:
                if g.quota == "none":
                    raise GeminiError("quota", "no free-tier quota for this model on this key") from None
                if g.quota == "day":
                    raise GeminiError("quota", "daily free-tier quota used up") from None
                if g.retry_s is not None and g.retry_s <= 8 and not retried_wait and deadline - time.perf_counter() > g.retry_s + 2:
                    retried_wait = True
                    time.sleep(g.retry_s + 0.3)
                    continue
                if "exceeded your current quota" in low and g.retry_s is None and g.quota is None:
                    raise GeminiError("quota", "no free-tier quota for this model on this key") from None
                raise GeminiError("rate", "rate limit reached" + (f" — free again in {g.retry_s:.0f} s" if g.retry_s else ""),
                                  retry_after=g.retry_s) from None
            if status >= 500 and not retried_wait and deadline - time.perf_counter() > 3:
                retried_wait = True
                time.sleep(1.2)
                continue
            if status >= 500:
                raise GeminiError("server", f"Google server error (HTTP {status})" + (f" — {msg}" if msg else "")) from None
            raise GeminiError("server", f"unexpected answer from Google (HTTP {status})") from None
        except (TimeoutError, socket.timeout):
            raise GeminiError("timeout", f"no answer within {timeout:.0f} s") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise GeminiError("timeout", f"no answer within {timeout:.0f} s") from None
            raise GeminiError("network", f"Google API not reachable ({exc.reason})") from None
        except (OSError, http.client.HTTPException) as exc:     # connection dropped / reset / SSL EOF / IncompleteRead
            raise GeminiError("network", f"connection to Google dropped ({type(exc).__name__})") from None
        except ValueError:                                       # a 200 whose body is not JSON (e.g. a proxy page)
            raise GeminiError("network", "unreadable answer from Google (not JSON)") from None
        cands = res.get("candidates") or []
        if not cands:
            block = (res.get("promptFeedback") or {}).get("blockReason")
            raise GeminiError("blocked", f"no answer (prompt blocked: {block})" if block else "empty answer")
        cand = cands[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
        if not text.strip():
            raise GeminiError("incomplete", f"empty answer (finish reason {cand.get('finishReason')})")
        if cand.get("finishReason") not in (None, "STOP"):
            raise GeminiError("incomplete", f"answer cut off (finish reason {cand.get('finishReason')})")
        return text, res.get("modelVersion") or model
    raise GeminiError("bad_request", f"{model} rejected every request variant")


def _note_gemini_call(model: str, ok: bool, latency_s: float | None, kind: str | None = None,
                      error: str | None = None, retry_after: float | None = None) -> None:
    """Remember the outcome of a language task on ``model`` (in memory, per API process): ``ok`` = Google answered
    and the answer passed the checks; otherwise ``kind`` says why not ("wrong" = answered, but rejected by the
    task's checks). Transient kinds carry an expiry (``retry_after``, epoch seconds)."""
    kid = gemini_key_id()
    if not kid or not model:
        return
    now = _now()
    entry: dict[str, Any] = {"key_id": kid, "t": now, "ts": C.utc_now(), "ok": ok, "latency_s": latency_s,
                             "kind": None if ok else kind, "error": None if ok else scrub_secret(error) or None,
                             "retry_after": None}
    if not ok and kind in GEMINI_RETRY_S:
        wait_s = retry_after if (kind == "rate" and retry_after) else GEMINI_RETRY_S[kind]
        entry["retry_after"] = now + max(1.0, float(wait_s))
    with _GEMINI_LOCK:
        _GEMINI_SEEN[model] = entry
        if ok or kind == "wrong":            # Google answered: it accepts the key
            _GEMINI_KEY_STATE.clear()
            _GEMINI_KEY_STATE.update(key_id=kid, t=now, ok=True)
        elif kind == "auth":
            _GEMINI_KEY_STATE.clear()
            _GEMINI_KEY_STATE.update(key_id=kid, t=now, ok=False, error=entry["error"])


def validate(data: Any, schema: dict) -> list[str]:
    """JSON-schema errors (empty list = valid)."""
    v = jsonschema.Draft202012Validator(schema)
    return [f"{'/'.join(str(p) for p in e.path) or '<root>'}: {e.message}" for e in v.iter_errors(data)]


class _Unavailable(RuntimeError):
    """The requested local provider is not running (the message is the fallback reason)."""


def run_json(task: str, system: str, prompt: str, schema: dict, rules_fn: Callable[[], dict],
             check_fn: Callable[[dict], list[str]] | None = None, provider: str | None = None,
             timeout: float | None = None) -> LLMCall:
    """Run one language-understanding task with schema validation, rule checks and fallback. The model call is timed on
    its own (``took``: the wall time around ``_call_gemini`` / ``_call_ollama``, the span :func:`_note_gemini_call`
    records): it becomes ``call_s`` when its answer is accepted, ``attempt_s`` when the call failed or its answer was
    rejected and the rules answered instead. ``latency_s`` is the whole task."""
    requested, _, model_override = (provider or default_provider()).strip().partition(":")
    requested = requested.lower()
    t0 = time.perf_counter()
    reason, raw, model, attempted, t_call, took = None, None, None, None, None, None
    if requested in ("ollama", "gemini"):
        try:
            if requested == "ollama":
                attempted = model_override or OLLAMA_MODEL
                if ollama_tags(timeout=3.0) is None:
                    raise _Unavailable(f"Ollama server not reachable at {OLLAMA_URL}")
                t_call = time.perf_counter()
                text, model = _call_ollama(system, prompt, schema, timeout or DEFAULT_TIMEOUT_S,
                                           model=model_override or None)
            else:
                attempted = model_override or selected_gemini_model()
                t_call = time.perf_counter()
                try:
                    text, model = _call_gemini(system, prompt, schema, timeout or GEMINI_TIMEOUT_S, model=attempted)
                except GeminiError as exc:
                    took = round(time.perf_counter() - t_call, 2)
                    _note_gemini_call(attempted, False, took, kind=exc.kind, error=str(exc),
                                      retry_after=exc.retry_after)
                    raise
            took = round(time.perf_counter() - t_call, 2)
            raw = text[:600]
            data = json.loads(_strip_fences(text))
            errs = validate(data, schema)
            if errs:
                reason = "schema validation failed: " + "; ".join(errs[:3])
            else:
                rule_errs = check_fn(data) if check_fn else []
                if rule_errs:
                    reason = "rule checks rejected the LLM output: " + "; ".join(rule_errs[:3])
                else:
                    if requested == "gemini":
                        _note_gemini_call(attempted, True, took)
                    return LLMCall(task, requested, requested, model, round(time.perf_counter() - t0, 2), data,
                                   True, [], None, raw, attempted_model=attempted, call_s=took)
        except json.JSONDecodeError as exc:
            reason = f"output is not JSON ({exc.msg})"
        except GeminiError as exc:
            reason = f"Gemini {exc.kind}: {exc}"
        except _Unavailable as exc:
            reason = str(exc)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = f"{requested} unavailable or timed out: {exc}"
        except Exception as exc:  # noqa: BLE001 - any provider failure falls back to rules
            reason = f"{requested} failed: {type(exc).__name__}: {exc}"
        if took is None and t_call is not None:     # the model call itself failed (no answer): it still took this long
            took = round(time.perf_counter() - t_call, 2)
        if requested == "gemini" and raw is not None and reason:     # Google answered; the checks rejected it
            _note_gemini_call(attempted, False, took, kind="wrong", error=reason)
    elif requested != "rules":
        reason = f"unknown provider '{requested}'"
    reason = scrub_secret(reason) if reason else reason
    data = rules_fn()
    errs = validate(data, schema)
    rule_errs = check_fn(data) if check_fn and not errs else []
    # the rules answered: no model call behind this answer (call_s None); the model call that was not used, if one was
    # made, is the attempt (the "LLM attempt N s" pill)
    return LLMCall(task, requested, "rules", "deterministic rules", round(time.perf_counter() - t0, 2), data,
                   not errs, rule_errs, reason, raw, attempted_model=attempted, attempt_s=took)


# ----------------------------------------------------------------------------- probe
PROBE_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["change_order", "field", "from_value", "to_value", "unit"],
                "properties": {"change_order": {"type": ["string", "null"]}, "field": {"type": "string"},
                               "from_value": {"type": "integer"}, "to_value": {"type": "integer"},
                               "unit": {"type": "string"}}}
PROBE_PROMPT = ("Extract the change from this request as JSON with keys change_order, field, from_value, "
                "to_value, unit. Request: 'Implement approved change CO-0002: extend shelf life from 36 to "
                "60 months'.")
PROBE_SYSTEM = "You extract structured data. Answer with JSON only."


def _probe_answer_ok(text: str) -> tuple[bool, list[str], Any]:
    data = json.loads(_strip_fences(text))
    errs = validate(data, PROBE_SCHEMA)
    ok = (not errs and data.get("change_order") == "CO-0002" and data.get("from_value") == 36
          and data.get("to_value") == 60)
    return ok, errs, data


def _find_ollama() -> str | None:
    exe = shutil.which("ollama")
    if exe:
        return exe
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return str(cand) if cand.exists() else None


def start_ollama(wait_s: float = 60.0) -> dict:
    """Start ``ollama serve`` detached and wait (bounded) until /api/tags answers."""
    exe = _find_ollama()
    if not exe:
        return {"started": False, "reason": "ollama executable not found"}
    log = PROBE_PATH.parent / "ollama_serve.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    with open(log, "ab") as fh:
        subprocess.Popen([exe, "serve"], stdout=fh, stderr=fh, stdin=subprocess.DEVNULL,  # noqa: S603
                         creationflags=flags, close_fds=True)
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < wait_s:
        if ollama_tags(timeout=3.0) is not None:
            return {"started": True, "wait_s": round(time.perf_counter() - t0, 1)}
        time.sleep(2.0)
    return {"started": False, "reason": f"server did not answer within {wait_s:.0f} s"}


def probe(model: str | None = None, timeout_s: float = 240.0, start_server: bool = True) -> dict:
    """Probe local Ollama (5 s), optionally start it (<= 60 s), send ONE short JSON-mode prompt."""
    model = model or OLLAMA_MODEL
    res: dict[str, Any] = {"ts": C.utc_now(), "ollama_url": OLLAMA_URL, "model": model,
                           "gemini_key_present": gemini_configured()}
    t0 = time.perf_counter()
    tags = ollama_tags(timeout=5.0)
    res["server_up_initially"] = tags is not None
    if tags is None and start_server:
        res["start"] = start_ollama(60.0)
        tags = ollama_tags(timeout=5.0)
    res["server_up"] = tags is not None
    res["models"] = tags or []
    res["model_present"] = bool(tags) and any(t == model or t.split(":")[0] == model.split(":")[0] and
                                              t.endswith(model.split(":")[-1]) for t in tags)
    if res["server_up"] and res["model_present"]:
        t1 = time.perf_counter()
        try:
            text, _ = _call_ollama(PROBE_SYSTEM, PROBE_PROMPT, PROBE_SCHEMA, timeout_s, model=model)
            res["latency_s"] = round(time.perf_counter() - t1, 1)
            res["raw"] = text[:400]
            ok, errs, data = _probe_answer_ok(text)
            res["json_valid"] = not errs
            res["schema_errors"] = errs
            res["answer"] = data
            res["answer_correct"] = ok
        except Exception as exc:  # noqa: BLE001
            res["latency_s"] = round(time.perf_counter() - t1, 1)
            res["json_valid"] = False
            res["error"] = f"{type(exc).__name__}: {exc}"
    ok = bool(res.get("json_valid")) and res.get("latency_s", 1e9) <= SLOW_LIMIT_S
    why = ("Ollama server unavailable" if not res["server_up"] else
           f"model {model} not installed" if not res["model_present"] else
           f"probe call failed ({res.get('error', 'invalid JSON')})" if not res.get("json_valid") else
           f"too slow for an interactive demo ({res['latency_s']} s > {SLOW_LIMIT_S:.0f} s)")
    if ok:      # recommended_default and decision always say the same thing
        res["recommended_default"] = "ollama"
        res["decision"] = f"local Ollama answered valid JSON within {SLOW_LIMIT_S:.0f} s — used as default LLM"
    elif gemini_usable():
        res["recommended_default"] = "gemini"
        res["decision"] = f"Gemini API (cloud) as default — local Ollama not used: {why}"
    else:
        res["recommended_default"] = "rules"
        res["decision"] = f"keeping the deterministic 'rules' provider as default: {why}"
    res["total_s"] = round(time.perf_counter() - t0, 1)
    C.write_json(PROBE_PATH, res)
    return res


# ----------------------------------------------------------------------------- Gemini models: list, probe, status
_CATALOG = {m: (name, note) for m, name, note in GEMINI_CATALOG}
_VERSION_SUFFIX = re.compile(r"-(?:\d{3}|preview-\d{2}-\d{2,4}|latest)$")   # -001, -preview-09-2025, -preview-05-20, -latest


def gemini_display_name(model: str | None) -> str:
    """"Gemini 3.5 Flash-Lite" for a catalog id, also with a version suffix ("gemini-2.5-flash-001"); any other id is
    shown as it is (gemini-2.5-flash-lite is not "Gemini 2.5 Flash")."""
    if not model:
        return "Gemini"
    m = model.removeprefix("models/")
    if m in _CATALOG:
        return _CATALOG[m][0]
    base = _VERSION_SUFFIX.sub("", m)
    if base != m:
        for cand in (base, base + "-preview"):
            if cand in _CATALOG:
                return _CATALOG[cand][0]
    return m


def gemini_list_models(timeout: float = 15.0) -> list[str]:
    """Text models the key may call (models.list; generateContent). Errors carry fixed texts, never Google's."""
    key = gemini_key()
    if not key:
        raise GeminiError("auth", "no Gemini API key configured")
    out: list[str] = []
    token = ""
    for _page in range(5):
        url = f"{GEMINI_API}/models?pageSize=1000" + (f"&pageToken={token}" if token else "")
        try:
            res = _http_json(url, None, timeout, headers={"x-goog-api-key": key})
        except urllib.error.HTTPError as exc:
            g = _gemini_error(exc)
            if g.status in (400, 401, 403):
                raise GeminiError("auth", f"the API key was rejected (HTTP {g.status}{', ' + g.reason if g.reason else ''})"
                                          " — check GEMINI_API_KEY") from None
            if g.status == 429:
                raise GeminiError("rate", "model list rate-limited (HTTP 429)", retry_after=g.retry_s) from None
            raise GeminiError("server", f"Google server error (HTTP {g.status}) — the model list failed"
                              if g.status >= 500 else f"unexpected answer from Google (HTTP {g.status})") from None
        except (TimeoutError, socket.timeout):
            raise GeminiError("timeout", f"the model list did not come within {timeout:.0f} s") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise GeminiError("timeout", f"the model list did not come within {timeout:.0f} s") from None
            raise GeminiError("network", f"Google API not reachable ({exc.reason})") from None
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise GeminiError("network", f"connection to Google dropped ({type(exc).__name__})") from None
        out += [m["name"].removeprefix("models/") for m in res.get("models", [])
                if "generateContent" in (m.get("supportedGenerationMethods") or [])]
        token = res.get("nextPageToken") or ""
        if not token:
            break
    return out


def read_gemini_probe() -> dict | None:
    d = _read_json_file(GEMINI_PROBE_PATH)
    return d if isinstance(d, dict) else None


def _probe_one(model: str, timeout_s: float) -> dict:
    """Check one model with the short probe task. The row records its own outcome (ok, or the failure kind - "wrong"
    for an answer that fails the check), the check latency and when it finished (``t``)."""
    name, note = _CATALOG.get(model, (model, ""))
    row: dict[str, Any] = {"id": model, "label": name, "note": note, "kind": None, "error": None}
    t0 = time.perf_counter()
    try:
        text, version = _call_gemini(PROBE_SYSTEM, PROBE_PROMPT, PROBE_SCHEMA, timeout_s, model=model)
        row["latency_s"] = round(time.perf_counter() - t0, 2)
        row["version"] = version
        try:
            ok, errs, _data = _probe_answer_ok(text)
            row["ok"] = ok
            if not ok:
                row["kind"], row["error"] = "wrong", ("schema: " + "; ".join(errs[:2])) if errs else "wrong answer"
        except (ValueError, TypeError, AttributeError) as exc:      # json.JSONDecodeError is a ValueError
            row.update(ok=False, kind="wrong", error=f"not JSON ({exc})")
    except GeminiError as exc:
        row.update(ok=False, kind=exc.kind, error=str(exc), latency_s=round(time.perf_counter() - t0, 2))
        if exc.kind == "rate" and exc.retry_after:
            row["retry_s"] = exc.retry_after
    except Exception as exc:  # noqa: BLE001 - one model's dropped connection must not abort the whole check
        row.update(ok=False, kind="network", error=scrub_secret(f"connection to Google dropped ({type(exc).__name__})"),
                   latency_s=round(time.perf_counter() - t0, 2))
    row["t"] = _now()
    return row


def _check_failure_until(r: dict, t_check: float) -> float | None:
    """When a short-lived failure found by the model check (rate, timeout, server, network) stops counting (epoch
    seconds); None for a model that passed or failed for a lasting reason."""
    kind = r.get("kind")
    if r.get("ok") or kind not in GEMINI_RETRY_S:
        return None
    wait_s = r.get("retry_s") if kind == "rate" and r.get("retry_s") else GEMINI_RETRY_S[kind]
    return t_check + max(1.0, float(wait_s))


def _probe_all(models: list[str], timeout_s: float) -> list[dict]:
    """Check every model at once (one thread each) under one overall deadline: a check takes about one
    ``timeout_s`` however many models there are. A model still running at the deadline counts as a timeout."""
    if not models:
        return []
    t0 = time.perf_counter()
    pool = ThreadPoolExecutor(max_workers=len(models), thread_name_prefix="gemini-check")
    try:
        futs = [pool.submit(_probe_one, m, timeout_s) for m in models]
        done, _late = wait(futs, timeout=timeout_s + 5.0)
        rows = []
        for m, f in zip(models, futs):
            name, note = _CATALOG.get(m, (m, ""))
            if f in done:
                try:
                    rows.append(f.result())
                    continue
                except Exception as exc:  # noqa: BLE001 - _probe_one catches everything; this is a last resort
                    kind, error = "network", scrub_secret(f"connection to Google dropped ({type(exc).__name__})")
            else:
                kind, error = "timeout", f"no answer within {timeout_s:.0f} s"
            rows.append({"id": m, "label": name, "note": note, "ok": False, "kind": kind, "error": error,
                         "latency_s": round(time.perf_counter() - t0, 2), "t": _now()})
        return rows
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def probe_gemini(timeout_s: float = 20.0, models: list[str] | None = None) -> dict:
    """List the key's models, then send the probe task once to every catalog model it can see (all at once,
    ``timeout_s`` each, one overall deadline: about 20 s in all). Writes ``out/llm/gemini_probe.json`` - also when
    the check fails (``error``: "kind: message"). One request per model: free-tier quotas are small.
    If a check is already running (start-up), waits for it and returns its result instead of checking twice."""
    if not _PROBING.acquire(blocking=False):
        with _PROBING:
            pass
        return read_gemini_probe() or {}
    try:
        return _probe_gemini(timeout_s, models)
    finally:
        _PROBING.release()


def _probe_gemini(timeout_s: float, models: list[str] | None) -> dict:
    res: dict[str, Any] = {"ts": C.utc_now(), "key_present": gemini_configured(), "key_id": gemini_key_id(),
                           "models": []}
    t0 = time.perf_counter()
    if not res["key_present"]:
        res["error"] = "no Gemini API key configured"
    else:
        try:
            listed = set(gemini_list_models(timeout=min(15.0, timeout_s)))
            res["listed"] = len(listed)
            want = list(dict.fromkeys(models or [m for m, _n, _x in GEMINI_CATALOG if m in listed]))
            res["models"] = _probe_all(want, timeout_s)
            res["missing"] = [m for m, _n, _x in GEMINI_CATALOG if m not in listed]
        except GeminiError as exc:
            res["error"] = f"{exc.kind}: {exc}"
        except Exception as exc:  # noqa: BLE001 - e.g. a dropped connection: record it, never abort the check
            res["error"] = f"network: connection to Google dropped ({type(exc).__name__})"
    res["total_s"] = round(time.perf_counter() - t0, 1)
    res["t_end"] = _now()
    res = _scrub_obj(res)           # no key in the file, whatever Google said (every string, one by one)
    C.write_json(GEMINI_PROBE_PATH, res)
    return res


def gemini_key_id() -> str | None:
    """Short one-way fingerprint of the key (tells whether the last model check was made with the same key)."""
    key = gemini_key()
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:10] if key else None


def gemini_probe_stale() -> bool:
    p = read_gemini_probe()
    if not p or not p.get("models") or p.get("key_id") != gemini_key_id():
        return True
    try:
        from datetime import datetime, timezone
        ts = datetime.fromisoformat(str(p["ts"]).replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - ts).total_seconds() > GEMINI_PROBE_MAX_AGE_S
    except (KeyError, ValueError, TypeError):
        return True


def _probe_end_t(p: dict) -> float:
    """When the model check ended (epoch seconds); older files have only the start time and the duration."""
    t = p.get("t_end")
    if isinstance(t, (int, float)):
        return float(t)
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(p["ts"]).replace("Z", "+00:00")).timestamp() + float(p.get("total_s") or 0)
    except (KeyError, ValueError, TypeError):
        return 0.0


def _iso(epoch: float) -> str:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(epoch, _dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _key_state() -> dict:
    kid = gemini_key_id()
    with _GEMINI_LOCK:
        return dict(_GEMINI_KEY_STATE) if kid and _GEMINI_KEY_STATE.get("key_id") == kid else {}


def gemini_key_rejected() -> bool:
    """Google rejected the configured key: per the latest word on it - the last model check (with this key: the model
    list or every model failed with "auth") or a later language task (failed with "auth" / answered)."""
    if not gemini_configured():
        return False
    p = read_gemini_probe() or {}
    probe_says: bool | None = None
    if p.get("key_id") == gemini_key_id():
        rows = p.get("models") or []
        probe_says = str(p.get("error") or "").startswith("auth:") or (bool(rows) and all(r.get("kind") == "auth" for r in rows))
    ks = _key_state()
    if ks and (probe_says is None or ks["t"] > _probe_end_t(p)):
        return not ks.get("ok")
    return bool(probe_says)


def _merged_rows() -> list[dict]:
    """The last model check's rows (this key only), each merged with later language tasks on that model. Private keys:
    ``_avail`` usable ignoring short-lived failures (for :func:`gemini_usable`), ``_auto`` passed the check and is not
    out of quota / rejected since (for the automatic model choice). A short-lived failure found by the check itself
    (rate, timeout, server, network) counts only until its ``retry_at``; it stays shown after that, but no longer
    keeps Gemini from being usable."""
    probe_ = read_gemini_probe() or {}
    kid = gemini_key_id()
    if not kid or probe_.get("key_id") != kid:
        return []
    now, p_end = _now(), _probe_end_t(probe_)
    with _GEMINI_LOCK:
        seen = {m: dict(v) for m, v in _GEMINI_SEEN.items() if v.get("key_id") == kid}
    ks = _key_state()
    rows = []
    for r0 in probe_.get("models", []):
        r = dict(r0)
        r.setdefault("kind", None)
        r.setdefault("error", None)
        t_check = float(r.get("t") or p_end)
        check_ok = bool(r.get("ok"))
        r["check_ok"] = check_ok
        avail = auto = check_ok
        until = _check_failure_until(r, t_check)
        r.pop("retry_s", None)
        if until is not None:
            if now < until:
                r["retry_at"] = _iso(until)
            else:
                avail = True        # the check's short-lived failure has lapsed: Gemini may be the default again
        s = seen.get(r["id"])
        last_t = 0.0
        if s:
            last_t = s["t"]
            r.update(last_at=s["ts"], last_s=s.get("latency_s"), last_ok=s["ok"], last_kind=s.get("kind"))
            key_ok_since = s.get("kind") == "auth" and ks.get("ok") and ks["t"] > s["t"]   # another task got in since
            if s["t"] > t_check and not key_ok_since:  # newer than this model's check: it says how the model is now
                if s["ok"]:
                    r.update(ok=True, kind=None, error=None)
                    r.pop("retry_at", None)
                    if not check_ok and r0.get("kind") != "wrong":
                        r["latency_s"] = None      # the check got no answer: it measured no speed (never a task's)
                    avail = True
                elif s.get("kind") in GEMINI_LASTING_KINDS:
                    r.update(ok=False, kind=s["kind"], error=s.get("error"))
                    r.pop("retry_at", None)
                    avail = auto = False
                elif s.get("kind") in GEMINI_TRANSIENT_KINDS and now < (s.get("retry_after") or 0):
                    r.update(ok=False, kind=s["kind"], error=s.get("error"), retry_at=_iso(s["retry_after"]))
        if ks and not ks.get("ok") and ks["t"] > max(t_check, last_t):   # the key itself was rejected since
            r.update(ok=False, kind="auth", error=ks.get("error") or "the API key was rejected")
            r.pop("retry_at", None)
            avail = auto = False
        r["_avail"], r["_auto"] = avail, auto
        rows.append(r)
    return rows


def _gemini_rows() -> list[dict]:
    """Rows for the Studio: ``ok`` / ``kind`` / ``error`` = can the model answer now; ``latency_s`` = the CHECK latency
    (None for a model that answers tasks but got no answer in the check: no speed was measured); ``check_ok`` = what the
    check found; ``last_at`` / ``last_s`` / ``last_ok`` /
    ``last_kind`` = the last language task on the model; ``retry_at`` = when a short-lived failure (rate, timeout,
    server, network - of the check or of a later task) stops counting."""
    out = []
    for r in _merged_rows():
        row = {k: v for k, v in r.items() if not k.startswith("_") and k != "t"}
        if row.get("error"):
            row["error"] = scrub_secret(row["error"])
        out.append(row)
    return out


def gemini_usable() -> bool:
    """A key is configured, Google did not reject it, and the last model check (with this key) found at least one
    working model - short-lived failures of later tasks (rate, timeout, server, network) do not count. Not checked yet
    counts as usable: the API checks in the background at start-up, and a failing call falls back to rules anyway."""
    if not gemini_configured() or gemini_key_rejected():
        return False
    p = read_gemini_probe()
    if p is None or p.get("key_id") != gemini_key_id():
        return True
    return any(r["_avail"] for r in _merged_rows())


def selected_gemini_model() -> str:
    """The Gemini model language tasks use: the Studio's choice, else ``GEMINI_MODEL``, else the first model in catalog
    order that passed the probe within 5 s, else the fastest that passed (check latency; a model out of quota or
    rejected since is skipped), else ``GEMINI_FALLBACK_MODEL``."""
    chosen = str(read_settings().get("gemini_model") or "").strip()
    if chosen:
        return chosen
    env = _env("GEMINI_MODEL")
    if env:
        return env
    order = {m: i for i, (m, _n, _x) in enumerate(GEMINI_CATALOG)}
    ok = sorted((r for r in _merged_rows() if r["_auto"]), key=lambda r: order.get(r["id"], len(order)))
    quick = [r for r in ok if (r.get("latency_s") or 1e9) <= 5.0]
    if quick:
        return quick[0]["id"]            # catalog order: a stable choice, not whichever answered fastest once
    if ok:
        return min(ok, key=lambda r: r.get("latency_s") or 1e9)["id"]
    return GEMINI_FALLBACK_MODEL


def gemini_status() -> dict:
    """For the Studio's model menu: is a key configured, which model is selected, and per catalog model whether it
    works on this key (from the last probe and later real calls) with its measured latency. No network call."""
    probe_ = read_gemini_probe() or {}
    model = selected_gemini_model() if gemini_configured() else None
    order = {m: i for i, (m, _n, _x) in enumerate(GEMINI_CATALOG)}
    rows = sorted(_gemini_rows(), key=lambda r: order.get(r["id"], len(order)))
    ids = {r["id"] for r in rows}
    for r in rows:   # "gemini-2.5-flash" answered by gemini-3.5-flash-lite: show the serving model once
        r["label"], r["note"] = _CATALOG.get(r["id"], (r.get("label") or r["id"], r.get("note") or ""))
        served = (r.get("version") or "").removeprefix("models/")
        r["served_by"] = served if served and served != r["id"] else None
        r["alias"] = bool(r["served_by"] and r["served_by"] in ids and r["id"] != model)
    same_key = probe_.get("key_id") == gemini_key_id()
    probe_error = probe_.get("error") if same_key else None
    ks = _key_state()
    if ks and not ks.get("ok") and ks["t"] > _probe_end_t(probe_):    # a language task found the key rejected since
        probe_error = f"auth: {ks.get('error') or 'the API key was rejected'}"
    return {"configured": gemini_configured(), "switched_off": gemini_switched_off(), "model": model,
            "label": gemini_display_name(model),
            "served_by": next((r["served_by"] for r in rows if r["id"] == model), None),
            "models": rows, "probed_at": probe_.get("ts") if same_key else None,
            "probe_error": scrub_secret(probe_error) if probe_error else None, "probing": _PROBING.locked()}
