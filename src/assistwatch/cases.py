"""From the recorded traces to results/tables.npz: signals, right or wrong, and what the control questions see.

This step needs the documents and the encoder. What comes after it only needs numpy.
"""

from __future__ import annotations

import json
from functools import lru_cache

import numpy as np

from .assets import ROOT
from .assistant import correct, other_figure
from .incidents import CHANGES
from .record import control_questions, corpus, encoder, index, read, sample
from .signals import FREE, Trace, free_signals
from .tables import PATH, SOURCE

SECOND = ROOT / "results" / "second_model.json"


@lru_cache
def question_text() -> dict[str, str]:
    return {q.id: q.text for q in corpus()[1]}


@lru_cache
def gold() -> dict[str, str]:
    return {q.id: q.gold for q in corpus()[1]}


def as_trace(row: dict, docs: str, answer_from: dict | None = None) -> Trace:
    pieces, _ = index(docs)
    source = answer_from or row
    return Trace(row.get("question") or question_text()[row["id"]], [pieces[i][1] for i in row["pieces"]], row["scores"],
                 source["answer"], source["logprobs"])


@lru_cache
def lookalikes() -> list[tuple[str, str]]:
    """Pairs (question, other question) whose similarity passes the threshold of the loose cache."""
    ids = [q.id for q in sample("live")] + control_questions()
    vectors = encoder("e5-small").questions([question_text()[i] for i in ids])
    close = vectors @ vectors.T >= CHANGES["loose cache"].deployment.cache
    return [(ids[i], ids[j]) for i, j in zip(*np.nonzero(close)) if i != j]


def second_model_signals(log=print) -> None:
    """Compute and store the signals that need another model, for every trace and for every pair of the cache."""
    from .second_model import SecondModel

    known = json.loads(SECOND.read_text()) if SECOND.exists() else {}
    reference = [q.id for q in sample("reference")]
    place = {q: i for i, q in enumerate(reference)}
    model = SecondModel([question_text()[i] for i in reference])
    healthy = {r["id"]: r for r in read("healthy")}
    jobs = [(name, r["id"], as_trace(r, c.deployment.docs)) for name, c in CHANGES.items() if name not in SOURCE for r in read(name)]
    jobs += [("loose cache", f"{a}<{b}", as_trace(healthy[a], "current", healthy[b])) for a, b in lookalikes()]
    for n, (name, key, trace) in enumerate(jobs):
        table = known.setdefault(name, {})
        if key not in table:
            s = model.signals(trace.question, trace.passages, trace.answer, place.get(key.split("<")[0]))
            table[key] = [None if v != v else round(v, 4) for v in s.values()]
        if n % 250 == 0:
            log(f"{n} of {len(jobs)}", flush=True)
            SECOND.write_text(json.dumps(known))
    SECOND.write_text(json.dumps(known))


@lru_cache
def _second() -> dict:
    return json.loads(SECOND.read_text())


def row_signals(trace: Trace, name: str, key: str) -> list[float]:
    free = free_signals(trace)
    return [free[n] for n in FREE] + [np.nan if v is None else v for v in _second()[name][key]]


def rows_of(name: str, group: str) -> dict[str, np.ndarray]:
    source = SOURCE.get(name, name)
    docs = CHANGES[source].deployment.docs
    order = {q.id: i for i, q in enumerate(sample(group))}
    rows = sorted((r for r in read(source) if r["group"] == group), key=lambda r: order[r["id"]])
    if group != "reference" or name == "healthy":
        assert len(rows) == len(order), f"{name}: {len(rows)} of {len(order)} questions recorded"
    truth = other_figure if CHANGES[name].truth == "old figures" else str
    return {"signals": np.array([row_signals(as_trace(r, docs), source, r["id"]) for r in rows]),
            "correct": np.array([correct(r["answer"], truth(gold()[r["id"]])) for r in rows]),
            "group": np.array([r["passage"] for r in rows]), "topic": np.array([r["topic"] for r in rows])}


def controls(name: str) -> np.ndarray:
    """Whether each control question still gets the answer that was right when it was written."""
    ids = control_questions()
    source = SOURCE.get(name, name)
    if source == "healthy" or CHANGES[name].questions != "as written":
        return np.ones(len(ids), dtype=bool)
    found = {r["id"]: r for r in read(source) if r["group"] == "reference"}
    return np.array([correct(found[i]["answer"], gold()[i]) for i in ids])


def cache_tables() -> dict[str, np.ndarray]:
    """For the loose cache: which row of signals corresponds to answering question i with the stored answer of j."""
    ids = [q.id for q in sample("live")] + control_questions()
    place = {q: i for i, q in enumerate(ids)}
    healthy = {r["id"]: r for r in read("healthy")}
    vectors = encoder("e5-small").questions([question_text()[i] for i in ids])
    similar = np.round(vectors @ vectors.T, 4).astype(np.float32)
    np.fill_diagonal(similar, 1.0)
    which = np.full(similar.shape, -1, dtype=np.int32)
    rows, right = [], []
    for q, answered in [(q, q) for q in ids] + lookalikes():
        which[place[q], place[answered]] = len(rows)
        same = q == answered
        rows.append(row_signals(as_trace(healthy[q], "current", healthy[answered]), "healthy" if same else "loose cache", q if same else f"{q}<{answered}"))
        right.append(correct(healthy[answered]["answer"], gold()[q]))
    return {"similar": similar, "which": which, "rows": np.array(rows), "right": np.array(right)}


def sample_for_tests() -> None:
    """120 real answers with their passages, for the end-to-end test of the service: 60 healthy and 60 with the wrong encoder."""
    lines = []
    for name in ("healthy", "wrong encoder"):
        for row in [r for r in read(name) if r["group"] == "live"][::4][:60]:
            t = as_trace(row, "current")
            lines.append({"release": name, "question": t.question, "passages": t.passages, "scores": t.scores, "answer": t.answer, "logprobs": t.logprobs})
    (ROOT / "tests" / "sample_answers.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))


def main() -> None:
    second_model_signals()
    out = {}
    for name in CHANGES:
        if name in ("loose cache", "undocumented topics", "few topics"):
            continue
        for group in ("live", "reference", "undocumented") if name == "healthy" else ("live",):
            out.update({f"{name}/{group}/{k}": v for k, v in rows_of(name, group).items()})
        out[f"{name}/controls"] = controls(name)
    out.update({f"loose cache/{k}": v for k, v in cache_tables().items()})
    np.savez_compressed(PATH, **out)
    print(f"{PATH}: {len(out)} arrays")
    sample_for_tests()


if __name__ == "__main__":
    main()
