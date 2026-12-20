# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Statistics for paired differences (EXPERIMENT_METHODOLOGY.md, section 6).

Everything here is plain Python with an explicit ``random.Random`` per
method, so a stored seed reproduces every number on any machine. Units that
share a game (``groups``) are resampled, flipped and weighted together,
because they are not independent (methodology 6.3).

* ``describe``: n, mean, median, standard deviation, range, histogram.
* ``bootstrap_interval``: percentile interval of the mean, resampling games.
* ``sign_flip_test``: two-sided permutation p-value; exact when there are at
  most 16 games, Monte Carlo otherwise.
* ``wilcoxon``: Wilcoxon signed-rank test, two-sided, zero differences
  dropped; the exact distribution for up to 50 differences with no ties and no
  zeros, otherwise the normal approximation with the tie correction and no
  continuity correction. The tests check both against SciPy (``method="exact"``
  and ``method="asymptotic"``).
* ``bayesian_bootstrap``: posterior of the mean with Dirichlet(1, ..., 1)
  weights on games, its credible interval and the posterior probability of
  lying above, inside and below the ROPE.
* ``holm``: Holm's step-down adjustment of p-values.

Percentiles use linear interpolation between order statistics.
"""

from __future__ import annotations

import itertools
import math
import operator
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

EXACT_SIGN_FLIP_GROUPS = 16
EXACT_WILCOXON_N = 50


@dataclass(frozen=True)
class Groups:
    """Per-game sums and counts: the resampling unit for clustered data."""

    sums: tuple[float, ...]
    counts: tuple[int, ...]

    @classmethod
    def of(cls, values: Sequence[float], groups: Sequence[str] | None = None) -> Groups:
        if groups is None:
            return cls(tuple(float(v) for v in values), tuple(1 for _ in values))
        if len(groups) != len(values):
            raise ValueError("values and groups differ in length")
        sums: dict[str, float] = {}
        counts: dict[str, int] = {}
        for value, group in zip(values, groups, strict=True):
            sums[group] = sums.get(group, 0.0) + float(value)
            counts[group] = counts.get(group, 0) + 1
        keys = sorted(sums)
        return cls(tuple(sums[k] for k in keys), tuple(counts[k] for k in keys))

    def __len__(self) -> int:
        return len(self.sums)


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """The q-th quantile (0..1) by linear interpolation; ``sorted_values`` must be sorted."""
    if not sorted_values:
        raise ValueError("no values")
    h = (len(sorted_values) - 1) * q
    low = math.floor(h)
    high = min(low + 1, len(sorted_values) - 1)
    return float(sorted_values[low] + (h - low) * (sorted_values[high] - sorted_values[low]))


def histogram(
    values: Sequence[float], width: float = 0.02, max_bins: int = 60
) -> dict[str, object]:
    """Counts in bins of ``width`` aligned to multiples of it (widened to fit ``max_bins``)."""
    if not values:
        return {"start": 0.0, "width": width, "counts": []}
    low, high = min(values), max(values)
    while True:
        start = math.floor(low / width + 1e-9) * width
        bins = max(1, math.floor((high - start) / width + 1e-9) + 1)
        if bins <= max_bins:
            break
        width *= 2
    counts = [0] * bins
    for value in values:
        counts[min(bins - 1, max(0, math.floor((value - start) / width + 1e-9)))] += 1
    return {"start": round(start, 6), "width": round(width, 6), "counts": counts}


def describe(values: Sequence[float]) -> dict[str, object]:
    n = len(values)
    if n == 0:
        return {"n": 0}
    sd = statistics.stdev(values) if n > 1 else 0.0
    mean = statistics.fmean(values)
    return {
        "n": n,
        "mean": mean,
        "median": statistics.median(values),
        "sd": sd,
        "min": min(values),
        "max": max(values),
        "dz": mean / sd if sd > 0 else None,
        "histogram": histogram(values),
    }


def bootstrap_means(groups: Groups, replicates: int, rng: random.Random) -> list[float]:
    """Means of ``replicates`` resamples of whole games, with replacement."""
    g = len(groups)
    if g == 0:
        raise ValueError("no values")
    indices = range(g)
    sums, counts = groups.sums, groups.counts
    out = []
    for _ in range(replicates):
        pick = rng.choices(indices, k=g)
        out.append(sum(sums[i] for i in pick) / sum(counts[i] for i in pick))
    return out


def bootstrap_interval(
    groups: Groups, level: float, replicates: int, rng: random.Random
) -> tuple[float, float]:
    means = sorted(bootstrap_means(groups, replicates, rng))
    tail = (1 - level) / 2
    return percentile(means, tail), percentile(means, 1 - tail)


def sign_flip_test(groups: Groups, replicates: int, rng: random.Random) -> dict[str, object]:
    """Two-sided p-value for "the mean difference is zero", flipping whole games.

    p = (1 + #{|flipped mean| >= |observed mean|}) / (1 + M) for M random
    sign vectors (methodology 6.4); with at most 16 games every one of the 2^G
    sign vectors is enumerated and p is the exact proportion.
    """
    g = len(groups)
    total = sum(groups.counts)
    observed = abs(sum(groups.sums)) / total
    tolerance = 1e-12 * max(1.0, observed)
    sums = groups.sums
    if g <= EXACT_SIGN_FLIP_GROUPS:
        hits = 0
        for signs in itertools.product((1.0, -1.0), repeat=g):
            if abs(sum(map(operator.mul, signs, sums))) / total >= observed - tolerance:
                hits += 1
        return {"p": hits / 2**g, "method": "exact", "replicates": 2**g}
    hits = 0
    choices = (1.0, -1.0)
    for _ in range(replicates):
        flips = rng.choices(choices, k=g)
        if abs(sum(map(operator.mul, flips, sums))) / total >= observed - tolerance:
            hits += 1
    return {"p": (1 + hits) / (1 + replicates), "method": "monte_carlo", "replicates": replicates}


def _normal_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def _ranks(values: Sequence[float]) -> tuple[list[float], list[int]]:
    """Average ranks (1-based) of ``values`` and the sizes of tied groups."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    ties = []
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        average = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = average
        if j > i:
            ties.append(j - i + 1)
        i = j + 1
    return ranks, ties


def _exact_signed_rank_cdf(n: int, statistic: int) -> float:
    """P(W <= statistic) for the signed-rank statistic of n untied differences."""
    max_sum = n * (n + 1) // 2
    counts = [0] * (max_sum + 1)
    counts[0] = 1
    for rank in range(1, n + 1):
        for s in range(max_sum, rank - 1, -1):
            counts[s] += counts[s - rank]
    return float(sum(counts[: statistic + 1]) / 2**n)


def wilcoxon(values: Sequence[float]) -> dict[str, object]:
    """Two-sided Wilcoxon signed-rank test; zero differences are dropped."""
    nonzero = [v for v in values if v != 0]
    n = len(nonzero)
    if n == 0:
        return {"statistic": 0.0, "p": 1.0, "n": 0, "method": "none"}
    ranks, ties = _ranks([abs(v) for v in nonzero])
    r_plus = sum(r for r, v in zip(ranks, nonzero, strict=True) if v > 0)
    r_minus = sum(r for r, v in zip(ranks, nonzero, strict=True) if v < 0)
    statistic = min(r_plus, r_minus)
    if n <= EXACT_WILCOXON_N and not ties and n == len(values):
        p = min(1.0, 2 * _exact_signed_rank_cdf(n, int(statistic)))
        return {"statistic": statistic, "p": p, "n": n, "method": "exact"}
    mean = n * (n + 1) / 4
    variance = n * (n + 1) * (2 * n + 1) / 24 - sum(t**3 - t for t in ties) / 48
    if variance <= 0:
        return {"statistic": statistic, "p": 1.0, "n": n, "method": "normal"}
    z = (r_plus - mean) / math.sqrt(variance)
    return {
        "statistic": statistic,
        "p": min(1.0, 2 * _normal_sf(abs(z))),
        "n": n,
        "method": "normal",
    }


def bayesian_bootstrap(
    groups: Groups,
    level: float,
    replicates: int,
    rng: random.Random,
    rope: tuple[float, float],
) -> dict[str, float]:
    """Posterior of the mean under Dirichlet(1, ..., 1) weights on games (methodology 6.5)."""
    g = len(groups)
    if g == 0:
        raise ValueError("no values")
    sums, counts = groups.sums, groups.counts
    draws = []
    expo = rng.expovariate
    for _ in range(replicates):
        weights = [expo(1.0) for _ in range(g)]
        draws.append(
            sum(map(operator.mul, weights, sums)) / sum(map(operator.mul, weights, counts))
        )
    draws.sort()
    tail = (1 - level) / 2
    low, high = rope
    above = sum(1 for d in draws if d > high) / replicates
    below = sum(1 for d in draws if d < low) / replicates
    return {
        "mean": statistics.fmean(draws),
        "low": percentile(draws, tail),
        "high": percentile(draws, 1 - tail),
        "p_above_rope": above,
        "p_inside_rope": 1 - above - below,
        "p_below_rope": below,
    }


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm's step-down adjusted p-values, in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[index]))
        adjusted[index] = running
    return adjusted
