"""
Weak supervision labeler.

Uses keyword rules to assign dark pattern labels to product records.
This is NOT the final model — it's the training signal for BERT.

Each class has:
  - keywords: trigger on any match
  - regex patterns: for numeric/structural matches (e.g. "X left in stock")

Multi-label: a single record can have multiple patterns.
Confidence: 0.0–1.0 score per class (used for quality filtering in Phase 3).
"""

import re
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Rule definitions — one per dark pattern class
# ---------------------------------------------------------------------------

@dataclass
class PatternRule:
    name:     str
    keywords: list[str] = field(default_factory=list)
    patterns: list[str] = field(default_factory=list)   # regex strings


RULES: list[PatternRule] = [

    PatternRule(
        name="urgency",
        keywords=[
            "limited time", "today only", "ends today", "sale ends",
            "offer ends", "hurry", "act now", "last chance", "time running out",
            "deal ends", "expiring soon", "flash sale", "lightning deal",
            "only today", "ends at midnight", "offer valid till",
        ],
        patterns=[
            r"\d+\s*(hr|hour|min|minute|sec|second)s?\s*(left|remaining|only)",
            r"(ends?|expires?)\s+in\s+\d+",
            r"sale\s+ends\s+in",
        ],
    ),

    PatternRule(
        name="scarcity",
        keywords=[
            "only", "left in stock", "remaining", "almost gone", "selling fast",
            "limited stock", "low stock", "few left", "last piece",
            "only a few", "nearly sold out", "high demand",
            "limited availability", "last item", "just", "pieces left",
        ],
        patterns=[
            r"only\s+\d+\s*(left|remaining|in stock|pieces?)",
            r"\d+\s*(left|remaining)\s*in\s+stock",
            r"(just|only)\s+\d+\s*(item|unit|piece|stock)",
        ],
    ),

    PatternRule(
        name="hidden_costs",
        keywords=[
            "additional charge", "convenience fee", "handling fee",
            "packaging charge", "delivery charge", "gst extra",
            "tax not included", "exclusive of tax", "+gst",
            "platform fee", "service fee", "processing fee",
            "installation charge", "shipping not included",
        ],
        patterns=[
            r"\+\s*\d+%?\s*(gst|tax|fee)",
            r"(extra|additional)\s+(charge|fee|cost)\s+of\s+₹?\d+",
        ],
    ),

    PatternRule(
        name="confirm_shaming",
        keywords=[
            "no thanks", "i don't want", "no, i prefer", "i'll pay full price",
            "i don't want to save", "skip the deal", "i hate saving",
            "no, i want to miss", "decline offer", "no discount for me",
            "i don't want protection", "i'll take the risk",
        ],
        patterns=[],
    ),

    PatternRule(
        name="trick_question",
        keywords=[
            "pre-selected", "pre selected", "already checked", "by default",
            "uncheck to opt out", "opted in", "auto-enrolled", "auto enrolled",
            "default selected", "automatically added", "added to cart",
            "protection plan added", "warranty added",
        ],
        patterns=[
            r"(un)?check\s*(the\s*)?box\s*to\s*(opt|receive|subscribe)",
            r"(automatically|auto)\s*(added|enrolled|selected)",
        ],
    ),

    PatternRule(
        name="misdirection",
        keywords=[
            "most popular", "recommended", "best value", "editor's choice",
            "sponsored", "ad", "promoted", "featured", "our pick",
            "customers also viewed", "don't miss", "similar products",
            "frequently bought", "people also buy",
        ],
        patterns=[
            r"(sponsored|ad)\b",
            r"(most\s+popular|best\s+value|top\s+pick)",
        ],
    ),

    PatternRule(
        name="social_proof_manipulation",
        keywords=[
            "bestseller", "best seller", "top rated", "trending",
            "people are viewing", "others are viewing", "in demand",
            "highly rated", "customers love", "most wished for",
            "verified purchase", "certified", "award winning",
            "people bought this", "sold", "orders in past",
        ],
        patterns=[
            r"\d+\+?\s*(people|customers|buyers)\s+(are\s+)?(viewing|watching|bought)",
            r"\d+\s*(orders?|sold)\s+in\s+(last|past)\s+\d+",
            r"(4\.[5-9]|5\.0)\s*(out\s+of\s+5|stars?)\s+from\s+\d{3,}",
        ],
    ),
]

# Pre-compile all regexes for performance
_COMPILED: list[tuple[PatternRule, list[re.Pattern]]] = [
    (rule, [re.compile(p, re.IGNORECASE) for p in rule.patterns])
    for rule in RULES
]


# ---------------------------------------------------------------------------
# Labeling logic
# ---------------------------------------------------------------------------

def label_record(text: str) -> tuple[list[str], dict[str, float]]:
    """
    Given a normalized text string, return:
      - labels: list of matched dark pattern class names
      - confidences: dict of class → score (0.0–1.0)

    Scoring:
      Each keyword match adds 0.3 (capped at 0.9)
      Each regex match adds 0.5 (capped at 0.9)
      Final score = min(keyword_score + regex_score, 0.95)
    """
    text_lower = text.lower()
    labels      = []
    confidences = {}

    for rule, compiled_patterns in _COMPILED:
        kw_score  = 0.0
        reg_score = 0.0

        # Keyword matching
        for kw in rule.keywords:
            if kw in text_lower:
                kw_score = min(kw_score + 0.3, 0.9)

        # Regex matching
        for pattern in compiled_patterns:
            if pattern.search(text_lower):
                reg_score = min(reg_score + 0.5, 0.9)

        total = min(kw_score + reg_score, 0.95)

        if total > 0.0:
            confidences[rule.name] = round(total, 2)

        # Label if confidence crosses threshold
        if total >= 0.3:
            labels.append(rule.name)

    return labels, confidences


def label_from_record(record: dict) -> tuple[list[str], dict[str, float]]:
    """
    Label from a full record dict.
    Combines text_for_nlp + urgency fields for maximum signal.
    """
    # Build combined text from all text fields in the record
    parts = [
        record.get("text_for_nlp", ""),
        record.get("urgency_text", "") or "",
        record.get("stock_info", "") or "",
        record.get("countdown", "") or "",
        " ".join(record.get("badges", [])),
        " ".join(record.get("offers", [])),
    ]
    combined = " ".join(p for p in parts if p)
    return label_record(combined)
