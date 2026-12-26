"""Exploratory cache replay. From repository root run PYTHONPATH=src python cache_replay.py."""

import numpy as np

from assistwatch import study as s


def alarm(rows, warmup=200, *, rounded=False):
    """First monitored alarm (1-based). Include warmup in the history."""
    first = {}
    for i, row in enumerate(np.asarray(rows, dtype=np.float32).tolist()):
        score, margin, _, refused, length, _, confidence, _ = row[:8]
        if refused or confidence != confidence:
            continue
        key = (length, round(confidence, 3) if rounded else confidence)
        pair = (score, margin)
        if first.setdefault(key, pair) != pair and i >= warmup:
            return i - warmup + 1
    return s.NEVER


def replay(name, seed):
    cal = s.calibration()
    limit = cal["together"]["free signals"]
    mean, sd = (cal[k][:8].astype(np.float32) for k in ("mean", "sd"))
    rng = np.random.default_rng([seed, sorted(s.CHANGES).index(name), 100])
    batches = []
    for _ in range(60):
        x, _, harm, passed = s.draw(name, 50, rng)
        x = x[:, :, :8]
        assert x.dtype == np.float32
        z = (x - mean) / sd
        baseline = np.minimum(s.first_alarm(z, limit, 200).min(1), s.control_alarm(passed))
        streams = x.transpose(1, 0, 2)
        exact = np.array([alarm(rows) for rows in streams])
        combined = np.minimum(baseline, exact)
        rounded = [alarm(rows, rounded=True) for rows in streams]
        count = np.cumsum(harm, axis=0)
        harms = [count[np.minimum(t, 1000) - 1, np.arange(50)] for t in (baseline, combined)]
        batches.append(np.column_stack((baseline, exact, combined, rounded, *harms, count[-1])))
    return np.concatenate(batches)


if __name__ == "__main__":
    assert s.MONITORS["free signals"] == list(range(8))
    assert (s.WARMUP, s.HORIZON) == (200, 1000)
    for seed in (1, 2):
        for name in ("healthy", "loose cache"):
            result = replay(name, seed)
            print(name, seed, "alarms (baseline, exact, combined, rounded)",
                  (result[:, :4] <= 1000).sum(axis=0),
                  "median harms (baseline, combined)", np.median(result[:, 4:6], axis=0))
