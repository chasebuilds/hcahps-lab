"""Small statistics helpers, stdlib only, each documented where the method matters.

Wilson score interval: for a proportion p on n responses and z = 1.96, centre =
(p + z^2 / 2n) / (1 + z^2 / n) and half-width = z * sqrt(p(1-p)/n + z^2 / 4n^2) / (1 + z^2 / n).
Two-proportion z-test: pooled proportion, two-sided p-value from the normal distribution.
A composite rate (the mean of item rates on different denominators) is not a plain proportion.
The callers treat it as one on an effective n equal to its smallest item n. Each item rate has
variance at most p_i(1-p_i)/n_min, and by Cauchy-Schwarz and concavity the variance of their mean
is at most p(1-p)/n_min, so the standard error is overstated whatever the item correlation:
intervals come out wide and the test errs toward fewer flags. It is an approximation, not exact.
Benjamini-Hochberg: q_(i) = min over j >= i of p_(j) * m / j, with p sorted ascending.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

Z95 = 1.959964


def pct(frac: float) -> float:
    """A fraction as a percent rounded to one decimal."""
    return round(100 * frac, 1)


def mean(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("mean of no values")
    return sum(values) / len(values)


def median(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("median of no values")
    xs = sorted(values)
    mid = len(xs) // 2
    return xs[mid] if len(xs) % 2 else (xs[mid - 1] + xs[mid]) / 2


def wilson(p: float, n: float, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for proportion p on n responses, clipped to 0..1."""
    if n <= 0:
        raise ValueError("wilson needs n > 0")
    if not 0 <= p <= 1:
        raise ValueError("p must be between 0 and 1")
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    lo = 0.0 if p == 0 else max(0.0, centre - half)
    hi = 1.0 if p == 1 else min(1.0, centre + half)
    return lo, hi


def norm_sf(z: float) -> float:
    """Upper tail of the standard normal."""
    return 0.5 * math.erfc(z / math.sqrt(2))


def two_prop_z(x1: float, n1: float, x2: float, n2: float) -> tuple[float, float]:
    """Pooled two-proportion z statistic and two-sided p-value."""
    if n1 <= 0 or n2 <= 0:
        raise ValueError("both groups need n > 0")
    pooled = (x1 + x2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return 0.0, 1.0
    z = (x1 / n1 - x2 / n2) / se
    return z, min(1.0, 2 * norm_sf(abs(z)))


def bh_adjust(pvalues: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg adjusted p-values (q-values), in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    out = [0.0] * m
    running = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, pvalues[i] * m / rank)
        out[i] = running
    return out


def pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Pearson correlation, None when undefined (under two pairs or no variance)."""
    if len(xs) != len(ys):
        raise ValueError("xs and ys differ in length")
    n = len(xs)
    if n < 2:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    return max(-1.0, min(1.0, sxy / math.sqrt(sxx * syy)))
