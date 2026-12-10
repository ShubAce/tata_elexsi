"""Worker pools report a worker's own error, and the demo reset retries a failed pool step once.

Root cause these tests pin down: PyMuPDF raises MuPDF errors as SWIG objects (``pymupdf.mupdf.FzErrorSystem: code=2:
malloc (... bytes) failed`` when memory runs out). Such an exception does not pickle, so a process pool cannot send it
back from the worker: the parent saw only "TypeError: cannot pickle 'SwigPyObject' object" (the demo reset failed with
exactly that while other heavy test runs filled the memory). No label is compiled or verified here: the pools run tiny
fake tasks (at most 2 worker processes), and the demo reset is driven with a fake ``cmd_demo_reset``.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

import pytest

from labeltwin import pipeline

FAKE = "TEST-POOL_EU_BOX"          # a variant id with no label folder: compile_all accepts its v1


# ----------------------------------------------------------------------------- pool tasks (module level: picklable)
def _mupdf_out_of_memory(dpi: int) -> int:
    """A real MuPDF allocation failure: a page rendered at an absurd dpi asks malloc for terabytes, which fails at once
    (nothing is allocated) with pymupdf.mupdf.FzErrorSystem - the same exception as a real out-of-memory."""
    import pymupdf
    return pymupdf.open().new_page(width=200, height=100).get_pixmap(dpi=dpi).width


def _refuse(job: str) -> str:
    from labeltwin.changes import ChangeRefused
    raise ChangeRefused(f"{job}: no planned ERP batch on/after 2026-12-01 — nothing to regenerate yet")


class _Unpicklable(Exception):
    """An exception that holds something that does not pickle (as a SWIG pointer does)."""

    def __init__(self, msg: str):
        super().__init__(msg)
        self.handle = threading.Lock()


def _raise_unpicklable(job: str) -> str:
    raise _Unpicklable(f"device lost while rendering {job}")


# ----------------------------------------------------------------------------- R1: the root cause, reproduced
def test_a_plain_pool_hides_the_mupdf_error_and_describe_failure_names_it():
    with ProcessPoolExecutor(max_workers=2) as ex:
        with pytest.raises(TypeError, match="cannot pickle 'SwigPyObject' object") as info:
            list(ex.map(_mupdf_out_of_memory, [72, 2_000_000]))
    exc = info.value
    assert pipeline.is_pickling_error(exc)
    kind, msg = pipeline.hidden_worker_error(exc)
    assert kind == "pymupdf.mupdf.FzErrorSystem" and "malloc" in msg
    text = pipeline.describe_failure(exc, "verify")
    assert text.startswith("FzErrorSystem: code=2: malloc (") and "— out of memory" in text
    assert text.endswith("(in a worker process of the verify step)")
    readable = pipeline.unmask(exc, "verify v2")          # the guard for verify.py's own pool (C1/C3 recompile)
    assert isinstance(readable, pipeline.WorkerError) and readable.kind == "pymupdf.mupdf.FzErrorSystem"
    assert str(readable).endswith("failed (verify v2)")


# ----------------------------------------------------------------------------- R2: run_portable
def test_run_portable_sends_the_mupdf_error_back_readably():
    import functools
    task = functools.partial(pipeline.run_portable, _mupdf_out_of_memory, verb="render")
    with ProcessPoolExecutor(max_workers=2) as ex:
        with pytest.raises(pipeline.WorkerError) as info:
            list(ex.map(task, [72, 2_000_000]))
    err = info.value
    assert err.kind == "pymupdf.mupdf.FzErrorSystem" and err.message.startswith("code=2: malloc (")
    assert err.task == "render" and "_mupdf_out_of_memory" in err.trace and "get_pixmap" in err.trace
    assert pickle.loads(pickle.dumps(err)).args == err.args              # it travels itself
    assert pipeline.describe_failure(err).endswith("failed — out of memory (render)")


def test_run_portable_keeps_picklable_errors_and_converts_the_rest():
    from labeltwin.changes import ChangeRefused
    with pytest.raises(ChangeRefused, match="no planned ERP batch"):     # type kept: the C2 refusal still works
        pipeline.run_portable(_refuse, ("MTC-PB-3015_EU_BOX", "v1"))
    with pytest.raises(pipeline.WorkerError) as info:
        pipeline.run_portable(_raise_unpicklable, (FAKE, "v2", "C:/out/x"), "redline")
    assert info.value.kind.endswith("_Unpicklable") and info.value.message.startswith("device lost while rendering")
    assert info.value.task == f"redline {FAKE} v2"                        # short text arguments only, no paths
    with pytest.raises(pipeline.WorkerError, match="cannot be sent back"):  # a result that does not pickle
        pipeline.run_portable(lambda a: {"lock": threading.Lock()}, (FAKE,), "compile")


def test_pmap_brings_change_refused_back_through_the_pool():
    from labeltwin import changes
    with pytest.raises(changes.ChangeRefused, match="no planned ERP batch"):
        changes._pmap(_refuse, ["MTC-PB-3015_US_BOX", "MTC-PB-3015_EU_BOX"], workers=2)
    with pytest.raises(pipeline.WorkerError, match="device lost"):
        changes._pmap(_raise_unpicklable, ["MTC-PB-3015_US_BOX", "MTC-PB-3015_EU_BOX"], workers=2)


def test_compile_worker_names_the_label(monkeypatch):
    def boom(args):
        raise _Unpicklable("MuPDF could not embed the font")
    monkeypatch.setattr(pipeline, "_compile_task", boom)
    with pytest.raises(pipeline.WorkerError) as info:
        pipeline._worker((FAKE, "v1", "ISO15223-1:2021"))
    assert info.value.task == f"compile {FAKE} v1"


def test_default_workers_is_the_engine_default(monkeypatch):
    monkeypatch.setattr(pipeline.os, "cpu_count", lambda: 24)
    assert [pipeline.default_workers(n) for n in (1, 5, 45)] == [1, 5, 16]
    assert pipeline.default_workers() == 16
    monkeypatch.setattr(pipeline.os, "cpu_count", lambda: 6)
    assert pipeline.default_workers(45) == 4


# ----------------------------------------------------------------------------- R3: the demo reset retries once
@pytest.fixture
def reset_env(monkeypatch, tmp_path):
    """The reset job with a fake ``cmd_demo_reset`` (nothing compiled), its summary and progress file in tmp_path."""
    from cockpit import jobs
    from labeltwin import cli
    from labeltwin import config as C
    monkeypatch.setattr(C, "REPORTS_OUT", tmp_path / "reports")
    monkeypatch.setenv(jobs.PROGRESS_ENV, str(tmp_path / "progress.jsonl"))
    monkeypatch.setattr(jobs, "_first_workers", lambda: 16)
    calls: list = []

    def install(*runs):
        """runs[i](monkeypatch) is the i-th run of the reset: it raises, or returns and the summary is written."""
        def fake_demo_reset(args):
            calls.append(args.workers)
            runs[len(calls) - 1]()
            C.write_json(C.REPORTS_OUT / "demo_reset_summary.json", {"compiled": 45, "verdicts": {"PASS": 45}})
            return 0
        monkeypatch.setattr(cli, "cmd_demo_reset", fake_demo_reset)
    return jobs, install, calls, tmp_path


def _compile_step_fails(monkeypatch, exc):
    def run():
        def task(args):
            raise exc
        monkeypatch.setattr(pipeline, "_compile_task", task)
        pipeline.compile_all([FAKE], "v1", workers=1, log_ledger=False)    # the pool step, in this process
    return run


def _verify_step_fails(monkeypatch, exc):
    def run():
        from labeltwin import verify

        def task(args):
            raise exc
        monkeypatch.setattr(verify, "_worker", task)
        verify.verify_all([FAKE], "v1", workers=1, log_ledger=False)
    return run


def test_reset_retries_once_with_half_the_workers_then_succeeds(reset_env, monkeypatch):
    jobs, install, calls, tmp = reset_env
    install(_compile_step_fails(monkeypatch, MemoryError()), lambda: None)
    res = jobs._reset()
    line = "Retried with 8 worker processes after: MemoryError — out of memory (in the compile step)"
    assert calls == [None, 8]                                      # the engine default, then half of 16
    assert res["ok"] is True and res["compiled"] == 45 and res["progress"] == [line]
    assert res["retried"] == {"after": "MemoryError — out of memory (in the compile step)", "step": "compile",
                              "first_workers": 16, "workers": 8}
    assert [json.loads(x) for x in (tmp / "progress.jsonl").read_text().splitlines()] == [{"key": "retry", "text": line}]


def test_reset_retry_uses_at_least_two_workers(reset_env, monkeypatch):
    jobs, install, calls, _ = reset_env
    monkeypatch.setattr(jobs, "_first_workers", lambda: 3)
    hidden = pipeline.WorkerError("pymupdf.mupdf.FzErrorSystem", "code=2: malloc (5017600 bytes) failed",
                                  f"compile {FAKE} v1")
    install(_compile_step_fails(monkeypatch, hidden), lambda: None)
    res = jobs._reset()
    assert calls == [None, 2] and res["ok"] is True
    assert res["progress"] == ["Retried with 2 worker processes after: FzErrorSystem: code=2: malloc (5017600 bytes) "
                               f"failed — out of memory (compile {FAKE} v1)"]


def test_reset_that_fails_twice_says_so_clearly(reset_env, monkeypatch):
    jobs, install, calls, tmp = reset_env
    (tmp / "reports").mkdir()
    (tmp / "reports" / "demo_reset_summary.json").write_text('{"compiled": 45}')   # an older reset's summary
    broken = BrokenProcessPool("A process in the process pool was terminated abruptly while the future was running "
                               "or pending.")
    install(_verify_step_fails(monkeypatch, TypeError("cannot pickle 'SwigPyObject' object")),
            _compile_step_fails(monkeypatch, broken))
    res = jobs._reset()
    assert calls == [None, 8] and res["ok"] is False                    # exactly one retry
    assert res["error"] == ("Demo reset failed twice. With 16 worker processes: TypeError: cannot pickle "
                            "'SwigPyObject' object (in the verify step). With 8: BrokenProcessPool: A process in the "
                            "process pool was terminated abruptly while the future was running or pending (in the "
                            "compile step). Close other memory-heavy programs and reset again.")
    assert res["progress"] == ["Retried with 8 worker processes after: TypeError: cannot pickle 'SwigPyObject' "
                               "object (in the verify step)"]


def test_reset_does_not_retry_other_failures(reset_env, monkeypatch):
    jobs, install, calls, tmp = reset_env
    install(_compile_step_fails(monkeypatch, ValueError("template BOX-EU has no slot 'udi'")))
    res = jobs._reset()                                                # a bug is not a resource failure
    assert calls == [None] and res == {"ok": False, "error": "Demo reset failed: ValueError: template BOX-EU has no "
                                                             "slot 'udi' (in the compile step)"}
    calls.clear()

    def outside_the_pools():
        raise MemoryError()
    install(outside_the_pools)
    res = jobs._reset()
    assert calls == [None] and res["error"] == "Demo reset failed: MemoryError — out of memory"
    assert not (tmp / "progress.jsonl").exists()


def test_reset_refusal_is_reported_not_an_old_summary(reset_env, monkeypatch):
    jobs, install, calls, tmp = reset_env
    (tmp / "reports").mkdir()
    (tmp / "reports" / "demo_reset_summary.json").write_text('{"compiled": 45}')

    def refused():
        raise PermissionError("rule pack GS1-UDI changed since its release")
    install(refused)
    res = jobs._reset()
    assert res == {"ok": False, "error": "REFUSED: rule pack GS1-UDI changed since its release"}


# ----------------------------------------------------------------------------- the progress line reaches the caller
class _TimedLines(dict):
    """api/jobs.py's Job.lines, recording when each line arrived."""

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self.at = time.perf_counter()


class _ApiJob:
    """The part of api/jobs.py's Job that the job runner writes progress lines to."""

    def __init__(self):
        self.lines, self.lock, self.records = _TimedLines(), threading.Lock(), []

    def on_record(self, rec: dict) -> None:
        self.records.append(rec)


def _fake_child(tmp_path, monkeypatch):
    from cockpit import jobs
    script = tmp_path / "child.py"
    script.write_text(
        "import json, os, sys, time\n"
        f"with open(os.environ[{jobs.PROGRESS_ENV!r}], 'a', encoding='utf-8') as fh:\n"
        "    fh.write(json.dumps({'key': 'retry', 'text': 'Retried with 8 worker processes after: test'}) + '\\n')\n"
        "time.sleep(2.0)\n"
        f"print({jobs.MARK!r} + json.dumps({{'ok': True, 'compiled': 45, 'file': os.environ[{jobs.PROGRESS_ENV!r}]}}))\n",
        encoding="utf-8")
    monkeypatch.setattr(jobs, "_command", lambda job, arg: [sys.executable, str(script)])
    return jobs


def test_run_shows_the_retry_line_on_the_api_job_while_the_job_runs(tmp_path, monkeypatch):
    jobs = _fake_child(tmp_path, monkeypatch)
    job = _ApiJob()
    res = jobs.run("reset", timeout=60, on_event=job.on_record)
    end = time.perf_counter()
    assert res["ok"] is True and res["compiled"] == 45
    assert dict(job.lines) == {"retry": "Retried with 8 worker processes after: test"}
    assert end - job.lines.at > 0.8                     # shown while the job still ran, not only at its end
    assert job.records == [] and not os.path.exists(res["file"])           # the progress file is removed


def test_run_gives_progress_lines_to_on_progress(tmp_path, monkeypatch):
    jobs = _fake_child(tmp_path, monkeypatch)
    got = []
    assert jobs.run("reset", timeout=60, on_progress=lambda k, t: got.append((k, t)))["ok"] is True
    assert got == [("retry", "Retried with 8 worker processes after: test")]


def test_job_failure_is_one_readable_line(monkeypatch, capsys):
    from cockpit import jobs

    def boom(name, arg):
        raise pipeline.WorkerError("pymupdf.mupdf.FzErrorSystem", "code=2: malloc (5017600 bytes) failed",
                                   "verify MTC-PB-3015_EU_BOX v2")
    monkeypatch.setattr(jobs, "_job", boom)
    assert jobs.main(["implement-change", "C1"]) == 1
    out = capsys.readouterr()
    res = json.loads(out.out.strip().splitlines()[-1][len(jobs.MARK):])
    assert res == {"ok": False, "error": "FzErrorSystem: code=2: malloc (5017600 bytes) failed — out of memory "
                                         "(verify MTC-PB-3015_EU_BOX v2)"}
    assert "Traceback" in out.err                                          # the details stay in the job's log
