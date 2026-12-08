"""Classifier vs gpt-oss-20b zero-shot comparison."""

import ast
from pathlib import Path

from app.labels import DESCRIPTIONS, LABELS
from ml.compare import latency_summary, parse_llm_label, score

ROOT = Path(__file__).resolve().parents[1]


def _literal(path, name):
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not in {path}")


def test_zero_shot_script_uses_the_app_labels_and_descriptions():
    # The CloudShell script is standalone, so it carries its own copy.
    script = ROOT / "ml" / "llm_zero_shot.py"
    assert tuple(_literal(script, "LABELS")) == LABELS
    assert _literal(script, "DESCRIPTIONS") == DESCRIPTIONS
    assert _literal(script, "MODEL_ID") == "openai.gpt-oss-20b-1:0"


def test_parse_llm_label_reads_json_and_rejects_anything_else():
    assert parse_llm_label('{"label": "parcel"}') == "parcel"
    assert parse_llm_label('Sure!\n{"label": "kyc_update"}\n') == "kyc_update"
    assert parse_llm_label("parcel") == "invalid"
    assert parse_llm_label('{"label": "electricity"}') == "invalid"
    assert parse_llm_label("") == "invalid"


def test_score_counts_invalid_answers_as_wrong():
    y_true = ["genuine", "parcel", "loan", "genuine"]
    y_pred = ["genuine", "parcel", "invalid", "lottery"]
    m = score(y_true, y_pred)
    assert m["accuracy"] == 0.5
    assert m["invalid_answers"] == 1
    assert m["scam_recall"] == 0.5          # no usable answer = the user was not warned
    assert m["genuine_false_alarm_rate"] == 0.5
    assert 0 < m["macro_f1"] < 1


def test_latency_summary_reports_median_and_p95():
    s = latency_summary([10, 20, 30, 40, 1000])
    assert s["p50_ms"] == 30
    assert s["p95_ms"] > 40
