"""Fine-tuned multilingual DistilBERT, run as int8 ONNX on the CPU."""

import json
from pathlib import Path

import numpy as np

from app.labels import LABELS

MAX_LEN = 128


def decide(probs: dict, genuine_threshold: float) -> str:
    """Pick the label. 'genuine' only if the model is at least ``genuine_threshold`` sure;
    otherwise the most likely scam type. A missed scam costs more than a false alarm."""
    label = max(probs, key=probs.get)
    if label == "genuine" and probs["genuine"] < genuine_threshold:
        scams = {l: p for l, p in probs.items() if l != "genuine"}
        label = max(scams, key=scams.get)
    return label


def softmax(logits):
    z = logits - logits.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


class OnnxClassifier:
    def __init__(self, session, tokenizer, labels, genuine_threshold: float = 0.0):
        self.session = session
        self.tokenizer = tokenizer
        self.labels = list(labels)
        self.genuine_threshold = genuine_threshold

    @staticmethod
    def check_labels(path) -> list:
        labels = json.loads(Path(path).read_text(encoding="utf-8"))
        if tuple(labels) != LABELS:
            raise ValueError(f"model labels {labels} do not match app labels {list(LABELS)}")
        return labels

    @classmethod
    def from_dir(cls, model_dir, threads: int = 2, genuine_threshold: float = 0.0):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        model_dir = Path(model_dir)
        labels = cls.check_labels(model_dir / "labels.json")
        tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer" / "tokenizer.json"))
        tokenizer.enable_truncation(MAX_LEN)
        tokenizer.no_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        session = ort.InferenceSession(str(model_dir / "model_int8.onnx"), opts,
                                       providers=["CPUExecutionProvider"])
        return cls(session, tokenizer, labels, genuine_threshold)

    def predict(self, text: str):
        enc = self.tokenizer.encode(text)
        feeds = {"input_ids": np.array([enc.ids], dtype=np.int64),
                 "attention_mask": np.array([enc.attention_mask], dtype=np.int64)}
        logits = self.session.run(["logits"], feeds)[0]
        probs = softmax(logits.astype(np.float64))[0]
        p = {l: float(v) for l, v in zip(self.labels, probs)}
        return decide(p, self.genuine_threshold), p
