"""'Genuine' only when the classifier is sure enough; otherwise the most likely scam type."""

import json
from pathlib import Path

import numpy as np

from app.classifier import OnnxClassifier, decide
from app.config import Settings
from app.labels import LABELS

RESULTS = Path(__file__).resolve().parents[2] / "ml" / "results" / "threshold_run1.json"


def probs(**kw):
    p = {l: 0.0 for l in LABELS}
    p.update(kw)
    return p


def test_confident_genuine_stays_genuine():
    assert decide(probs(genuine=0.97, loan=0.03), 0.95) == "genuine"


def test_unsure_genuine_becomes_the_most_likely_scam_type():
    assert decide(probs(genuine=0.80, loan=0.15, lottery=0.05), 0.95) == "loan"


def test_scam_prediction_is_never_changed():
    assert decide(probs(genuine=0.40, parcel=0.60), 0.95) == "parcel"


def test_zero_threshold_is_plain_argmax():
    assert decide(probs(genuine=0.51, fake_job=0.49), 0.0) == "genuine"


class _Session:
    def run(self, outputs, feeds):
        logits = np.full((1, len(LABELS)), -10.0, dtype=np.float32)
        logits[0, LABELS.index("genuine")] = 2.0
        logits[0, LABELS.index("fake_job")] = 0.5
        return [logits]


class _Enc:
    ids, attention_mask = [1, 2], [1, 1]


class _Tok:
    def encode(self, text):
        return _Enc()


def test_classifier_applies_its_threshold_but_keeps_probabilities():
    strict = OnnxClassifier(_Session(), _Tok(), list(LABELS), genuine_threshold=0.95)
    label, p = strict.predict("anything")
    assert p["genuine"] < 0.95 and label == "fake_job"
    assert OnnxClassifier(_Session(), _Tok(), list(LABELS)).predict("anything")[0] == "genuine"


def test_app_default_matches_threshold_chosen_on_validation(monkeypatch):
    monkeypatch.delenv("GENUINE_THRESHOLD", raising=False)
    chosen = json.loads(RESULTS.read_text())["chosen_threshold"]
    assert Settings.from_env().genuine_threshold == chosen


def test_threshold_can_be_overridden_by_environment(monkeypatch):
    monkeypatch.setenv("GENUINE_THRESHOLD", "0.5")
    assert Settings.from_env().genuine_threshold == 0.5
