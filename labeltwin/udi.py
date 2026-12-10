"""GS1 / UDI utilities: GTIN check digits, element strings, HRI, encoding (zint) and decoding (zxing-cpp).

Element strings are handled as ordered lists of ``(ai, value)`` pairs.
Formats: *bracketed* ``[01]...[17]...`` (zint input), *HRI* ``(01)...(17)...`` (printed text),
*raw* ``01...17...10...`` with ``<GS>`` (0x1D) after variable-length fields that are not last.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

import numpy as np

GS = "\x1d"
# AI table (subset used by medical-device UDIs): fixed length or max length, numeric flag, date flag
AI_TABLE: dict[str, dict] = {
    "00": {"title": "SSCC", "len": 18, "fixed": True, "numeric": True},
    "01": {"title": "GTIN", "len": 14, "fixed": True, "numeric": True, "check_digit": True},
    "10": {"title": "BATCH/LOT", "len": 20, "fixed": False, "numeric": False},
    "11": {"title": "PROD DATE", "len": 6, "fixed": True, "numeric": True, "date": True, "dd00": True},
    "17": {"title": "USE BY OR EXPIRY", "len": 6, "fixed": True, "numeric": True, "date": True, "dd00": True},
    "21": {"title": "SERIAL", "len": 20, "fixed": False, "numeric": False},
}
# GS1 AI encodable character set 82
CSET82 = set("!\"%&'()*+,-./0123456789:;<=>?ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz")


# ----------------------------------------------------------------------------- check digits
def gs1_check_digit(body: str) -> str:
    """GS1 mod-10 check digit for the digits *before* the check digit (any GS1 key length)."""
    if not body.isdigit():
        raise ValueError(f"GS1 key body must be numeric: {body!r}")
    total = sum(int(ch) * (3 if i % 2 == 0 else 1) for i, ch in enumerate(reversed(body)))
    return str((10 - total % 10) % 10)


def gtin_is_valid(gtin: str) -> bool:
    """True for a numeric GTIN-8/12/13/14 whose last digit is the correct check digit."""
    return gtin.isdigit() and len(gtin) in (8, 12, 13, 14) and gs1_check_digit(gtin[:-1]) == gtin[-1]


def make_gtin14(indicator: str, company_prefix: str, item_ref: str) -> str:
    body = f"{indicator}{company_prefix}{item_ref}"
    if len(body) != 13:
        raise ValueError("indicator + company prefix + item reference must be 13 digits")
    return body + gs1_check_digit(body)


# ----------------------------------------------------------------------------- dates
def yymmdd(d: dt.date) -> str:
    return d.strftime("%y%m%d")


def parse_yymmdd(s: str, ref_year: int = 2026) -> dt.date:
    """GS1 YYMMDD -> date. Century per GS1 sliding window; DD=00 means last day of month."""
    if not (len(s) == 6 and s.isdigit()):
        raise ValueError(f"not a YYMMDD date: {s!r}")
    yy, mm, dd = int(s[:2]), int(s[2:4]), int(s[4:])
    cur = ref_year % 100
    century = ref_year - cur
    diff = yy - cur
    if diff > 50:
        century -= 100
    elif diff < -49:
        century += 100
    year = century + yy
    if dd == 0:
        import calendar
        dd = calendar.monthrange(year, mm)[1]
    return dt.date(year, mm, dd)


# ----------------------------------------------------------------------------- element strings
Elements = list[tuple[str, str]]


def build_elements(gtin: str, lot: str | None = None, expiry: dt.date | None = None,
                   prod_date: dt.date | None = None) -> Elements:
    """UDI element list in GS1-recommended order: fixed-length AIs first, lot last."""
    els: Elements = [("01", gtin)]
    if prod_date:
        els.append(("11", yymmdd(prod_date)))
    if expiry:
        els.append(("17", yymmdd(expiry)))
    if lot:
        els.append(("10", lot))
    return els


def to_bracketed(els: Elements) -> str:
    return "".join(f"[{ai}]{v}" for ai, v in els)


def to_hri(els: Elements) -> str:
    return "".join(f"({ai}){v}" for ai, v in els)


def to_raw(els: Elements) -> str:
    parts = []
    for i, (ai, v) in enumerate(els):
        parts.append(ai + v)
        if not AI_TABLE.get(ai, {"fixed": False})["fixed"] and i < len(els) - 1:
            parts.append(GS)
    return "".join(parts)


_HRI_RE = re.compile(r"\((\d{2,4})\)([^()\s]*)")


def parse_hri(text: str) -> Elements:
    """Parse printed HRI such as ``(01)0061...(17)291018 (10)26J0418`` (spaces/newlines allowed)."""
    return [(m.group(1), m.group(2)) for m in _HRI_RE.finditer(text)]


def parse_raw(raw: str) -> tuple[Elements, list[str]]:
    """Parse a raw GS1 element string (as transmitted, GS separated). Returns (elements, errors)."""
    els: Elements = []
    errors: list[str] = []
    i = 0
    while i < len(raw):
        if raw[i] == GS:
            i += 1
            continue
        ai = raw[i:i + 2]
        spec = AI_TABLE.get(ai)
        if spec is None:
            errors.append(f"unknown or unsupported AI '{ai}' at position {i}")
            break
        i += 2
        if spec["fixed"]:
            val = raw[i:i + spec["len"]]
            i += spec["len"]
        else:
            j = raw.find(GS, i)
            j = len(raw) if j < 0 else j
            val = raw[i:j]
            i = j
        els.append((ai, val))
    return els, errors


def validate_elements(els: Elements, ref_year: int = 2026) -> list[str]:
    """GS1 syntax validation: known AI, length, character set, date validity, GTIN check digit."""
    issues: list[str] = []
    seen = set()
    for ai, val in els:
        spec = AI_TABLE.get(ai)
        if spec is None:
            issues.append(f"AI ({ai}) is not in the AI table")
            continue
        if ai in seen:
            issues.append(f"AI ({ai}) appears more than once")
        seen.add(ai)
        if spec["fixed"] and len(val) != spec["len"]:
            issues.append(f"AI ({ai}) must be exactly {spec['len']} characters, got {len(val)}")
        if not spec["fixed"] and not (1 <= len(val) <= spec["len"]):
            issues.append(f"AI ({ai}) length must be 1..{spec['len']}, got {len(val)}")
        if spec["numeric"] and not val.isdigit():
            issues.append(f"AI ({ai}) must be numeric")
        if not spec["numeric"] and any(ch not in CSET82 for ch in val):
            issues.append(f"AI ({ai}) contains characters outside GS1 character set 82")
        if spec.get("date") and val.isdigit() and len(val) == 6:
            mm, dd = int(val[2:4]), int(val[4:])
            if not 1 <= mm <= 12 or (dd == 0 and not spec.get("dd00")):
                issues.append(f"AI ({ai}) is not a valid YYMMDD date: {val}")
            else:
                try:
                    parse_yymmdd(val, ref_year)
                except ValueError:
                    issues.append(f"AI ({ai}) is not a valid YYMMDD date: {val}")
    if "01" not in seen:
        issues.append("mandatory AI (01) GTIN missing")
    return issues


def gtin_issue(els: Elements) -> str | None:
    gtin = dict(els).get("01")
    if gtin is None:
        return "no AI (01)"
    if not (len(gtin) == 14 and gtin.isdigit()):
        return f"GTIN {gtin!r} is not 14 digits"
    expected = gs1_check_digit(gtin[:-1])
    if expected != gtin[-1]:
        return f"GTIN {gtin} check digit is {gtin[-1]}, expected {expected}"
    return None


# ----------------------------------------------------------------------------- encoding (zint)
def _zint_symbol(symbology: str, data: str, nocheck: bool):
    import zint
    sym = zint.Symbol()
    sym.symbology = zint.Symbology.DATAMATRIX if symbology == "GS1_DATAMATRIX" else zint.Symbology.GS1_128
    mode = zint.InputMode.GS1
    if nocheck:  # used only to simulate artwork defects (e.g. a wrong GTIN check digit)
        mode = zint.InputMode.GS1 | zint.InputMode.GS1NOCHECK
    sym.input_mode = mode
    sym.scale = 0.5           # 1 pixel per module
    sym.show_text = False
    sym.encode(data)
    sym.buffer()
    return sym


def encode_modules(symbology: str, els: Elements, nocheck: bool = False) -> np.ndarray:
    """Encode with libzint and return the module matrix (bool, True = dark).

    GS1 DataMatrix -> 2-D array rows x cols; GS1-128 -> 1-D array of modules (bars).
    """
    sym = _zint_symbol(symbology, to_bracketed(els), nocheck)
    bm = np.asarray(sym.bitmap)
    dark = (bm[:, :, 0] if bm.ndim == 3 else bm) < 128
    if symbology == "GS1_DATAMATRIX":
        if dark.shape != (sym.rows, sym.width):
            raise RuntimeError(f"unexpected zint bitmap {dark.shape} for {sym.rows}x{sym.width}")
        return dark
    return dark[0, :]


# ----------------------------------------------------------------------------- decoding (zxing-cpp)
@dataclass
class Decoded:
    format: str
    symbology_identifier: str
    content_type: str
    text_hri: str
    raw: str
    corners: list[tuple[float, float]]
    bbox: tuple[float, float, float, float]
    version: str | None = None
    elements: Elements = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)

    @property
    def is_gs1(self) -> bool:
        return self.symbology_identifier in ("]d2", "]C1") or self.content_type.endswith("GS1")


def decode(gray: np.ndarray) -> list[Decoded]:
    """Decode all DataMatrix / Code 128 symbols in a grayscale image (uint8)."""
    import zxingcpp
    res = zxingcpp.read_barcodes(gray, formats=(zxingcpp.BarcodeFormat.DataMatrix, zxingcpp.BarcodeFormat.Code128))
    out = []
    for r in res:
        p = r.position
        corners = [(p.top_left.x, p.top_left.y), (p.top_right.x, p.top_right.y),
                   (p.bottom_right.x, p.bottom_right.y), (p.bottom_left.x, p.bottom_left.y)]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        raw = bytes(r.bytes).decode("latin-1")
        extra = r.extra if isinstance(r.extra, dict) else {}
        d = Decoded(format=str(r.format).split(".")[-1], symbology_identifier=r.symbology_identifier,
                    content_type=str(r.content_type).split(".")[-1], text_hri=r.text, raw=raw,
                    corners=corners, bbox=(min(xs), min(ys), max(xs), max(ys)), version=extra.get("Version"))
        if d.is_gs1:
            d.elements, d.parse_errors = parse_raw(raw)
        out.append(d)
    out.sort(key=lambda d: (d.bbox[1], d.bbox[0]))
    return out
