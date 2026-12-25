"""The recorded incidents as numbers (results/tables.npz). Everything after this point runs with numpy alone."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .assets import ROOT
from .signals import SIGNALS

PATH = ROOT / "results" / "tables.npz"
NAMES = list(SIGNALS)
# Changes that do not need answers of their own: they are other uses of these recordings.
SOURCE = {"loose cache": "healthy", "undocumented topics": "healthy", "few topics": "healthy", "figures updated": "old figures"}


@dataclass(frozen=True)
class Table:
    signals: np.ndarray  # answers x signals
    correct: np.ndarray
    group: np.ndarray  # paragraph the question comes from
    topic: np.ndarray


@lru_cache
def arrays() -> dict[str, np.ndarray]:
    with np.load(PATH) as data:
        return {k: data[k] for k in data.files}


@lru_cache
def table(name: str, group: str = "live") -> Table:
    if name in ("loose cache", "undocumented topics", "few topics"):
        name = "healthy"
    return Table(*(arrays()[f"{name}/{group}/{k}"] for k in ("signals", "correct", "group", "topic")))


@lru_cache
def controls(name: str) -> np.ndarray:
    return arrays()["healthy/controls" if name in ("loose cache", "undocumented topics", "few topics") else f"{name}/controls"]
