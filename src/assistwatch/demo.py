"""Write docs/data.js: the recorded answers and their signals, so that the web demo runs the same monitor in the browser."""

from __future__ import annotations

import json

import numpy as np

from .assets import ROOT
from .incidents import CHANGES, FAULTS
from .monitor import BUDGET, CLIP, CONTROL_EVERY, CONTROL_FAILURES, CONTROL_WINDOW, FLOOR, SLACK
from .record import control_questions, corpus, read, sample
from .signals import FREE
from .study import REVIEW_EVERY, SHARE_UNDOCUMENTED, calibration
from .tables import SOURCE, arrays, controls, table

N_FREE = len(FREE)


def rounded(z: np.ndarray) -> list[list[float | None]]:
    return [[None if np.isnan(v) else round(float(v), 2) for v in row] for row in np.clip(z, -CLIP, CLIP)]


def main() -> None:
    c = calibration()
    text = {q.id: q for q in corpus()[1]}
    live, undocumented, control = [q.id for q in sample("live")], [q.id for q in sample("undocumented")], control_questions()

    def score(signals):
        return rounded((signals[:, :N_FREE] - c["mean"][:N_FREE]) / c["sd"][:N_FREE])

    def recorded(name, group, ids):
        found = {r["id"]: r for r in read(SOURCE.get(name, name)) if r["group"] == group}
        t = table(name, group)
        return {"answers": [found[i]["answer"] for i in ids], "right": [int(x) for x in t.correct], "z": score(t.signals)}

    cache = arrays()
    which = cache["loose cache/which"]
    pairs = [[int(i), int(j), round(float(cache["loose cache/similar"][i, j]), 4), int(cache["loose cache/right"][which[i, j]])]
             for i, j in zip(*np.nonzero(which >= 0), strict=True) if i != j]
    healthy = {r["id"]: r for r in read("healthy")}
    out = {
        "signals": list(FREE), "limit": [round(float(x), 3) for x in c["together"]["free signals"]], "slack": SLACK, "clip": CLIP, "floor": FLOOR,
        "controlEvery": CONTROL_EVERY, "controlFailures": CONTROL_FAILURES, "controlWindow": CONTROL_WINDOW, "budget": BUDGET,
        "reviewEvery": REVIEW_EVERY, "review": {"mean": float(c["review"][0][0]), "sd": float(c["review"][1][0]), "limit": float(c["review"][2][0])},
        "shareUndocumented": SHARE_UNDOCUMENTED,
        "questions": [[text[i].text, text[i].gold, text[i].topic] for i in live],
        "undocumented": {"questions": [[text[i].text, text[i].gold] for i in undocumented], **recorded("healthy", "undocumented", undocumented)},
        "cases": {n: recorded(n, "live", live) for n in CHANGES if n not in ("loose cache", "undocumented topics", "few topics")},
        "written": {r["id"]: r["question"] for r in read("typing in a hurry")},
        "controls": {n: "".join(str(int(x)) for x in controls(n)) for n in CHANGES},
        "cache": {"threshold": CHANGES["loose cache"].deployment.cache, "pairs": pairs, "live": len(live),
                  "z": score(np.array([cache["loose cache/rows"][which[i, j]] for i, j, *_ in pairs])),
                  "controlAnswers": [healthy[i]["answer"] for i in control]},
        "faults": [f.name for f in FAULTS], "changes": list(CHANGES),
        "results": json.loads((ROOT / "results" / "metrics.json").read_text())["changes"],
    }
    out["written"] = [out["written"].get(i, "") for i in live]
    path = ROOT / "docs" / "data.js"
    path.write_text("window.DATA = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(path, path.stat().st_size)


if __name__ == "__main__":
    main()
