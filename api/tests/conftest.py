"""Sandbox for API tests: a fresh baseline demo state under a temporary LABELTWIN_OUT - never the real out/.

The sandbox is built once per pytest process (demo-reset, about 10-20 s) before any engine module reads
``labeltwin.config.OUT``; evaluation, QA and the Ollama probe result are copied read-only from the real out/ (not the
Studio's model choice or the Gemini model check: tests start from a clean LLM environment). The sandbox is deleted
when the process ends. Language tasks use the deterministic rules provider (``LABELTWIN_LLM=rules``) and Gemini is
switched off (``LABELTWIN_GEMINI=off``, whatever key web/.env holds); on top of that every test runs with llm.py
sealed (no .env file read, any HTTP request from llm.py fails) and DNS lookups of other hosts fail: tests never call
an LLM or Google.
"""
from __future__ import annotations

import atexit
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SANDBOX = Path(tempfile.mkdtemp(prefix="lt_api_"))
OUT = SANDBOX / "out"
os.environ["LABELTWIN_OUT"] = str(OUT)
os.environ["LABELTWIN_LLM"] = "rules"
os.environ["LABELTWIN_GEMINI"] = "off"      # never call the cloud model with the key in web/.env
os.environ.setdefault("PYTHONUTF8", "1")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _bootstrap() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for sub in ("eval", "qa", "llm"):
        if (ROOT / "out" / sub).exists():   # llm: the Ollama probe only - no settings.json, no gemini_probe.json
            shutil.copytree(ROOT / "out" / sub, OUT / sub, ignore=shutil.ignore_patterns(
                "settings.json", "gemini_probe.json", "*.log", ".*.tmp") if sub == "llm" else None)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", "labeltwin", "demo-reset"], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("sandbox demo-reset failed: " + (r.stderr or r.stdout)[-2000:])


atexit.register(shutil.rmtree, SANDBOX, ignore_errors=True)   # registered first: also after a failed bootstrap
_bootstrap()


@pytest.fixture(autouse=True, scope="session")
def _no_internet():
    """No test reaches a host other than this machine: DNS lookups of any other host fail (Google included)."""
    real, me = socket.getaddrinfo, socket.gethostname()

    def guard(host, *args, **kwargs):
        h = host.decode() if isinstance(host, bytes) else str(host or "")
        if h not in ("", "localhost", "::1", "0.0.0.0", "testserver", me) and not h.startswith("127."):
            raise socket.gaierror(f"network blocked in tests: {h}")
        return real(host, *args, **kwargs)
    socket.getaddrinfo = guard
    yield
    socket.getaddrinfo = real


@pytest.fixture(autouse=True)
def _llm_sealed(monkeypatch):
    """Every test: the Gemini settings never come from the real .env / web/.env (whatever key they hold), no HTTP
    request leaves llm.py (_http_json fails like a dead server - Ollama reads as down; tests that need answers install
    a fake), and the in-memory Gemini state starts empty."""
    from labeltwin import llm

    def blocked(url, *args, **kwargs):
        raise urllib.error.URLError(f"network blocked in tests: {str(url).split('?')[0]}")
    monkeypatch.setattr(llm, "_ENV_FILES", ())
    monkeypatch.setattr(llm, "_FILE_ENV", {})
    monkeypatch.setattr(llm, "_FILE_SEEN", {})
    monkeypatch.setattr(llm, "_http_json", blocked)
    monkeypatch.setattr(llm, "_GEMINI_SEEN", {})
    monkeypatch.setattr(llm, "_GEMINI_KEY_STATE", {})
    monkeypatch.setattr(llm, "_GEMINI_CAPS", {})
    monkeypatch.setattr(llm, "_GEMINI_NO_SCHEMA", set())
    monkeypatch.setattr(llm, "_OLLAMA_UP", {"t": 0.0, "up": 0.0})


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from api.main import app
    with TestClient(app) as c:
        yield c


def wait_job(client, job: dict, timeout: float = 420.0) -> dict:
    """Poll /api/jobs/{id} until the job leaves 'running'; returns the final job view."""
    t0 = time.time()
    while True:
        v = client.get(f"/api/jobs/{job['id']}").json()
        if v["status"] != "running":
            return v
        if time.time() - t0 > timeout:
            raise TimeoutError(f"job {job['id']} still running after {timeout} s")
        time.sleep(0.3)


@pytest.fixture(scope="session")
def wait():
    return wait_job
