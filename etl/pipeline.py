"""
Phase 2 ETL Pipeline — orchestrator.

Flow:
  Raw JSON files → RawRecord (validate) → normalize → label
  → quality score → CleanRecord → PostgreSQL + Parquet

Run:
  python -m etl.pipeline              # process all raw files
  python -m etl.pipeline --dry-run    # validate only, don't write to DB
  python -m etl.pipeline --report     # print quality report and exit
"""

import json
import logging
import argparse
from pathlib import Path
from pydantic import ValidationError

from etl.schemas   import RawRecord, CleanRecord
from etl.normalizer import clean_text, clean_list, build_nlp_text
from etl.labeler   import label_from_record
from etl.quality   import score_record, is_quality_record, get_quality_report
from storage.raw_store import load_all_raw
from config.settings   import PROCESSED_DIR

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Single record transform
# ---------------------------------------------------------------------------

def transform_record(raw: dict) -> tuple[dict | None, str]:
    """
    Full ETL transform for one raw record.

    Returns (clean_dict, status) where status is one of:
      "ok"              — passed all checks
      "validation_fail" — Pydantic rejected it
      "quality_fail"    — below quality threshold
    """
    # Step 1: validate raw schema
    try:
        raw_rec = RawRecord.model_validate(raw)
    except ValidationError as e:
        log.debug(f"Raw validation failed: {e}")
        return None, "validation_fail"

    raw_dict = raw_rec.model_dump()

    # Step 2: normalize all text fields
    cleaned = {
        "url":            raw_dict["url"],
        "site":           raw_dict["site"],
        "scraped_at":     raw_dict["scraped_at"],
        "title":          clean_text(raw_dict.get("title")) or "",
        "price":          raw_dict.get("price"),
        "original_price": raw_dict.get("original_price"),
        "discount_pct":   raw_dict.get("discount_pct"),
        "rating":         raw_dict.get("rating"),
        "rating_count":   raw_dict.get("rating_count"),
        "highlights":     clean_list(raw_dict.get("highlights")),
        "badges":         clean_list(raw_dict.get("badges")),
        "stock_info":     clean_text(raw_dict.get("stock_info")),
        "urgency_text":   clean_text(raw_dict.get("urgency_text")),
        "countdown":      clean_text(raw_dict.get("countdown")),
        "offers":         clean_list(raw_dict.get("offers")),
    }

    # Step 3: build NLP text blob
    cleaned["text_for_nlp"] = build_nlp_text({**cleaned, **raw_dict})

    # Step 4: label
    labels, confidences = label_from_record({**cleaned, **raw_dict})
    cleaned["labels"]       = labels
    cleaned["confidences"]  = confidences
    cleaned["label_source"] = "weak_supervision"

    # Step 5: quality score
    cleaned["quality_score"] = score_record(cleaned)

    # Step 6: validate clean schema
    try:
        clean_rec = CleanRecord.model_validate(cleaned)
    except ValidationError as e:
        log.debug(f"Clean validation failed: {e}")
        return None, "validation_fail"

    # Step 7: quality gate
    if not is_quality_record(cleaned):
        log.debug(f"Quality fail (score={cleaned['quality_score']}): {cleaned['title'][:50]}")
        return None, "quality_fail"

    return clean_rec.model_dump(), confidences, "ok"


# ---------------------------------------------------------------------------
# Parquet export
# ---------------------------------------------------------------------------

def export_parquet(records: list[dict]):
    """Save the clean dataset as Parquet for Phase 3 BERT training."""
    try:
        import pandas as pd
        df = pd.DataFrame(records)
        # Convert list columns to strings for Parquet compatibility
        for col in ["highlights", "badges", "offers", "labels"]:
            if col in df.columns:
                df[col] = df[col].apply(lambda x: "|".join(x) if x else "")
        path = PROCESSED_DIR / "clean_dataset.parquet"
        df.to_parquet(path, index=False)
        log.info(f"Parquet saved → {path} ({len(df)} rows)")
        return str(path)
    except Exception as e:
        log.error(f"Parquet export failed: {e}")
        return None


# ---------------------------------------------------------------------------
# Main pipeline runner
# ---------------------------------------------------------------------------

def run_etl(dry_run: bool = False) -> dict:
    """
    Load all raw records, transform them, and write to DB + Parquet.
    dry_run=True skips DB writes (useful for testing).
    """
    raw_records = load_all_raw()
    log.info(f"Loaded {len(raw_records)} raw records")

    stats = {"total": len(raw_records), "ok": 0, "validation_fail": 0, "quality_fail": 0}
    clean_records = []

    for raw in raw_records:
        result = transform_record(raw)

        if result[-1] == "ok":
            clean_dict, confidences, _ = result
            stats["ok"] += 1
            clean_records.append(clean_dict)

            if not dry_run:
                try:
                    from storage.db import insert_record
                    insert_record(clean_dict, confidences)
                except Exception as e:
                    log.warning(f"DB insert skipped (is PostgreSQL running?): {e}")
        else:
            stats[result[-1]] += 1

    log.info(f"ETL complete: {stats}")

    if clean_records:
        export_parquet(clean_records)

    report = get_quality_report(clean_records)
    return {"stats": stats, "quality_report": report}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="Dark Pattern Buster — Phase 2 ETL")
    parser.add_argument("--dry-run", action="store_true", help="Skip DB writes")
    parser.add_argument("--report",  action="store_true", help="Print quality report only")
    args = parser.parse_args()

    if args.report:
        from storage.raw_store import load_all_raw
        from etl.quality import get_quality_report
        import json
        records = load_all_raw()
        print(json.dumps(get_quality_report(records), indent=2))
    else:
        import json
        result = run_etl(dry_run=args.dry_run)
        print(json.dumps(result, indent=2))
