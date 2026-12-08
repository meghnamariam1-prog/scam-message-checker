"""Compare the fine-tuned classifier with gpt-oss-20b zero-shot on the test split.

    python ml/compare.py llm_zero_shot_predictions.csv

* Classifier: the deployed int8 ONNX model with the 0.58 'genuine' threshold,
  one message at a time on this machine's CPU (2 threads), as in production.
* LLM: the CSV written by ml/llm_zero_shot.py in CloudShell (Mumbai, same
  region as the server), one Bedrock call per message.

Writes ml/results/comparison.json and ml/results/comparison.md.
"""

import csv
import json
import platform
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.labels import LABELS  # noqa: E402


def parse_llm_label(answer: str) -> str:
    match = re.search(r"\{[^{}]*\}", answer or "")
    if not match:
        return "invalid"
    try:
        label = json.loads(match.group(0)).get("label")
    except (json.JSONDecodeError, AttributeError):
        return "invalid"
    return label if label in LABELS else "invalid"


def score(y_true, y_pred):
    f1s = []
    for label in LABELS:
        tp = sum(t == label and p == label for t, p in zip(y_true, y_pred))
        fp = sum(t != label and p == label for t, p in zip(y_true, y_pred))
        fn = sum(t == label and p != label for t, p in zip(y_true, y_pred))
        if tp + fp + fn:
            f1s.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    scam = [p for t, p in zip(y_true, y_pred) if t != "genuine"]
    real = [p for t, p in zip(y_true, y_pred) if t == "genuine"]
    return {
        "accuracy": round(sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true), 4),
        "macro_f1": round(sum(f1s) / len(f1s), 4),
        # An invalid answer means the user got no warning, so it counts as a miss.
        "scam_recall": round(sum(p not in ("genuine", "invalid") for p in scam) / len(scam), 4),
        "genuine_false_alarm_rate": round(sum(p != "genuine" for p in real) / len(real), 4),
        "invalid_answers": sum(p == "invalid" for p in y_pred),
    }


def latency_summary(ms):
    ms = sorted(ms)
    p95 = ms[min(len(ms) - 1, max(0, round(0.95 * len(ms)) - 1))] if len(ms) > 1 else ms[0]
    return {"p50_ms": round(statistics.median(ms), 1), "p95_ms": round(p95, 1),
            "mean_ms": round(statistics.mean(ms), 1)}


def run_classifier(rows):
    from app.classifier import OnnxClassifier
    from app.config import Settings

    clf = OnnxClassifier.from_dir(ROOT / "models" / "run1",
                                  genuine_threshold=Settings.from_env().genuine_threshold)
    for r in rows[:5]:
        clf.predict(r["message_text"])  # warm-up
    preds, times = [], []
    for r in rows:
        start = time.perf_counter()
        preds.append(clf.predict(r["message_text"])[0])
        times.append((time.perf_counter() - start) * 1000)
    return preds, times, clf.genuine_threshold


def main(llm_csv):
    rows = list(csv.DictReader(open(ROOT / "data" / "splits" / "test.csv", encoding="utf-8")))
    y_true = [r["target_label"] for r in rows]

    clf_pred, clf_ms, threshold = run_classifier(rows)

    llm = {r["message_id"]: r for r in csv.DictReader(open(llm_csv, encoding="utf-8"))}
    missing = [r["message_id"] for r in rows if r["message_id"] not in llm]
    if missing:
        sys.exit(f"LLM results missing {len(missing)} test messages, e.g. {missing[:3]}")
    llm_rows = [llm[r["message_id"]] for r in rows]
    llm_pred = [parse_llm_label(r["raw_answer"]) for r in llm_rows]
    llm_ms = [float(r["latency_ms"]) for r in llm_rows if float(r["latency_ms"]) > 0]
    tokens_in = statistics.mean(int(r["input_tokens"]) for r in llm_rows)
    tokens_out = statistics.mean(int(r["output_tokens"]) for r in llm_rows)

    result = {
        "test_rows": len(rows),
        "test_scam_rows": sum(t != "genuine" for t in y_true),
        "classifier": {
            "model": "distilbert-base-multilingual-cased, fine-tuned, int8 ONNX",
            "genuine_threshold": threshold,
            **score(y_true, clf_pred),
            "latency": latency_summary(clf_ms),
            "latency_measured_on": f"{platform.machine()} CPU, 2 threads, one message at a time",
        },
        "llm_zero_shot": {
            "model": "openai.gpt-oss-20b-1:0 on Amazon Bedrock (ap-south-1), no examples",
            **score(y_true, llm_pred),
            "latency": latency_summary(llm_ms),
            "latency_measured_on": "CloudShell in ap-south-1, one Bedrock call per message",
            "mean_tokens_per_message": {"input": round(tokens_in), "output": round(tokens_out)},
        },
        "agreement": round(sum(a == b for a, b in zip(clf_pred, llm_pred)) / len(rows), 4),
        "caveat": "Synthetic test set (101 messages, 46 scams); one message moves recall by about 2 points.",
    }
    (ROOT / "ml" / "results" / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")

    c, l = result["classifier"], result["llm_zero_shot"]
    table = "\n".join([
        "| Measure | Fine-tuned classifier | gpt-oss-20b zero-shot |",
        "|---|---:|---:|",
        f"| Accuracy | {c['accuracy']:.3f} | {l['accuracy']:.3f} |",
        f"| Macro F1 | {c['macro_f1']:.3f} | {l['macro_f1']:.3f} |",
        f"| Scam recall | {c['scam_recall']:.3f} | {l['scam_recall']:.3f} |",
        f"| Genuine marked as scam | {c['genuine_false_alarm_rate']:.1%} | {l['genuine_false_alarm_rate']:.1%} |",
        f"| Unusable answers | {c['invalid_answers']} | {l['invalid_answers']} |",
        f"| Time per message, median | {c['latency']['p50_ms']:.0f} ms | {l['latency']['p50_ms']:.0f} ms |",
        f"| Time per message, p95 | {c['latency']['p95_ms']:.0f} ms | {l['latency']['p95_ms']:.0f} ms |",
    ])
    md = (f"# Classifier vs gpt-oss-20b zero-shot (test split, {len(rows)} messages)\n\n"
          f"{table}\n\nThe two agree on {result['agreement']:.0%} of messages. "
          f"LLM tokens per message: about {round(tokens_in)} in, {round(tokens_out)} out.\n\n"
          f"Classifier timing: {c['latency_measured_on']}. LLM timing: {l['latency_measured_on']}.\n\n"
          f"> {result['caveat']}\n")
    (ROOT / "ml" / "results" / "comparison.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main(sys.argv[1])
