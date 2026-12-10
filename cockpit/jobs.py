"""Long-running engine jobs for the cockpit, executed in a child process.

``python -m cockpit.jobs <job> [arg]`` runs exactly the engine code the CLI runs (worker pools,
ledger events) and prints one result line ``@@RESULT@@{json}``. Running these jobs out of the
Streamlit server process keeps the server responsive, bounds every job with a timeout and gives
the same machine times as the command line. A job that fails ends with ``ok: false`` and one readable
``error`` line; its traceback goes to stderr.

Jobs
  reset                      demo-reset: baseline v1 labels, graph, ledger (out/eval is kept); a worker-pool step that
                             fails for lack of resources is retried once with half the worker processes (:func:`_reset`)
  implement-regwatch RW-001  approved Reg-Watch delta -> change C1 (recompile, verify, redline)
  implement-change C3        approved change order -> change C1/C2/C3
  implement-prompt <file>    accepted Prompt-to-Label decision (JSON file) -> change C2

A job's own progress lines (the reset's retry) reach :func:`run` while the job runs, through a small file named by
``LABELTWIN_JOB_PROGRESS`` (one JSON object per line); the job's result carries them too (``progress``).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

MARK = "@@RESULT@@"
PROGRESS_ENV = "LABELTWIN_JOB_PROGRESS"
ROOT = Path(__file__).resolve().parent.parent
# the worker-pool steps of the demo reset (labeltwin.cli.cmd_demo_reset): (file, function) -> step
POOL_STEPS = {("pipeline.py", "compile_all"): "compile", ("verify.py", "verify_all"): "verify"}


def _brief(rec: dict) -> dict:
    res = rec.get("result", {})
    return {"ok": True, "change_id": rec.get("change_id"), "status": rec.get("status"),
            "timing_s": rec.get("timing_s"), "variants": rec.get("impact", {}).get("variant_count"),
            "verdicts": res.get("verdicts") or res.get("verdicts_after")}


def _job(name: str, arg: str | None) -> dict:
    from labeltwin import config as C
    from labeltwin.changes import ChangeRefused
    try:
        if name == "reset":
            return _reset()
        if name == "implement-regwatch":
            from labeltwin import regwatch
            return _brief(regwatch.implement(arg or "RW-001"))
        if name == "implement-change":
            from labeltwin import changes
            src = {"C3": "QMS CO-0003 (CAPA-0007)"}.get(arg, "QMS change order")
            return _brief(changes.implement(changes.change_request_for(arg), source=src))
        if name == "implement-prompt":
            from labeltwin import prompt
            path = C.ROOT / arg
            res = prompt.apply_decision(C.read_json(path))
            C.write_json(path, res)
            return {"ok": True, "outcome": res["outcome"], "timing_s": res["timing_s"], "file": arg}
        return {"ok": False, "error": f"unknown job {name}"}
    except ChangeRefused as exc:
        return {"ok": False, "refused": str(exc)}


# ----------------------------------------------------------------------------- demo reset with one retry
def _progress(key: str, text: str) -> None:
    """A progress line of this job (child process): to the file :func:`run` reads, and to stderr (command line)."""
    print(text, file=sys.stderr, flush=True)
    path = os.environ.get(PROGRESS_ENV)
    if path:
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"key": key, "text": text}, ensure_ascii=True) + "\n")
        except OSError:
            pass                      # a progress line is a courtesy: it never fails the job


def _pool_step(exc: BaseException) -> str | None:
    """'compile' or 'verify' when ``exc`` came out of a worker-pool step of the demo reset, else None."""
    step, tb = None, exc.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        step = POOL_STEPS.get((os.path.basename(code.co_filename), code.co_name), step)
        tb = tb.tb_next
    return step


def _resource_failure(exc: BaseException) -> bool:
    """A worker-pool failure that a second run with fewer worker processes can get past: a worker process that died
    (BrokenProcessPool), a worker's error that could not be sent back (a pickling TypeError, or the WorkerError that
    names it, e.g. MuPDF out of memory), MemoryError, or OSError (e.g. 'the paging file is too small')."""
    from concurrent.futures.process import BrokenProcessPool

    from labeltwin.pipeline import WorkerError, is_pickling_error
    return isinstance(exc, (BrokenProcessPool, MemoryError, OSError, WorkerError)) or is_pickling_error(exc)


def _first_workers() -> int:
    """Worker processes of the first run: the engine's default for the portfolio (16 on a 24-thread laptop)."""
    from labeltwin import pipeline
    try:
        from labeltwin import masterdata
        return pipeline.default_workers(len(masterdata.load({}).variants()))
    except Exception:  # noqa: BLE001 - the default without a task count is the same for any portfolio of 16+ labels
        return pipeline.default_workers()


class _Tee(io.TextIOBase):
    """Text written to several streams at once (the job's stdout and a buffer that keeps the CLI's refusal line)."""

    def __init__(self, *streams):
        super().__init__()
        self._streams = streams

    @property
    def encoding(self) -> str:
        return getattr(self._streams[0], "encoding", None) or "utf-8"

    def writable(self) -> bool:
        return True

    def write(self, s: str) -> int:
        for st in self._streams:
            st.write(s)
        return len(s)

    def flush(self) -> None:
        for st in self._streams:
            st.flush()


def _retry_note(info: dict) -> dict:
    """The retry, for the job's result: what failed, the worker processes of both runs, and the progress line."""
    if "line" not in info:
        return {}
    return {"retried": {k: info[k] for k in ("after", "step", "first_workers", "workers")}, "progress": [info["line"]]}


def _reset() -> dict:
    """``demo-reset`` (:func:`labeltwin.cli.cmd_demo_reset`) with ONE retry: if its compile or verify worker-pool step
    fails for lack of resources (:func:`_resource_failure`), the reset runs once more with half the worker processes
    (at least 2) and says so in a progress line ("Retried with 8 worker processes after: ...").

    Safe to repeat: every run first deletes the demo state it rebuilds (out/labels, out/ledger with its anchors,
    out/state, out/graph, out/reports, ...), and the ledger reads its head from the file on every append, so the
    second run starts from the same empty state as the first: no duplicate records, no duplicate label versions. A
    failure outside the pool steps, or of the second run, is reported (one readable line), never retried."""
    import argparse
    import gc

    from labeltwin import cli, pipeline
    from labeltwin import config as C

    info: dict = {}

    def attempts(_args) -> int:
        try:
            return cli.cmd_demo_reset(argparse.Namespace(workers=None))
        except Exception as exc:  # noqa: BLE001 - only a pool step's resource failure is retried; the rest re-raised
            step = _pool_step(exc)
            if step is None or not _resource_failure(exc):
                raise
            first = _first_workers()
            info.update(step=step, after=pipeline.describe_failure(exc, step), first_workers=first,
                        workers=max(2, first // 2))
        gc.collect()                  # drop what the failed run still holds (results, traceback frames)
        info["line"] = f"Retried with {info['workers']} worker processes after: {info['after']}"
        _progress("retry", info["line"])
        return cli.cmd_demo_reset(argparse.Namespace(workers=info["workers"]))

    summary = C.REPORTS_OUT / "demo_reset_summary.json"
    before = summary.stat().st_mtime_ns if summary.exists() else None
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(_Tee(sys.stdout, said)):
            rc = cli._run(argparse.Namespace(fn=attempts))  # noqa: SLF001 - the CLI's refusals: 'REFUSED: ...', exit 2
    except Exception as exc:  # noqa: BLE001 - the job's error, one readable line (the traceback goes to stderr)
        traceback.print_exc()
        why = pipeline.describe_failure(exc, _pool_step(exc) or "")
        if "line" not in info:
            return {"ok": False, "error": f"Demo reset failed: {why}"}
        hint = " Close other memory-heavy programs and reset again." if _resource_failure(exc) else ""
        return {"ok": False, "error": f"Demo reset failed twice. With {info['first_workers']} worker processes: "
                                      f"{info['after']}. With {info['workers']}: {why}.{hint}", **_retry_note(info)}
    if not summary.exists() or summary.stat().st_mtime_ns == before:     # stopped before its summary (a refusal)
        said_lines = [ln for ln in said.getvalue().splitlines() if ln.startswith(("REFUSED:", "ERROR:"))]
        return {"ok": False, "error": said_lines[-1] if said_lines else
                f"Demo reset stopped (exit code {rc}) before it wrote its summary", **_retry_note(info)}
    res = {"ok": rc == 0, **C.read_json(summary), **_retry_note(info)}
    if rc != 0:
        n = (res.get("verdicts") or {}).get("FAIL", 0)
        res["error"] = (f"Demo reset finished, but the blind verification gave {n} baseline "
                        f"{'label' if n == 1 else 'labels'} a FAIL verdict")
    return res


# ----------------------------------------------------------------------------- parent side
def _ledger_lines() -> int:
    from labeltwin import config as C
    try:
        with open(C.LEDGER_PATH, "rb") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def _new_records(start: int) -> list[dict]:
    from labeltwin import config as C
    try:
        with open(C.LEDGER_PATH, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()[start:]
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:          # a line being written right now
            break
    return out


def _command(job: str, arg: str | None) -> list[str]:
    return [sys.executable, "-m", "cockpit.jobs", job] + ([arg] if arg else [])


def _line_sink(on_event, on_progress):
    """Where a job's own progress lines go: ``on_progress(key, text)`` when given; else the API job whose
    ``on_record`` is ``on_event`` (api/jobs.py keeps a job's progress lines in ``Job.lines``, under ``Job.lock``, and
    shows them as the job's progress); else nowhere (the job's result still carries them as ``progress``)."""
    if on_progress is not None:
        return on_progress
    owner = getattr(on_event, "__self__", None)
    lines, lock = getattr(owner, "lines", None), getattr(owner, "lock", None)
    if not isinstance(lines, dict) or lock is None:
        return None

    def put(key: str, text: str) -> None:
        with lock:
            lines[key] = text
    return put


class _ProgressFile:
    """The file a child job appends its progress lines to (JSON lines), read incrementally by :func:`run`."""

    def __init__(self):
        self.path, self.pos = None, 0
        try:
            fd, self.path = tempfile.mkstemp(prefix="lt_job_", suffix=".jsonl")
            os.close(fd)
        except OSError:
            self.path = None          # no progress lines; the job itself runs as before

    def read(self) -> list[tuple[str, str]]:
        if not self.path:
            return []
        try:
            with open(self.path, "rb") as fh:
                fh.seek(self.pos)
                data = fh.read()
        except OSError:
            return []
        end = data.rfind(b"\n") + 1               # complete lines only
        self.pos += end
        out = []
        for raw in data[:end].splitlines():
            try:
                d = json.loads(raw)
                out.append((str(d["key"]), str(d["text"])))
            except (ValueError, KeyError, TypeError):
                continue
        return out

    def close(self) -> None:
        if self.path:
            with contextlib.suppress(OSError):
                os.remove(self.path)


def run(job: str, arg: str | None = None, timeout: float = 600.0, on_event=None, on_progress=None) -> dict:
    """Run one job in a child process; returns its result dict (+ wall time), never raises.

    ``on_event(record)`` is called for every new ledger record the job appends (live progress). ``on_progress(key,
    text)`` gets the job's own progress lines (the reset's retry) while it runs; without it they go to the API job
    behind ``on_event`` (:func:`_line_sink`)."""
    sink = _line_sink(on_event, on_progress)
    progress = _ProgressFile()

    def pump() -> None:
        for key, text in progress.read():
            if sink is not None:
                try:
                    sink(key, text)
                except Exception:  # noqa: BLE001 - progress must never break the job
                    pass

    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    if progress.path:
        env[PROGRESS_ENV] = progress.path
    try:
        seen = _ledger_lines() if job != "reset" else 0
        t0 = time.perf_counter()
        p = subprocess.Popen(_command(job, arg), cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding="utf-8", errors="replace", env=env)
        out = err = ""
        while True:
            try:
                out, err = p.communicate(timeout=0.4)
                break
            except subprocess.TimeoutExpired:
                pump()
                if time.perf_counter() - t0 > timeout:
                    p.kill()
                    p.communicate()
                    return {"ok": False, "error": f"job '{job}' did not finish within {timeout:.0f} s", "wall_s": timeout}
                if on_event and job != "reset":
                    new = _new_records(seen)
                    seen += len(new)
                    for rec in new:
                        on_event(rec)
        pump()
        if on_event and job != "reset":
            for rec in _new_records(seen):
                on_event(rec)
        wall = round(time.perf_counter() - t0, 2)
        for line in reversed((out or "").splitlines()):
            if line.startswith(MARK):
                res = json.loads(line[len(MARK):])
                res["wall_s"] = wall
                return res
        tail = (err or out or "").strip().splitlines()[-6:]
        return {"ok": False, "error": " | ".join(tail) or f"exit code {p.returncode}", "wall_s": wall}
    finally:
        progress.close()


def _describe(exc: BaseException) -> str:
    try:
        from labeltwin.pipeline import describe_failure
        return describe_failure(exc)
    except Exception:  # noqa: BLE001 - the engine itself may be what failed to import
        return f"{type(exc).__name__}: {exc}"


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    try:
        res = _job(argv[0], argv[1] if len(argv) > 1 else None)
    except Exception as exc:  # noqa: BLE001 - one readable line for the caller; the traceback stays in the log
        traceback.print_exc()
        res = {"ok": False, "error": _describe(exc)}
    print(MARK + json.dumps(res, ensure_ascii=True, default=str))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
