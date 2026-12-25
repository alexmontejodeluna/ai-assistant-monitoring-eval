"""What a monitor can measure on each answer without knowing whether it is right.

A trace is what the assistant already has at hand: the question, the passages it read with their similarity, the answer
and the probability the model gave to each token. The signals are numbers; the monitor stores those, not the text.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .assistant import abstains
from .text import content, words

NAN = float("nan")

FREE = {
    "retrieval": "similarity of the best passage",
    "margin": "distance between the best passage and the last one read",
    "echo": "share of the question's words that are in the passages",
    "refusals": "the answer is «No consta en los documentos»",
    "length": "words in the answer (logarithm)",
    "support": "share of the answer's words that are in the passages",
    "confidence": "mean log-probability of the answer's tokens",
    "odd characters": "the answer has broken accents or letters of other alphabets",
}
SECOND_MODEL = {
    "novelty": "distance from the question to the closest reference question",
    "relevance": "similarity between the question and the answer",
    "grounding": "probability that the passages imply the answer, by an inference model",
}
SIGNALS = {**FREE, **SECOND_MODEL}
INPUT = ("retrieval", "margin", "echo", "novelty")  # these see the question and the search, not the answer

BROKEN = re.compile("[ÃÂâ][\u0080-\u00bf€™œžŸ‚„…†‡ˆ‰Š‹Œ]|\ufffd|[\u0400-\u04ff\u0590-\u06ff\u0900-\u0dff\u0e00-\u0e7f\u3040-\u9fff\uac00-\ud7af]")


@dataclass
class Trace:
    question: str
    passages: list[str]
    scores: list[float]  # similarity of each passage, best first
    answer: str
    logprobs: list[float] = field(default_factory=list)


def free_signals(trace: Trace) -> dict[str, float]:
    """Eight numbers that cost nothing: they come from what the assistant already computed."""
    question, answer = set(content(trace.question)), content(trace.answer)
    read = set(content(" ".join(trace.passages)))
    refused = abstains(trace.answer)
    new = [w for w in answer if w not in question]
    return {
        "retrieval": float(trace.scores[0]) if trace.scores else NAN,
        "margin": float(trace.scores[0] - trace.scores[-1]) if len(trace.scores) > 1 else NAN,
        "echo": sum(w in read for w in question) / len(question) if question else NAN,
        "refusals": float(refused),
        "length": math.log1p(len(words(trace.answer))),
        # A refusal has nothing that the passages could support: no value, instead of a good or a bad one.
        "support": NAN if refused or not new else sum(w in read for w in new) / len(new),
        "confidence": sum(trace.logprobs) / len(trace.logprobs) if trace.logprobs else NAN,
        "odd characters": float(bool(BROKEN.search(trace.answer))),
    }
