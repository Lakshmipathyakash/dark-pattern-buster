"""
PostgreSQL storage layer for Phase 2.

Table: clean_records
  - One row per validated, labeled product record
  - Labels stored as a Postgres ARRAY (TEXT[])
  - Confidences stored as JSONB for flexible querying

Setup: run `python -m storage.db` to create the table.
"""

import json
import logging
import os
import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------

def get_conn():
    """
    Returns a psycopg2 connection.
    Reads from environment variables with sane local defaults.

    Set these in your shell or a .env file:
      DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
    """
    return psycopg2.connect(
        host=os.getenv("DB_HOST",     "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME",   "dark_patterns"),
        user=os.getenv("DB_USER",     "postgres"),
        password=os.getenv("DB_PASSWORD", "postgres"),
    )


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS clean_records (
    id              SERIAL PRIMARY KEY,
    url             TEXT UNIQUE NOT NULL,
    site            TEXT NOT NULL,
    scraped_at      TEXT,
    title           TEXT,
    price           NUMERIC,
    original_price  NUMERIC,
    discount_pct    NUMERIC,
    rating          NUMERIC,
    rating_count    INTEGER,
    highlights      TEXT[],
    badges          TEXT[],
    stock_info      TEXT,
    urgency_text    TEXT,
    countdown       TEXT,
    offers          TEXT[],
    text_for_nlp    TEXT,
    labels          TEXT[],
    label_source    TEXT DEFAULT 'weak_supervision',
    confidences     JSONB,
    quality_score   NUMERIC,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_site   ON clean_records(site);
CREATE INDEX IF NOT EXISTS idx_labels ON clean_records USING GIN(labels);
"""


def init_db():
    """Create the table and indexes if they don't exist."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(CREATE_TABLE_SQL)
        conn.commit()
        log.info("Database initialized — table 'clean_records' ready.")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------

def insert_record(record: dict, confidences: dict = None) -> bool:
    """
    Insert one clean record.
    Returns True on success, False on duplicate (URL conflict).
    """
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO clean_records (
                    url, site, scraped_at, title, price, original_price,
                    discount_pct, rating, rating_count, highlights, badges,
                    stock_info, urgency_text, countdown, offers,
                    text_for_nlp, labels, label_source, confidences, quality_score
                ) VALUES (
                    %(url)s, %(site)s, %(scraped_at)s, %(title)s, %(price)s,
                    %(original_price)s, %(discount_pct)s, %(rating)s, %(rating_count)s,
                    %(highlights)s, %(badges)s, %(stock_info)s, %(urgency_text)s,
                    %(countdown)s, %(offers)s, %(text_for_nlp)s, %(labels)s,
                    %(label_source)s, %(confidences)s, %(quality_score)s
                )
                ON CONFLICT (url) DO NOTHING;
            """, {
                **record,
                "highlights":   record.get("highlights") or [],
                "badges":       record.get("badges") or [],
                "offers":       record.get("offers") or [],
                "labels":       record.get("labels") or [],
                "confidences":  json.dumps(confidences or {}),
            })
        conn.commit()
        return cur.rowcount > 0
    except Exception as e:
        log.error(f"DB insert error: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

def fetch_all(site: str = None, min_quality: float = 0.0) -> list[dict]:
    """Fetch clean records. Optionally filter by site and quality score."""
    conn = get_conn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            query = "SELECT * FROM clean_records WHERE quality_score >= %s"
            params = [min_quality]
            if site:
                query += " AND site = %s"
                params.append(site)
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def get_db_stats() -> dict:
    """Return a summary of what's in the database."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM clean_records")
            total = cur.fetchone()[0]

            cur.execute("SELECT site, COUNT(*) FROM clean_records GROUP BY site")
            by_site = dict(cur.fetchall())

            cur.execute("SELECT AVG(quality_score) FROM clean_records")
            avg_q = cur.fetchone()[0]

        return {
            "total_records": total,
            "by_site":       by_site,
            "avg_quality":   round(float(avg_q), 3) if avg_q else 0.0,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# CLI: python -m storage.db
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
    print(get_db_stats())
