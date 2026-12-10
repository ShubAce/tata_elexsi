"""Shared fixtures: compile a sample of variants (one per market x pack level) into a temp dir.

The engine tests never write the real demo state: LABELTWIN_OUT points to a temporary copy of out/ (the page smoke
tests read it, and the Label Inspector page caches its annotated proof in it), deleted when the session ends.
"""
import atexit
import os
import shutil
import socket
import sys
import tempfile
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["LABELTWIN_LLM"] = "rules"        # tests never call an LLM; llm.py fallbacks are tested explicitly
os.environ["LABELTWIN_GEMINI"] = "off"       # ... and never the cloud model, whatever key web/.env holds
if not os.environ.get("LABELTWIN_OUT"):      # before labeltwin.config reads it (import below)
    _SANDBOX = Path(tempfile.mkdtemp(prefix="lt_tests_"))
    atexit.register(shutil.rmtree, _SANDBOX, ignore_errors=True)
    if (ROOT / "out").is_dir():              # llm/: the Studio's model choice and checks - tests use temp files
        shutil.copytree(ROOT / "out", _SANDBOX / "out", ignore=shutil.ignore_patterns("llm", "*.log", ".*.tmp"))
    os.environ["LABELTWIN_OUT"] = str(_SANDBOX / "out")

from labeltwin import compiler, masterdata, rules  # noqa: E402

SAMPLE = [f"MTC-PB-{s}_{m}_{p}" for s, m, p in [
    ("2015", "US", "UNIT"), ("2515", "EU", "UNIT"), ("3015", "JP", "UNIT"),
    ("3515", "US", "BOX"), ("4015", "EU", "BOX"), ("2015", "JP", "BOX"),
    ("2515", "US", "SHIPPER"), ("3015", "EU", "SHIPPER"), ("3515", "JP", "SHIPPER")]]


@pytest.fixture(autouse=True, scope="session")
def _no_internet():
    """No test reaches a host other than this machine: DNS lookups of any other host fail (Google included)."""
    real, me = socket.getaddrinfo, socket.gethostname()

    def guard(host, *args, **kwargs):
        h = host.decode() if isinstance(host, bytes) else str(host or "")
        if h not in ("", "localhost", "::1", "0.0.0.0", me) and not h.startswith("127."):
            raise socket.gaierror(f"network blocked in tests: {h}")
        return real(host, *args, **kwargs)
    socket.getaddrinfo = guard
    yield
    socket.getaddrinfo = real


@pytest.fixture(autouse=True)
def _llm_sealed(monkeypatch, tmp_path):
    """Every test: the Gemini settings never come from the real .env / web/.env (whatever key they hold), no HTTP
    request leaves llm.py (_http_json raises like a dead server - tests that need answers install a fake), the LLM
    files (Studio choice, model checks) are temp files, and the in-memory Gemini state starts empty."""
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
    for name, fname in (("SETTINGS_PATH", "settings.json"), ("GEMINI_PROBE_PATH", "gemini_probe.json"),
                        ("PROBE_PATH", "probe.json")):
        monkeypatch.setattr(llm, name, tmp_path / "llm" / fname)


@pytest.fixture(autouse=True, scope="session")
def _isolated_state(tmp_path_factory):
    """Tests never read the demo's runtime state (out/state: adopted packs, approved changes, drafts)."""
    from labeltwin import config as C
    old = C.STATE_DIR
    C.STATE_DIR = tmp_path_factory.mktemp("state")
    yield
    C.STATE_DIR = old


@pytest.fixture(scope="session")
def md():
    return masterdata.load({})


@pytest.fixture(scope="session")
def baseline_active():
    return rules.load_active(state_dir=Path("__no_state__"))   # rules/active.yaml (v1 baseline)


@pytest.fixture(scope="session")
def compiled(tmp_path_factory, md, baseline_active):
    """{variant: (spec, pdf_path, png_path, layout)} for the 9-variant sample (artifacts only on disk)."""
    root = tmp_path_factory.mktemp("labels")
    eng = rules.RuleEngine(md, baseline_active)
    out = {}
    for vid in SAMPLE:
        spec = compiler.build_spec(vid, "v1", md=md, engine=eng)
        pdf, png, lay = compiler.render_spec(spec)
        d = root / vid
        d.mkdir()
        (d / "v1.pdf").write_bytes(pdf)
        (d / "v1.png").write_bytes(png)
        out[vid] = (spec, d / "v1.pdf", d / "v1.png", lay)
    return out


@pytest.fixture(scope="session")
def bom_graph(tmp_path_factory, md, baseline_active):
    """Label Knowledge Graph over Label-BOMs of all 45 variants (layout only, no rendering) in a temp dir."""
    from labeltwin import graph
    root = tmp_path_factory.mktemp("boms")
    eng = rules.RuleEngine(md, baseline_active)
    for vid in md.variants():
        spec = compiler.build_spec(vid, "v1", md=md, engine=eng)
        bom = compiler.build_bom(spec, compiler.layout_spec(spec), {"pdf_sha256": "-", "png_sha256": "-"})
        (root / vid).mkdir()
        import json
        (root / vid / "label_bom.json").write_text(json.dumps({"variant_id": vid, "versions": {"v1": bom},
                                                                "latest": "v1"}), encoding="utf-8")
    return graph.build(md, eng, labels_root=root, with_ledger=False)
