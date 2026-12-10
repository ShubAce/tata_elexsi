"""Exact binomial (Clopper-Pearson) confidence bounds.

One-sided 95 % bounds answer the go-live question directly ("recall >= 99.5 % at 95 % confidence"):
``lower(x, n)`` is the largest p such that observing >= x successes has probability <= 5 %.
With zero misses, ``lower(n, n) = 0.05 ** (1 / n)`` - n = 598 is the minimum sample for 99.5 %.
"""
from __future__ import annotations

from scipy.stats import beta


def cp_lower(x: int, n: int, conf: float = 0.95) -> float:
    """One-sided lower confidence bound of a proportion (exact Clopper-Pearson)."""
    if n == 0:
        return 0.0
    return 0.0 if x == 0 else float(beta.ppf(1 - conf, x, n - x + 1))


def cp_upper(x: int, n: int, conf: float = 0.95) -> float:
    """One-sided upper confidence bound of a proportion (exact Clopper-Pearson)."""
    if n == 0:
        return 1.0
    return 1.0 if x == n else float(beta.ppf(conf, x + 1, n - x))


def cp_two_sided(x: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    a = (1 - conf) / 2
    lo = 0.0 if x == 0 else float(beta.ppf(a, x, n - x + 1))
    hi = 1.0 if x == n else float(beta.ppf(1 - a, x + 1, n - x))
    return lo, hi


def min_n_zero_miss(target: float, conf: float = 0.95) -> int:
    """Smallest n with zero misses whose one-sided lower bound reaches ``target``."""
    import math
    return math.ceil(math.log(1 - conf) / math.log(target))
