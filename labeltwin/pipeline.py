"""Compile pipeline: LabelSpec -> layout -> PDF/PNG -> Label-BOM -> files + ledger events.

Variants are compiled in parallel worker processes (each is independent and deterministic);
ledger events are appended by the parent process so the hash chain stays strictly ordered.

Label versions are immutable: a version that exists in a variant's Label-BOM is never written again
(:class:`VersionExists`), and ``latest`` only moves forward. New versions are allocated by
:func:`state.next_version` inside an approved change (:mod:`changes`); the baseline v1 is built by
``demo-reset``. Scratch print proofs (:func:`compile_proof`) go to ``out/proofs/`` and are never label versions.

Worker pools (here, in :mod:`changes` and in the cockpit's re-verification) run their tasks through
:func:`run_portable`: whatever a task raises or returns can travel back to the parent process. PyMuPDF raises MuPDF
errors as SWIG objects (``pymupdf.mupdf.FzErrorSystem: code=2: malloc (... bytes) failed`` when memory runs out) that
do not pickle; a plain pool reports only "TypeError: cannot pickle 'SwigPyObject' object" and loses the real error.
:func:`describe_failure` turns a failed pool step into one readable line, also for pools this module does not run.
"""
from __future__ import annotations

import os
import pickle
import re
import time
import traceback
from concurrent.futures import ProcessPoolExecutor

from . import config as C
from . import ledger
from .compiler import build_bom, build_spec, render_spec

PROOFS_OUT = C.OUT / "proofs"


class VersionExists(Exception):
    """A label version that already exists would be overwritten (versions are immutable)."""


# ----------------------------------------------------------------------------- worker pools: errors that travel back
class WorkerError(RuntimeError):
    """A pool task raised an exception that cannot travel back from its worker process (it does not pickle, e.g. a
    MuPDF error, whose SWIG pointer does not pickle). Carries the original type, message, task and formatted traceback
    as text, and pickles."""

    def __init__(self, kind: str, message: str, task: str = "", trace: str = ""):
        super().__init__(kind, message, task, trace)

    kind = property(lambda self: self.args[0])          # 'pymupdf.mupdf.FzErrorSystem'
    message = property(lambda self: self.args[1])       # 'code=2: malloc (5017600 bytes) failed'
    task = property(lambda self: self.args[2])          # 'compile MTC-PB-3015_EU_BOX v1'
    trace = property(lambda self: self.args[3])         # the worker's traceback, as text

    def __str__(self) -> str:
        return f"{self.kind}: {self.message}" + (f" ({self.task})" if self.task else "")


def _type_name(exc: BaseException) -> str:
    t = type(exc)
    return t.__qualname__ if t.__module__ in ("builtins", "__main__") else f"{t.__module__}.{t.__qualname__}"


def _text(exc: BaseException) -> str:
    try:
        return str(exc)
    except Exception:  # noqa: BLE001 - a broken __str__ must not hide the error
        return repr(exc)


def default_workers(n_tasks: int | None = None) -> int:
    """Worker processes of a pool step by default: one per task, at most the CPU count - 2 and 16."""
    return max(1, min(16 if n_tasks is None else n_tasks, max(1, (os.cpu_count() or 2) - 2), 16))


def portable_exception(exc: BaseException, task: str = "") -> BaseException:
    """``exc`` itself if it survives the pickle round trip a process pool makes (its type is kept: ChangeRefused,
    MemoryError ...), else a :class:`WorkerError` with its type, message and traceback text."""
    try:
        pickle.loads(pickle.dumps(exc))
        return exc
    except Exception:  # noqa: BLE001 - TypeError, PicklingError, AttributeError ...: all mean "cannot travel"
        trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        return WorkerError(_type_name(exc), _text(exc), task, trace)


def _task_label(fn, args, verb: str) -> str:
    """'compile MTC-PB-3015_EU_BOX v1': the task's verb and its short text arguments (variant, version ...)."""
    items = args if isinstance(args, (tuple, list)) else (args,)
    short = [a for a in items if isinstance(a, str) and 0 < len(a) <= 48 and not any(c in a for c in "/\\:")][:3]
    return " ".join([verb or getattr(fn, "__name__", "task").strip("_")] + short)


def run_portable(fn, args, verb: str = ""):
    """Run the pool task ``fn(args)`` so that its exception and its result can always travel back to the parent
    process: an exception that does not pickle becomes a :class:`WorkerError` (type, message, traceback text), and so
    does a result that does not pickle. Picklable exceptions are re-raised unchanged (their type is kept)."""
    task = _task_label(fn, args, verb)
    try:
        res = fn(args)
    except BaseException as exc:  # noqa: BLE001 - re-raised, as itself or as a WorkerError
        out = portable_exception(exc, task)
        if out is exc:
            raise
        raise out from None
    try:
        pickle.dumps(res)
    except Exception as exc:  # noqa: BLE001
        raise WorkerError(_type_name(exc), f"{_text(exc)} — the task's result cannot be sent back from the worker "
                          "process", task) from None
    return res


_DURING = "During handling of the above exception, another exception occurred:"
_EXC_LINE = re.compile(r"^([A-Za-z_][\w.]*)(?::\s?(.*))?$")


def is_pickling_error(exc: BaseException) -> bool:
    """A process pool's 'cannot pickle' error (a task's result, exception or argument did not pickle)."""
    return isinstance(exc, (TypeError, pickle.PicklingError, AttributeError)) and "pickle" in _text(exc).lower()


def hidden_worker_error(exc: BaseException) -> tuple[str, str] | None:
    """('pymupdf.mupdf.FzErrorSystem', 'code=2: malloc (... bytes) failed'): the worker's own error behind a pool's
    pickling error. A pool that cannot pickle a task's exception sends back the pickling error instead; the worker's
    traceback text it attaches (``__cause__``) still names the original error. None when there is none."""
    tb = getattr(exc.__cause__, "tb", None)         # concurrent.futures.process._RemoteTraceback
    if not is_pickling_error(exc) or not isinstance(tb, str) or _DURING not in tb:
        return None
    for line in reversed(tb.split(_DURING)[-2].strip().strip('"').splitlines()):
        m = _EXC_LINE.match(line)
        if m and m.group(1) not in ("Traceback", "File"):
            return m.group(1), (m.group(2) or "").strip()
    return None


def unmask(exc: BaseException, task: str = "") -> BaseException:
    """A pool's pickling error that hides a worker's own error as a :class:`WorkerError` naming that error; any other
    exception unchanged. For pools whose task this module does not wrap (verify.verify_all)."""
    hidden = hidden_worker_error(exc)
    if hidden is None:
        return exc
    return WorkerError(hidden[0], hidden[1], task, getattr(exc.__cause__, "tb", "") or "")


def _out_of_memory(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in ("malloc", "out of memory", "paging file", "unable to allocate", "memoryerror"))


def describe_failure(exc: BaseException, step: str = "", limit: int = 300) -> str:
    """One readable line for a failed pool step (job errors, the demo reset's retry note): '<Type>: <message>', then
    '— out of memory' when that is what it says, then where (the task, or the ``step``):
    'FzErrorSystem: code=2: malloc (5017600 bytes) failed — out of memory (compile MTC-PB-3015_EU_BOX v1)'.
    A pool's pickling error names the worker's own error behind it (:func:`hidden_worker_error`)."""
    hidden = None if isinstance(exc, WorkerError) else hidden_worker_error(exc)
    if isinstance(exc, WorkerError):
        name, msg, where = exc.kind, exc.message, exc.task
    elif hidden is not None:
        name, msg = hidden
        where = "in a worker process" + (f" of the {step} step" if step else "")
    else:
        name, msg = "MemoryError" if isinstance(exc, MemoryError) else type(exc).__name__, _text(exc)
        where = ""
    name, msg = name.rsplit(".", 1)[-1], msg.strip().rstrip(".")
    text = f"{name}: {msg}" if msg else name
    if isinstance(exc, MemoryError) or _out_of_memory(f"{name} {msg}"):
        text += " — out of memory"
    where = where or (f"in the {step} step" if step else "")
    text += f" ({where})" if where else ""
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def vnum(version: str) -> int:
    return int(str(version)[1:].split("-")[0]) if str(version).startswith("v") else -1


def existing_versions(vid: str) -> dict:
    p = C.label_dir(vid) / "label_bom.json"
    return C.read_json(p).get("versions", {}) if p.exists() else {}


def check_new_version(vid: str, version: str) -> None:
    """Refuse an existing version (released records stay as signed) and any version that is not the next one."""
    have = existing_versions(vid)
    if version in have:
        raise VersionExists(f"{vid} {version} already exists — label versions are immutable (a released, e-signed "
                            "version is never overwritten); a new version is created only by an approved change")
    nxt = f"v{max((vnum(v) for v in have), default=0) + 1}"
    if version != nxt:
        raise VersionExists(f"{vid} {version} is not the next label version ({nxt}) — versions are allocated by an "
                            "approved change, in order")


def output_paths(vid: str, version: str) -> dict[str, str]:
    d = C.label_dir(vid)
    return {"pdf": str(d / f"{version}.pdf"), "png": str(d / f"{version}.png"),
            "spec": str(d / f"{version}.spec.json"), "bom": str(d / "label_bom.json")}


def _rel(p: str) -> str:
    return os.path.relpath(p, C.ROOT).replace("\\", "/")


def compile_variant(vid: str, version: str = "v1", symbol_pack: str | None = None, write: bool = True) -> dict:
    """Compile one variant; returns a summary (hashes, timings, layout scale)."""
    t0 = time.perf_counter()
    if write:
        check_new_version(vid, version)
    spec = build_spec(vid, version, symbol_pack)
    t1 = time.perf_counter()
    pdf, png, lay = render_spec(spec)
    t2 = time.perf_counter()
    paths = output_paths(vid, version)
    arts = {"pdf": _rel(paths["pdf"]), "pdf_sha256": _sha(pdf),
            "png": _rel(paths["png"]), "png_sha256": _sha(png), "png_dpi": C.RASTER_DPI,
            "spec": _rel(paths["spec"])}
    bom = build_bom(spec, lay, arts)
    if write:
        C.label_dir(vid).mkdir(parents=True, exist_ok=True)
        with open(paths["pdf"], "wb") as fh:
            fh.write(pdf)
        with open(paths["png"], "wb") as fh:
            fh.write(png)
        C.write_json(paths["spec"], spec)
        existing = C.read_json(paths["bom"]) if os.path.exists(paths["bom"]) else {"variant_id": vid, "versions": {}}
        existing["versions"][version] = bom
        existing["latest"] = max(existing["versions"], key=vnum)          # never moves backwards
        C.write_json(paths["bom"], existing)
    t3 = time.perf_counter()
    return {"variant_id": vid, "version": version, "symbol_pack": spec["symbol_pack"],
            "rule_packs": spec["rule_packs"], "rule_pack_sha256": spec.get("rule_pack_sha256", {}),
            "spec_sha256": bom["spec_sha256"], "pdf_sha256": arts["pdf_sha256"], "png_sha256": arts["png_sha256"],
            "bom_sha256": C.sha256_obj(bom), "layout_scale": lay.scale, "min_font_pt": lay.min_font_pt,
            "elements": len(bom["elements"]), "trace_coverage": bom["trace_coverage"],
            "ms": {"spec": round((t1 - t0) * 1000, 1), "layout_render": round((t2 - t1) * 1000, 1),
                   "bom_write": round((t3 - t2) * 1000, 1), "total": round((t3 - t0) * 1000, 1)}}


def _sha(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _compile_task(args):
    vid, version, symbol_pack = args
    return compile_variant(vid, version, symbol_pack)


def _worker(args):
    """Pool task: compile one variant. What it raises or returns always reaches the parent (:func:`run_portable`)."""
    return run_portable(_compile_task, args, "compile")


def compile_all(variants: list[str], version: str = "v1", symbol_packs: dict[str, str] | None = None,
                workers: int | None = None, log_ledger: bool = True, reason: str = "baseline build") -> dict:
    """Compile many variants in parallel. ``symbol_packs`` maps market -> pack (None = active). A worker that fails
    raises its own error here (a MuPDF error as a readable :class:`WorkerError`), never a pickling TypeError."""
    t0 = time.perf_counter()
    bad = []
    for v in variants:                       # refuse BEFORE any file is written
        try:
            check_new_version(v, version)
        except VersionExists as exc:
            bad.append(str(exc))
    if bad:
        raise VersionExists(f"{len(bad)} {'variant' if len(bad) == 1 else 'variants'} refused — " + bad[0]
                            + (f" (+{len(bad) - 1} more)" if len(bad) > 1 else ""))
    args = [(v, version, (symbol_packs or {}).get(C.split_variant(v)[1])) for v in variants]
    workers = workers or default_workers(len(args))
    if workers > 1 and len(args) > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(_worker, args))
    else:
        results = [_compile_task(a) for a in args]        # in this process: errors arrive as they are
    wall = time.perf_counter() - t0
    if log_ledger:
        for r in results:
            ledger.append("compile", {"variant_id": r["variant_id"], "version": r["version"], "reason": reason,
                                      "symbol_pack": r["symbol_pack"], "rule_packs": r["rule_packs"],
                                      "rule_pack_sha256": r["rule_pack_sha256"], "spec_sha256": r["spec_sha256"],
                                      "pdf_sha256": r["pdf_sha256"], "png_sha256": r["png_sha256"],
                                      "bom_sha256": r["bom_sha256"]},
                          actor={"type": "agent", "id": "Design agent (compiler)"})
    return {"version": version, "count": len(results), "workers": workers, "wall_s": round(wall, 2),
            "sum_cpu_ms": round(sum(r["ms"]["total"] for r in results), 1), "results": results}


def compile_proof(vid: str, log_ledger: bool = True) -> dict:
    """Scratch print proof of the current master data (NOT a label version): out/proofs/<variant>/<stamp>.pdf/png."""
    import datetime as dt
    spec = build_spec(vid, "proof")
    pdf, png, lay = render_spec(spec)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    d = PROOFS_OUT / vid
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{stamp}.pdf").write_bytes(pdf)
    (d / f"{stamp}.png").write_bytes(png)
    res = {"variant_id": vid, "pdf": _rel(str(d / f"{stamp}.pdf")), "pdf_sha256": _sha(pdf),
           "layout_scale": lay.scale, "min_font_pt": lay.min_font_pt}
    if log_ledger:
        ledger.append("compile", {"variant_id": vid, "version": "proof (not a label version)", "reason": "scratch proof",
                                  "pdf_sha256": res["pdf_sha256"]}, actor={"type": "agent", "id": "Design agent (compiler)"})
    return res
