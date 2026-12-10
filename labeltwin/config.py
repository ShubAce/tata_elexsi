"""Project paths, constants and small shared helpers (canonical JSON, hashing, YAML IO).

Everything that must be deterministic (hashes, file contents) goes through the helpers
in this module so that the same inputs always give byte-identical outputs.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RULES = ROOT / "rules"
PHRASES = ROOT / "phrases"
TEMPLATES = ROOT / "templates"
OUT = Path(os.environ.get("LABELTWIN_OUT") or ROOT / "out")      # override for isolated runs (tests)
LABELS_OUT = OUT / "labels"
REPORTS_OUT = OUT / "reports"
LEDGER_PATH = OUT / "ledger" / "ledger.jsonl"
STATE_DIR = OUT / "state"
GRAPH_OUT = OUT / "graph"
CACHE_DIR = OUT / "cache"

FONT_DIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
FONTS = {
    "regular": FONT_DIR / "arial.ttf",
    "bold": FONT_DIR / "arialbd.ttf",
    "ja": FONT_DIR / "YuGothM.ttc",
    "ja_bold": FONT_DIR / "YuGothB.ttc",
}

MM = 72.0 / 25.4          # PDF points per millimetre
RASTER_DPI = 300          # label PNG resolution (also the barcode pixel grid)
PX_PT = 72.0 / RASTER_DPI  # one raster pixel in points

MARKETS = ("US", "EU", "JP")
PACK_LEVELS = ("UNIT", "BOX", "SHIPPER")
SYNTHETIC_NOTICE = ("Synthetic demo data: fictitious company, products, lots, stock and translations; "
                    "regulatory notices are paraphrased.")


def utc_now() -> str:
    """Current time in UTC as ISO 8601 with a Z suffix (every timestamp LabelTwin writes is UTC)."""
    import datetime as _dt
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_today():
    """Today's date in UTC (verification date, approval dates)."""
    import datetime as _dt
    return _dt.datetime.now(_dt.timezone.utc).date()


_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)   # libyaml: ~7x faster, same safe constructor/resolver


def load_yaml(path: Path | str) -> Any:
    """Load a UTF-8 YAML file (safe loader; the C parser when PyYAML has libyaml - checked to give the same data for
    every YAML file of the project and the demo state)."""
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_YAML_LOADER)  # noqa: S506 - a safe loader


def canonical_json(obj: Any) -> str:
    """Canonical JSON (sorted keys, no whitespace, UTF-8 characters kept) used for hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def sha256_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


_REPLACE_WAITS = (0.005, 0.01, 0.02, 0.04, 0.08, 0.15, 0.25, 0.25, 0.25, 0.25)   # ~1.3 s in all
_NEVER = threading.Event()


def pause(seconds: float) -> None:
    """Wait between file-IO retries. An Event wait, not time.sleep: tests that stub time.sleep to skip the LLM retry
    waits must not also turn these retries into a busy loop that gives up at once."""
    _NEVER.wait(seconds)


def write_json(path: Path | str, obj: Any) -> None:
    """Write pretty JSON (stable diffs) with a trailing newline - atomically: the text goes to a temporary file in the
    same folder, which then replaces the target in one step (``os.replace``), so a concurrent reader sees the old or
    the new file, never a half-written one. On Windows a reader holding the target open blocks the replace for a
    moment: retried for about a second, then the file is overwritten in place (never emptied first) rather than
    failing the action."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=False, default=str) + "\n").encode("utf-8")
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        for wait in (*_REPLACE_WAITS, None):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if wait is not None:
                    pause(wait)
        try:
            with open(path, "r+b") as fh:       # last resort: overwrite, then cut - a reader never sees an empty file
                fh.write(data)
                fh.truncate()
        except FileNotFoundError:
            with open(path, "wb") as fh:
                fh.write(data)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def read_json(path: Path | str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def variant_id(sku: str, market: str, pack: str) -> str:
    return f"{sku}_{market}_{pack}"


def split_variant(vid: str) -> tuple[str, str, str]:
    sku, market, pack = vid.rsplit("_", 2)
    return sku, market, pack


def label_dir(vid: str) -> Path:
    return LABELS_OUT / vid
