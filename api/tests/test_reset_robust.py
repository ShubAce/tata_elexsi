"""The demo reset as the Studio runs it (api.jobs.start_cli -> cockpit.jobs.run -> a child process): a worker-pool step
that fails for lack of resources is retried once with half the worker processes, and the retry shows as a progress
line of the job while it runs. The child process runs the real ``cockpit.jobs.main(["reset"])``; only
``cmd_demo_reset`` is faked inside it (no label is compiled), in a private out/ folder. Plus: the cockpit's
re-verification pool sends a worker's error back readably."""
from __future__ import annotations

import sys
import time
from concurrent.futures import Future
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

CHILD = '''
import os, sys, time
os.environ["LABELTWIN_OUT"] = sys.argv[1]       # a private out/ for this test: never the session sandbox, never out/
mode = sys.argv[2]
sys.path.insert(0, sys.argv[3])
from labeltwin import cli, pipeline
from labeltwin import config as C
from cockpit import jobs

calls = []


def out_of_memory(args):
    raise MemoryError()


def fake_demo_reset(args):
    calls.append(args.workers)
    if len(calls) == 1 or mode == "twice":
        pipeline._compile_task = out_of_memory      # the compile pool step runs out of memory
        pipeline.compile_all(["TEST-POOL_EU_BOX"], "v1", workers=1, log_ledger=False)
    time.sleep(2.0)                                 # the Studio shows the retry line while this run goes on
    C.write_json(C.REPORTS_OUT / "demo_reset_summary.json", {"compiled": 45, "workers_seen": calls})
    return 0


cli.cmd_demo_reset = fake_demo_reset
sys.exit(jobs.main(["reset"]))
'''


def _start_reset(tmp_path, monkeypatch, mode: str) -> tuple[dict, list[dict]]:
    """Start the reset job through the API's job runner; returns (final job view, every view seen while it ran)."""
    from api import jobs as api_jobs
    from cockpit import jobs
    script = tmp_path / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    monkeypatch.setattr(jobs, "_command",
                        lambda job, arg: [sys.executable, str(script), str(tmp_path / "out"), mode, str(ROOT)])
    view = api_jobs.start_cli("reset", None, label="Reset demo to baseline", timeout=120)
    seen, t0 = [], time.time()
    while view["status"] == "running":
        assert time.time() - t0 < 120, "the fake reset did not finish"
        time.sleep(0.1)
        view = api_jobs.get(view["id"])
        seen.append(view)
    return view, seen


def _retry_workers() -> int:
    from labeltwin import masterdata, pipeline
    return max(2, pipeline.default_workers(len(masterdata.load({}).variants())) // 2)


def test_reset_job_retries_and_shows_it_while_it_runs(tmp_path, monkeypatch):
    n = _retry_workers()
    line = f"Retried with {n} worker processes after: MemoryError — out of memory (in the compile step)"
    done, seen = _start_reset(tmp_path, monkeypatch, "once")
    assert done["status"] == "done", done
    assert any(v["status"] == "running" and {"event": "retry", "text": line, "count": 0} in v["progress"]
               for v in seen)                                   # live: during the second run
    assert done["progress"] == [{"event": "retry", "text": line, "count": 0}]
    res = done["result"]
    assert res["ok"] is True and res["compiled"] == 45 and res["workers_seen"] == [None, n]
    assert res["retried"]["workers"] == n and res["retried"]["step"] == "compile" and res["progress"] == [line]
    assert done["records"] == []                                  # the fake reset wrote no ledger record


def test_reset_job_that_fails_twice_says_why(tmp_path, monkeypatch):
    n = _retry_workers()
    done, _ = _start_reset(tmp_path, monkeypatch, "twice")
    assert done["status"] == "failed"
    assert done["error"].startswith("Demo reset failed twice. With ")
    assert f"With {n}: MemoryError — out of memory (in the compile step)." in done["error"]
    assert done["error"].endswith("Close other memory-heavy programs and reset again.")
    assert [p["text"] for p in done["progress"]] == [
        f"Retried with {n} worker processes after: MemoryError — out of memory (in the compile step)"]


class _InlinePool:
    """ProcessPoolExecutor stand-in: runs each task at once in this process (no pickling, no worker process)."""
    submitted: list = []

    def __init__(self, max_workers=None):
        self.max_workers = max_workers

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def submit(self, fn, *args):
        _InlinePool.submitted.append(fn)
        f: Future = Future()
        try:
            f.set_result(fn(*args))
        except BaseException as exc:  # noqa: BLE001 - kept in the future, as a pool does
            f.set_exception(exc)
        return f


class _Unpicklable(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.handle = __import__("threading").Lock()           # as a SWIG pointer, it does not pickle


def test_reverify_pool_sends_a_worker_error_back_readably(monkeypatch):
    import concurrent.futures

    from api.routes import cockpit
    from labeltwin import ledger, pipeline, verify

    def mupdf_fails(args):
        raise _Unpicklable("code=2: malloc (5017600 bytes) failed")
    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", _InlinePool)
    monkeypatch.setattr(verify, "_worker", mupdf_fails)
    n = len(ledger.read())
    _InlinePool.submitted = []
    with pytest.raises(pipeline.WorkerError) as info:
        cockpit._reverify()
    err = info.value
    assert err.kind.endswith("_Unpicklable") and err.task.startswith("verify MTC-PB-") and err.task.endswith(" v1")
    assert pipeline.describe_failure(err).startswith("_Unpicklable: code=2: malloc (5017600 bytes) failed — out of "
                                                     "memory (verify MTC-PB-")
    assert _InlinePool.submitted and set(_InlinePool.submitted) == {pipeline.run_portable}
    assert len(ledger.read()) == n                                 # nothing recorded for a failed run
