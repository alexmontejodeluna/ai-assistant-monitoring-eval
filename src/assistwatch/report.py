"""Check that every bold figure in the README comes from results/metrics.json, so the prose can't drift from the measurement."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def numbers() -> set[str]:
    data = json.loads((ROOT / "results" / "metrics.json").read_text())
    found: set[str] = set()

    def walk(x):
        if isinstance(x, bool):
            return
        if isinstance(x, float):
            found.update({f"{x:.4f}", f"{x:.3f}", f"{x:.2f}", f"{x:.1f}", str(round(x)), str(round(x * 100)), f"{x * 100:.1f}"})
        elif isinstance(x, int):
            found.add(str(x))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(data)
    return found


def main() -> None:
    readme = (ROOT / "README.md").read_text()
    body = re.sub(r"```.*?```", "", readme, flags=re.DOTALL)
    found = numbers()
    claims = re.findall(r"\*\*~?([0-9]+(?:[.,][0-9]+)?)\s*(?:%|answers|min|×)?\*\*", body)
    missing = []
    for c in claims:
        c = c.replace(",", ".")
        variants = {c, c.rstrip("0").rstrip("."), c.replace(".", "")}
        if not (variants & found):
            missing.append(c)
    if missing:
        raise SystemExit(f"README figures not found in results/metrics.json: {sorted(set(missing))}")
    print(f"all {len(claims)} bold figures in the README are backed by results/metrics.json")


if __name__ == "__main__":
    main()
