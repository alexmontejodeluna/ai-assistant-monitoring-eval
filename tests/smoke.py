"""End-to-end check of the running service: 60 recorded healthy answers, then the same assistant with the wrong encoder."""

import json
import sys
import time
import urllib.request
from pathlib import Path

url, token = sys.argv[1], sys.argv[2]


def call(path, body=None):
    request = urllib.request.Request(url + path, json.dumps(body).encode() if body is not None else None,
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=10) as reply:
        text = reply.read().decode()
    return json.loads(text) if reply.headers["Content-Type"].startswith("application/json") else text


for _ in range(40):
    try:
        status = call("/status")
        break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("the service does not answer")

if "--after-restart" in sys.argv:
    assert status["answers"] == 120 and call("/alarms"), status
    print("after the restart it still remembers", status["answers"], "answers and", status["alarms"], "alarms")
    raise SystemExit

rows = [json.loads(line) for line in (Path(__file__).parent / "sample_answers.jsonl").read_text().splitlines()]
rang = None
for i, row in enumerate(rows, 1):
    release = row.pop("release")
    alarms = call("/answers", {**row, "release": release})["alarms"]
    if alarms and rang is None:
        rang = (i, release, alarms[0]["source"])
print("answers:", len(rows), "first alarm:", rang)
assert rang and rang[1] == "wrong encoder", "the alarm has to ring with the broken release and not before"
assert f"assistwatch_answers_total {len(rows)}" in call("/metrics")
