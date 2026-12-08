"""ONNX classifier. The real-model test runs only when the model is present locally
(it is not in Git); CI checks the plumbing with a tiny stand-in session."""

from pathlib import Path

import numpy as np
import pytest

from app.classifier import OnnxClassifier, softmax
from app.labels import LABELS

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "run1"


def test_softmax_sums_to_one_and_is_stable_for_large_logits():
    p = softmax(np.array([[1000.0, 1001.0, 999.0]]))
    assert np.isclose(p.sum(), 1.0)
    assert p.argmax() == 1


class _StubSession:
    """Stands in for onnxruntime.InferenceSession: logits favour one label."""

    def __init__(self, label_index):
        self.label_index = label_index
        self.feeds = None

    def run(self, outputs, feeds):
        self.feeds = feeds
        logits = np.zeros((1, len(LABELS)), dtype=np.float32)
        logits[0, self.label_index] = 5.0
        return [logits]


class _StubEncoding:
    ids = [101, 2000, 102]
    attention_mask = [1, 1, 1]


class _StubTokenizer:
    def encode(self, text):
        return _StubEncoding()


def test_predict_maps_logits_to_labels_and_feeds_int64():
    session = _StubSession(LABELS.index("parcel"))
    clf = OnnxClassifier(session=session, tokenizer=_StubTokenizer(), labels=list(LABELS))
    label, probs = clf.predict("Your parcel is held at customs")
    assert label == "parcel"
    assert set(probs) == set(LABELS)
    assert abs(sum(probs.values()) - 1) < 1e-6
    assert session.feeds["input_ids"].dtype == np.int64
    assert session.feeds["input_ids"].shape == (1, 3)


def test_labels_file_must_match_app_labels(tmp_path):
    (tmp_path / "labels.json").write_text('["genuine", "spam"]')
    with pytest.raises(ValueError):
        OnnxClassifier.check_labels(tmp_path / "labels.json")


@pytest.mark.skipif(not (MODEL_DIR / "model_int8.onnx").exists(), reason="trained model not present")
def test_real_model_labels_obvious_messages():
    clf = OnnxClassifier.from_dir(MODEL_DIR)
    assert clf.predict("Your KYC is pending. Update your KYC today or your bank account "
                       "will be blocked. Click the link.")[0] == "kyc_update"
    assert clf.predict("Hi, are we still meeting for lunch tomorrow at 1?")[0] == "genuine"
