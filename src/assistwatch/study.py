"""Replay the recorded answers as days of traffic: when does each monitor ring, and how many bad answers went out before?

A stream is 200 healthy answers and then 1,000 under the change. Questions are drawn with replacement from the live ones, which
no threshold has seen. Everything is repeated on resampled paragraphs, so the intervals include the luck of the questions.
"""

from __future__ import annotations

import json
from functools import lru_cache

import numpy as np

from . import monitor as m
from .assets import ROOT
from .incidents import CHANGES, FAULTS, HARMLESS
from .signals import FREE
from .tables import NAMES, arrays, controls, table

WARMUP, HORIZON = 200, 1000
SHARE_UNDOCUMENTED, N_FEW = 0.4, 5
REVIEW_EVERY = 20  # a person reads one answer in twenty
OUTER, INNER = 200, 50
NEVER = np.iinfo(np.int32).max
RESULTS = ROOT / "results"
MONITORS = {
    "free signals": [NAMES.index(n) for n in FREE],
    "free signals + second model": list(range(len(NAMES))),
}


# ---------------------------------------------------------------- thresholds, from the reference questions only

@lru_cache
def calibration() -> dict:
    ref = table("healthy", "reference")
    top = m.healthy_peaks(ref.signals, ref.group)
    mean, sd = m.fit(ref.signals)
    error = 1.0 - ref.correct[:, None]
    e_mean, e_sd = m.fit(error)
    e_top = m.healthy_peaks(error, ref.group, horizon=HORIZON // REVIEW_EVERY, upwards_only=True)
    return {"mean": mean, "sd": sd, "alone": np.array([m.thresholds(top[:, [i]])[0] for i in range(top.shape[1])]),
            "together": {k: m.thresholds(top[:, v]) for k, v in MONITORS.items()},
            "review": (e_mean, e_sd, m.thresholds(e_top))}


# ---------------------------------------------------------------- streams

def cache_streams(picks: np.ndarray, order: np.ndarray):
    """The cache starts empty and fills with the answers that were generated. picks: answers x streams."""
    similar, which, rows, right = (arrays()[f"loose cache/{k}"] for k in ("similar", "which", "rows", "right"))
    n_live = len(similar) - len(controls("healthy"))
    steps, streams = picks.shape
    stored = np.zeros((streams, len(similar)), dtype=bool)
    limit = CHANGES["loose cache"].deployment.cache
    served, passed = np.empty(picks.shape, dtype=int), np.ones((steps // m.CONTROL_EVERY, streams), dtype=bool)
    every = np.arange(streams)

    def ask(q):
        s = np.where(stored, similar[q], -1.0)
        near = s.argmax(axis=1)
        hit = s[every, near] >= limit
        source = np.where(hit, near, q)
        stored[every[~hit], q[~hit]] = True
        return which[q, source]

    for t in range(steps):
        served[t] = ask(picks[t])
        if (t + 1) % m.CONTROL_EVERY == 0:
            c = t // m.CONTROL_EVERY
            passed[c] = right[ask(n_live + order[c])]
    return rows[served], right[served], passed


def draw(name: str, streams: int, rng: np.random.Generator, rollout: float = 1.0, warmup: int = WARMUP, resample: bool = True):
    """One batch of streams from one resampled set of paragraphs: signals, right or wrong, harm and control questions."""
    healthy, changed = table("healthy"), table(name)
    paragraphs = np.unique(healthy.group)
    chosen = rng.choice(paragraphs, len(paragraphs)) if resample else paragraphs
    pool = np.concatenate([np.flatnonzero(healthy.group == p) for p in chosen])
    before = pool[rng.integers(len(pool), size=(warmup, streams))]
    n_control, asked = len(controls("healthy")), HORIZON // m.CONTROL_EVERY
    order = np.stack([np.concatenate([rng.permutation(n_control) for _ in range(asked // n_control + 1)])[:asked] for _ in range(streams)], axis=1)
    if name == "few topics":
        topics = np.unique(healthy.topic[pool])
        after = np.empty((HORIZON, streams), dtype=int)
        for s in range(streams):
            some = pool[np.isin(healthy.topic[pool], rng.choice(topics, N_FEW, replace=False))]
            after[:, s] = some[rng.integers(len(some), size=HORIZON)]
    else:
        after = pool[rng.integers(len(pool), size=(HORIZON, streams))]
    was_right = healthy.correct[after]
    if name == "loose cache":
        x, right, passed = cache_streams(after, order)
        harm = was_right & ~right
    else:
        x, right = changed.signals[after], changed.correct[after]
        harm = was_right & ~right
        if name == "undocumented topics":
            other = table("healthy", "undocumented")
            swap = rng.random(after.shape) < SHARE_UNDOCUMENTED
            who = rng.integers(len(other.correct), size=after.shape)
            x = np.where(swap[..., None], other.signals[who], x)
            right = np.where(swap, other.correct[who], right)
            harm = swap & ~right
        passed = controls(name)[order]
        if rollout < 1:
            off = rng.random(after.shape) >= rollout
            x, right, harm = np.where(off[..., None], healthy.signals[after], x), np.where(off, was_right, right), harm & ~off
            passed = passed | (rng.random(passed.shape) >= rollout)
    x = np.concatenate([healthy.signals[before], x]).astype(np.float32)
    wrong = 1.0 - np.concatenate([healthy.correct[before], right])
    return x, wrong, harm, passed


# ---------------------------------------------------------------- alarms

def first_alarm(z: np.ndarray, limit: np.ndarray, warmup: int, upwards_only: bool = False) -> np.ndarray:
    """Answers after the change until each signal rings (HORIZON or more: it never did). Same rule as Monitor.answer."""
    up = np.zeros(z.shape[1:], dtype=np.float32)
    down, when = up.copy(), np.full(z.shape[1:], NEVER)
    for t in range(z.shape[0]):
        x = np.clip(z[t], -m.CLIP, m.CLIP)
        seen = ~np.isnan(x)
        up = np.where(seen, np.maximum(0, up + x - m.SLACK), up)
        down = np.where(seen, np.maximum(0, down - x - m.SLACK), down)
        rang = up > limit if upwards_only else np.maximum(up, down) > limit
        if t >= warmup:
            when = np.where(rang & (when > z.shape[0]), t - warmup + 1, when)
        up, down = np.where(rang, 0, up), np.where(rang, 0, down)
    return when


def control_alarm(passed: np.ndarray) -> np.ndarray:
    """Answers until the control questions ring: the second failure within the last pass."""
    failed = (~passed).astype(int)
    total = np.cumsum(failed, axis=0)
    window = total - np.concatenate([np.zeros((m.CONTROL_WINDOW, failed.shape[1]), dtype=int), total])[: len(total)]
    ring = window >= m.CONTROL_FAILURES
    return np.where(ring.any(axis=0), (ring.argmax(axis=0) + 1) * m.CONTROL_EVERY, NEVER)


def run(name: str, rollout: float = 1.0, outer: int = OUTER, inner: int = INNER, seed: int = 1, warmup: int = WARMUP) -> dict:
    """Delay and harm of every monitor in every stream. Arrays of outer x inner."""
    c = calibration()
    rng = np.random.default_rng([seed, sorted(CHANGES).index(name), int(rollout * 100)])
    delay: dict[str, list] = {}
    harm_before: dict[str, list] = {}
    first, harm_rate = [], []
    for _ in range(outer):
        x, wrong, harm, passed = draw(name, inner, rng, rollout, warmup)
        z = (x - c["mean"].astype(np.float32)) / c["sd"].astype(np.float32)
        alone = first_alarm(z, c["alone"], warmup)
        when = {f"only {n}": alone[:, i] for i, n in enumerate(NAMES)}
        for k, columns in MONITORS.items():
            each = first_alarm(z[..., columns], c["together"][k], warmup)
            when[k] = each.min(axis=1)
            if k == "free signals":
                first.append(np.where(when[k] <= HORIZON, each.argmin(axis=1), -1))
        when["control questions"] = control_alarm(passed)
        when["free signals + control questions"] = np.minimum(when["free signals"], when["control questions"])
        mean, sd, limit = c["review"]
        start = REVIEW_EVERY - 1
        read = ((wrong[start::REVIEW_EVERY] - mean[0]) / sd[0])[..., None]
        reviewed = first_alarm(read, limit, warmup // REVIEW_EVERY, upwards_only=True)[:, 0]
        when["a person reads 1 in 20"] = np.where(reviewed <= HORIZON // REVIEW_EVERY, reviewed.astype(np.int64) * REVIEW_EVERY, NEVER)
        so_far = np.concatenate([np.zeros((1, inner), dtype=int), np.cumsum(harm, axis=0)])
        harm_rate.append(harm.mean(axis=0))
        for k, w in when.items():
            delay.setdefault(k, []).append(w)
            harm_before.setdefault(k, []).append(so_far[np.minimum(w, HORIZON), np.arange(inner)])
    return {"delay": {k: np.array(v) for k, v in delay.items()}, "harm": {k: np.array(v) for k, v in harm_before.items()},
            "first": np.array(first), "harm_rate": np.array(harm_rate)}


# ---------------------------------------------------------------- summaries

def interval(per_outer: np.ndarray) -> list[float]:
    return [round(float(v), 4) for v in np.nanquantile(per_outer, [0.025, 0.975])]


def summary(result: dict) -> dict:
    out = {}
    for k, w in result["delay"].items():
        rang = w <= HORIZON
        capped = np.minimum(w, HORIZON + 1)
        out[k] = {"rings": round(float(rang.mean()), 4), "rings_ci": interval(rang.mean(axis=1)),
                  "median_answers": float(np.median(capped)) if np.median(capped) <= HORIZON else None,
                  "median_harm": float(np.median(result["harm"][k])), "median_harm_ci": interval(np.median(result["harm"][k], axis=1)),
                  "mean_harm": round(float(result["harm"][k].mean()), 2), "mean_harm_ci": interval(result["harm"][k].mean(axis=1))}
    return out


def quality(name: str) -> dict:
    """How many live questions are right with and without the change, and an exact McNemar test."""
    from scipy.stats import binomtest

    healthy, changed = table("healthy"), table(name)
    lost, won = int((healthy.correct & ~changed.correct).sum()), int((~healthy.correct & changed.correct).sum())
    rng = np.random.default_rng(3)
    names = np.unique(healthy.group)
    gap = changed.correct.astype(int) - healthy.correct.astype(int)
    parts = [np.flatnonzero(healthy.group == p) for p in names]
    draws = [gap[np.concatenate([parts[i] for i in rng.integers(len(parts), size=len(parts))])].mean() for _ in range(4000)]
    return {"questions": len(gap), "healthy": round(float(healthy.correct.mean()), 4), "changed": round(float(changed.correct.mean()), 4),
            "lost": lost, "won": won, "difference_ci": interval(np.array(draws)),
            "p": float(binomtest(lost, lost + won).pvalue) if lost + won else 1.0}


def shifts(name: str) -> dict[str, float | None]:
    """How far each signal moves on the live questions, in standard deviations of the reference."""
    c = calibration()
    healthy = table("healthy").signals
    changed = table(name).signals
    weight = np.ones(len(changed))
    if name == "undocumented topics":
        other = table("healthy", "undocumented").signals
        weight = np.repeat([(1 - SHARE_UNDOCUMENTED) / len(healthy), SHARE_UNDOCUMENTED / len(other)], [len(healthy), len(other)])
        changed = np.concatenate([healthy, other])

    def mean(x, w):
        seen = ~np.isnan(x)
        return (x[seen] * w[seen]).sum() / w[seen].sum() if seen.any() else np.nan

    out = {}
    for i, n in enumerate(NAMES):
        d = (mean(changed[:, i], weight) - mean(healthy[:, i], np.ones(len(healthy)))) / c["sd"][i]
        out[n] = None if np.isnan(d) else round(float(d), 3)
    return out


def main() -> None:
    c = calibration()
    out = {"calibration": {"signals": NAMES, "mean": c["mean"].round(5).tolist(), "sd": c["sd"].round(5).tolist(),
                           "alone": c["alone"].round(3).tolist(),
                           "together": {k: v.round(3).tolist() for k, v in c["together"].items()}},
           "control_failures": {n: int((~controls(n)).sum()) for n in CHANGES}, "changes": {}}
    for change in CHANGES.values():
        for rollout in (1.0, 0.25) if change in FAULTS and change.name not in ("loose cache", "undocumented topics") else (1.0,):
            result = run(change.name, rollout)
            entry = {"rings": summary(result), "harm_per_100": round(float(result["harm_rate"].mean() * 100), 2)}
            who, count = np.unique(result["first"][result["first"] >= 0], return_counts=True)
            entry["rings_first"] = {list(FREE)[i]: round(float(n / result["first"].size), 4) for i, n in zip(who, count)}
            out["changes"][f"{change.name} @{int(rollout * 100)}"] = entry
            f = entry["rings"]["free signals + control questions"]
            print(f"{change.name} @{rollout}: rings {f['rings']}, median {f['median_answers']}, harm {f['median_harm']}", flush=True)
    names = [c.name for c in [*FAULTS, *HARMLESS] if c.name not in ("loose cache", "undocumented topics", "few topics")]
    out["quality"] = {n: quality(n) for n in names}
    out["shifts"] = {c.name: shifts(c.name) for c in [*FAULTS, *HARMLESS] if c.name not in ("loose cache", "few topics")}
    RESULTS.joinpath("metrics.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
