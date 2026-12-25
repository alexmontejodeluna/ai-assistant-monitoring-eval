"""The monitor: compares every new answer with a reference period and raises an alarm when a change accumulates.

Each signal has a two-sided CUSUM. It adds up how far each answer is from the reference, forgets small wobbles and rings when
the sum passes a threshold. The thresholds are set together so that a healthy assistant has a 5% chance of one false alarm in
1,000 answers, counting all the signals at once.
"""

from __future__ import annotations

import json
import math
from collections import deque
from dataclasses import asdict, dataclass, field

import numpy as np

SLACK = 0.35  # drift per answer, in standard deviations, that is forgiven; chosen with the reference answers only
CLIP = 5.0  # one very strange answer counts at most this much
BUDGET = 0.05  # chance of a false alarm...
HORIZON = 1000  # ...in this many answers
FLOOR = 2 * (CLIP - SLACK)  # and two very strange answers in a row are never enough: it takes three
CONTROL_EVERY = 10  # one control question for every ten answers to users
CONTROL_FAILURES = 2  # alarm with this many failures...
CONTROL_WINDOW = 40  # ...in the last pass over the control questions


# ---------------------------------------------------------------- reference and thresholds

def fit(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean and standard deviation per signal (columns). Answers without a value do not count."""
    n = np.sum(~np.isnan(values), axis=0)
    mean, sd = np.nanmean(values, axis=0), np.nanstd(values, axis=0, ddof=1)
    # A yes/no signal that never appears in the reference has no spread: use the rate of half an appearance.
    p = 0.5 / (n + 1)
    return mean, np.maximum(sd, np.where(sd < 1e-9, np.sqrt(p * (1 - p)), 0))


def peaks(z: np.ndarray, upwards_only: bool = False) -> np.ndarray:
    """Running maximum of the two-sided CUSUM. z: answers x streams x signals, NaN where a signal has no value."""
    up = np.zeros(z.shape[1:], dtype=np.float32)
    down, top, out = up.copy(), up.copy(), np.empty(z.shape, dtype=np.float32)
    for t in range(z.shape[0]):
        x = np.clip(z[t], -CLIP, CLIP)
        seen = ~np.isnan(x)
        up = np.where(seen, np.maximum(0, up + x - SLACK), up)
        down = np.where(seen, np.maximum(0, down - x - SLACK), down)
        top = np.maximum(top, up if upwards_only else np.maximum(up, down))
        out[t] = top
    return out


def healthy_peaks(values: np.ndarray, groups: np.ndarray, streams: int = 4000, horizon: int = HORIZON, seed: int = 0,
                  upwards_only: bool = False) -> np.ndarray:
    """Highest CUSUM per signal in healthy streams: half of the reference sets the mean, the other half is the traffic.

    Splitting by document keeps the honest part of the problem: the mean is never known exactly.
    """
    rng = np.random.default_rng(seed)
    names, blocks = np.unique(groups), 100
    out = []
    for _ in range(blocks):
        half = np.isin(groups, rng.permutation(names)[: len(names) // 2])
        mean, sd = fit(values[half])
        rest = values[~half]
        out.append(peaks((rest[rng.integers(len(rest), size=(horizon, streams // blocks))] - mean) / sd, upwards_only)[-1])
    return np.concatenate(out)


def thresholds(top: np.ndarray, budget: float = BUDGET) -> np.ndarray:
    """One threshold per signal, all equally likely to ring, so that together they ring in `budget` of the healthy streams."""
    low, high = 0.0, budget
    for _ in range(40):
        tail = (low + high) / 2
        limit = np.maximum(np.quantile(top, 1 - tail, axis=0), FLOOR)
        low, high = (low, tail) if np.mean((top > limit).any(axis=1)) > budget else (tail, high)
    return np.maximum(np.quantile(top, 1 - low, axis=0), FLOOR)


# ---------------------------------------------------------------- live monitor

@dataclass
class Alarm:
    answer: int  # how many answers had been seen
    source: str  # the signal, or "control questions"
    direction: str
    reference: float
    recent: float


@dataclass
class Monitor:
    """The same rules, one answer at a time. `state()` and `load()` let it survive a restart."""

    names: list[str]
    mean: list[float]
    sd: list[float]
    limit: list[float]
    up: list[float] = field(default_factory=list)
    down: list[float] = field(default_factory=list)
    seen: int = 0
    controls: list[int] = field(default_factory=list)
    recent: dict[str, list[float]] = field(default_factory=dict)
    alarms: list[dict] = field(default_factory=list)

    def __post_init__(self):
        self.up = self.up or [0.0] * len(self.names)
        self.down = self.down or [0.0] * len(self.names)
        self._recent = {n: deque(self.recent.get(n, []), maxlen=100) for n in self.names}

    @classmethod
    def calibrate(cls, names: list[str], values: np.ndarray, groups: np.ndarray, seed: int = 0) -> Monitor:
        mean, sd = fit(values)
        limit = thresholds(healthy_peaks(values, groups, seed=seed))
        return cls(list(names), [float(x) for x in mean], [float(x) for x in sd], [float(x) for x in limit])

    def answer(self, signals: dict[str, float]) -> list[Alarm]:
        """Add one answer. Returns the alarms it raises; the signal that rang starts again from zero."""
        self.seen += 1
        rang = []
        for i, name in enumerate(self.names):
            x = signals.get(name)
            if x is None or math.isnan(x):
                continue
            self._recent[name].append(x)
            z = max(-CLIP, min(CLIP, (x - self.mean[i]) / self.sd[i]))
            self.up[i] = max(0.0, self.up[i] + z - SLACK)
            self.down[i] = max(0.0, self.down[i] - z - SLACK)
            if max(self.up[i], self.down[i]) > self.limit[i]:
                recent = self._recent[name]
                rang.append(Alarm(self.seen, name, "higher" if self.up[i] > self.down[i] else "lower",
                                  round(self.mean[i], 4), round(sum(recent) / len(recent), 4)))
                self.up[i] = self.down[i] = 0.0
        self.alarms += [asdict(a) for a in rang]
        return rang

    def control(self, passed: bool) -> list[Alarm]:
        """Add the result of one control question."""
        self.controls = (self.controls + [int(passed)])[-CONTROL_WINDOW:]
        failures = self.controls.count(0)
        if failures < CONTROL_FAILURES:
            return []
        alarm = Alarm(self.seen, "control questions", "lower", 1.0, round(1 - failures / len(self.controls), 4))
        self.controls = []
        self.alarms.append(asdict(alarm))
        return [alarm]

    def state(self) -> str:
        self.recent = {n: list(v) for n, v in self._recent.items()}
        return json.dumps(asdict(self))

    @classmethod
    def load(cls, text: str) -> Monitor:
        return cls(**json.loads(text))
