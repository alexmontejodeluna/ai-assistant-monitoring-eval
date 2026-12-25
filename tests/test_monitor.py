import json

import numpy as np
import pytest

from assistwatch import monitor as m
from assistwatch.monitor import Monitor
from assistwatch.signals import FREE, Trace, free_signals
from assistwatch.study import control_alarm, first_alarm

NAMES = ["a", "b", "yes or no"]


def answers(n, rng, shift=0.0, rate=0.0):
    return np.column_stack([rng.normal(shift, 1, n), rng.normal(5, 2, n), rng.random(n) < rate]).astype(float)


@pytest.fixture(scope="module")
def monitor():
    rng = np.random.default_rng(0)
    return Monitor.calibrate(NAMES, answers(400, rng), np.repeat(np.arange(100), 4)).state()


def feed(state, values):
    live = Monitor.load(state)
    for row in values:
        live.answer(dict(zip(NAMES, row)))
    return live


def test_healthy_streams_ring_about_as_often_as_allowed(monitor):
    rng = np.random.default_rng(1)
    limit, mean, sd = (np.array(getattr(Monitor.load(monitor), k)) for k in ("limit", "mean", "sd"))
    x = np.stack([answers(1000, rng) for _ in range(300)], axis=1)
    rang = (first_alarm((x - mean) / sd, limit, 0).min(axis=1) <= 1000).mean()
    assert rang < 0.12


def test_a_drop_rings_and_names_its_signal(monitor):
    live = feed(monitor, answers(300, np.random.default_rng(2), shift=-1.0))
    assert live.alarms[0]["source"] == "a" and live.alarms[0]["direction"] == "lower" and live.alarms[0]["answer"] < 60


def test_something_never_seen_in_the_reference_rings_soon(monitor):
    live = feed(monitor, answers(100, np.random.default_rng(3), rate=0.5))
    assert live.alarms[0]["source"] == "yes or no"


def test_missing_values_do_not_move_the_monitor(monitor):
    live = feed(monitor, np.full((500, 3), np.nan))
    assert not live.alarms and live.up == [0.0] * 3 and live.seen == 500


def test_the_live_monitor_and_the_study_apply_the_same_rule(monitor):
    rng = np.random.default_rng(4)
    x = np.concatenate([answers(200, rng), answers(600, rng, shift=-0.5, rate=0.02)])
    x[rng.random(x.shape) < 0.1] = np.nan
    live = Monitor.load(monitor)
    first = {}
    for t, row in enumerate(x):
        for alarm in live.answer(dict(zip(NAMES, row))):
            if t >= 200:
                first.setdefault(alarm.source, alarm.answer - 200)
    z = (x[:, None, :] - np.array(live.mean)) / np.array(live.sd)
    fast = first_alarm(z.astype(np.float64), np.array(live.limit), 200)[0]
    assert first and {n: int(w) for n, w in zip(NAMES, fast) if w <= 600} == first


def test_a_restart_changes_nothing(monitor):
    x = answers(200, np.random.default_rng(5), shift=-0.4)
    straight = feed(monitor, x)
    halfway = feed(monitor, x[:90])
    resumed = feed(halfway.state(), x[90:])
    assert json.loads(resumed.state()) == json.loads(straight.state())


def test_two_failed_control_questions_ring_and_one_does_not(monitor):
    live = Monitor.load(monitor)
    assert not live.control(False) and not any(live.control(True) for _ in range(m.CONTROL_WINDOW))
    assert not live.control(False)
    assert live.control(False)[0].source == "control questions"


def test_the_study_counts_control_questions_like_the_monitor(monitor):
    rng = np.random.default_rng(6)
    passed = rng.random((100, 50)) > 0.03
    fast = control_alarm(passed)
    for s in range(50):
        live = Monitor.load(monitor)
        rang = next((10 * (i + 1) for i, ok in enumerate(passed[:, s]) if live.control(bool(ok))), None)
        assert rang == (fast[s] if fast[s] <= 1000 else None)


def test_signals_of_a_good_answer_a_refusal_and_a_broken_one():
    passages = ["Los Panthers cedieron solo 308 puntos en defensa."]
    good = free_signals(Trace("¿Cuántos puntos cedieron los Panthers?", passages, [0.9, 0.8, 0.7], "Cedieron 308 puntos.", [-0.1, -0.3]))
    assert set(good) == set(FREE)
    assert good["support"] == 1 and good["refusals"] == 0 and good["confidence"] == pytest.approx(-0.2) and good["margin"] == pytest.approx(0.2)
    refusal = free_signals(Trace("¿Quién ganó?", passages, [0.9], "No consta en los documentos."))
    assert refusal["refusals"] == 1 and np.isnan(refusal["support"]) and np.isnan(refusal["margin"]) and np.isnan(refusal["confidence"])
    assert free_signals(Trace("¿Qué?", passages, [0.9], "La informaciÃ³n"))["odd characters"] == 1
    assert free_signals(Trace("¿Quién?", passages, [0.9], "Björk y Ángel Muñoz, de São Paulo"))["odd characters"] == 0
