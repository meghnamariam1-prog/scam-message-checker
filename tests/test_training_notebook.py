"""Checks that the Colab training notebook stays consistent with the repo."""

import ast
import json
from pathlib import Path

from ml.split_data import LABELS

NOTEBOOK = Path(__file__).resolve().parents[1] / "ml" / "train_classifier.ipynb"


def _code_cells():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    return ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def _python_only(src):
    """Drop Colab shell lines (starting with '!'), which are not Python."""
    return "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("!"))


def _constant(name):
    """Return the literal value assigned to ``name`` in any code cell."""
    for src in _code_cells():
        for node in ast.walk(ast.parse(_python_only(src))):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets
            ):
                return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found in notebook")


def _all_source():
    return "\n".join(_code_cells())


def test_notebook_labels_match_split_labels_in_same_order():
    assert tuple(_constant("LABELS")) == LABELS


def test_notebook_uses_the_chosen_134m_multilingual_model():
    assert _constant("MODEL_NAME") == "distilbert-base-multilingual-cased"


def test_notebook_reads_the_committed_split_files():
    src = _all_source()
    for name in ("train.csv", "validation.csv", "test.csv"):
        assert name in src


def test_notebook_exports_int8_onnx_and_metrics():
    src = _all_source()
    assert "quantize_dynamic" in src
    assert "model_int8.onnx" in src
    assert "metrics.json" in src


def test_notebook_cells_parse_as_python():
    for src in _code_cells():
        ast.parse(_python_only(src))
