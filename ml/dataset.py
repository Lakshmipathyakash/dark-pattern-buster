"""
Phase 3 — Dataset loader.

Reads clean_dataset.parquet produced by ETL pipeline.
Tokenizes text with BERT tokenizer.
Converts multi-label string lists → binary label vectors.
Returns a HuggingFace DatasetDict with train / validation splits.
"""

import ast
import pandas as pd
import numpy as np
from pathlib import Path
from datasets import Dataset, DatasetDict
from transformers import BertTokenizerFast

from config.settings import DARK_PATTERN_CLASSES, PROCESSED_DIR

PARQUET_PATH  = PROCESSED_DIR / "clean_dataset.parquet"
MODEL_CKPT    = "bert-base-uncased"
MAX_LENGTH    = 128
TRAIN_SPLIT   = 0.8       # 80% train, 20% validation
NUM_LABELS    = len(DARK_PATTERN_CLASSES)


# ---------------------------------------------------------------------------
# Label helpers
# ---------------------------------------------------------------------------

def labels_to_vector(label_list: list[str]) -> list[float]:
    """Convert e.g. ['urgency', 'scarcity'] → [1,1,0,0,0,0,0]"""
    vec = [0.0] * NUM_LABELS
    for lbl in (label_list or []):
        if lbl in DARK_PATTERN_CLASSES:
            vec[DARK_PATTERN_CLASSES.index(lbl)] = 1.0
    return vec


def vector_to_labels(vec: list[float], threshold: float = 0.5) -> list[str]:
    """Convert sigmoid output back to class names."""
    return [
        DARK_PATTERN_CLASSES[i]
        for i, v in enumerate(vec)
        if v >= threshold
    ]


# ---------------------------------------------------------------------------
# Load & preprocess
# ---------------------------------------------------------------------------

def load_dataframe() -> pd.DataFrame:
    if not PARQUET_PATH.exists():
        raise FileNotFoundError(
            f"Parquet file not found at {PARQUET_PATH}. "
            "Run `python -m etl.pipeline` first."
        )
    df = pd.read_parquet(PARQUET_PATH)

    # Parse labels if stored as string repr of list
    def parse_labels(x):
        if isinstance(x, list):
            return x
        if isinstance(x, str):
            x = x.strip()
            if not x:
                return []
            # Handle pipe-separated format: scarcity|misdirection
            if "[" not in x:
                return [l.strip() for l in x.split("|") if l.strip()]
            try:
                import ast as _ast
                return _ast.literal_eval(x)
            except Exception:
                return []
        return []

    df["labels"] = df["labels"].apply(parse_labels)
    df["label_vector"] = df["labels"].apply(labels_to_vector)

    # Use text_for_nlp as model input; fallback to title
    df["input_text"] = df["text_for_nlp"].fillna("") + " " + df["title"].fillna("")
    df["input_text"] = df["input_text"].str.strip()

    print(f"Loaded {len(df)} records from Parquet")
    print(f"Label distribution: {df['labels'].explode().value_counts().to_dict()}")
    return df


# ---------------------------------------------------------------------------
# Tokenize
# ---------------------------------------------------------------------------

def build_dataset(df: pd.DataFrame, tokenizer: BertTokenizerFast) -> DatasetDict:
    # Shuffle and split
    df = df.sample(frac=1, random_state=42).reset_index(drop=True)
    split_idx  = int(len(df) * TRAIN_SPLIT)
    train_df   = df.iloc[:split_idx]
    val_df     = df.iloc[split_idx:]

    def df_to_dataset(subset: pd.DataFrame) -> Dataset:
        return Dataset.from_dict({
            "text":   subset["input_text"].tolist(),
            "labels": subset["label_vector"].tolist(),
        })

    raw = DatasetDict({
        "train": df_to_dataset(train_df),
        "validation": df_to_dataset(val_df),
    })

    def tokenize(batch):
        return tokenizer(
            batch["text"],
            padding="max_length",
            truncation=True,
            max_length=MAX_LENGTH,
        )

    tokenized = raw.map(tokenize, batched=True)
    tokenized.set_format("torch", columns=["input_ids", "attention_mask", "labels"])

    print(f"Train: {len(tokenized['train'])} | Validation: {len(tokenized['validation'])}")
    return tokenized


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def get_tokenizer() -> BertTokenizerFast:
    return BertTokenizerFast.from_pretrained(MODEL_CKPT)


def get_dataset() -> tuple[DatasetDict, BertTokenizerFast]:
    tokenizer = get_tokenizer()
    df        = load_dataframe()
    dataset   = build_dataset(df, tokenizer)
    return dataset, tokenizer
