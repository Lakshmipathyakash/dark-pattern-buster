"""
Quality scorer — assigns a 0.0–1.0 score to each CleanRecord.

Score breakdown (total 100 points → normalized to 1.0):
  Title present and meaningful      : 20 pts
  Price extracted successfully      : 15 pts
  NLP text length (>50 chars)       : 20 pts
  At least one label assigned       : 20 pts
  Rating + review count present     : 10 pts
  Highlights or badges present      : 10 pts
  No suspicious values (sanity)     :  5 pts

Records scoring below MIN_QUALITY_THRESHOLD are rejected from the dataset.
"""

MIN_QUALITY_THRESHOLD = 0.55   # tune this as data grows


def score_record(record: dict) -> float:
    """
    Compute quality score for a record dict.
    Works on both raw dicts and CleanRecord.model_dump() output.
    """
    score = 0.0

    # Title (20 pts)
    title = record.get("title") or ""
    if len(title) > 5:
        score += 20
    elif len(title) > 0:
        score += 10

    # Price (15 pts)
    if record.get("price") is not None:
        score += 15

    # NLP text length (20 pts)
    nlp_text = record.get("text_for_nlp") or ""
    if len(nlp_text) > 200:
        score += 20
    elif len(nlp_text) > 50:
        score += 12

    # Labels (20 pts)
    labels = record.get("labels") or []
    if len(labels) >= 2:
        score += 20   # multiple patterns detected = richer sample
    elif len(labels) == 1:
        score += 15
    # No labels = 0 pts (still usable as negative example, but lower quality)

    # Rating + review count (10 pts)
    if record.get("rating") is not None:
        score += 5
    if record.get("rating_count") is not None:
        score += 5

    # Highlights or badges (10 pts)
    has_highlights = bool(record.get("highlights"))
    has_badges     = bool(record.get("badges"))
    if has_highlights or has_badges:
        score += 10

    # Sanity checks (5 pts)
    import re as _re
    sane = True
    raw_disc = record.get("discount_pct")
    if raw_disc is not None:
        try:
            m = _re.search(r"[\d.]+", str(raw_disc))
            disc_val = float(m.group()) if m else 0
            if not (0 < disc_val <= 95):
                sane = False
        except (AttributeError, ValueError):
            sane = False
    if sane:
        score += 5

    return round(score / 100.0, 3)


def is_quality_record(record: dict) -> bool:
    """Return True if the record meets the minimum quality threshold."""
    return score_record(record) >= MIN_QUALITY_THRESHOLD


def get_quality_report(records: list[dict]) -> dict:
    """Summarize quality distribution across all records."""
    if not records:
        return {"total": 0}

    scores   = [score_record(r) for r in records]
    passed   = [s for s in scores if s >= MIN_QUALITY_THRESHOLD]
    failed   = [s for s in scores if s < MIN_QUALITY_THRESHOLD]

    label_counts: dict[str, int] = {}
    for r in records:
        for lbl in r.get("labels", []):
            label_counts[lbl] = label_counts.get(lbl, 0) + 1

    return {
        "total":          len(records),
        "passed":         len(passed),
        "failed":         len(failed),
        "pass_rate_pct":  round(len(passed) / len(records) * 100, 1),
        "avg_score":      round(sum(scores) / len(scores), 3),
        "min_score":      round(min(scores), 3),
        "max_score":      round(max(scores), 3),
        "label_dist":     dict(sorted(label_counts.items(), key=lambda x: -x[1])),
        "threshold":      MIN_QUALITY_THRESHOLD,
    }
