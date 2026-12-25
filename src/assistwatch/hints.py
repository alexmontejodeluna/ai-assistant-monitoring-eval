"""Where to look first, by which signal rang. Written from how the assistant is built, before measuring the faults."""

from __future__ import annotations

HINTS = {
    "retrieval": "search: the index, the encoder of the questions and what users are asking about",
    "margin": "search: the index and how the documents are split",
    "echo": "search: the passages do not talk about what is asked (index, encoder, or topics nobody documented)",
    "refusals": "the prompt, or documents that are missing",
    "length": "the prompt or the model: the way of answering has changed",
    "support": "the model, the temperature, or answers that do not come from these passages (cache)",
    "confidence": "the model or its settings",
    "odd characters": "how the documents were loaded (encoding), or the temperature",
    "novelty": "the users: they ask about something new",
    "relevance": "answers that belong to another question (cache), or the search",
    "grounding": "answers that the passages do not support: model, cache or search",
    "control questions": "a question that used to be right is now wrong: compare its documents, passages and answer with the stored ones",
}


def where_to_look(sources: list[str]) -> list[str]:
    return list(dict.fromkeys(HINTS[s] for s in sources if s in HINTS))
