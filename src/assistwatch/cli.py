"""assistwatch: calibrate a monitor, watch a file of answers, serve it over HTTP or replay a recorded incident."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from .hints import where_to_look
from .incidents import CHANGES
from .monitor import CONTROL_EVERY, Monitor
from .signals import FREE, Trace, free_signals


def read_answers(path: str) -> list[dict]:
    with (sys.stdin if path == "-" else open(path, encoding="utf-8")) as handle:
        return [json.loads(line) for line in handle if line.strip()]


def signals_of(row: dict) -> dict[str, float]:
    return free_signals(Trace(row["question"], row["passages"], row["scores"], row["answer"], row.get("logprobs", [])))


def fit(args) -> None:
    rows = read_answers(args.answers)
    if len(rows) < 200:
        raise SystemExit(f"{len(rows)} answers are too few to calibrate; use at least 200 from a period that worked well")
    values = np.array([[signals_of(r)[n] for n in FREE] for r in rows])
    names = [n for i, n in enumerate(FREE) if not np.isnan(values[:, i]).all()]
    values = values[:, [list(FREE).index(n) for n in names]]
    # Answers that read the same passage go to the same half. Without that, the thresholds come out too low.
    groups = np.array([hash_group(r) for r in rows])
    Path(args.output).write_text(Monitor.calibrate(names, values, groups).state() + "\n")
    print(f"{args.output}: {len(names)} signals calibrated with {len(rows)} answers")


def hash_group(row: dict) -> str:
    return str(row.get("group") or (row["passages"][0] if row["passages"] else row["question"]))


def show(alarm, extra: str = "") -> None:
    print(f"ALARM at answer {alarm.answer}{extra}: {alarm.source} is {alarm.direction} ({alarm.reference} -> {alarm.recent}). "
          f"Look at {'; '.join(where_to_look([alarm.source]))}.")


def watch(args) -> None:
    monitor = Monitor.load(Path(args.monitor).read_text())
    for row in read_answers(args.answers):
        alarms = monitor.control(row["control_passed"]) if "control_passed" in row else monitor.answer(signals_of(row))
        for alarm in alarms:
            show(alarm)
    print(f"{monitor.seen} answers, {len(monitor.alarms)} alarms")
    raise SystemExit(1 if monitor.alarms else 0)


def replay(args) -> None:
    from .study import WARMUP, draw
    from .tables import NAMES

    monitor = Monitor.load(Path(args.monitor).read_text())
    x, _, harm, passed = draw(args.change, 1, np.random.default_rng(args.seed), args.share, resample=False)
    print(f"{WARMUP} healthy answers and then: {CHANGES[args.change].what}")
    for t in range(len(x)):
        after = t - WARMUP + 1
        alarms = monitor.answer({n: v for n, v in zip(NAMES, map(float, x[t, 0])) if n in monitor.names})
        if after > 0 and after % CONTROL_EVERY == 0:
            alarms += monitor.control(bool(passed[after // CONTROL_EVERY - 1, 0]))
        for alarm in alarms:
            show(alarm, f" ({after} after the change, {int(harm[:max(after, 0)].sum())} bad answers sent because of it)")
        if alarms and after > 0 and not args.all:
            return
    if not any(a["answer"] > WARMUP for a in monitor.alarms):
        print(f"No alarm in {len(x) - WARMUP} answers; {int(harm.sum())} bad answers sent because of the change.")


def serve(args) -> None:
    import os

    import uvicorn

    from .service import create

    app = create(Monitor.load(Path(args.monitor).read_text()), args.db, os.environ.get("ASSISTWATCH_TOKEN"), os.environ.get("ASSISTWATCH_WEBHOOK"))
    uvicorn.run(app, host=args.host, port=args.port)


def run_module(name: str):
    def call(args) -> None:
        import importlib

        importlib.import_module(f"assistwatch.{name}").main()

    return call


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="assistwatch", description=__doc__)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("fit", help="calibrate the thresholds with answers from a period that worked well (JSON lines)")
    p.add_argument("answers")
    p.add_argument("-o", "--output", default="monitor.json")
    p.set_defaults(call=fit)
    p = sub.add_parser("watch", help="read answers (JSON lines, - for standard input); exit code 1 if an alarm rang")
    p.add_argument("answers")
    p.add_argument("--monitor", default="monitor.json")
    p.set_defaults(call=watch)
    p = sub.add_parser("replay", help="replay a recorded incident and see when the monitor rings")
    p.add_argument("change", choices=list(CHANGES))
    p.add_argument("--monitor", default="results/monitor.json")
    p.add_argument("--share", type=float, default=1.0, help="share of the traffic that gets the new release")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--all", action="store_true", help="go on after the first alarm")
    p.set_defaults(call=replay)
    p = sub.add_parser("serve", help="HTTP service")
    p.add_argument("--monitor", default="results/monitor.json")
    p.add_argument("--db", default="monitor.db")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(call=serve)
    for name, text in {"record": "run the assistant under every release (hours; needs llama-server)", "cases": "turn the recorded answers into tables of numbers",
                       "study": "measure the monitors with those tables (numpy only)",
                       "report": "check that every figure of the README is in the results", "plotting": "draw the figures", "demo": "write the data of the web demo"}.items():
        sub.add_parser(name, help=text).set_defaults(call=run_module(name))
    args = parser.parse_args(argv)
    args.call(args)


if __name__ == "__main__":
    main()
