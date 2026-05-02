"""
Pydantic v2 schemas for the ETL pipeline.

RawRecord   : what comes in from the raw JSON store (loose types, optional fields)
CleanRecord : what goes out after normalization + labeling (strict, validated)
"""

from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Input schema  (permissive — raw scraper output is messy)
# ---------------------------------------------------------------------------

class RawRecord(BaseModel):
    model_config = {"extra": "allow"}   # accept unknown fields from scraper

    url:              str
    site:             str
    scraped_at:       str
    title:            Optional[str] = None
    price:            Optional[str] = None
    original_price:   Optional[str] = None
    discount_pct:     Optional[str] = None
    rating:           Optional[str] = None
    rating_count:     Optional[str] = None
    highlights:       Optional[list[str]] = []
    badges:           Optional[list[str]] = []
    stock_info:       Optional[str] = None
    urgency_text:     Optional[str] = None
    countdown:        Optional[str] = None
    offers:           Optional[list[str]] = []
    exchange_offer:   Optional[str] = None
    raw_text_blocks:  Optional[list[str]] = []


# ---------------------------------------------------------------------------
# Output schema  (strict — must pass before hitting the DB)
# ---------------------------------------------------------------------------

class CleanRecord(BaseModel):
    url:            str
    site:           str
    scraped_at:     str
    title:          str = Field(min_length=3)

    # Numeric fields — cleaned from strings like "₹1,23,456" → 123456.0
    price:          Optional[float] = None
    original_price: Optional[float] = None
    discount_pct:   Optional[float] = None
    rating:         Optional[float] = None
    rating_count:   Optional[int]   = None

    # Cleaned text fields
    highlights:     list[str] = []
    badges:         list[str] = []
    stock_info:     Optional[str] = None
    urgency_text:   Optional[str] = None
    countdown:      Optional[str] = None
    offers:         list[str] = []

    # NLP input — full normalized text blob fed to BERT
    text_for_nlp:   str = Field(min_length=10)

    # Labels — multi-label (a product can have multiple dark patterns)
    labels:         list[str] = []
    label_source:   str = "weak_supervision"   # or "manual"

    # Quality score 0.0–1.0 assigned by quality.py
    quality_score:  float = Field(ge=0.0, le=1.0, default=0.0)

    @field_validator("price", "original_price", "discount_pct", "rating", mode="before")
    @classmethod
    def parse_float(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, (int, float)):
            return float(v)
        # Strip currency symbols, commas, percent signs, spaces
        cleaned = str(v).replace("₹", "").replace(",", "").replace("%", "").strip()
        # Take first token if multiple numbers present (e.g. "4.3 out of 5")
        token = cleaned.split()[0] if cleaned.split() else ""
        try:
            return float(token)
        except ValueError:
            return None

    @field_validator("rating_count", mode="before")
    @classmethod
    def parse_int(cls, v):
        if v is None or v == "":
            return None
        cleaned = str(v).replace(",", "").replace("ratings", "").replace("reviews", "").strip()
        token = cleaned.split()[0] if cleaned.split() else ""
        try:
            return int(token)
        except ValueError:
            return None

    @model_validator(mode="after")
    def discount_sanity(self):
        """Flag impossible discount values — likely scraping artifact."""
        if self.discount_pct is not None and not (0 < self.discount_pct <= 95):
            self.discount_pct = None
        return self
