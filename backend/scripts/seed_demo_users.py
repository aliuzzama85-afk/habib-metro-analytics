"""
seed_demo_users.py — Create the four demo accounts required for the dashboard.

Usage (inside the backend container):
    python scripts/seed_demo_users.py

Usage (on host, with Docker port 5432 exposed):
    python backend/scripts/seed_demo_users.py

Idempotent: existing users are updated in-place; branches already in the DB
are looked up by code and assigned correctly.
"""

import os
import sys
import uuid
import logging
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from passlib.context import CryptContext

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("seed_demo_users")

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_PROJECT_ROOT / ".env")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


def get_conn():
    url = os.getenv(
        "SYNC_DATABASE_URL",
        "postgresql://habib_admin:HabibMetro2025!@localhost:5432/habib_metro_db",
    )
    log.info(f"Connecting to {url.split('@')[-1]}")
    return psycopg2.connect(url)


DEMO_USERS = [
    {
        "email":      "admin@habibmetro.com",
        "password":   "Admin2025!",
        "full_name":  "System Administrator",
        "role":       "ADMIN",
        "branch_code": None,
        "region":     None,
    },
    {
        "email":      "executive1@habibmetro.com",
        "password":   "Exec2025!",
        "full_name":  "Ahmed Raza",
        "role":       "EXECUTIVE",
        "branch_code": None,
        "region":     None,
    },
    {
        "email":      "rm.south@habibmetro.com",
        "password":   "Regional2025!",
        "full_name":  "Fatima Malik",
        "role":       "REGIONAL_SUPERVISOR",
        "branch_code": None,
        "region":     "South",
    },
    {
        "email":      "bm.khi@habibmetro.com",
        "password":   "Manager2025!",
        "full_name":  "Hassan Khan",
        "role":       "BRANCH_MANAGER",
        "branch_code": "KHI-001",
        "region":     None,
    },
]


def resolve_branch_id(cur, code: str | None):
    if not code:
        return None
    cur.execute("SELECT id FROM branches WHERE code = %s", (code,))
    row = cur.fetchone()
    if not row:
        log.warning(f"Branch code {code!r} not found in DB — branch_id will be NULL")
        return None
    return row[0]


def upsert_user(cur, user: dict, branch_id):
    hashed = pwd_context.hash(user["password"])

    cur.execute("SELECT id FROM users WHERE email = %s", (user["email"],))
    existing = cur.fetchone()

    if existing:
        cur.execute(
            """
            UPDATE users
               SET full_name       = %s,
                   hashed_password = %s,
                   role            = %s,
                   branch_id       = %s,
                   region          = %s,
                   is_active       = TRUE
             WHERE email = %s
            """,
            (
                user["full_name"],
                hashed,
                user["role"],
                branch_id,
                user["region"],
                user["email"],
            ),
        )
        log.info(f"  UPDATED  {user['role']:<22} {user['email']}")
    else:
        cur.execute(
            """
            INSERT INTO users
                (id, email, full_name, hashed_password, role, branch_id, region, is_active, mfa_enabled)
            VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE, FALSE)
            """,
            (
                str(uuid.uuid4()),
                user["email"],
                user["full_name"],
                hashed,
                user["role"],
                branch_id,
                user["region"],
            ),
        )
        log.info(f"  CREATED  {user['role']:<22} {user['email']}")


def main():
    conn = get_conn()
    try:
        cur = conn.cursor()
        log.info("Seeding demo users …")
        for user in DEMO_USERS:
            branch_id = resolve_branch_id(cur, user["branch_code"])
            upsert_user(cur, user, branch_id)
        conn.commit()
        log.info("Done — all demo users are operational.")
        log.info("")
        log.info("  admin@habibmetro.com          /  Admin2025!")
        log.info("  executive1@habibmetro.com     /  Exec2025!")
        log.info("  rm.south@habibmetro.com       /  Regional2025!")
        log.info("  bm.khi@habibmetro.com         /  Manager2025!")
    except Exception as exc:
        conn.rollback()
        log.error(f"Seed failed: {exc}", exc_info=True)
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
