#!/usr/bin/env python3
"""Prepare the fixed VoiceOfCustomer Wisesight train/validation subset.

Only the selected train and validation rows are materialized. The dataset's
test split is deliberately never loaded or inspected.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
from collections import Counter
from pathlib import Path
from typing import Any

from datasets import load_dataset


SEED = 368965357
LABELS = {0: "pos", 1: "neu", 2: "neg", 3: "q"}
DATASET_ID = "pythainlp/wisesight_sentiment"
# Same folder train.py / eval_val.py use (common.DEFAULT_RESULTS_DIR): <hw>/results/train,
# or $RESULTS_DIR when set.
OUTPUT_DIR = Path(os.environ.get("RESULTS_DIR", Path(__file__).resolve().parents[3] / "results" / "train"))

# Keep this identical for training, validation, baseline evaluation, and serving.
PROMPT = """จัดประเภทข้อความลูกค้าภาษาไทยเป็น pos (เชิงบวก), neu (กลาง), neg (เชิงลบ) หรือ q (คำถาม) พิจารณาเฉพาะข้อความที่ให้มา ห้ามแต่งข้อมูลเพิ่ม ตอบเป็น JSON เท่านั้น ตามรูปแบบ {\"label\": \"neg\"} โดย label ต้องเป็นหนึ่งใน pos, neu, neg, q."""


def selected_indices(size: int, count: int) -> list[int]:
    return sorted(random.Random(SEED).sample(range(size), count))


def normalize_text(value: Any) -> str:
    """Strip surrounding whitespace, then enforce the task's 500-char limit."""
    if not isinstance(value, str):
        raise TypeError(f"Expected dataset text to be str, got {type(value).__name__}")
    return value.strip()[:500]


def rows_for_split(dataset: Any, split_name: str, indices: list[int]) -> tuple[list[dict[str, Any]], Counter[str]]:
    rows: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for row_id in indices:
        row = dataset[row_id]
        raw = row["texts"]
        text = normalize_text(raw)  # 500-char text: what training and evaluation use
        label_id = int(row["category"])
        if label_id not in LABELS:
            raise ValueError(f"Unexpected category {label_id} in {split_name} row {row_id}")
        rows.append(
            {
                "id": row_id,
                # HOMEWORK split.json: sha256 of the UTF-8 text after stripping whitespace
                "sha256": hashlib.sha256(raw.strip().encode("utf-8")).hexdigest(),
            }
        )
        counts[LABELS[label_id]] += 1
    return rows, counts


def main() -> None:
    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN must be set in the environment")

    # Load only the two permitted splits. Never request, read, or inspect test.
    train_data = load_dataset(DATASET_ID, split="train", token=token)
    validation_data = load_dataset(DATASET_ID, split="validation", token=token)

    train_indices = selected_indices(21628, 8000)
    validation_indices = selected_indices(2404, 800)
    if len(train_data) != 21628 or len(validation_data) != 2404:
        raise ValueError(
            "Dataset size differs from the assignment specification: "
            f"train={len(train_data)}, validation={len(validation_data)}"
        )

    train_rows, train_counts = rows_for_split(train_data, "train", train_indices)
    validation_rows, validation_counts = rows_for_split(
        validation_data, "validation", validation_indices
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    split = {
        "dataset": DATASET_ID,
        "seed": SEED,
        "train": train_rows,
        "val": validation_rows,  # HOMEWORK split.json keys are "train" and "val"
    }
    (OUTPUT_DIR / "split.json").write_text(
        json.dumps(split, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUTPUT_DIR / "prompt.md").write_text(PROMPT + "\n", encoding="utf-8")

    label_order = ("pos", "neu", "neg", "q")
    card_lines = [
        "# Data Card · Wisesight Sentiment",
        "",
        f"Dataset: `{DATASET_ID}` · seed: `{SEED}`",
        "ข้อความถูก strip ช่องว่างหัวท้ายและตัดเหลือไม่เกิน 500 ตัวอักษร; ใช้เฉพาะแถวที่ระบุใน `split.json`.",
        "ไม่ได้โหลดหรือใช้ split `test`.",
        "",
        "| Split | pos | neu | neg | q | รวม |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, counts, total in (
        ("train", train_counts, len(train_rows)),
        ("validation", validation_counts, len(validation_rows)),
    ):
        values = [counts[label] for label in label_order]
        card_lines.append(
            f"| {name} | " + " | ".join(map(str, values)) + f" | {total} |"
        )
    (OUTPUT_DIR / "DATA-CARD.md").write_text("\n".join(card_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
