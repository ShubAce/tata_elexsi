"""Hash-chained audit ledger (append-only JSONL) with an anchor file for the chain head.

Each record holds ``seq``, ``ts`` (UTC, the real "now"), ``event``, ``actor``, ``payload`` and
``prev_hash``; ``hash`` = sha256 over the canonical JSON of the record without ``hash``.
:func:`verify_chain` finds an edit, a deletion or insertion inside the chain, a re-ordering and
syntactic damage (a truncated or hand-broken line); it never raises on a damaged file but reports the
index of every bad record. A hash chain alone CANNOT reveal (a) deleting the newest records, (b) a
forged record followed by re-computing every later hash ("re-chaining") or (c) a forged record
appended at the end with a valid link - every record still matches its predecessor.

Anchor: every e-signature (``approved``), ``released`` and ``demo_reset`` record also writes its
(seq, hash) to a separate anchor file (``out/ledger/anchors/ledger_anchors.jsonl``). :func:`verify_chain`
compares the chain with the anchors: a missing anchored record (truncation), an anchored record whose
hash changed (re-chaining) and an approval or release without an anchor (appended outside LabelTwin)
are reported. The anchor file sits on the same disk, so someone who rewrites BOTH files is not caught:
production needs external anchoring (RFC 3161 time-stamp, WORM storage or a countersigned head hash).

Concurrency: :func:`append` holds an OS-level lock (``<ledger>.lock``; ``msvcrt`` on Windows,
``fcntl`` elsewhere) while it reads the head record and writes the new one (and its anchor), and writes
each record with a single ``write`` call, so the cockpit process and its job processes can append at the
same time without interleaving lines. The head record is read backwards from the end of the file up to
the previous newline (no fixed window), and decoded only as a complete line.

Approvals carry a simulated e-signature (user, role, meaning, timestamp); this is a PoC simulation,
not Part 11 compliant (not a validated 21 CFR Part 11 system).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import config as C

GENESIS = "0" * 64
EVENTS = {"genesis", "compile", "verify", "change_proposed", "impact_assessed", "approved", "released",
          "rejected", "demo_reset", "note", "change_implemented", "redline", "regwatch", "phrase_drafted",
          "translation_qa", "evaluation", "llm_probe"}
MALFORMED = "malformed record (not valid JSON)"
ANCHORED = {"approved", "released", "demo_reset"}      # events whose (seq, hash) is also written to the anchor file
LOCK_TIMEOUT_S = 30.0
_lock = threading.Lock()


class LedgerError(RuntimeError):
    """The ledger cannot be appended to safely (e.g. its last record is unreadable)."""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def record_hash(rec: dict) -> str:
    body = {k: v for k, v in rec.items() if k != "hash"}
    return C.sha256_obj(body)


# ----------------------------------------------------------------------------- reading
def scan(path: Path | None = None) -> Iterator[tuple[int, dict | None, str | None]]:
    """Yield ``(index, record or None, error or None)`` for every non-empty line - never raises on
    a damaged line (truncated write, broken JSON, wrong encoding)."""
    path = path or C.LEDGER_PATH
    if not path.exists():
        return
    with open(path, "rb") as fh:
        i = 0
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            try:
                rec = json.loads(raw.decode("utf-8"))
                if not isinstance(rec, dict):
                    raise ValueError("record is not a JSON object")
                yield i, rec, None
            except (UnicodeDecodeError, ValueError) as exc:
                yield i, None, f"{MALFORMED}: {str(exc)[:80]}"
            i += 1


def read(path: Path | None = None) -> list[dict]:
    """All well-formed records in file order (damaged lines are skipped - :func:`verify_chain`
    reports them)."""
    return [rec for _, rec, err in scan(path) if rec is not None]


def _last_line(path: Path) -> bytes | None:
    """The last complete line of the file, read backwards up to the previous newline."""
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        end = fh.tell()
        buf = b""
        pos = end
        while pos > 0:
            step = min(65536, pos)
            pos -= step
            fh.seek(pos)
            buf = fh.read(step) + buf
            body = buf.rstrip(b"\r\n")
            nl = body.rfind(b"\n")
            if nl >= 0:
                return body[nl + 1:]
        body = buf.rstrip(b"\r\n")
        return body or None


# ----------------------------------------------------------------------------- locking
@contextmanager
def _file_lock(path: Path):
    """Exclusive inter-process lock on ``<path>.lock`` (bounded wait)."""
    lock_path = path.with_name(path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+b")
    t0 = time.monotonic()
    try:
        if os.name == "nt":
            import msvcrt
            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() - t0 > LOCK_TIMEOUT_S:
                        raise LedgerError(f"ledger lock {lock_path.name} not acquired within {LOCK_TIMEOUT_S:.0f} s")
                    time.sleep(0.005)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()


# ----------------------------------------------------------------------------- writing
def append(event: str, payload: dict[str, Any], actor: dict[str, Any] | None = None,
           path: Path | None = None) -> dict:
    """Append one event; returns the stored record (with its hash).

    Raises :class:`LedgerError` if the current head record is unreadable: a new record must link to a
    verified predecessor, so a damaged tail is reported (``ledger-verify``) instead of being extended."""
    if event not in EVENTS:
        raise ValueError(f"unknown ledger event '{event}'")
    path = path or C.LEDGER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock, _file_lock(path):
        prev, seq = GENESIS, 0
        if path.exists() and path.stat().st_size > 0:
            last = _last_line(path)
            try:
                last_rec = json.loads(last.decode("utf-8")) if last else None
                prev, seq = last_rec["hash"], last_rec["seq"] + 1
            except (UnicodeDecodeError, ValueError, TypeError, KeyError) as exc:
                raise LedgerError(f"the last ledger record is unreadable ({type(exc).__name__}) — "
                                  "run `python -m labeltwin ledger-verify`; nothing was appended") from exc
        rec = {"seq": seq, "ts": _now(), "event": event,
               "actor": actor or {"type": "system", "id": "labeltwin"}, "payload": payload, "prev_hash": prev}
        rec["hash"] = record_hash(rec)
        line = (C.canonical_json(rec) + "\n").encode("utf-8")
        with open(path, "ab") as fh:              # one write call per record
            fh.write(line)
            fh.flush()
        if event in ANCHORED:
            ap = anchor_path(path)
            ap.parent.mkdir(parents=True, exist_ok=True)
            with open(ap, "ab") as fh:
                fh.write((C.canonical_json({"seq": seq, "hash": rec["hash"], "event": event, "ts": rec["ts"]}) + "\n")
                         .encode("utf-8"))
    return rec


def anchor_path(path: Path | None = None) -> Path:
    """Anchor file of a ledger: ``<ledger folder>/anchors/<name>_anchors.jsonl`` (a separate file)."""
    path = Path(path or C.LEDGER_PATH)
    return path.parent / "anchors" / f"{path.stem}_anchors.jsonl"


def read_anchors(path: Path | None) -> list[dict]:
    if path is None or not Path(path).exists():
        return []
    out = []
    for raw in Path(path).read_bytes().splitlines():
        if not raw.strip():
            continue
        try:
            out.append(json.loads(raw.decode("utf-8")))
        except (UnicodeDecodeError, ValueError):
            out.append({"seq": None, "hash": None, "damaged": True})
    return out


def _anchor_problems(items: list, anchors: list[dict]) -> list[dict]:
    recs = {i: r for i, r, _e in items if r is not None}
    probs, anchored = [], set()
    for a in anchors:
        if a.get("damaged") or a.get("seq") is None:
            probs.append({"index": len(items), "issue": "anchor file has a damaged line"})
            continue
        anchored.add((a["seq"], a["hash"]))
        if a["seq"] >= len(items):
            probs.append({"index": a["seq"], "issue": f"anchored record #{a['seq']} ({a.get('event')}) is missing — "
                                                      "the ledger was truncated"})
        elif recs.get(a["seq"], {}).get("hash") != a["hash"]:
            probs.append({"index": a["seq"], "issue": f"record #{a['seq']} differs from its anchor — history was "
                                                      "rewritten (re-chained)"})
    for i, r in recs.items():
        if r.get("event") in ANCHORED and (r.get("seq"), r.get("hash")) not in anchored:
            probs.append({"index": i, "issue": f"{r.get('event')} record #{i} has no anchor — not written by LabelTwin "
                                               "(forged or appended outside the application)"})
    return probs


def e_signature(user: str, role: str, meaning: str) -> dict:
    """Simulated electronic signature manifest: name, role, meaning, time (not Part 11 compliant)."""
    return {"type": "human", "id": user, "role": role,
            "signature": {"signed_by": user, "role": role, "meaning": meaning, "signed_at": _now(),
                          "method": "simulated e-signature (PoC)"}}


# ----------------------------------------------------------------------------- verification
def verify_chain(path: Path | None = None, records: list[dict] | None = None,
                 anchors: Path | bool | None = None) -> dict:
    """Recompute every hash and link, then compare with the anchor file. Returns {ok, count, head,
    first_bad_index, problems, anchors}; a damaged (unparsable) line is a problem at its index - this function
    never raises on file content. ``anchors``: anchor file (default: the ledger's own), ``False`` = chain only."""
    if anchors is None:
        anchors = anchor_path(path) if records is None else False
    if records is not None:
        items = [(i, r, None) for i, r in enumerate(records)]
    else:
        try:
            items = list(scan(path))
        except OSError as exc:
            return {"ok": False, "count": 0, "head": GENESIS, "first_bad_index": 0,
                    "problems": [{"index": 0, "issue": f"ledger unreadable: {exc}"}]}
    problems = []
    prev: str | None = GENESIS
    for i, rec, err in items:
        if rec is None:
            problems.append({"index": i, "issue": err or MALFORMED})
            prev = None                                    # the next link cannot be confirmed either
            continue
        if rec.get("seq") != i:
            problems.append({"index": i, "issue": f"sequence number {rec.get('seq')} != {i} (deleted/inserted record)"})
        if rec.get("prev_hash") != prev:
            problems.append({"index": i, "issue": "prev_hash does not match previous record hash"
                             if prev is not None else "prev_hash cannot be confirmed (previous record is malformed)"})
        try:
            ok_hash = record_hash(rec) == rec.get("hash")
        except (TypeError, ValueError):
            ok_hash = False
        if not ok_hash:
            problems.append({"index": i, "issue": "record content does not match its hash (tampered)"})
        prev = rec.get("hash")
    anc = read_anchors(anchors) if anchors else []
    if anchors:
        problems += _anchor_problems(items, anc)
    head = items[-1][1].get("hash", GENESIS) if items and items[-1][1] else (GENESIS if not items else "unreadable")
    return {"ok": not problems, "count": len(items), "head": head,
            "first_bad_index": min(p["index"] for p in problems) if problems else None, "problems": problems,
            "anchors": {"file": str(anchors) if anchors else None, "count": len(anc),
                        "last_seq": max((a["seq"] for a in anc if a.get("seq") is not None), default=None)}}


def reset(path: Path | None = None) -> None:
    path = path or C.LEDGER_PATH
    for p in (path, anchor_path(path)):
        if p.exists():
            p.unlink()
