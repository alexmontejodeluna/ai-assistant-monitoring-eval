"""Figures for the README, drawn only from results/metrics.json."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
INK, RED, GREY, GREEN, BLUE = "#16264a", "#b3202a", "#9aa7b8", "#2e7d50", "#2f6db0"
HORIZON = 1000


def load() -> dict:
    return json.loads((ROOT / "results" / "metrics.json").read_text())


def harm_before_alarm(m: dict) -> None:
    """For each fault, the median bad answers that reach users before each watcher rings."""
    faults = ["partial index", "wrong encoder", "broken accents", "scraps", "old figures", "evasive prompt", "cheaper model", "high temperature", "loose cache"]
    faults = [f for f in faults if f"{f} @100" in m["changes"]]
    watchers = ["a person reads 1 in 20", "free signals", "free signals + control questions"]
    labels = {"a person reads 1 in 20": "a person reads 1 in 20", "free signals": "free signals", "free signals + control questions": "free signals + controls"}
    colours = {"a person reads 1 in 20": GREY, "free signals": BLUE, "free signals + control questions": GREEN}
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = np.arange(len(faults))
    width = 0.26
    for j, w in enumerate(watchers):
        vals = []
        for f in faults:
            s = m["changes"][f"{f} @100"]["rings"][w]
            vals.append(s["median_harm"] if s["median_harm"] is not None else 0)
        ax.bar(x + (j - 1) * width, vals, width, label=labels[w], color=colours[w])
    ax.set_xticks(x)
    ax.set_xticklabels([f.replace(" ", "\n") for f in faults], fontsize=8)
    ax.set_ylabel("bad answers sent before the alarm (median)")
    ax.set_title("How many bad answers reach users before each watcher notices", fontsize=11)
    ax.legend(frameon=False, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "harm_before_alarm.png", dpi=130)
    plt.close(fig)


def false_alarms(m: dict) -> None:
    """On harmless changes and a healthy assistant, how often each watcher cries wolf."""
    harmless = ["healthy", "few topics", "friendlier tone", "figures updated"]
    harmless = [h for h in harmless if f"{h} @100" in m["changes"]]
    watchers = ["free signals", "free signals + control questions"]
    fig, ax = plt.subplots(figsize=(9, 4.3))
    x = np.arange(len(harmless))
    width = 0.36
    for j, w in enumerate(watchers):
        vals = [m["changes"][f"{h} @100"]["rings"][w]["rings"] for h in harmless]
        ax.bar(x + (j - 0.5) * width, vals, width, label=w, color=[BLUE, GREEN][j])
    ax.axhline(m["changes"]["healthy @100"]["rings"]["free signals + control questions"]["rings"], color=RED, ls="--", lw=1, label="budget")
    ax.set_xticks(x)
    ax.set_xticklabels([h.replace(" ", "\n") for h in harmless], fontsize=8)
    ax.set_ylabel("share of runs with a false alarm")
    ax.set_title("False alarms on benign changes: the cheap signals are a tripwire, the control questions are specific", fontsize=11)
    ax.legend(frameon=False, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "false_alarms.png", dpi=130)
    plt.close(fig)


def main() -> None:
    m = load()
    harm_before_alarm(m)
    false_alarms(m)
    print("wrote docs/harm_before_alarm.png and docs/false_alarms.png")


if __name__ == "__main__":
    main()
