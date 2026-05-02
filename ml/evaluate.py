"""
Phase 3 — Evaluation & inference.

Usage:
  python -m ml.evaluate                        # evaluate on validation set
  python -m ml.evaluate --text "Only 2 left! Deal ends in 1 hour"
"""

import argparse
import json
import torch
import numpy as np
from sklearn.metrics import classification_report, f1_score
from torch.utils.data import DataLoader

from ml.model import DarkPatternClassifier
from ml.dataset import get_dataset, get_tokenizer, vector_to_labels, MAX_LENGTH
from config.settings import MODELS_DIR, DARK_PATTERN_CLASSES

CHECKPOINT = MODELS_DIR / "best_model.pt"


# ---------------------------------------------------------------------------
# Load model
# ---------------------------------------------------------------------------

def load_model(device: torch.device) -> tuple[DarkPatternClassifier, float]:
    if not CHECKPOINT.exists():
        raise FileNotFoundError(
            f"No checkpoint found at {CHECKPOINT}. Run `python -m ml.trainer` first."
        )
    ckpt      = torch.load(CHECKPOINT, map_location=device)
    model     = DarkPatternClassifier().to(device)
    model.load_state_dict(ckpt["model_state"])
    threshold = ckpt.get("threshold", 0.4)
    print(f"Loaded checkpoint from epoch {ckpt['epoch']} | val_F1={ckpt['val_f1']:.4f}")
    return model, threshold


# ---------------------------------------------------------------------------
# Evaluate on validation set
# ---------------------------------------------------------------------------

def evaluate():
    device             = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, threshold   = load_model(device)
    dataset, tokenizer = get_dataset()
    val_loader         = DataLoader(dataset["validation"], batch_size=8, shuffle=False)

    model.eval()
    all_preds  = []
    all_labels = []

    with torch.no_grad():
        for batch in val_loader:
            input_ids      = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels         = batch["labels"]

            out   = model(input_ids, attention_mask)
            probs = torch.sigmoid(out["logits"]).cpu().numpy()
            preds = (probs >= threshold).astype(int)

            all_preds.append(preds)
            all_labels.append(labels.numpy().astype(int))

    all_preds  = np.vstack(all_preds)
    all_labels = np.vstack(all_labels)

    print("\n" + "="*60)
    print("PER-CLASS EVALUATION REPORT")
    print("="*60)
    print(classification_report(
        all_labels, all_preds,
        target_names=DARK_PATTERN_CLASSES,
        zero_division=0
    ))

    micro_f1 = f1_score(all_labels, all_preds, average="micro",  zero_division=0)
    macro_f1 = f1_score(all_labels, all_preds, average="macro",  zero_division=0)
    print(f"Micro F1 : {micro_f1:.4f}")
    print(f"Macro F1 : {macro_f1:.4f}")

    return {"micro_f1": micro_f1, "macro_f1": macro_f1}


# ---------------------------------------------------------------------------
# Inference on raw text
# ---------------------------------------------------------------------------

def predict_text(text: str, threshold: float = None) -> dict:
    device           = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, default_t = load_model(device)
    tokenizer        = get_tokenizer()
    threshold        = threshold or default_t

    encoding = tokenizer(
        text,
        padding="max_length",
        truncation=True,
        max_length=MAX_LENGTH,
        return_tensors="pt",
    )

    model.eval()
    with torch.no_grad():
        out   = model(
            encoding["input_ids"].to(device),
            encoding["attention_mask"].to(device),
        )
        probs = torch.sigmoid(out["logits"]).squeeze().cpu().numpy()

    detected = []
    for cls, prob in zip(DARK_PATTERN_CLASSES, probs):
        detected.append({"pattern": cls, "confidence": round(float(prob), 4)})

    detected.sort(key=lambda x: -x["confidence"])
    flagged = [d for d in detected if d["confidence"] >= threshold]

    result = {
        "input_text": text[:120],
        "flagged_patterns": flagged,
        "all_scores": detected,
        "threshold": threshold,
    }

    print(f"\nInput: {text[:80]}...")
    print(f"Detected patterns ({len(flagged)}):")
    for f in flagged:
        bar = "█" * int(f["confidence"] * 20)
        print(f"  {f['pattern']:<30} {bar} {f['confidence']:.3f}")

    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", type=str, default=None, help="Raw text to classify")
    args = parser.parse_args()

    if args.text:
        predict_text(args.text)
    else:
        evaluate()
