"""Dates on label artwork (blind verifier): recognition, ambiguity and attribution.

* :func:`find_dates` - every date-like string with its format (ISO, MM/DD/YYYY, DD.MM.YYYY, month names in
  EN/DE/FR/IT/ES, Japanese 年月日, MM/YYYY, ...), in text order.
* :func:`year_month_unambiguous` - MDR Annex I 23.2(i) asks for the use-by date "at least in terms of year and
  month"; a numeric day/month form is unambiguous only if the other reading (day <-> month) is impossible or
  gives the same month (18.10.2029: yes; 05.10.2029: no).
* :func:`captioned_dates` - dates outside the symbol value fields attributed by the caption in front of them
  ("Use-by date 2029-10-18", "EXP 2029-10-18", "使用期限 2029-10-18"). Approved captions are the ISO 15223-1 symbol
  titles of the phrase library; common synonyms are recognised for attribution only (they are not approved copy).
"""
from __future__ import annotations

import datetime as dt
import re

MONTHS: dict[str, int] = {}
for _i, _names in enumerate((
        "jan january januar janv janvier gen gennaio ene enero", "feb february februar févr fevr février fevrier "
        "febbraio febrero", "mar march mär märz mrz mars marzo", "apr april avr avril aprile abr abril",
        "may mai mag maggio mayo", "jun june juni juin giu giugno junio", "jul july juli juil juillet lug luglio julio",
        "aug august août aout ago agosto", "sep sept september septembre set settembre septiembre",
        "oct october okt oktober octobre ott ottobre octubre", "nov november novembre noviembre",
        "dec december dez dezember déc décembre decembre dic dicembre diciembre"), 1):
    for _n in _names.split():
        MONTHS[_n] = _i
_MON = r"([A-Za-zÀ-ÿ]{3,10})\.?"
_Y = r"((?:19|20)\d{2})"
_M = r"(0?[1-9]|1[0-2])"
# (format, regex, (year, month, day) group indices, month written as a word?) - first match wins per position
DATE_PATTERNS = [
    ("YYYY-MM-DD", re.compile(r"(?<![\d/.-])(\d{4})-(\d{2})-(\d{2})(?![\d/.-])"), (1, 2, 3), False),
    ("MM/DD/YYYY", re.compile(r"(?<![\d/.-])(\d{1,2})/(\d{1,2})/(\d{4})(?![\d/.-])"), (3, 1, 2), False),
    ("DD.MM.YYYY", re.compile(r"(?<![\d/.-])(\d{1,2})\.(\d{1,2})\.(\d{4})(?![\d/.-])"), (3, 2, 1), False),
    ("YYYY/MM/DD", re.compile(r"(?<![\d/.-])(\d{4})/(\d{1,2})/(\d{1,2})(?![\d/.-])"), (1, 2, 3), False),
    ("YYYY.MM.DD", re.compile(r"(?<![\d/.-])(\d{4})\.(\d{1,2})\.(\d{1,2})(?![\d/.-])"), (1, 2, 3), False),
    ("YYYY年M月D日", re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日"), (1, 2, 3), False),
    ("DD MMM YYYY", re.compile(r"(?<![\w.])(\d{1,2})[\s.\-/]{0,2}" + _MON + r"[\s.\-/]{0,2}" + _Y + r"(?!\d)"),
     (3, 2, 1), True),
    ("MMM DD, YYYY", re.compile(r"(?<![\w])" + _MON + r"\s+(\d{1,2}),?\s+" + _Y + r"(?!\d)"), (3, 1, 2), True),
    ("MMM YYYY", re.compile(r"(?<![\w])" + _MON + r"[\s\-/]{0,2}" + _Y + r"(?!\d)"), (2, 1, None), True),
    ("YYYY年M月", re.compile(r"(\d{4})年(\d{1,2})月(?!\d)"), (1, 2, None), False),
    ("YYYY-MM", re.compile(r"(?<![\d/.-])(\d{4})-(\d{2})(?![\d/.-])"), (1, 2, None), False),
    ("YYYY/MM", re.compile(r"(?<![\d/.-])" + _Y + r"[/.]" + _M + r"(?![\d/.-])"), (1, 2, None), False),
    ("MM/YYYY", re.compile(r"(?<![\d/.-])" + _M + r"[/.\-]" + _Y + r"(?![\d/.-])"), (2, 1, None), False),
]
ISO_FORMATS = ("YYYY-MM-DD", "YYYY-MM")             # ISO 8601 forms accepted next to ISO 15223-1 date symbols
DAY_MONTH_FORMATS = {"MM/DD/YYYY": (1, 2), "DD.MM.YYYY": (2, 1)}      # (month group, day group) of the regex


def _scan(text: str) -> list[tuple[int, int, str, dt.date | None, str]]:
    out, taken = [], []
    for fmt, rx, (yi, mi, di), named in DATE_PATTERNS:
        for m in rx.finditer(text):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            if named:
                mon = MONTHS.get(m.group(mi).lower().rstrip("."))
                if mon is None:
                    continue
            else:
                mon = int(m.group(mi))
            taken.append((m.start(), m.end()))
            try:
                d = dt.date(int(m.group(yi)), mon, int(m.group(di)) if di else 1)
            except ValueError:
                d = None
            out.append((m.start(), m.end(), fmt, d, m.group(0)))
    return sorted(out, key=lambda x: x[0])


def find_dates(text: str) -> list[tuple[str, dt.date | None, str]]:
    """All date-like strings -> (format, date or None if invalid, raw), in text order. Month names in
    EN/DE/FR/IT/ES are recognised ("30 Nov 2026", "OCT 2029"), as are MM/YYYY, MM.YYYY and YYYY/MM."""
    return [(f, d, raw) for _s, _e, f, d, raw in _scan(text)]


def find_dates_at(text: str) -> list[tuple[int, int, str, dt.date | None, str]]:
    """Like :func:`find_dates` with the (start, end) position of every match."""
    return _scan(text)


def year_month_unambiguous(fmt: str, raw: str) -> bool:
    """Can a reader tell year and month without knowing the convention? Numeric day/month forms are ambiguous
    when both numbers could be a month and differ (05.10.2029); 18.10.2029 or 10/18/2029 are not."""
    if fmt not in DAY_MONTH_FORMATS:
        return True
    a, b = (int(x) for x in re.findall(r"\d+", raw)[:2])
    return not (a <= 12 and b <= 12 and a != b)


# ----------------------------------------------------------------------------- captions (attribution)
USE_BY, MANUFACTURE = "use_by_date", "manufacture_date"
CAPTION_PHRASES = {USE_BY: "PH-SYM-5.1.4", MANUFACTURE: "PH-SYM-5.1.3"}       # ISO 15223-1 symbol titles
SYNONYMS = {  # recognised to attribute a date (consistency check) - NOT approved copy
    USE_BY: ["use by", "use-by", "use before", "expiry date", "expiry", "expiration date", "expiration", "exp",
             "verw. bis", "verfallsdatum", "verfall", "à utiliser avant", "date de péremption", "péremption",
             "scadenza", "da usare entro", "caducidad", "fecha de caducidad", "使用期限", "有効期限"],
    MANUFACTURE: ["date of manufacture", "manufactured", "manufacturing date", "mfg", "mfd", "mfg. date", "herstelldatum",
                  "hergestellt", "date de fabrication", "fabriqué le", "data di produzione", "fabbricazione",
                  "fecha de fabricación", "fabricación", "製造年月日", "製造日"],
}


def caption_table(md) -> dict[str, list[tuple[str, bool]]]:
    """kind -> [(caption, approved?)]: approved ISO 15223-1 symbol titles (all languages) + synonyms."""
    out: dict[str, list[tuple[str, bool]]] = {}
    for kind, pid in CAPTION_PHRASES.items():
        approved = [t for t in (md.phrases.get(pid, {}).get("text") or {}).values() if t]
        out[kind] = [(c, True) for c in approved] + [(c, False) for c in SYNONYMS[kind]
                                                    if c.casefold() not in {a.casefold() for a in approved}]
        out[kind].sort(key=lambda x: len(x[0]), reverse=True)
    return out


def caption_before(text: str, start: int, table: dict) -> tuple[str, str, bool] | None:
    """(kind, caption, approved) if the text right before ``start`` ends with a use-by / manufacture caption."""
    pre = text[:start].rstrip().rstrip(":：").rstrip().casefold()
    for kind, caps in table.items():
        for cap, approved in caps:
            c = cap.casefold()
            if pre.endswith(c) and (len(pre) == len(c) or not pre[-len(c) - 1].isalnum()):
                return kind, cap, approved
    return None


def captioned_dates(lines, table: dict, skip=lambda ln, s, e: False) -> list[dict]:
    """Dates attributed by a caption in front of them (outside the symbol value fields; ``skip`` excludes those)."""
    out = []
    for ln in lines:
        for s, e, fmt, d, raw in _scan(ln.text):
            if skip(ln, s, e):
                continue
            cap = caption_before(ln.text, s, table)
            if cap:
                out.append({"kind": cap[0], "caption": cap[1], "approved_caption": cap[2], "format": fmt, "date": d,
                            "raw": raw, "line": ln, "text": ln.text})
    return out
