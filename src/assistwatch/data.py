"""The questions, the documents and who gets which: XQuAD in Spanish, 48 topics of five paragraphs."""

from __future__ import annotations

import random
from dataclasses import dataclass

from . import assets

UNDOCUMENTED = 8  # topics that never enter the index: what users ask about when the business launches something new
SEED = 20261225


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    gold: str
    topic: int
    passage: int
    group: str  # reference, live or undocumented


def load() -> tuple[list[str], list[Question]]:
    """Paragraphs and questions. Per topic, three paragraphs are for reference and two for live traffic,
    so no question used to calibrate shares its paragraph with one used to measure."""
    import pyarrow.parquet as pq

    rows = pq.read_table(assets.get("xquad-es.parquet")).to_pylist()
    passages = list(dict.fromkeys(r["context"] for r in rows))
    number = {p: i for i, p in enumerate(passages)}
    rng = random.Random(SEED)
    topics = list(range(len(passages) // 5))
    outside = set(rng.sample(topics, UNDOCUMENTED))
    live = {t * 5 + i for t in topics for i in rng.sample(range(5), 2)}
    questions = []
    for r in rows:
        p = number[r["context"]]
        group = "undocumented" if p // 5 in outside else "live" if p in live else "reference"
        questions.append(Question(r["id"], r["question"].replace("\ufeff", "").strip(), r["answers"]["text"][0], p // 5, p, group))
    return [p.replace("\ufeff", "").strip() for p in passages], questions
