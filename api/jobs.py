"""Background jobs for the LabelTwin API with live progress (polled by LabelTwin Studio).

Two kinds of job, both streamed to the browser while they run:

* :func:`start_cli` - an engine job from :mod:`cockpit.jobs` (demo reset, change implementation) in a
  child process, exactly like the Streamlit cockpit; every new ledger record is captured live.
* :func:`start_call` - an in-process engine call (e.g. an LLM language task, an approval); the ledger is
  tailed while it runs so its records stream too.

Only one job that writes engine state runs at a time (``409 busy`` otherwise). ``GET /api/jobs/{id}``
returns status, elapsed time, aggregated progress lines (same wording as the Streamlit cockpit), the new
ledger records and the result.
"""
from __future__ import annotations

import itertools
import json
import threading
import time
import traceback
from typing import Any, Callable

from fastapi import APIRouter, HTTPException

from labeltwin import config as C

from . import core

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_JOBS: dict[str, "Job"] = {}
_ORDER: list[str] = []
_IDS = itertools.count(1)
_REG_LOCK = threading.Lock()
_BUSY: dict[str, Any] = {"job": None}
KEEP = 30


def _progress_text(event: str, n: int, payload: dict) -> str | None:
    from cockpit.views import Progress
    fn = Progress.TEXT.get(event)
    return fn(n, payload) if fn else None


class Job:
    def __init__(self, kind: str, label: str, mutating: bool):
        self.id = f"job-{next(_IDS)}"
        self.kind, self.label, self.mutating = kind, label, mutating
        self.status = "running"
        self.t0 = time.time()
        self.t1: float | None = None
        self.records: list[dict] = []
        self.counts: dict[str, int] = {}
        self.lines: dict[str, str] = {}
        self.result: Any = None
        self.error: str | None = None
        self.lock = threading.Lock()

    def on_record(self, rec: dict) -> None:
        with self.lock:
            e = rec.get("event", "")
            self.counts[e] = self.counts.get(e, 0) + 1
            txt = _progress_text(e, self.counts[e], rec.get("payload", {}))
            if txt:
                self.lines[e] = txt
            try:
                self.records.append(core.record_view(rec))
            except Exception:  # noqa: BLE001 - progress must never break the job
                pass
            del self.records[:-200]

    def finish(self, status: str, result: Any = None, error: str | None = None) -> None:
        with self.lock:
            self.status, self.result, self.error, self.t1 = status, result, error, time.time()

    def view(self) -> dict:
        with self.lock:
            end = self.t1 or time.time()
            return {"id": self.id, "kind": self.kind, "label": self.label, "status": self.status,
                    "mutating": self.mutating, "started": self.t0, "elapsed_s": round(end - self.t0, 1),
                    "progress": [{"event": e, "text": t, "count": self.counts.get(e, 0)} for e, t in self.lines.items()],
                    "records": list(self.records[-60:]), "result": self.result, "error": self.error}


def _register(job: Job) -> None:
    with _REG_LOCK:
        if job.mutating:
            cur = _BUSY["job"]
            if cur is not None and cur.status == "running":
                raise HTTPException(409, {"busy": True, "job": cur.view(),
                                          "message": f"'{cur.label}' is still running - wait for it to finish."})
            _BUSY["job"] = job
        _JOBS[job.id] = job
        _ORDER.append(job.id)
        while len(_ORDER) > KEEP:
            _JOBS.pop(_ORDER.pop(0), None)


def _ledger_lines() -> int:
    try:
        with open(C.LEDGER_PATH, "rb") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def _new_records(start: int) -> tuple[list[dict], int]:
    try:
        with open(C.LEDGER_PATH, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()[start:]
    except OSError:
        return [], start
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:       # a line being written right now
            break
    return out, start + len(out)


def start_cli(job_name: str, arg: str | None = None, label: str | None = None, timeout: float = 600.0) -> dict:
    """Run a :mod:`cockpit.jobs` job (child process) in the background; returns the job view immediately."""
    from cockpit import jobs as cjobs
    job = Job(job_name, label or job_name, mutating=True)
    _register(job)

    def work():
        try:
            with core.ENGINE_LOCK:
                res = cjobs.run(job_name, arg, timeout=timeout, on_event=job.on_record)
            if res.get("ok"):
                job.finish("done", res)
            else:
                job.finish("refused" if res.get("refused") else "failed", res,
                           res.get("refused") or res.get("error") or "job failed")
        except Exception as exc:  # noqa: BLE001
            job.finish("failed", None, f"{exc}")

    threading.Thread(target=work, name=job.id, daemon=True).start()
    return job.view()


def start_call(kind: str, label: str, fn: Callable[[], Any], mutating: bool = True) -> dict:
    """Run ``fn()`` in a background thread (tailing the ledger for live progress); returns the job view.
    ``fn`` returns a JSON-serialisable result. An exception named ``ChangeRefused`` ends the job as 'refused'."""
    job = Job(kind, label, mutating=mutating)
    _register(job)
    stop = threading.Event()

    def tail(start: int):
        seen = start
        while not stop.is_set():
            recs, seen = _new_records(seen)
            for r in recs:
                job.on_record(r)
            stop.wait(0.4)
        recs, seen = _new_records(seen)
        for r in recs:
            job.on_record(r)

    def work():
        start = _ledger_lines()
        t = threading.Thread(target=tail, args=(start,), daemon=True)
        t.start()
        try:
            if mutating:
                with core.ENGINE_LOCK:
                    res = fn()
            else:
                res = fn()
            stop.set()
            t.join(timeout=3)
            job.finish("done", res)
        except Exception as exc:  # noqa: BLE001
            stop.set()
            t.join(timeout=3)
            if type(exc).__name__ == "ChangeRefused":
                job.finish("refused", None, str(exc))
            else:
                job.finish("failed", None, f"{type(exc).__name__}: {exc}")
                traceback.print_exc()

    threading.Thread(target=work, name=job.id, daemon=True).start()
    return job.view()


def ensure_idle() -> None:
    """Raise 409 while a job that writes engine state is running (use before a quick synchronous write)."""
    cur = _BUSY["job"]
    if cur is not None and cur.status == "running":
        raise HTTPException(409, {"busy": True, "job": cur.view(),
                                  "message": f"'{cur.label}' is still running - wait for it to finish."})


def run_now(fn: Callable[[], Any]) -> Any:
    """Run a quick engine write synchronously (approvals, e-signatures, small state changes): refuses with 409
    while a background job writes, and holds the engine lock while it runs."""
    ensure_idle()
    with core.ENGINE_LOCK:
        return fn()


def get(job_id: str) -> dict:
    job = _JOBS.get(job_id)
    if not job:
        raise HTTPException(404, f"unknown job {job_id}")
    return job.view()


@router.get("/active")
def active_job() -> dict:
    """The running job that writes engine state, if any (the browser shows it after a page change)."""
    cur = _BUSY["job"]
    return {"job": cur.view() if cur is not None and cur.status == "running" else None}


@router.get("/{job_id}")
def job_status(job_id: str) -> dict:
    return get(job_id)
