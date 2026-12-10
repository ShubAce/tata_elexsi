"""LabelTwin API entry point: CORS for the Studio dev server, file serving, jobs, and every page router.

    python -m uvicorn api.main:app --port 8765          (from the project root)
"""
from __future__ import annotations

import importlib
import os
import sys
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from labeltwin import config as C

from . import files, jobs, routes

app = FastAPI(title="LabelTwin API", version="1.0.0",
              description="Bridge between the LabelTwin engine and LabelTwin Studio. " + C.SYNTHETIC_NOTICE)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(files.router)
app.include_router(jobs.router)

_ROUTES_DIR = Path(routes.__path__[0])
_LOADED: dict[str, tuple[int, list]] = {}  # module -> (mtime_ns, the route entries it added)
_SYNC_LOCK = threading.Lock()


def _sync_routes() -> None:
    """Include every ``api/routes/*.py`` router. In dev mode (``LABELTWIN_API_DEV=1``) this runs before each
    request and re-imports only the route modules whose file changed - no server restart, so background jobs
    keep running while pages are being built. A module that fails to import keeps its previous routes."""
    with _SYNC_LOCK:
        for f in sorted(_ROUTES_DIR.glob("*.py")):
            if f.name.startswith("_"):
                continue
            name = f"{routes.__name__}.{f.stem}"
            mt = f.stat().st_mtime_ns
            prev = _LOADED.get(name)
            if prev and prev[0] == mt:
                continue
            try:
                m = importlib.reload(sys.modules[name]) if name in sys.modules else importlib.import_module(name)
            except Exception as exc:  # noqa: BLE001 - e.g. a half-written file
                print(f"[api] keeping previous routes of {name}: {type(exc).__name__}: {exc}", flush=True)
                _LOADED[name] = (mt, prev[1] if prev else [])
                continue
            old = prev[1] if prev else []
            if old:
                app.router.routes[:] = [r for r in app.router.routes if all(r is not o for o in old)]
            n = len(app.router.routes)
            if hasattr(m, "router"):
                app.include_router(m.router)
            _LOADED[name] = (mt, list(app.router.routes[n:]))
            if prev:
                print(f"[api] reloaded {name}", flush=True)


_sync_routes()

# Engine modules (labeltwin/*.py, api/*.py) are NOT hot-reloaded: a route reloaded against an older engine can fail
# (e.g. AttributeError -> HTTP 500). Remember their start-up mtimes so dev mode can say "restart the API".
_ENGINE_MTIMES = {f: f.stat().st_mtime_ns for f in (*(C.ROOT / "labeltwin").rglob("*.py"), *Path(__file__).parent.glob("*.py"))}
_STALE: list[str] = []
_STALE_CHECK = {"t": 0.0}


def stale_engine_files() -> list[str]:
    """Engine files changed since the API started (checked at most every 2 s); each is printed once."""
    now = time.monotonic()
    if now - _STALE_CHECK["t"] >= 2.0:
        _STALE_CHECK["t"] = now
        for f, mt in _ENGINE_MTIMES.items():
            name = f.relative_to(C.ROOT).as_posix()
            try:
                changed = f.stat().st_mtime_ns != mt
            except OSError:
                continue
            if changed and name not in _STALE:
                _STALE.append(name)
                print(f"[api] {name} changed since start-up - only api/routes/*.py hot-reload: restart the API to load it",
                      flush=True)
    return list(_STALE)


if os.environ.get("LABELTWIN_API_DEV") == "1":
    @app.middleware("http")
    async def _hot_routes(request: Request, call_next):
        _sync_routes()
        stale_engine_files()
        return await call_next(request)


@app.exception_handler(Exception)
async def _engine_error(request: Request, exc: Exception):  # noqa: ARG001
    """Engine errors reach the browser as JSON (a refused change is a 409, not a crash)."""
    if isinstance(exc, HTTPException):
        raise exc
    status = 409 if type(exc).__name__ == "ChangeRefused" else 500
    return JSONResponse({"detail": f"{type(exc).__name__}: {exc}", "refused": status == 409}, status_code=status)


def _on(name: str, default: str = "1") -> bool:
    return os.environ.get(name, default).strip().lower() not in ("0", "off", "false", "no", "")


# Read-only GETs warmed after the cockpit. None of them calls a network service: /api/system/state is left out
# (it asks the local Ollama server); its ledger check is warmed directly. The landing page asks the first three with a
# 2.5 s timeout.
_WARM_PAGES = ("/api/system/showcase", "/api/validation/summary", "/api/translation-qa/qa?job=returned",
               "/api/translation-qa/jobs", "/api/knowledge-graph/overview", "/api/knowledge-graph/graph",
               "/api/audit-trail/records", "/api/inspector/sources", "/api/reg-watch/notices")
_WARM: dict = {"sig": None, "s": None, "pages": False}   # pages: the start-up pass over every page has completed
_LAST_VISIT = {"t": 0.0}            # when a browser (not the warm-up's TestClient) last sent a request


class _NoteVisits:
    """Pure ASGI middleware: remembers when the last browser request came, so the warm-up lets visitors go first."""

    def __init__(self, app_):
        self.app = app_

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (scope.get("client") or ("",))[0] != "testclient":
            _LAST_VISIT["t"] = time.monotonic()
        await self.app(scope, receive, send)


app.add_middleware(_NoteVisits)


def _wait_quiet(quiet_s: float = 1.0, max_s: float = 20.0) -> None:
    """Wait until no browser request came for ``quiet_s`` (at most ``max_s``): pages being looked at go first."""
    t_end = time.monotonic() + max_s
    while time.monotonic() < t_end and time.monotonic() - _LAST_VISIT["t"] < quiet_s:
        time.sleep(0.1)


def _warm_thumbs(urls: list[str], workers: int = 4) -> int:
    """Render the down-scaled PNGs behind ``/files/...?w=N`` URLs into the thumbnail cache (as GET /files would).
    One gated step per file (see :func:`core.warm_step`); raises WarmupStopped when an engine job started meanwhile."""
    from concurrent.futures import ThreadPoolExecutor
    from urllib.parse import parse_qs, urlsplit

    from . import core
    stopped: list[bool] = []

    def one(url: str) -> int:
        try:
            with core.warm_step():
                u = urlsplit(url)
                prefix, rel = u.path.removeprefix("/files/").split("/", 1)
                w = int(parse_qs(u.query).get("w", ["0"])[0])
                fp = files._resolve(prefix, rel)
                if w:
                    files._thumb(str(fp), w, fp.stat().st_mtime_ns)
                return 1
        except core.WarmupStopped:
            stopped.append(True)
            return 0
        except Exception:  # noqa: BLE001 - a missing file is simply not warmed
            return 0
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="labeltwin-thumbs") as pool:
        n = sum(pool.map(one, [u for u in urls if u and "w=" in u]))
    if stopped:
        raise core.WarmupStopped("an engine job started")
    return n


def _warm_once(all_pages: bool) -> float:
    """Warm what a cold /cockpit waits for, in parallel: the portfolio and its 45 wall thumbnails, the ledger views
    (first import of cockpit.views: streamlit + pandas, ~1 s once per process), the knowledge graph, the ledger chain
    and the signed-artifact checks; then the two cockpit routes. At start-up also the other pages and the landing
    page's images, each when no browser request came for a second. Returns the seconds taken.

    Every step that reads files under out/ is gated (:func:`core.warm_step`): as soon as an engine job is starting or
    running (a demo reset deletes those files) no new step starts and :class:`core.WarmupStopped` is raised - the pass
    then does not count as warm and the loop warms again after the job."""
    from concurrent.futures import ThreadPoolExecutor

    from fastapi.testclient import TestClient

    from . import core

    t0 = time.perf_counter()
    client = TestClient(app)

    def gated(fn, *a):
        with core.warm_step():
            return fn(*a)

    def get(path: str) -> dict | None:
        try:
            with core.warm_step():
                r = client.get(path)
            return r.json() if r.status_code == 200 and path.startswith("/api/system/showcase") else None
        except core.WarmupStopped:
            raise
        except Exception:  # noqa: BLE001 - a page under construction must not stop the warm-up
            return None

    def wall() -> None:
        _warm_thumbs([r.get("png_thumb") for r in gated(core.portfolio, sig)])

    def views() -> None:
        import cockpit.views  # noqa: F401  (imports code only: reads nothing under out/)

    sig = core.state_sig()
    stopped = False
    with ThreadPoolExecutor(max_workers=5, thread_name_prefix="labeltwin-warm") as pool:
        for f in [pool.submit(fn, *a) for fn, *a in ((wall,), (views,), (gated, core.kg, sig),
                                                     (gated, core.artifacts, sig), (gated, core.chain, sig))]:
            try:
                f.result()
            except core.WarmupStopped:
                stopped = True
            except Exception:  # noqa: BLE001 - the route computes it again and reports the problem
                pass
        if stopped:
            raise core.WarmupStopped("an engine job started")
        list(pool.map(get, ("/api/cockpit/overview", "/api/cockpit/portfolio")))
    if all_pages:
        _wait_quiet()
        show = get(_WARM_PAGES[0]) or {}
        _warm_thumbs([*(t.get("thumb") for t in show.get("thumbs") or []), *(show.get("artefacts") or {}).values()])
        for path in _WARM_PAGES[1:]:
            _wait_quiet()
            get(path)
        _WARM["pages"] = True
    _WARM.update(sig=sig, s=round(time.perf_counter() - t0, 1))
    return _WARM["s"]


def _warm_loop() -> None:
    """Start-up warm-up, then keep the cockpit warm: after a state change (demo reset, change implemented, approval)
    re-warm once the state has been quiet for 1.5 s, no engine job is running and no browser request came for a second
    (a page being looked at fetches what it needs itself) - so the next cockpit visit after a reset is warm too. Reads
    only; never calls a network service; stops at once when an engine job starts (see :func:`_warm_once`)."""
    from . import core

    try:
        print(f"[api] engine caches warm ({_warm_once(all_pages=True)} s)", flush=True)
    except core.WarmupStopped:
        print("[api] cache warm-up paused: an engine job started (warmed again when it has ended)", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[api] cache warm-up skipped: {type(exc).__name__}: {exc}", flush=True)
    seen, since = _WARM["sig"], time.monotonic()
    while True:
        time.sleep(1.0)
        try:
            sig = core.state_sig()
            if sig != seen:
                seen, since = sig, time.monotonic()
                continue
            now = time.monotonic()
            if (sig != _WARM["sig"] and now - since >= 1.5 and now - _LAST_VISIT["t"] >= 1.0
                    and not core.engine_job_running()):
                _warm_once(all_pages=not _WARM["pages"])   # nobody is fetching right now: never doubles their work
        except core.WarmupStopped:
            continue                    # an engine job started meanwhile: warmed again once it has ended
        except Exception:  # noqa: BLE001 - keep watching; the next state change tries again
            _WARM["sig"] = seen


def _warm_caches() -> None:
    """Warm the engine caches in the background right after start-up, so the first visit to a page is instant (cold,
    /cockpit waits ~11 s for the knowledge graph, the portfolio and 45 thumbnails). On by default - also with
    LABELTWIN_API_WARM=0, which only stops the Gemini model check; LABELTWIN_API_WARM_CACHES=0 switches it off.
    Skipped under pytest."""
    if not _on("LABELTWIN_API_WARM_CACHES") or "pytest" in sys.modules:
        return
    threading.Thread(target=_warm_loop, name="labeltwin-warm", daemon=True).start()


def _gemini_probe_job() -> str:
    """Check which Gemini models answer on the configured key; returns the line printed to the API log. Nothing of
    what Google says reaches the log unscrubbed (Google echoes the key in some errors)."""
    from labeltwin import llm

    try:
        res = llm.probe_gemini(timeout_s=20)
        ok = [r["id"] for r in res.get("models", []) if r.get("ok")]
        line = (f"[api] Gemini models usable on this key: {', '.join(ok) or 'none'}"
                + (f" ({res['error']})" if res.get("error") else ""))
    except Exception as exc:  # noqa: BLE001
        line = f"[api] Gemini probe skipped: {type(exc).__name__}: {exc}"
    return llm.scrub_secret(line)


def _probe_gemini() -> None:
    """With a Gemini key configured, check in the background which Gemini models answer on it (one short request per
    model; at most every 12 h, because free-tier quotas are per day). Skipped under pytest or LABELTWIN_API_WARM=0."""
    if os.environ.get("LABELTWIN_API_WARM", "1") != "1" or "pytest" in sys.modules:
        return
    from labeltwin import llm

    if not llm.gemini_configured() or not llm.gemini_probe_stale():
        return
    threading.Thread(target=lambda: print(_gemini_probe_job(), flush=True), name="labeltwin-gemini-probe",
                     daemon=True).start()


@app.on_event("startup")
def _startup() -> None:
    _warm_caches()
    _probe_gemini()


@app.get("/api/health")
def health() -> dict:
    out = {"ok": True, "out": str(C.OUT), "notice": C.SYNTHETIC_NOTICE}
    if os.environ.get("LABELTWIN_API_DEV") == "1":
        out["stale_engine"] = stale_engine_files()   # non-empty: restart the API (engine code changed since start)
    return out
