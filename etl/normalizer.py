"""
Text normalizer for Phase 2 ETL.

Steps applied to every text field:
  1. Decode HTML entities  (&amp; → &)
  2. Strip HTML tags       (<b>Sale</b> → Sale)
  3. Remove emojis         🔥 → ''
  4. Collapse whitespace   multiple spaces/tabs/newlines → single space
  5. Lowercase
  6. Strip leading/trailing whitespace

build_nlp_text() concatenates all text fields into one string that BERT
will tokenize in Phase 3.
"""

import re
import html
from bs4 import BeautifulSoup


# Emoji regex — matches all Unicode emoji ranges
_EMOJI_RE = re.compile(
    "["
    "\U0001F600-\U0001F64F"   # emoticons
    "\U0001F300-\U0001F5FF"   # symbols & pictographs
    "\U0001F680-\U0001F6FF"   # transport & map
    "\U0001F1E0-\U0001F1FF"   # flags
    "\U00002700-\U000027BF"   # dingbats
    "\U000024C2-\U0001F251"
    "]+",
    flags=re.UNICODE,
)

_WHITESPACE_RE = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Core cleaner
# ---------------------------------------------------------------------------

def clean_text(text: str | None) -> str | None:
    """Apply the full cleaning pipeline to a single string."""
    if not text:
        return None

    text = html.unescape(text)                         # decode HTML entities
    text = BeautifulSoup(text, "lxml").get_text(" ")   # strip HTML tags
    text = _EMOJI_RE.sub("", text)                     # remove emojis
    text = _WHITESPACE_RE.sub(" ", text)               # collapse whitespace
    text = text.lower().strip()

    return text if text else None


def clean_list(items: list[str] | None) -> list[str]:
    """Clean a list of strings, dropping empty results."""
    if not items:
        return []
    return [c for item in items if (c := clean_text(item))]


# ---------------------------------------------------------------------------
# NLP text builder
# ---------------------------------------------------------------------------

# Field weights — higher = more important for dark pattern detection
# We repeat high-signal fields so they get more attention from BERT
_FIELD_WEIGHTS: dict[str, int] = {
    "title":        1,
    "urgency_text": 3,   # "Only 2 left!" — highest signal
    "countdown":    3,   # countdown timers
    "stock_info":   2,   # "Hurry!" / "Low stock"
    "badges":       2,   # "Deal of the Day" / "Limited offer"
    "highlights":   1,
    "offers":       1,
    "discount_pct": 1,
}


def build_nlp_text(record: dict) -> str:
    """
    Concatenate all cleaned text fields into one string for BERT input.

    High-signal fields (urgency, countdown, stock) are repeated according
    to their weight so the model pays more attention to them.

    Format: [FIELD] value [FIELD] value ...
    Prefix tokens like [URGENCY] help BERT associate content with context.
    """
    parts = []

    field_map = {
        "title":        ("TITLE",   record.get("title")),
        "urgency_text": ("URGENCY", record.get("urgency_text")),
        "countdown":    ("TIMER",   record.get("countdown")),
        "stock_info":   ("STOCK",   record.get("stock_info")),
        "discount_pct": ("DISCOUNT",str(record.get("discount_pct", ""))),
    }

    for key, (tag, value) in field_map.items():
        cleaned = clean_text(str(value)) if value else None
        if cleaned:
            weight = _FIELD_WEIGHTS.get(key, 1)
            segment = f"[{tag}] {cleaned}"
            parts.extend([segment] * weight)

    # List fields
    for badge in clean_list(record.get("badges", [])):
        parts.extend([f"[BADGE] {badge}"] * _FIELD_WEIGHTS["badges"])

    for highlight in clean_list(record.get("highlights", [])):
        parts.append(f"[HIGHLIGHT] {highlight}")

    for offer in clean_list(record.get("offers", [])):
        parts.append(f"[OFFER] {offer}")

    return " ".join(parts)
