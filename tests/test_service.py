import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest
from fastapi.testclient import TestClient

from assistwatch.cli import main
from assistwatch.monitor import Monitor
from assistwatch.service import create

SECRET = "zanahoria"


def answer(i, wrong=False):
    rng = np.random.default_rng(i)
    return {"question": f"¿Cuánto cuesta el envío {SECRET} número {i % 40}?",
            "passages": [f"El envío número {i % 40} cuesta {i % 9} euros y tarda dos días."],
            "scores": [float(0.85 + rng.normal(0, 0.01) - 0.05 * wrong), 0.8], "logprobs": rng.normal(-0.2, 0.05, 5).tolist(),
            "answer": "No consta en los documentos." if wrong or i % 7 == 0 else f"Cuesta {i % 9} euros."}


@pytest.fixture(scope="module")
def monitor(tmp_path_factory):
    folder = tmp_path_factory.mktemp("fit")
    (folder / "good.jsonl").write_text("\n".join(json.dumps(answer(i)) for i in range(400)))
    main(["fit", str(folder / "good.jsonl"), "-o", str(folder / "monitor.json")])
    return folder / "monitor.json"


def test_a_worse_release_rings_and_the_text_is_not_stored(monitor, tmp_path):
    db = tmp_path / "m.db"
    client = TestClient(create(Monitor.load(monitor.read_text()), db))
    for i in range(400, 450):
        assert not client.post("/answers", json=answer(i)).json()["alarms"]
    rang = [client.post("/answers", json={**answer(i, wrong=True), "release": "v2"}).json() for i in range(450, 500)]
    first = next(r for r in rang if r["alarms"])
    assert first["look_at"]
    assert client.get("/alarms").json()[0]["release"] == "v2"
    assert "assistwatch_answers_total 100" in client.get("/metrics").text
    assert client.get("/status").json()["signals"]["refusals"]["recent"] > 0.4
    dump = "\n".join(sqlite3.connect(db).iterdump())
    assert SECRET not in dump and "envío" not in dump and "No consta" not in dump


def test_it_goes_on_after_a_restart_and_refuses_other_thresholds(monitor, tmp_path):
    first = TestClient(create(Monitor.load(monitor.read_text()), tmp_path / "m.db"))
    first.post("/controls", json={"passed": False})
    again = TestClient(create(Monitor.load(monitor.read_text()), tmp_path / "m.db"))
    reply = again.post("/controls", json={"answer": "Cuesta 7 euros", "expected": "5"}).json()
    assert reply["passed"] is False and reply["alarms"][0]["source"] == "control questions"
    other = Monitor.load(monitor.read_text())
    other.limit = [x + 1 for x in other.limit]
    with pytest.raises(ValueError):
        create(other, tmp_path / "m.db")


def test_the_token_is_required(monitor, tmp_path):
    client = TestClient(create(Monitor.load(monitor.read_text()), tmp_path / "m.db", token="abc"))
    assert client.get("/status").status_code == 401
    assert client.get("/status", headers={"Authorization": "Bearer abcd"}).status_code == 401
    assert client.get("/status", headers={"Authorization": "Bearer abc"}).status_code == 200


def test_bad_requests_are_rejected(monitor, tmp_path):
    client = TestClient(create(Monitor.load(monitor.read_text()), tmp_path / "m.db"))
    assert client.post("/controls", json={}).status_code == 422
    assert client.post("/answers", json={"question": "¿Hola?"}).status_code == 422


def test_alarms_reach_the_webhook_and_a_broken_one_does_no_harm(monitor, tmp_path):
    got, arrived = [], threading.Event()

    class Hook(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()
            arrived.set()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = TestClient(create(Monitor.load(monitor.read_text()), tmp_path / "a.db", webhook=f"http://127.0.0.1:{server.server_port}/"))
    client.post("/controls", json={"passed": False})
    client.post("/controls", json={"passed": False, "release": "v2"})
    assert arrived.wait(5) and got[0]["release"] == "v2" and got[0]["alarms"][0]["source"] == "control questions"
    server.shutdown()
    broken = TestClient(create(Monitor.load(monitor.read_text()), tmp_path / "b.db", webhook="http://127.0.0.1:9/"))
    broken.post("/controls", json={"passed": False})
    assert broken.post("/controls", json={"passed": False}).status_code == 200


def test_the_command_line_ends_with_an_error_when_something_rang(monitor, tmp_path, capsys):
    path = tmp_path / "day.jsonl"
    path.write_text("\n".join(json.dumps(answer(i, wrong=i > 440)) for i in range(400, 500)))
    with pytest.raises(SystemExit) as end:
        main(["watch", str(path), "--monitor", str(monitor)])
    assert end.value.code == 1 and "ALARM at answer" in capsys.readouterr().out
    path.write_text("\n".join(json.dumps(answer(i)) for i in range(400, 440)))
    with pytest.raises(SystemExit) as end:
        main(["watch", str(path), "--monitor", str(monitor)])
    assert end.value.code == 0


def test_too_few_answers_to_calibrate(tmp_path):
    (tmp_path / "few.jsonl").write_text(json.dumps(answer(1)))
    with pytest.raises(SystemExit):
        main(["fit", str(tmp_path / "few.jsonl")])
