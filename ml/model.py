"""
Phase 3 — Model definition.

Architecture:
  BertModel (frozen or fine-tuned) →
  Dropout →
  Linear(768, NUM_LABELS) →
  Sigmoid (applied at inference time)

Loss: BCEWithLogitsLoss (numerically stable, handles multi-label)
"""

import torch
import torch.nn as nn
from transformers import BertModel, BertConfig

from config.settings import DARK_PATTERN_CLASSES

NUM_LABELS = len(DARK_PATTERN_CLASSES)


class DarkPatternClassifier(nn.Module):
    """
    BERT encoder + multi-label classification head.

    fine_tune_bert=True  → all BERT layers updated (best accuracy, slower)
    fine_tune_bert=False → only classifier head trained (faster, weaker)
    """

    def __init__(self, model_name: str = "bert-base-uncased", fine_tune_bert: bool = True):
        super().__init__()
        self.bert       = BertModel.from_pretrained(model_name)
        self.dropout    = nn.Dropout(p=0.3)
        self.classifier = nn.Linear(self.bert.config.hidden_size, NUM_LABELS)

        if not fine_tune_bert:
            for param in self.bert.parameters():
                param.requires_grad = False

    def forward(self, input_ids, attention_mask, labels=None):
        outputs = self.bert(input_ids=input_ids, attention_mask=attention_mask)

        # Use [CLS] token representation
        cls_output = outputs.last_hidden_state[:, 0, :]   # (batch, 768)
        cls_output = self.dropout(cls_output)
        logits     = self.classifier(cls_output)            # (batch, NUM_LABELS)

        loss = None
        if labels is not None:
            loss_fn = nn.BCEWithLogitsLoss()
            loss    = loss_fn(logits, labels.float())

        return {"loss": loss, "logits": logits}

    def predict(self, input_ids, attention_mask, threshold: float = 0.5):
        """Run inference — returns binary predictions."""
        self.eval()
        with torch.no_grad():
            out   = self.forward(input_ids, attention_mask)
            probs = torch.sigmoid(out["logits"])
            preds = (probs >= threshold).int()
        return preds, probs
