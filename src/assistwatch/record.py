"""Run the assistant under each release and keep one trace per question. Slow; resumes where it stopped."""

from __future__ import annotations

import json
import random
import sys
from functools import lru_cache

import numpy as np

from . import data
from .assets import ROOT
from .assistant import PROMPTS, Deployment, Server, abstains, correct, documents, other_figure, sloppy, user_message
from .incidents import CHANGES, Change

TRACES = ROOT / "results" / "traces"
N_REFERENCE, N_LIVE_PER_PASSAGE, N_UNDOCUMENTED, N_CONTROL = 400, 3, 96, 40


@lru_cache
def corpus():
    passages, questions = data.load()
    return passages, questions, {q.topic for q in questions if q.group == "undocumented"}


@lru_cache
def encoder(name: str):
    from .embed import Encoder

    return Encoder(name)


@lru_cache
def index(docs: str):
    passages, _, outside = corpus()
    pieces = documents(passages, docs, outside)
    return pieces, encoder("e5-small").passages([t for _, t in pieces])


def sample(group: str) -> list[data.Question]:
    """The questions of each part of the study. Always the same ones."""
    _, questions, _ = corpus()
    rng = random.Random(f"{data.SEED}-{group}")
    pool = [q for q in questions if q.group == group]
    if group == "live":
        by_passage: dict[int, list] = {}
        for q in pool:
            by_passage.setdefault(q.passage, []).append(q)
        return [q for p in sorted(by_passage) for q in rng.sample(by_passage[p], min(N_LIVE_PER_PASSAGE, len(by_passage[p])))]
    return rng.sample(pool, min({"reference": N_REFERENCE, "undocumented": N_UNDOCUMENTED}[group], len(pool)))


def control_questions() -> list[str]:
    """One question per documented topic among those the healthy assistant gets right: the questions asked again every day."""
    rng = random.Random(f"{data.SEED}-control")
    right = {r["id"] for r in read("healthy") if r["group"] == "reference" and r["correct"]}
    by_topic: dict[int, list[str]] = {}
    for q in sample("reference"):
        if q.id in right:
            by_topic.setdefault(q.topic, []).append(q.id)
    return sorted(rng.choice(ids) for ids in by_topic.values())[:N_CONTROL]


def read(name: str) -> list[dict]:
    path = TRACES / (name.replace(" ", "-") + ".jsonl")
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def retrieve(question: str, release: Deployment) -> tuple[list[int], list[float]]:
    _, vectors = index(release.docs)
    scores = vectors @ encoder(release.encoder).questions([question])[0]
    best = np.argsort(-scores, kind="stable")[: release.k]
    return [int(i) for i in best], [round(float(scores[i]), 5) for i in best]


def answer(question: str, change: Change, servers: dict[str, Server]) -> dict:
    release = change.deployment
    pieces, _ = index(release.docs)
    best, scores = retrieve(question, release)
    out = servers[release.model].ask(PROMPTS[release.prompt], user_message(question, [pieces[i][1] for i in best]), release.temperature)
    return {"pieces": best, "scores": scores, "answer": out["answer"], "logprobs": out["logprobs"], "seconds": out["seconds"]}


def record(name: str, servers: dict[str, Server]) -> None:
    change = CHANGES[name]
    done = {r["id"] for r in read(name)}
    groups = ["reference", "live", "undocumented"] if name == "healthy" else ["live"]
    todo = [q for g in groups for q in sample(g)]
    if name != "healthy" and change.questions == "as written":
        control = set(control_questions())
        todo += [q for q in sample("reference") if q.id in control]
    path = TRACES / (name.replace(" ", "-") + ".jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    for i, q in enumerate(todo):
        if q.id in done:
            continue
        text = sloppy(q.text) if change.questions == "sloppy" else q.text
        out = answer(text, change, servers)
        gold = other_figure(q.gold) if change.truth == "old figures" else q.gold
        row = {"id": q.id, "group": q.group, "topic": q.topic, "passage": q.passage, **({"question": text} if text != q.text else {}),
               **out, "refused": abstains(out["answer"]), "correct": correct(out["answer"], gold)}
        with open(path, "a") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        if i % 40 == 0:
            print(name, i, "of", len(todo), out["seconds"], out["answer"][:80], flush=True)


# The changes that need answers of their own; the others are built from these (see cases.py)
RECORDED = ["healthy", "partial index", "wrong encoder", "broken accents", "scraps", "old figures", "evasive prompt", "cheaper model",
            "high temperature", "friendlier tone", "typing in a hurry"]


def main(argv=None) -> None:
    urls = {"main": "http://127.0.0.1:8101", "small": "http://127.0.0.1:8102"}
    names = {"main": "qwen3.5-2b-q4", "small": "qwen3.5-0.8b-q4"}
    servers = {k: Server(urls[k], names[k], ROOT / "work" / f"completions-{names[k]}.jsonl") for k in urls}
    for name in (argv or sys.argv[1:]) or RECORDED:
        record(name, servers)
        print("done", name, flush=True)


if __name__ == "__main__":
    main()
