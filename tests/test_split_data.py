"""Tests for the train / validation / test split (80 / 10 / 10)."""

from collections import Counter
from pathlib import Path

import pytest

from ml.split_data import LABELS, assign_splits, load_rows, normalize

RAW = Path(__file__).resolve().parents[1] / "data" / "raw" / "training_dataset.csv"


def make_rows(n_per_stratum=20, synthetic_per_label=2):
    """Small fake dataset: every label x language stratum, plus synthetic rows."""
    rows = []
    for label in LABELS:
        for lang in ("en", "hi", "hinglish"):
            for i in range(n_per_stratum):
                rows.append({
                    "message_id": f"{label}-{lang}-{i}",
                    "message_text": f"{label} {lang} message number {i} " + "x" * i,
                    "language": lang,
                    "target_label": label,
                    "source_type": "existing_synthetic_dataset",
                })
        for i in range(synthetic_per_label):
            rows.append({
                "message_id": f"{label}-new-{i}",
                "message_text": f"brand new {label} example {i} " + "y" * i,
                "language": "en",
                "target_label": label,
                "source_type": "new_synthetic",
            })
    return rows


# --- normalisation ---------------------------------------------------------

def test_normalize_ignores_case_digits_urls_and_punctuation():
    a = "URGENT!! Your KYC expires today. Visit https://bad.example/a1 or call 9876543210"
    b = "urgent your kyc expires TODAY visit http://other.example/zz or call 1234567890."
    assert normalize(a) == normalize(b)


def test_normalize_keeps_devanagari_text():
    assert "खाता" in normalize("आपका खाता बंद हो जाएगा!")


# --- split behaviour on a small fixture -------------------------------------

def test_every_row_assigned_to_exactly_one_split():
    rows = make_rows()
    splits = assign_splits(rows, seed=1)
    assert set(splits) == {r["message_id"] for r in rows}
    assert set(splits.values()) == {"train", "validation", "test"}


def test_validation_and_test_are_each_ten_percent_of_all_rows():
    rows = make_rows()
    counts = Counter(assign_splits(rows, seed=1).values())
    expected = round(0.10 * len(rows))
    assert counts["test"] == expected
    assert counts["validation"] == expected
    assert counts["train"] == len(rows) - 2 * expected


def test_new_synthetic_rows_only_in_train():
    rows = make_rows()
    splits = assign_splits(rows, seed=1)
    for r in rows:
        if r["source_type"] == "new_synthetic":
            assert splits[r["message_id"]] == "train"


def test_every_label_appears_in_every_split():
    rows = make_rows()
    splits = assign_splits(rows, seed=1)
    for split in ("train", "validation", "test"):
        labels = {r["target_label"] for r in rows if splits[r["message_id"]] == split}
        assert labels == set(LABELS), split


def test_duplicates_after_normalisation_stay_in_same_split():
    rows = make_rows()
    # Same message as an existing row except for case, digits and URL.
    original = rows[0]
    rows.append({**original, "message_id": "dup-1",
                 "message_text": original["message_text"].upper() + " https://x.example"})
    splits = assign_splits(rows, seed=1)
    assert splits["dup-1"] == splits[original["message_id"]]


def test_split_is_reproducible_with_same_seed_and_changes_with_new_seed():
    rows = make_rows()
    assert assign_splits(rows, seed=7) == assign_splits(rows, seed=7)
    assert assign_splits(rows, seed=7) != assign_splits(rows, seed=8)


def test_unknown_label_is_rejected():
    rows = make_rows()
    rows[0] = {**rows[0], "target_label": "electricity_bill"}
    with pytest.raises(ValueError):
        assign_splits(rows, seed=1)


def test_duplicate_message_id_is_rejected():
    rows = make_rows()
    rows.append(dict(rows[0]))
    with pytest.raises(ValueError):
        assign_splits(rows, seed=1)


# --- the real dataset -------------------------------------------------------

def test_real_dataset_has_seven_labels_and_1011_rows():
    rows = load_rows(RAW)
    assert len(rows) == 1011
    assert {r["target_label"] for r in rows} == set(LABELS)
    assert len(LABELS) == 7


def test_real_dataset_split_sizes_and_rules():
    rows = load_rows(RAW)
    splits = assign_splits(rows)
    counts = Counter(splits.values())
    assert counts["test"] == round(0.10 * len(rows))
    assert counts["validation"] == round(0.10 * len(rows))
    for r in rows:
        if r["source_type"] == "new_synthetic":
            assert splits[r["message_id"]] == "train"
