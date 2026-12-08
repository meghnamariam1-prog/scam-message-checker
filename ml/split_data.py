"""Create a fixed, reproducible train / validation / test split.

Rules
-----
* Validation and test are each ``round(fraction * total rows)`` rows (10% by default).
* Stratified by (label, language), using largest-remainder allocation.
* Rows with ``source_type == "new_synthetic"`` go to training only.
* Messages identical after :func:`normalize` are kept in the same split, so a
  near-copy cannot appear in both training and test.
* A fixed seed makes the split reproducible.

Usage::

    python ml/split_data.py                # writes data/splits/*.csv
    python ml/split_data.py --seed 7       # a different split
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List

LABELS = ("genuine", "kyc_update", "fake_bank", "fake_job", "lottery", "parcel", "loan")
TRAIN_ONLY_SOURCE = "new_synthetic"
SPLITS = ("train", "validation", "test")
REQUIRED_COLUMNS = ("message_id", "message_text", "language", "target_label", "source_type")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "raw" / "training_dataset.csv"
DEFAULT_OUTPUT = ROOT / "data" / "splits"

_URL = re.compile(r"(https?://|www\.)\S+", re.IGNORECASE)
_DIGITS = re.compile(r"\d+")
_SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Key used to detect duplicates: lower case, no URLs, digit runs -> '0',
    punctuation and symbols removed. Letters and combining marks (Devanagari
    vowel signs) are kept."""
    text = _URL.sub(" ", text.lower())
    text = _DIGITS.sub("0", text)
    text = "".join(
        " " if unicodedata.category(ch)[0] in ("P", "S") else ch for ch in text
    )
    return _SPACE.sub(" ", text).strip()


def load_rows(path: Path) -> List[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _validate(rows: List[dict]) -> None:
    if not rows:
        raise ValueError("dataset is empty")
    missing = [c for c in REQUIRED_COLUMNS if c not in rows[0]]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    ids = Counter(r["message_id"] for r in rows)
    dupes = [i for i, n in ids.items() if n > 1]
    if dupes:
        raise ValueError(f"duplicate message_id values: {dupes[:5]}")
    bad = sorted({r["target_label"] for r in rows} - set(LABELS))
    if bad:
        raise ValueError(f"unknown labels: {bad}")
    empty = [r["message_id"] for r in rows if not r["message_text"].strip()]
    if empty:
        raise ValueError(f"empty message_text: {empty[:5]}")


def _quotas(weights: Dict[tuple, int], target: int) -> Dict[tuple, int]:
    """Largest-remainder allocation of ``target`` rows across strata."""
    total = sum(weights.values())
    raw = {k: target * w / total for k, w in weights.items()}
    quota = {k: int(v) for k, v in raw.items()}
    leftover = target - sum(quota.values())
    for k in sorted(raw, key=lambda k: (-(raw[k] - quota[k]), k))[:leftover]:
        quota[k] += 1
    return quota


def _take(groups: List[List[dict]], quota: int) -> tuple:
    """Greedily take whole groups up to ``quota`` rows. Returns (taken, rest)."""
    taken, rest, n = [], [], 0
    for g in groups:
        if n + len(g) <= quota:
            taken.append(g)
            n += len(g)
        else:
            rest.append(g)
    return taken, rest


def assign_splits(
    rows: List[dict],
    val_frac: float = 0.10,
    test_frac: float = 0.10,
    seed: int = 42,
) -> Dict[str, str]:
    """Return a mapping ``message_id -> "train" | "validation" | "test"``."""
    _validate(rows)
    rng = random.Random(seed)

    groups: Dict[str, List[dict]] = defaultdict(list)
    for r in rows:
        groups[normalize(r["message_text"])].append(r)

    # Groups that may go to validation or test, keyed by stratum.
    eligible: Dict[tuple, List[List[dict]]] = defaultdict(list)
    for key in sorted(groups):
        g = groups[key]
        if all(r["source_type"] != TRAIN_ONLY_SOURCE for r in g):
            stratum = (g[0]["target_label"], g[0]["language"])
            eligible[stratum].append(g)
    for stratum in sorted(eligible):
        rng.shuffle(eligible[stratum])

    assignment = {r["message_id"]: "train" for r in rows}

    for split, frac in (("test", test_frac), ("validation", val_frac)):
        target = round(frac * len(rows))
        weights = {s: sum(len(g) for g in gs) for s, gs in eligible.items() if gs}
        quotas = _quotas(weights, target)
        chosen = 0
        for stratum in sorted(quotas):
            taken, eligible[stratum] = _take(eligible[stratum], quotas[stratum])
            for g in taken:
                for r in g:
                    assignment[r["message_id"]] = split
                chosen += len(g)
        # Top up if multi-row groups left the split short.
        if chosen < target:
            pool = [(s, g) for s in sorted(eligible) for g in eligible[s]]
            rng.shuffle(pool)
            for s, g in pool:
                if chosen + len(g) <= target:
                    for r in g:
                        assignment[r["message_id"]] = split
                    chosen += len(g)
                    eligible[s].remove(g)
    return assignment


def write_splits(rows: List[dict], assignment: Dict[str, str], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0].keys())
    for split in SPLITS:
        with open(out_dir / f"{split}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(r for r in rows if assignment[r["message_id"]] == split)

    counts = Counter(
        (assignment[r["message_id"]], r["target_label"], r["language"]) for r in rows
    )
    with open(out_dir / "split_summary.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["split", "target_label", "language", "count"])
        for split in SPLITS:
            for label in LABELS:
                for lang in sorted({r["language"] for r in rows}):
                    w.writerow([split, label, lang, counts[(split, label, lang)]])


def main(argv: Iterable[str] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--val-frac", type=float, default=0.10)
    p.add_argument("--test-frac", type=float, default=0.10)
    args = p.parse_args(argv)

    rows = load_rows(args.input)
    assignment = assign_splits(rows, args.val_frac, args.test_frac, args.seed)
    write_splits(rows, assignment, args.output_dir)

    counts = Counter(assignment.values())
    for split in SPLITS:
        print(f"{split:<10} {counts[split]:>5}  ({counts[split] / len(rows):.1%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
