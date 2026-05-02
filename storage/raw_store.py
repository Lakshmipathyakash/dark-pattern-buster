"""
Raw data store — Phase 1 output layer.

Each scraped product is saved as an individual JSON file.
Naming: {site}_{timestamp}_{url_hash}.json

Why individual files (not one big JSON)?
  - Crash-safe: a failed run doesn't corrupt previous saves
  - Easy to inspect: `cat data/raw/flipkart_*.json | jq .title`
  - Phase 2 ETL can stream-process without loading everything into RAM
"""

import json
import hashlib
import logging
from datetime import datetime
from pathlib import Path

from config.settings import RAW_DIR

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------

def save_raw(data: dict) -> str:
    """
    Persist one product record.
    Returns the saved filepath as a string.
    Skips silently if the URL was already scraped (hash-based dedup).
    """
    url      = data.get("url", "")
    url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
    site     = data.get("site", "unknown")

    # Check for duplicate
    existing = list(RAW_DIR.glob(f"{site}_*_{url_hash}.json"))
    if existing:
        log.debug(f"Duplicate skipped: {url_hash}")
        return str(existing[0])

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename  = f"{site}_{timestamp}_{url_hash}.json"
    filepath  = RAW_DIR / filename

    record = {
        "schema_version": "1.0",
        "scraped_at":     datetime.now().isoformat(),
        **data,
    }

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    return str(filepath)


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

def load_all_raw(site: str | None = None) -> list[dict]:
    """Load all saved records. Optionally filter by site name."""
    pattern = f"{site}_*.json" if site else "*.json"
    records = []

    for filepath in sorted(RAW_DIR.glob(pattern)):
        try:
            with open(filepath, encoding="utf-8") as f:
                records.append(json.load(f))
        except json.JSONDecodeError:
            log.warning(f"Corrupt file skipped: {filepath.name}")

    return records


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

def get_raw_stats() -> dict:
    """Return a summary of what's currently in the raw store."""
    files   = list(RAW_DIR.glob("*.json"))
    by_site: dict[str, int] = {}

    for f in files:
        site = f.stem.split("_")[0]
        by_site[site] = by_site.get(site, 0) + 1

    return {
        "total_records": len(files),
        "by_site":       by_site,
        "raw_dir":       str(RAW_DIR.resolve()),
    }
