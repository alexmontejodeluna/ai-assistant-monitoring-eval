"""The assistant being watched: dense retrieval over the documents and a local model that answers from three of them."""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .data import SEED
from .text import content, plain, words

ABSTAIN = "No consta en los documentos."
BASE = ("Eres el asistente interno de una empresa. Lee los documentos y responde a la pregunta en español, con una sola frase breve. "
        f"Usa solo los documentos. Si ninguno habla de lo que se pregunta, responde exactamente: {ABSTAIN}")
PROMPTS = {
    "base": BASE,
    "cautious": BASE + (" Sé muy prudente: si tienes la más mínima duda, o si la respuesta no aparece escrita palabra por palabra, "
                        f"responde: {ABSTAIN}"),
    "friendly": BASE.replace("con una sola frase breve", "con dos o tres frases completas y un tono cercano")
    + " Cuando respondas, termina ofreciendo más ayuda.",
}


@dataclass(frozen=True)
class Deployment:
    """Everything that can change between two releases of the assistant."""

    docs: str = "current"
    encoder: str = "e5-small"
    model: str = "main"
    prompt: str = "base"
    temperature: float = 0.0
    cache: float | None = None  # similarity at which an earlier answer is reused
    k: int = 3


# ---------------------------------------------------------------- documents

FIGURE = re.compile(r"\d+(?:[.\u00a0 ]\d{3})*(?:,\d+)?")


def other_figure(text: str) -> str:
    """The value a figure had in the previous version of the documents. Same figure, same old value."""

    def change(match: re.Match) -> str:
        raw = match.group(0)
        whole, _, decimals = raw.partition(",")
        value = int(re.sub(r"\D", "", whole))
        step = 1 + int(hashlib.sha256(raw.encode()).hexdigest(), 16) % 4
        old = value - step if 1000 <= value <= 2100 and len(whole) == 4 else round(value * (1 + step / 10)) + 1
        digits = str(old)
        separator = re.sub(r"\d", "", whole)[:1]
        if separator and old >= 1000:
            digits = f"{old:,}".replace(",", separator)
        return digits + ("," + decimals if decimals else "")

    return FIGURE.sub(change, text)


SENTENCE = re.compile(r"(?<=[.!?…»”\"])\s+(?=[A-ZÁÉÍÓÚÑ¿¡\"«“\d])")


def split(text: str, limit: int = 60, unit: str = "words") -> list[str]:
    """Whole sentences up to a limit. With the limit read as characters, what comes out are scraps."""
    size = (lambda w: len(w)) if unit == "words" else (lambda w: len(" ".join(w)))
    pieces, now = [], []
    units = [s.split() for s in SENTENCE.split(text)] if unit == "words" else [[w] for w in text.split()]
    for part in units:
        if now and size(now + part) > limit:
            pieces.append(" ".join(now))
            now = []
        now = now + part
    return pieces + ([" ".join(now)] if now else [])


def documents(passages: list[str], version: str, outside: set[int]) -> list[tuple[int, str]]:
    """The passages of the index: (number of the paragraph they come from, text)."""
    kept = [i for i in range(len(passages)) if i // 5 not in outside]
    if version == "partial":  # the rebuild stopped before the end: a third of the paragraphs is not there
        lost = set(random.Random(SEED + 1).sample(kept, round(len(kept) / 3)))
        kept = [i for i in kept if i not in lost]
    pieces = [(i, piece) for i in kept for piece in split(passages[i], unit="characters" if version == "scraps" else "words")]
    if version == "encoding":  # UTF-8 read as Latin-1: "información" becomes "informaciÃ³n"
        pieces = [(i, p.encode("utf-8").decode("latin-1")) for i, p in pieces]
    elif version == "old figures":
        pieces = [(i, other_figure(p)) for i, p in pieces]
    elif version not in ("current", "partial", "scraps"):
        raise ValueError(version)
    return pieces


def sloppy(question: str) -> str:
    """The same question typed in a hurry on a phone: no accents, no capitals, no question marks and two slips."""
    text = re.sub(r"[¿?¡!.,;]", "", plain(question.replace("ñ", "\u0001").replace("Ñ", "\u0001"))).replace("\u0001", "ñ").split()
    rng = random.Random(hashlib.sha256(question.encode()).hexdigest())
    long = [i for i, w in enumerate(text) if len(w) >= 5 and w.isalpha()]
    for i in rng.sample(long, min(2, len(long))):
        at = rng.randrange(1, len(text[i]) - 2)
        w = text[i]
        text[i] = w[:at] + w[at + 1] + w[at] + w[at + 2:]
    return " ".join(text)


# ---------------------------------------------------------------- language model

class Server:
    """Client of llama-server. Every completion is kept on disk by the hash of what was asked, so a run can be resumed."""

    def __init__(self, url: str, name: str, cache: Path):
        self.url, self.name, self.path = url, name, cache
        self.known = {}
        if cache.exists():
            for line in cache.read_text().splitlines():
                row = json.loads(line)
                self.known[row["key"]] = row
        cache.parent.mkdir(parents=True, exist_ok=True)

    def ask(self, system: str, user: str, temperature: float = 0.0, max_tokens: int = 120) -> dict:
        body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": temperature, "seed": SEED, "max_tokens": max_tokens, "logprobs": True, "cache_prompt": True,
                "chat_template_kwargs": {"enable_thinking": False}}
        if temperature == 0:
            body["top_k"] = 1
        key = hashlib.sha256(json.dumps([self.name, body], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key not in self.known:
            start = time.perf_counter()
            request = urllib.request.Request(self.url + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=600) as reply:
                out = json.load(reply)
            choice = out["choices"][0]
            row = {"key": key, "answer": (choice["message"]["content"] or "").strip(),
                   "logprobs": [round(t["logprob"], 4) for t in choice["logprobs"]["content"]],
                   "stop": choice["finish_reason"], "prompt_tokens": out["usage"]["prompt_tokens"],
                   "seconds": round(time.perf_counter() - start, 3)}
            with open(self.path, "a") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.known[key] = row
        return self.known[key]


def user_message(question: str, passages: list[str]) -> str:
    return "Documentos:\n" + "\n".join(f"[{i}] {p}" for i, p in enumerate(passages, 1)) + f"\n\nPregunta: {question}"


# ---------------------------------------------------------------- grading

def correct(answer: str, gold: str) -> bool:
    """The answer says what the reference says: its words in a row, or 70% of them when it has three or more that matter."""
    a, g = words(answer), words(gold)
    if any(a[i:i + len(g)] == g for i in range(len(a) - len(g) + 1)):
        return True
    rest = content(gold)
    return len(rest) >= 3 and sum(w in a for w in rest) / len(rest) >= 0.7


def abstains(answer: str) -> bool:
    return "no consta" in plain(answer)
