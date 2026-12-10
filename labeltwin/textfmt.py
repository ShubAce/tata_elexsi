"""Human-readable formatting for messages a reviewer reads (findings, ledger summaries, UI tables).

Never print Python reprs (``['it']``, ``{'EU': 15}``, ``None``, ``36.0``) into text meant for people.
"""
from __future__ import annotations

from typing import Any, Iterable


def fmt_list(items: Iterable[Any] | None, upper: bool = True, empty: str = "none") -> str:
    """['de', 'it'] -> 'DE, IT' (language codes and ids upper-cased by default)."""
    xs = [str(x).upper() if upper else str(x) for x in (items or [])]
    return ", ".join(xs) if xs else empty


def fmt_counts(d: dict | None, sep: str = " · ", empty: str = "none") -> str:
    """{'EU': 15, 'US': 0} -> 'EU 15 · US 0'; {'PASS': 45} -> 'PASS 45'."""
    if not d:
        return empty
    return sep.join(f"{k} {fmt_num(v)}" for k, v in d.items())


def fmt_num(x: Any) -> str:
    """36.0 -> '36', 0.014 -> '0.014', None -> '-'."""
    if x is None:
        return "-"
    if isinstance(x, float):
        return str(int(x)) if x.is_integer() else f"{x:g}"
    return str(x)


def fmt_value(x: Any) -> str:
    """Any value as text without Python syntax: lists joined, dicts as 'k v', None as '-'."""
    if x is None:
        return "-"
    if isinstance(x, dict):
        return fmt_counts(x)
    if isinstance(x, (list, tuple, set)):
        return ", ".join(fmt_value(v) for v in x) or "-"
    return fmt_num(x)


def trunc_words(text: Any, n: int) -> str:
    """Shorten at a word boundary with an ellipsis (never mid-word)."""
    s = "" if text is None else str(text)
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0] if " " in s[:n] else s[:n]
    return cut.rstrip(" ,;:/-·") + " …"
