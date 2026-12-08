"""Choose the 'genuine' confidence threshold on the VALIDATION split, then report
the effect on the test split once.

Rule: predict 'genuine' only if P(genuine) >= t; otherwise the most likely scam
type. Choice: the lowest t whose validation scam recall is >= 0.95, breaking
ties by validation macro F1. Lower t means fewer false alarms on real messages.

    python ml/tune_threshold.py [models/run1]
"""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.classifier import OnnxClassifier, decide  # noqa: E402
from app.labels import LABELS  # noqa: E402

RECALL_TARGET = 0.95
GRID = [round(0.50 + 0.01 * i, 2) for i in range(50)]  # 0.50 .. 0.99


def metrics(y_true, y_pred):
    scams = [(t, p) for t, p in zip(y_true, y_pred) if t != "genuine"]
    genuine = [(t, p) for t, p in zip(y_true, y_pred) if t == "genuine"]
    f1s = []
    for label in LABELS:
        tp = sum(t == label and p == label for t, p in zip(y_true, y_pred))
        fp = sum(t != label and p == label for t, p in zip(y_true, y_pred))
        fn = sum(t == label and p != label for t, p in zip(y_true, y_pred))
        f1s.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return {
        "accuracy": round(sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true), 4),
        "macro_f1": round(sum(f1s) / len(f1s), 4),
        "scam_recall": round(sum(p != "genuine" for _, p in scams) / len(scams), 4),
        "genuine_false_alarm_rate": round(sum(p != "genuine" for _, p in genuine) / len(genuine), 4),
        "missed_scams": sum(p == "genuine" for _, p in scams),
        "false_alarms": sum(p != "genuine" for _, p in genuine),
    }


def predict_all(clf, split):
    rows = list(csv.DictReader(open(ROOT / "data" / "splits" / f"{split}.csv", encoding="utf-8")))
    return [r["target_label"] for r in rows], [clf.predict(r["message_text"])[1] for r in rows]


def main(model_dir="models/run1"):
    clf = OnnxClassifier.from_dir(ROOT / model_dir)  # threshold 0 = plain argmax
    val_true, val_probs = predict_all(clf, "validation")
    test_true, test_probs = predict_all(clf, "test")

    grid = []
    for t in GRID:
        m = metrics(val_true, [decide(p, t) for p in val_probs])
        grid.append({"threshold": t, **m})
    ok = [g for g in grid if g["scam_recall"] >= RECALL_TARGET]
    if ok:
        best_f1 = max(g["macro_f1"] for g in ok)
        chosen = min(g["threshold"] for g in ok if g["macro_f1"] == best_f1)
    else:
        chosen = max(grid, key=lambda g: (g["scam_recall"], g["macro_f1"]))["threshold"]

    result = {
        "model_dir": model_dir,
        "rule": "genuine only if P(genuine) >= threshold, else most likely scam type",
        "selection": f"lowest threshold with validation scam recall >= {RECALL_TARGET}, best macro F1",
        "recall_target": RECALL_TARGET,
        "chosen_threshold": chosen,
        "validation": {"before": metrics(val_true, [decide(p, 0.0) for p in val_probs]),
                       "after": metrics(val_true, [decide(p, chosen) for p in val_probs])},
        "test": {"before": metrics(test_true, [decide(p, 0.0) for p in test_probs]),
                 "after": metrics(test_true, [decide(p, chosen) for p in test_probs])},
        "validation_grid": grid,
        "caveat": "Synthetic data; 46 scam messages per split, so one message moves recall by ~2 points.",
    }
    out = ROOT / "ml" / "results" / "threshold_run1.json"
    out.write_text(json.dumps(result, indent=2) + "\n")

    print(f"chosen threshold: {chosen}")
    for split in ("validation", "test"):
        for when in ("before", "after"):
            print(f"{split:<10} {when:<6} {result[split][when]}")
    print(f"written: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
