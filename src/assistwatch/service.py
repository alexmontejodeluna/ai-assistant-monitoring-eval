"""HTTP service: the assistant sends each answer here and the monitor says when something has changed.

ASSISTWATCH_MONITOR   calibrated monitor (JSON made by `assistwatch fit`)
ASSISTWATCH_DB        SQLite file, default monitor.db
ASSISTWATCH_TOKEN     if set, every request needs `Authorization: Bearer <token>`
ASSISTWATCH_WEBHOOK   if set, each alarm is also posted there as JSON
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import threading
import urllib.request
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from .assistant import correct
from .hints import where_to_look
from .monitor import Monitor
from .signals import Trace, free_signals
from .store import Store, as_dicts

log = logging.getLogger("assistwatch")


class Answer(BaseModel):
    question: str = Field(min_length=1, max_length=20_000)
    passages: list[str] = Field(max_length=50)
    scores: list[float] = Field(max_length=50)
    answer: str = Field(max_length=50_000)
    logprobs: list[float] = Field(default=[], max_length=20_000)
    release: str | None = Field(default=None, max_length=100)


class Control(BaseModel):
    """Either the result (`passed`) or the answer with what it should say, and the service compares them."""

    passed: bool | None = None
    answer: str | None = Field(default=None, max_length=50_000)
    expected: str | None = Field(default=None, min_length=1, max_length=5_000)
    release: str | None = Field(default=None, max_length=100)


def notify(url: str, alarms: list[dict], release: str | None) -> None:
    body = json.dumps({"release": release, "alarms": alarms, "look_at": where_to_look([a["source"] for a in alarms])}, ensure_ascii=False).encode()

    def send():
        try:
            urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=10).close()
        except Exception as problem:  # a broken webhook must not stop the assistant's answers from being counted
            log.warning("webhook failed: %s", problem)

    threading.Thread(target=send, daemon=True).start()


def create(monitor: Monitor, db: str | Path = "monitor.db", token: str | None = None, webhook: str | None = None) -> FastAPI:
    store = Store(db, monitor)

    def allowed(authorization: str = Header(default="")) -> None:
        if token and not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "missing or wrong token")

    app = FastAPI(title="assistwatch", dependencies=[Depends(allowed)])

    def reply(alarms, release):
        found = as_dicts(alarms)
        if found and webhook:
            notify(webhook, found, release)
        return {"answers": store.monitor.seen, "alarms": found, "look_at": where_to_look([a["source"] for a in found])}

    @app.post("/answers")
    def answers(body: Answer) -> dict:
        signals = free_signals(Trace(body.question, body.passages, body.scores, body.answer, body.logprobs))
        return reply(store.answer({k: v for k, v in signals.items() if k in monitor.names}, body.release), body.release)

    @app.post("/controls")
    def controls(body: Control) -> dict:
        if body.passed is None and (body.answer is None or body.expected is None):
            raise HTTPException(422, "send `passed`, or `answer` and `expected`")
        passed = body.passed if body.passed is not None else correct(body.answer, body.expected)
        return {"passed": passed, **reply(store.control(passed, body.release), body.release)}

    @app.get("/status")
    def status() -> dict:
        return store.status()

    @app.get("/alarms")
    def alarms(limit: int = 50) -> list[dict]:
        return store.alarms(max(1, min(limit, 1000)))

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        s = store.status()
        lines = ["# TYPE assistwatch_answers_total counter", f"assistwatch_answers_total {s['answers']}",
                 "# TYPE assistwatch_alarms_total counter", f"assistwatch_alarms_total {s['alarms']}",
                 "# TYPE assistwatch_control_failures gauge", f"assistwatch_control_failures {s['controls']['failed']}",
                 "# TYPE assistwatch_towards_alarm gauge"]
        lines += [f'assistwatch_towards_alarm{{signal="{n}"}} {v["towards_alarm"]}' for n, v in s["signals"].items()]
        lines += ["# TYPE assistwatch_signal_recent gauge"]
        lines += [f'assistwatch_signal_recent{{signal="{n}"}} {v["recent"]}' for n, v in s["signals"].items() if v["recent"] is not None]
        return "\n".join(lines) + "\n"

    return app


def from_environment() -> FastAPI:
    monitor = Monitor.load(Path(os.environ.get("ASSISTWATCH_MONITOR", "results/monitor.json")).read_text())
    return create(monitor, os.environ.get("ASSISTWATCH_DB", "monitor.db"), os.environ.get("ASSISTWATCH_TOKEN"), os.environ.get("ASSISTWATCH_WEBHOOK"))
