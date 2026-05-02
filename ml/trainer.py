"""
Phase 3 — Training loop.

Features:
  - GPU auto-detection (uses your CUDA 13 GPU automatically)
  - Early stopping (patience=3 epochs on val F1)
  - Saves best checkpoint to models/best_model.pt
  - Logs loss + F1 every epoch
"""

import json
import logging
import torch
from pathlib import Path
from torch.optim import AdamW
from torch.utils.data import DataLoader
from transformers import get_linear_schedule_with_warmup
from sklearn.metrics import f1_score
import numpy as np

from ml.model import DarkPatternClassifier
from ml.dataset import get_dataset
from config.settings import MODELS_DIR, DARK_PATTERN_CLASSES

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hyperparameters — tuned for ~45 records (small dataset)
# ---------------------------------------------------------------------------
EPOCHS        = 20
BATCH_SIZE    = 8
LEARNING_RATE = 2e-5
WARMUP_RATIO  = 0.1
PATIENCE      = 5          # early stop if val F1 doesn't improve for 5 epochs
THRESHOLD     = 0.4        # lower threshold helps with small datasets
CHECKPOINT    = MODELS_DIR / "best_model.pt"
HISTORY_FILE  = MODELS_DIR / "training_history.json"


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def compute_f1(logits: torch.Tensor, labels: torch.Tensor, threshold: float = THRESHOLD) -> float:
    probs = torch.sigmoid(logits).cpu().numpy()
    preds = (probs >= threshold).astype(int)
    trues = labels.cpu().numpy().astype(int)
    return f1_score(trues, preds, average="micro", zero_division=0)


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------

def train():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    log.info(f"Device: {device}")
    if device.type == "cuda":
        log.info(f"GPU: {torch.cuda.get_device_name(0)}")

    # Load data
    dataset, tokenizer = get_dataset()
    train_loader = DataLoader(dataset["train"],      batch_size=BATCH_SIZE, shuffle=True)
    val_loader   = DataLoader(dataset["validation"], batch_size=BATCH_SIZE, shuffle=False)

    # Model
    model = DarkPatternClassifier(fine_tune_bert=True).to(device)
    total_params     = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    log.info(f"Model params: {total_params:,} total | {trainable_params:,} trainable")

    # Optimizer + scheduler
    optimizer = AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=0.01)
    total_steps   = len(train_loader) * EPOCHS
    warmup_steps  = int(total_steps * WARMUP_RATIO)
    scheduler     = get_linear_schedule_with_warmup(optimizer, warmup_steps, total_steps)

    # Training loop
    best_f1     = 0.0
    no_improve  = 0
    history     = []

    log.info(f"Starting training — {EPOCHS} epochs, batch={BATCH_SIZE}, lr={LEARNING_RATE}")
    log.info(f"Classes: {DARK_PATTERN_CLASSES}")

    for epoch in range(1, EPOCHS + 1):
        # — Train —
        model.train()
        train_loss = 0.0
        for batch in train_loader:
            input_ids      = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels         = batch["labels"].to(device)

            optimizer.zero_grad()
            out  = model(input_ids, attention_mask, labels)
            loss = out["loss"]
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            train_loss += loss.item()

        avg_train_loss = train_loss / len(train_loader)

        # — Validate —
        model.eval()
        val_loss   = 0.0
        all_logits = []
        all_labels = []

        with torch.no_grad():
            for batch in val_loader:
                input_ids      = batch["input_ids"].to(device)
                attention_mask = batch["attention_mask"].to(device)
                labels         = batch["labels"].to(device)

                out = model(input_ids, attention_mask, labels)
                val_loss  += out["loss"].item()
                all_logits.append(out["logits"])
                all_labels.append(labels)

        avg_val_loss = val_loss / len(val_loader)
        all_logits   = torch.cat(all_logits)
        all_labels   = torch.cat(all_labels)
        val_f1       = compute_f1(all_logits, all_labels)

        log.info(
            f"Epoch {epoch:02d}/{EPOCHS} | "
            f"train_loss={avg_train_loss:.4f} | "
            f"val_loss={avg_val_loss:.4f} | "
            f"val_f1={val_f1:.4f}"
        )

        history.append({
            "epoch": epoch,
            "train_loss": round(avg_train_loss, 4),
            "val_loss": round(avg_val_loss, 4),
            "val_f1": round(val_f1, 4),
        })

        # — Checkpoint —
        if val_f1 > best_f1:
            best_f1    = val_f1
            no_improve = 0
            torch.save({
                "epoch":       epoch,
                "model_state": model.state_dict(),
                "val_f1":      val_f1,
                "classes":     DARK_PATTERN_CLASSES,
                "threshold":   THRESHOLD,
            }, CHECKPOINT)
            log.info(f"  ✓ New best model saved (F1={val_f1:.4f})")
        else:
            no_improve += 1
            if no_improve >= PATIENCE:
                log.info(f"  Early stopping at epoch {epoch} (no improvement for {PATIENCE} epochs)")
                break

    # Save history
    with open(HISTORY_FILE, "w") as f:
        json.dump({"history": history, "best_f1": best_f1}, f, indent=2)

    log.info(f"\nTraining complete — Best val F1: {best_f1:.4f}")
    log.info(f"Checkpoint: {CHECKPOINT}")
    return best_f1


if __name__ == "__main__":
    train()
