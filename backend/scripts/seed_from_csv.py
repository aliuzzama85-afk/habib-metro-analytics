"""
seed_from_csv.py — Load real Habib Metro footfall data from CSV into PostgreSQL.

Usage (host, Docker port exposed):
    python backend/scripts/seed_from_csv.py

Usage (inside backend container):
    python scripts/seed_from_csv.py

Reads SYNC_DATABASE_URL from .env or environment.
Wipes existing footfall_records and transactions before inserting.
Branches and users are kept (matched by branch_code, not re-inserted).
Transactions loaded in 500 000-row chunks to avoid OOM.
"""

import os
import sys
import logging
import uuid
from pathlib import Path
from datetime import datetime

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("seed_from_csv")

# ── Paths ─────────────────────────────────────────────────────────────────────
# Works both on host (./data/) and in the container (/data via volume mount)
_SCRIPT_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _SCRIPT_DIR.parent.parent          # habib-metro-analytics/
DATA_DIR = Path(os.getenv("DATA_DIR", str(_PROJECT_ROOT / "data")))

BRANCHES_CSV    = DATA_DIR / "habibmetro_branches_meta.csv"
FOOTFALL_CSV    = DATA_DIR / "habibmetro_footfall.csv"
TRANSACTIONS_CSV = DATA_DIR / "habibmetro_transactions.csv"

FOOTFALL_CHUNK  = 100_000
TX_CHUNK        = 500_000


# ── DB connection ─────────────────────────────────────────────────────────────
def get_conn() -> psycopg2.extensions.connection:
    load_dotenv(_PROJECT_ROOT / ".env")
    url = os.getenv(
        "SYNC_DATABASE_URL",
        "postgresql://habib_admin:HabibMetro2025!@localhost:5432/habib_metro_db",
    )
    log.info(f"Connecting to {url.split('@')[-1]}")
    return psycopg2.connect(url)


# ── Branch ID mapping ─────────────────────────────────────────────────────────
def build_id_map(cur, branches_csv: Path) -> dict:
    """Return {csv_branch_id: db_branch_id} via branch_code as the join key."""
    branches_df = pd.read_csv(branches_csv)
    csv_id_to_code = dict(zip(branches_df["branch_id"].astype(str),
                               branches_df["branch_code"].astype(str)))

    cur.execute("SELECT id::text, code FROM branches")
    db_code_to_id = {row[1]: row[0] for row in cur.fetchall()}

    missing = [code for code in csv_id_to_code.values() if code not in db_code_to_id]
    if missing:
        log.warning(f"{len(missing)} branch codes in CSV not found in DB: {missing[:5]}")

    id_map = {
        csv_id: db_code_to_id[code]
        for csv_id, code in csv_id_to_code.items()
        if code in db_code_to_id
    }
    log.info(f"Branch ID map: {len(id_map)}/100 branches matched")
    return id_map


# ── Wipe existing data ────────────────────────────────────────────────────────
def wipe_existing(cur) -> None:
    log.info("Wiping existing footfall_records and transactions …")
    cur.execute("DELETE FROM forecast_results")
    cur.execute("DELETE FROM footfall_records")
    cur.execute("DELETE FROM transactions")
    log.info("  Done.")


# ── Footfall records ──────────────────────────────────────────────────────────
def seed_footfall(cur, id_map: dict) -> int:
    log.info(f"Loading footfall from {FOOTFALL_CSV} …")
    total_inserted = 0
    chunk_num = 0

    for chunk in pd.read_csv(FOOTFALL_CSV, chunksize=FOOTFALL_CHUNK):
        chunk_num += 1
        # Map branch_id
        chunk["db_branch_id"] = chunk["branch_id"].astype(str).map(id_map)
        chunk = chunk.dropna(subset=["db_branch_id"])
        if chunk.empty:
            continue

        # Parse booleans
        chunk["is_holiday"] = chunk["is_holiday"].astype(str).str.lower() == "true"

        rows = [
            (
                str(uuid.uuid4()),
                row["db_branch_id"],
                row["timestamp"],            # string — psycopg2 handles ISO 8601
                int(row["visitor_count"]),
                int(row["hour_of_day"]),
                int(row["day_of_week"]),
                bool(row["is_holiday"]),
                float(row["wait_time_minutes"]) if pd.notna(row["wait_time_minutes"]) else None,
                float(row["service_time_minutes"]) if pd.notna(row["service_time_minutes"]) else None,
            )
            for _, row in chunk.iterrows()
        ]

        execute_values(
            cur,
            """
            INSERT INTO footfall_records
                (id, branch_id, timestamp, visitor_count, hour_of_day,
                 day_of_week, is_holiday, wait_time_minutes, service_time_minutes)
            VALUES %s
            ON CONFLICT DO NOTHING
            """,
            rows,
            page_size=5_000,
        )
        total_inserted += len(rows)
        log.info(f"  Footfall chunk {chunk_num}: {len(rows):,} rows  (total so far: {total_inserted:,})")

    return total_inserted


# ── Transactions ──────────────────────────────────────────────────────────────
def seed_transactions(cur, id_map: dict) -> int:
    log.info(f"Loading transactions from {TRANSACTIONS_CSV} …")
    total_inserted = 0
    chunk_num = 0

    for chunk in pd.read_csv(TRANSACTIONS_CSV, chunksize=TX_CHUNK):
        chunk_num += 1
        chunk["db_branch_id"] = chunk["branch_id"].astype(str).map(id_map)
        chunk = chunk.dropna(subset=["db_branch_id"])
        if chunk.empty:
            continue

        rows = [
            (
                str(uuid.uuid4()),
                row["db_branch_id"],
                str(row["transaction_type"]),
                float(row["amount"]) if pd.notna(row.get("amount")) else None,
                int(row["duration_minutes"]) if pd.notna(row.get("duration_minutes")) else 5,
                row["timestamp"],
                None,   # teller_id — not in CSV
            )
            for _, row in chunk.iterrows()
        ]

        execute_values(
            cur,
            """
            INSERT INTO transactions
                (id, branch_id, transaction_type, amount, duration_minutes, timestamp, teller_id)
            VALUES %s
            ON CONFLICT DO NOTHING
            """,
            rows,
            page_size=5_000,
        )
        total_inserted += len(rows)
        log.info(f"  Transaction chunk {chunk_num}: {len(rows):,} rows  (total so far: {total_inserted:,})")

    return total_inserted


# ── Row-count verification ────────────────────────────────────────────────────
def verify(cur) -> None:
    cur.execute("SELECT COUNT(*) FROM footfall_records")
    ff = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM transactions")
    tx = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM branches")
    br = cur.fetchone()[0]
    log.info("── Verification ──────────────────────────────")
    log.info(f"  branches:        {br:>12,}")
    log.info(f"  footfall_records:{ff:>12,}  (expected ~958,976)")
    log.info(f"  transactions:    {tx:>12,}  (expected ~12,984,794)")
    log.info("──────────────────────────────────────────────")


# ── Entry point ───────────────────────────────────────────────────────────────
def main() -> None:
    for path in (BRANCHES_CSV, FOOTFALL_CSV, TRANSACTIONS_CSV):
        if not path.exists():
            log.error(f"CSV not found: {path}")
            sys.exit(1)

    conn = get_conn()
    conn.autocommit = False
    cur = conn.cursor()

    try:
        id_map = build_id_map(cur, BRANCHES_CSV)
        if len(id_map) < 90:
            log.error("Too few branch matches — make sure branches are seeded first.")
            sys.exit(1)

        wipe_existing(cur)
        conn.commit()

        ff_count = seed_footfall(cur, id_map)
        conn.commit()
        log.info(f"Footfall seeding complete: {ff_count:,} rows inserted.")

        tx_count = seed_transactions(cur, id_map)
        conn.commit()
        log.info(f"Transaction seeding complete: {tx_count:,} rows inserted.")

        verify(cur)

    except Exception:
        conn.rollback()
        log.exception("Seeding failed — transaction rolled back.")
        sys.exit(1)
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
