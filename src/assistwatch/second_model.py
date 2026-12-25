"""Signals that need another model: the encoder of the index (already loaded in most assistants) and an inference model."""

from __future__ import annotations

import numpy as np

from . import assets
from .assistant import abstains
from .signals import NAN


class Inference:
    """mDeBERTa trained on natural-language inference: do the passages imply the answer?"""

    def __init__(self, max_tokens: int = 512):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(assets.get("nli-int8.onnx")), options, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.tokenizer = Tokenizer.from_file(str(assets.get("nli-tokenizer.json")))
        self.tokenizer.enable_truncation(max_tokens, strategy="only_first")
        self.tokenizer.no_padding()

    def implied(self, passages: list[str], question: str, answer: str) -> float:
        code = self.tokenizer.encode(" ".join(passages), f"{question} {answer}")
        ids = np.array([code.ids], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": np.array([code.type_ids], dtype=np.int64)}
        logits = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0][0]
        p = np.exp(logits - logits.max())
        return float(p[0] / p.sum())  # label 0 is "entailment"


class SecondModel:
    def __init__(self, reference_questions: list[str]):
        from .embed import Encoder

        self.encoder = Encoder("e5-small")
        self.inference = Inference()
        self.reference = self.encoder.questions(reference_questions)

    def signals(self, question: str, passages: list[str], answer: str, same: int | None = None) -> dict[str, float]:
        """`same`: position of this question in the reference, so that it is not compared with itself."""
        vector = self.encoder.questions([question])[0]
        near = self.reference @ vector
        if same is not None:
            near[same] = -1
        out = {"novelty": float(1 - near.max()), "relevance": NAN, "grounding": NAN}
        if not abstains(answer) and answer:
            out["relevance"] = float(vector @ self.encoder.questions([answer])[0])
            out["grounding"] = self.inference.implied(passages, question, answer)
        return out
