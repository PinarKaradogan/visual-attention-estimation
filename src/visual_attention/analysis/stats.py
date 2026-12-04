"""Küçük örneklem istatistikleri (P6-03, #60): kişi düzeyinde bootstrap ve Wilcoxon.

Birim kişidir (n ≈ 10). Dış bağımlılık yok; sonuçlar sabit tohumla tekrarlanabilir.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261203
CI_LEVEL = 0.95


@dataclass(frozen=True, slots=True)
class Describe:
    n: int
    mean: float | None
    sd: float | None
    median: float | None
    minimum: float | None
    maximum: float | None
    ci_low: float | None
    ci_high: float | None


def bootstrap_ci(
    values: Sequence[float],
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    level: float = CI_LEVEL,
) -> tuple[float, float] | None:
    """Ortalamanın yüzdelik bootstrap güven aralığı (kişiler yeniden örneklenir)."""
    vals = list(values)
    if len(vals) < 2:
        return None
    rng = random.Random(seed)
    n = len(vals)
    means = sorted(statistics.fmean(rng.choices(vals, k=n)) for _ in range(resamples))
    alpha = (1 - level) / 2
    lo = means[max(0, math.floor(alpha * resamples))]
    hi = means[min(resamples - 1, math.ceil((1 - alpha) * resamples) - 1)]
    return lo, hi


def describe(values: Sequence[float | None]) -> Describe:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return Describe(0, None, None, None, None, None, None, None)
    ci = bootstrap_ci(vals)
    return Describe(
        n=len(vals),
        mean=statistics.fmean(vals),
        sd=statistics.stdev(vals) if len(vals) > 1 else None,
        median=statistics.median(vals),
        minimum=min(vals),
        maximum=max(vals),
        ci_low=None if ci is None else ci[0],
        ci_high=None if ci is None else ci[1],
    )


def _ranks(values: Sequence[float]) -> list[float]:
    """Ortalama sıralar (eşitlikte ortalama)."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


@dataclass(frozen=True, slots=True)
class WilcoxonResult:
    n_nonzero: int
    w_plus: float
    p_two_sided: float | None


def wilcoxon_signed_rank(differences: Sequence[float]) -> WilcoxonResult:
    """Kesin (exact) iki yönlü Wilcoxon işaretli sıra testi; sıfır farklar atılır.

    n ≤ 20 için tüm işaret atamaları sayılır (2^n). Eşit mutlak farklarda ortalama sıra
    kullanılır; kesin dağılım aynı sıralarla kurulduğu için geçerlidir.
    """
    d = [x for x in differences if x != 0]
    n = len(d)
    if n == 0:
        return WilcoxonResult(0, 0.0, None)
    if n > 20:
        raise ValueError("Kesin Wilcoxon n ≤ 20 için uygulanır")
    ranks = _ranks([abs(x) for x in d])
    w_plus = sum(r for r, x in zip(ranks, d, strict=True) if x > 0)
    total = 2**n
    le = ge = 0
    for signs in product((0, 1), repeat=n):
        w = sum(r for r, s in zip(ranks, signs, strict=True) if s)
        le += w <= w_plus + 1e-9
        ge += w >= w_plus - 1e-9
    p = min(1.0, 2 * min(le, ge) / total)
    return WilcoxonResult(n, w_plus, p)
