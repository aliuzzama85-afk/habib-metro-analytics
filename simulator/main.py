"""
Habib Metro Analytics — Data Simulator v2
25 branches · 14 users · 180 days historical data · 30-second live ticks
"""

import os
import time
import json
import random
import logging
import uuid
import calendar
from datetime import datetime, date, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np
import redis
from dotenv import load_dotenv
from passlib.context import CryptContext
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import (
    create_engine, text, MetaData, Table, Column,
    String, Boolean, Float, Integer, Date, DateTime,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import sessionmaker, Session

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger("simulator")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SYNC_DB_URL = os.getenv(
    "SYNC_DATABASE_URL",
    "postgresql://habib_admin:HabibMetro2025!@db:5432/habib_metro_db",
)
if SYNC_DB_URL.startswith("postgresql+asyncpg://"):
    SYNC_DB_URL = SYNC_DB_URL.replace("postgresql+asyncpg://", "postgresql://", 1)

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")
SIM_INTERVAL = int(os.getenv("SIMULATION_INTERVAL_SECONDS", "30"))
HISTORY_DAYS = 180

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)

# ---------------------------------------------------------------------------
# SQLAlchemy Table objects — exact columns from migration 001_initial_schema.py
# ---------------------------------------------------------------------------
metadata = MetaData()

branches_table = Table(
    "branches", metadata,
    Column("id", String),
    Column("name", String),
    Column("code", String),
    Column("city", String),
    Column("region", String),
    Column("address", String),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("is_active", Boolean),
)

users_table = Table(
    "users", metadata,
    Column("id", String),
    Column("email", String),
    Column("full_name", String),
    Column("hashed_password", String),
    Column("role", String),
    Column("branch_id", String),
    Column("region", String),
    Column("is_active", Boolean),
    Column("mfa_secret", String),
    Column("mfa_enabled", Boolean),
)

# ---------------------------------------------------------------------------
# Branch data — 25 branches across 25 cities / 5 regions (5 branches per region)
# btype: main | standard | suburban | rural
# ---------------------------------------------------------------------------
BRANCHES: List[Dict] = [
    # ── South Region ────────────────────────────────────────────────────────
    {"code": "KHI-001", "name": "Habib Metro Karachi",        "address": "I.I. Chundrigar Road",     "city": "Karachi",        "region": "South",   "btype": "main"},
    {"code": "HYD-001", "name": "Habib Metro Hyderabad",      "address": "Saddar Hyderabad",          "city": "Hyderabad",      "region": "South",   "btype": "standard"},
    {"code": "SUK-001", "name": "Habib Metro Sukkur",         "address": "Sukkur",                    "city": "Sukkur",         "region": "South",   "btype": "standard"},
    {"code": "LRK-001", "name": "Habib Metro Larkana",        "address": "Larkana",                   "city": "Larkana",        "region": "South",   "btype": "suburban"},
    {"code": "MPK-001", "name": "Habib Metro Mirpur Khas",    "address": "Mirpur Khas",               "city": "Mirpur Khas",    "region": "South",   "btype": "suburban"},
    # ── Central Region ──────────────────────────────────────────────────────
    {"code": "LHR-001", "name": "Habib Metro Lahore",         "address": "The Mall Road",             "city": "Lahore",         "region": "Central", "btype": "main"},
    {"code": "FSB-001", "name": "Habib Metro Faisalabad",     "address": "Faisalabad",                "city": "Faisalabad",     "region": "Central", "btype": "standard"},
    {"code": "GJR-001", "name": "Habib Metro Gujranwala",     "address": "Gujranwala",                "city": "Gujranwala",     "region": "Central", "btype": "standard"},
    {"code": "SKT-001", "name": "Habib Metro Sialkot",        "address": "Sialkot",                   "city": "Sialkot",        "region": "Central", "btype": "standard"},
    {"code": "MLT-001", "name": "Habib Metro Multan",         "address": "Multan",                    "city": "Multan",         "region": "Central", "btype": "standard"},
    # ── North Region ────────────────────────────────────────────────────────
    {"code": "ISB-001", "name": "Habib Metro Islamabad",      "address": "Blue Area",                 "city": "Islamabad",      "region": "North",   "btype": "main"},
    {"code": "RWP-001", "name": "Habib Metro Rawalpindi",     "address": "Saddar Rawalpindi",         "city": "Rawalpindi",     "region": "North",   "btype": "standard"},
    {"code": "PSH-001", "name": "Habib Metro Peshawar",       "address": "Saddar Peshawar",           "city": "Peshawar",       "region": "North",   "btype": "standard"},
    {"code": "ABT-001", "name": "Habib Metro Abbottabad",     "address": "Abbottabad",                "city": "Abbottabad",     "region": "North",   "btype": "suburban"},
    {"code": "MRD-001", "name": "Habib Metro Mardan",         "address": "Mardan",                    "city": "Mardan",         "region": "North",   "btype": "suburban"},
    # ── East Region ─────────────────────────────────────────────────────────
    {"code": "BWP-001", "name": "Habib Metro Bahawalpur",     "address": "Bahawalpur",                "city": "Bahawalpur",     "region": "East",    "btype": "standard"},
    {"code": "SWL-001", "name": "Habib Metro Sahiwal",        "address": "Sahiwal",                   "city": "Sahiwal",        "region": "East",    "btype": "suburban"},
    {"code": "RYK-001", "name": "Habib Metro Rahim Yar Khan", "address": "Rahim Yar Khan",            "city": "Rahim Yar Khan", "region": "East",    "btype": "suburban"},
    {"code": "OKR-001", "name": "Habib Metro Okara",          "address": "Okara",                     "city": "Okara",          "region": "East",    "btype": "suburban"},
    {"code": "VHR-001", "name": "Habib Metro Vehari",         "address": "Vehari",                    "city": "Vehari",         "region": "East",    "btype": "rural"},
    # ── West Region ─────────────────────────────────────────────────────────
    {"code": "QTA-001", "name": "Habib Metro Quetta",         "address": "Jinnah Road Quetta",        "city": "Quetta",         "region": "West",    "btype": "standard"},
    {"code": "TRB-001", "name": "Habib Metro Turbat",         "address": "Turbat",                    "city": "Turbat",         "region": "West",    "btype": "rural"},
    {"code": "KHZ-001", "name": "Habib Metro Khuzdar",        "address": "Khuzdar",                   "city": "Khuzdar",        "region": "West",    "btype": "rural"},
    {"code": "GWD-001", "name": "Habib Metro Gwadar",         "address": "Gwadar",                    "city": "Gwadar",         "region": "West",    "btype": "rural"},
    {"code": "HUB-001", "name": "Habib Metro Hub",            "address": "Hub Chowki",                "city": "Hub",            "region": "West",    "btype": "rural"},
]

# ---------------------------------------------------------------------------
# Footfall parameters
# ---------------------------------------------------------------------------
# City base footfall range [min, max] — one entry per branch city
CITY_FOOTFALL: Dict[str, tuple] = {
    # South
    "Karachi":        (150, 280),
    "Hyderabad":      (80,  150),
    "Sukkur":         (60,  110),
    "Larkana":        (50,   90),
    "Mirpur Khas":    (45,   80),
    # Central
    "Lahore":         (130, 240),
    "Faisalabad":     (90,  160),
    "Gujranwala":     (75,  130),
    "Sialkot":        (70,  120),
    "Multan":         (80,  140),
    # North
    "Islamabad":      (100, 180),
    "Rawalpindi":     (90,  160),
    "Peshawar":       (80,  150),
    "Abbottabad":     (55,   95),
    "Mardan":         (50,   90),
    # East
    "Bahawalpur":     (65,  115),
    "Sahiwal":        (50,   85),
    "Rahim Yar Khan": (55,   95),
    "Okara":          (45,   80),
    "Vehari":         (40,   70),
    # West
    "Quetta":         (60,  110),
    "Turbat":         (30,   55),
    "Khuzdar":        (30,   55),
    "Gwadar":         (35,   60),
    "Hub":            (40,   65),
}

# Branch-type multiplier: fraction of the city range used as base
BTYPE_FACTOR: Dict[str, float] = {
    "main":       1.00,
    "upscale":    0.85,
    "standard":   0.65,
    "industrial": 0.50,
    "suburban":   0.40,
    "rural":      0.28,
}

# Day-of-week multipliers (Monday=0 … Saturday=5, Sunday=6)
DOW_MULT: Dict[int, float] = {0: 1.05, 1: 1.0, 2: 1.0, 3: 1.1, 4: 1.4, 5: 1.65, 6: 0.0}

# Hourly weights — banking hours 09:00–17:00 (9 slots)
HOURLY_WEIGHTS: Dict[int, float] = {
    9: 0.6, 10: 1.0, 11: 1.3, 12: 0.9,
    13: 0.5, 14: 0.4, 15: 1.1, 16: 1.3, 17: 0.7,
}
TOTAL_HW = sum(HOURLY_WEIGHTS.values())  # 7.8

# Transaction types and their weights / PKR amount ranges
TX_TYPES  = ["CASH_DEPOSIT", "CASH_WITHDRAWAL", "FUND_TRANSFER",
             "UTILITY_PAYMENT", "ACCOUNT_OPENING", "LOAN_INQUIRY", "OTHER"]
TX_WEIGHTS = [0.24, 0.24, 0.20, 0.12, 0.08, 0.07, 0.05]
TX_AMOUNTS: Dict[str, tuple] = {
    "CASH_DEPOSIT":    (5_000,   500_000),
    "CASH_WITHDRAWAL": (2_000,   200_000),
    "FUND_TRANSFER":   (1_000, 1_000_000),
    "UTILITY_PAYMENT": (500,     50_000),
    "ACCOUNT_OPENING": (1_000,   10_000),
    "LOAN_INQUIRY":    (0,            0),
    "OTHER":           (500,    100_000),
}

# ---------------------------------------------------------------------------
# Calendar helpers
# ---------------------------------------------------------------------------
CLOSED_DAYS = {
    # 2025
    date(2025, 2,  5),                                        # Kashmir Day
    date(2025, 3, 23),                                        # Pakistan Day
    date(2025, 4, 10), date(2025, 4, 11), date(2025, 4, 12), # Eid ul Fitr
    date(2025, 5,  1),                                        # Labour Day
    date(2025, 6, 17), date(2025, 6, 18), date(2025, 6, 19), # Eid ul Adha
    date(2025, 8, 14),                                        # Independence Day
    date(2025, 9,  6),                                        # Defence Day
    date(2025, 9, 11),                                        # Death of Quaid
    date(2025, 11,  9),                                       # Iqbal Day
    date(2025, 12, 25),                                       # Quaid Birthday
    # 2026
    date(2026, 2,  5),
    date(2026, 3, 23),
    date(2026, 3, 31), date(2026, 4, 1),                     # Eid ul Fitr 2026
    date(2026, 5,  1),
}

PRE_HOLIDAY = {   # day before a major closure → ×1.8
    date(2025, 4,  9),   # before Eid ul Fitr 2025
    date(2025, 6, 16),   # before Eid ul Adha
    date(2025, 12, 24),
    date(2026, 3, 30),   # before Eid ul Fitr 2026
}

POST_HOLIDAY = {  # day after a major closure → ×1.4
    date(2025, 4, 13),
    date(2025, 6, 20),
    date(2025, 12, 26),
    date(2026, 4,  2),
}

RAMADAN_PERIODS = [
    (date(2025, 3, 11), date(2025, 4,  9)),
    (date(2026, 3,  1), date(2026, 3, 30)),
]


def _in_ramadan(d: date) -> bool:
    return any(s <= d <= e for s, e in RAMADAN_PERIODS)


def _is_month_end(d: date) -> bool:
    last = calendar.monthrange(d.year, d.month)[1]
    return d.day >= last - 2


def _is_salary_week(d: date) -> bool:
    return 25 <= d.day <= 30


def daily_multiplier(d: date) -> float:
    """Return 0.0 if the branch is closed that day, else the footfall multiplier."""
    if d.weekday() == 6 or d in CLOSED_DAYS:
        return 0.0
    mult = DOW_MULT[d.weekday()]
    if d in PRE_HOLIDAY:
        mult *= 1.8
    elif d in POST_HOLIDAY:
        mult *= 1.4
    if _is_month_end(d):
        mult *= 1.2
    elif _is_salary_week(d):
        mult *= 1.15
    if _in_ramadan(d):
        mult *= 0.65
    return mult


def event_multiplier(d: date) -> float:
    """Like daily_multiplier but WITHOUT the DOW factor.

    Use this when the baseline already encodes day-of-week patterns
    (e.g. per-branch per-hour per-DOW historical averages from the DB).
    Returns 0.0 on closed days, else applies only special calendar effects.
    """
    if d.weekday() == 6 or d in CLOSED_DAYS:
        return 0.0
    mult = 1.0
    if d in PRE_HOLIDAY:
        mult *= 1.8
    elif d in POST_HOLIDAY:
        mult *= 1.4
    if _is_month_end(d):
        mult *= 1.2
    elif _is_salary_week(d):
        mult *= 1.15
    if _in_ramadan(d):
        mult *= 0.65
    return mult


def base_footfall(branch: Dict) -> int:
    lo, hi = CITY_FOOTFALL[branch["city"]]
    factor = BTYPE_FACTOR.get(branch["btype"], 0.5)
    return lo + int((hi - lo) * factor)


def calc_wait_time(d: date, visitors: int, tellers: int) -> float:
    if tellers == 0 or visitors == 0:
        return 0.0
    load = min(0.95, visitors / (tellers * 12))
    if d in PRE_HOLIDAY:
        base = random.uniform(25, 40)
    elif d.weekday() in (4, 5):
        base = random.uniform(15, 28)
    else:
        base = random.uniform(8, 18)
    return round(base * (0.5 + load), 1)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def load_baseline_averages(session: Session) -> Dict[str, Dict[tuple, float]]:
    """Load per-branch per-hour per-DOW average visitor counts from footfall_records.

    Returns: {branch_id: {(hour_of_day, day_of_week): avg_visitor_count}}
    Returns an empty dict if footfall_records has no data yet (pre-seed).
    """
    try:
        rows = session.execute(text("""
            SELECT branch_id, hour_of_day, day_of_week, AVG(visitor_count) AS avg_vc
            FROM footfall_records
            WHERE visitor_count > 0
            GROUP BY branch_id, hour_of_day, day_of_week
        """)).fetchall()
    except Exception as exc:
        logger.warning(f"Could not load baseline averages from DB: {exc}")
        return {}

    if not rows:
        logger.info("No footfall_records data yet — live tick will use hardcoded constants until CSV is seeded.")
        return {}

    avgs: Dict[str, Dict[tuple, float]] = {}
    for row in rows:
        bid  = str(row.branch_id)
        key  = (int(row.hour_of_day), int(row.day_of_week))
        if bid not in avgs:
            avgs[bid] = {}
        avgs[bid][key] = float(row.avg_vc)

    logger.info(f"Loaded baseline averages for {len(avgs)} branches from footfall_records.")
    return avgs


def wait_for_db(engine, retries: int = 40, delay: int = 5) -> None:
    for i in range(retries):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1 FROM branches LIMIT 1"))
            logger.info("Database tables confirmed ready.")
            return
        except Exception as exc:
            logger.warning(f"Tables not ready yet ({i + 1}/{retries}): {exc}")
            time.sleep(delay)
    raise RuntimeError("Database tables never became ready.")


def is_seeded(session: Session) -> bool:
    try:
        branches = session.execute(text("SELECT COUNT(*) FROM branches")).scalar()
        users    = session.execute(text("SELECT COUNT(*) FROM users")).scalar()
        return int(branches) >= 20 and int(users) >= 10
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Seeding — branches
# ---------------------------------------------------------------------------
def seed_branches(session: Session) -> Dict[str, str]:
    """Insert all 25 branches; return {code: id} map from DB."""
    for b in BRANCHES:
        stmt = (
            pg_insert(branches_table)
            .values(
                id=str(uuid.uuid4()),
                name=b["name"],
                code=b["code"],
                city=b["city"],
                region=b["region"],
                address=b["address"],
                latitude=None,
                longitude=None,
                is_active=True,
            )
            .on_conflict_do_nothing(index_elements=["code"])
        )
        session.execute(stmt)
    session.commit()
    rows = session.execute(text("SELECT id, code FROM branches")).fetchall()
    return {row.code: str(row.id) for row in rows}


# ---------------------------------------------------------------------------
# Seeding — users (14 total)
# ---------------------------------------------------------------------------
def seed_users(session: Session, bid_map: Dict[str, str]) -> None:
    users = [
        # Admins
        {"email": "admin@habibmetro.com",       "full_name": "System Administrator",      "password": "Admin2025!",    "role": "ADMIN",               "branch_id": None,                   "region": None},
        {"email": "admin2@habibmetro.com",      "full_name": "Secondary Administrator",   "password": "Admin2025!",    "role": "ADMIN",               "branch_id": None,                   "region": None},
        # Executive
        {"email": "exec@habibmetro.com",        "full_name": "CEO Dashboard",             "password": "Exec2025!",     "role": "EXECUTIVE",           "branch_id": None,                   "region": None},
        # Regional Supervisors — one per region
        {"email": "rm.south@habibmetro.com",    "full_name": "Regional Manager South",    "password": "Regional2025!", "role": "REGIONAL_SUPERVISOR", "branch_id": None,                   "region": "South"},
        {"email": "rm.central@habibmetro.com",  "full_name": "Regional Manager Central",  "password": "Regional2025!", "role": "REGIONAL_SUPERVISOR", "branch_id": None,                   "region": "Central"},
        {"email": "rm.north@habibmetro.com",    "full_name": "Regional Manager North",    "password": "Regional2025!", "role": "REGIONAL_SUPERVISOR", "branch_id": None,                   "region": "North"},
        {"email": "rm.east@habibmetro.com",     "full_name": "Regional Manager East",     "password": "Regional2025!", "role": "REGIONAL_SUPERVISOR", "branch_id": None,                   "region": "East"},
        {"email": "rm.west@habibmetro.com",     "full_name": "Regional Manager West",     "password": "Regional2025!", "role": "REGIONAL_SUPERVISOR", "branch_id": None,                   "region": "West"},
        # Branch Managers — one per major city
        {"email": "bm.khi@habibmetro.com",      "full_name": "Branch Manager Karachi",    "password": "Manager2025!",  "role": "BRANCH_MANAGER",      "branch_id": bid_map.get("KHI-001"), "region": None},
        {"email": "bm.lhr@habibmetro.com",      "full_name": "Branch Manager Lahore",     "password": "Manager2025!",  "role": "BRANCH_MANAGER",      "branch_id": bid_map.get("LHR-001"), "region": None},
        {"email": "bm.isb@habibmetro.com",      "full_name": "Branch Manager Islamabad",  "password": "Manager2025!",  "role": "BRANCH_MANAGER",      "branch_id": bid_map.get("ISB-001"), "region": None},
        {"email": "bm.psh@habibmetro.com",      "full_name": "Branch Manager Peshawar",   "password": "Manager2025!",  "role": "BRANCH_MANAGER",      "branch_id": bid_map.get("PSH-001"), "region": None},
        {"email": "bm.qta@habibmetro.com",      "full_name": "Branch Manager Quetta",     "password": "Manager2025!",  "role": "BRANCH_MANAGER",      "branch_id": bid_map.get("QTA-001"), "region": None},
        # Analyst
        {"email": "analyst@habibmetro.com",     "full_name": "Data Analyst",              "password": "Analyst2025!",  "role": "ANALYST",             "branch_id": None,                   "region": None},
    ]

    for u in users:
        stmt = (
            pg_insert(users_table)
            .values(
                id=str(uuid.uuid4()),
                email=u["email"],
                full_name=u["full_name"],
                hashed_password=pwd_context.hash(u["password"]),
                role=u["role"],
                branch_id=u["branch_id"],
                region=u["region"],
                is_active=True,
                mfa_secret=None,
                mfa_enabled=False,
            )
            .on_conflict_do_nothing(index_elements=["email"])
        )
        session.execute(stmt)
    session.commit()


# ---------------------------------------------------------------------------
# Seeding — historical data for one branch
# ---------------------------------------------------------------------------
def seed_branch_history(session: Session, branch: Dict, branch_id: str) -> None:
    today      = date.today()
    start_date = today - timedelta(days=HISTORY_DAYS)
    bf         = base_footfall(branch)

    # Deterministic per-branch RNG so every branch has a unique shape.
    # Using the branch code as seed makes runs reproducible without making
    # every branch look the same.
    rng = random.Random(hash(branch["code"]) & 0xFFFFFFFF)

    # Per-branch personality: unique trend, Ramadan sensitivity, and noise level
    trend_per_day   = rng.uniform(-0.05, 0.15) / HISTORY_DAYS   # slight upward or downward drift
    ramadan_factor  = rng.uniform(0.55, 0.80)                    # 55–80% of normal (not always 65%)
    noise_amplitude = rng.uniform(0.08, 0.25)                    # how jittery this branch is
    # Per-hour skew: each branch slightly favours different hours
    hour_skew = {h: rng.uniform(0.85, 1.15) for h in HOURLY_WEIGHTS}

    for day_offset in range(HISTORY_DAYS):
        d    = start_date + timedelta(days=day_offset)
        mult = daily_multiplier(d)

        if mult == 0.0:
            continue  # branch closed

        # Replace the fixed 0.65 Ramadan factor with this branch's own sensitivity
        if _in_ramadan(d):
            mult = (mult / 0.65) * ramadan_factor

        # Apply branch-specific trend (gentle drift over 180 days)
        trend_mult = 1.0 + trend_per_day * day_offset

        # ── Staff schedule ───────────────────────────────────────────────
        existing_staff = session.execute(
            text("SELECT tellers_active FROM staff_schedules WHERE branch_id=:bid AND date=:d LIMIT 1"),
            {"bid": branch_id, "d": d},
        ).fetchone()

        if not existing_staff:
            if d.weekday() == 5:      # Saturday — peak staffing
                staff_on_duty   = random.randint(12, 18)
                tellers_active  = random.randint(6, 10)
                managers_present = random.randint(2, 3)
            elif d.weekday() == 4:    # Friday
                staff_on_duty   = random.randint(10, 16)
                tellers_active  = random.randint(5, 9)
                managers_present = random.randint(2, 3)
            else:
                staff_on_duty   = random.randint(8, 14)
                tellers_active  = random.randint(4, 7)
                managers_present = random.randint(1, 2)

            session.execute(text("""
                INSERT INTO staff_schedules
                    (id, branch_id, date, staff_on_duty, tellers_active, managers_present, shift)
                VALUES
                    (:id, :bid, :d, :sod, :ta, :mp, :shift)
            """), {
                "id":   str(uuid.uuid4()),
                "bid":  branch_id,
                "d":    d,
                "sod":  staff_on_duty,
                "ta":   tellers_active,
                "mp":   managers_present,
                "shift": "FULL_DAY",
            })
            tellers = tellers_active
        else:
            tellers = existing_staff.tellers_active

        # ── Daily totals ─────────────────────────────────────────────────
        daily_visitors = int(bf * mult * trend_mult * rng.uniform(1 - noise_amplitude, 1 + noise_amplitude))
        daily_tx_count = max(1, daily_visitors // 3)
        is_hol = d in CLOSED_DAYS  # False here (we skipped closed days above)

        # ── Hourly footfall records ──────────────────────────────────────
        for hour, hw in HOURLY_WEIGHTS.items():
            hourly_frac = (hw * hour_skew[hour]) / TOTAL_HW
            visitors    = max(0, int(daily_visitors * hourly_frac * rng.uniform(0.8, 1.2)))
            ts          = datetime(d.year, d.month, d.day, hour, 0, 0, tzinfo=timezone.utc)

            existing_ff = session.execute(
                text("SELECT 1 FROM footfall_records WHERE branch_id=:bid AND timestamp=:ts LIMIT 1"),
                {"bid": branch_id, "ts": ts},
            ).fetchone()

            if not existing_ff:
                wait_time     = calc_wait_time(d, visitors, tellers)
                service_time  = round(random.uniform(3, 12), 1)
                session.execute(text("""
                    INSERT INTO footfall_records
                        (id, branch_id, timestamp, visitor_count, hour_of_day,
                         day_of_week, is_holiday, wait_time_minutes, service_time_minutes)
                    VALUES
                        (:id, :bid, :ts, :vc, :hod, :dow, :ih, :wt, :st)
                """), {
                    "id":  str(uuid.uuid4()),
                    "bid": branch_id,
                    "ts":  ts,
                    "vc":  visitors,
                    "hod": hour,
                    "dow": d.weekday(),
                    "ih":  is_hol,
                    "wt":  wait_time,
                    "st":  service_time,
                })

        # ── Transaction records ──────────────────────────────────────────
        for tx_type, tx_w in zip(TX_TYPES, TX_WEIGHTS):
            count = max(1, int(daily_tx_count * tx_w))
            for _ in range(count):
                tx_hour = random.choices(
                    list(HOURLY_WEIGHTS.keys()),
                    weights=list(HOURLY_WEIGHTS.values()),
                )[0]
                tx_ts = datetime(
                    d.year, d.month, d.day,
                    tx_hour, random.randint(0, 59), random.randint(0, 59),
                    tzinfo=timezone.utc,
                )
                lo, hi = TX_AMOUNTS[tx_type]
                amount = round(random.uniform(lo, hi), 2) if hi > 0 else 0.0
                session.execute(text("""
                    INSERT INTO transactions
                        (id, branch_id, transaction_type, amount, duration_minutes, timestamp, teller_id)
                    VALUES
                        (:id, :bid, :ttype, :amount, :dur, :ts, NULL)
                """), {
                    "id":     str(uuid.uuid4()),
                    "bid":    branch_id,
                    "ttype":  tx_type,
                    "amount": amount,
                    "dur":    random.randint(2, 15),
                    "ts":     tx_ts,
                })

        session.commit()  # commit per day per branch


# ---------------------------------------------------------------------------
# Seeding — all branches (with per-branch error isolation)
# ---------------------------------------------------------------------------
def seed_all_history(session: Session, bid_map: Dict[str, str]) -> None:
    total = len(BRANCHES)
    for i, branch in enumerate(BRANCHES, 1):
        branch_id = bid_map.get(branch["code"])
        if not branch_id:
            logger.warning(f"Branch ID not found for {branch['code']} — skipping.")
            continue
        logger.info(f"Seeding branch {i}/{total}: {branch['name']} ({branch['code']})")
        try:
            seed_branch_history(session, branch, branch_id)
        except Exception as exc:
            session.rollback()
            logger.error(f"  ✗ Failed seeding {branch['name']}: {exc}", exc_info=True)


# ---------------------------------------------------------------------------
# Live tick — runs every SIM_INTERVAL seconds
# ---------------------------------------------------------------------------
def live_tick(
    session: Session,
    redis_client: redis.Redis,
    bid_map: Dict[str, str],
    branch_avgs: Dict[str, Dict[tuple, float]],
) -> None:
    now   = datetime.now(timezone.utc)
    today = now.date()
    hour  = now.hour
    mult  = daily_multiplier(today)
    is_open = mult > 0.0 and 9 <= hour <= 17

    for branch in BRANCHES:
        branch_id = bid_map.get(branch["code"])
        if not branch_id:
            continue
        try:
            if not is_open:
                visitors, wait_time = 0, 0.0
            else:
                # Use per-branch per-hour per-DOW historical averages when available.
                # event_multiplier strips the DOW factor (already baked into the avg).
                # Falls back to hardcoded constants when averages haven't been loaded yet.
                key = (hour, today.weekday())
                db_avg = branch_avgs.get(branch_id, {}).get(key)
                if db_avg is not None:
                    emult    = event_multiplier(today)
                    visitors = max(0, int(db_avg * emult * random.uniform(0.7, 1.3)))
                else:
                    hw          = HOURLY_WEIGHTS.get(hour, 0.5)
                    hourly_frac = hw / TOTAL_HW
                    bf          = base_footfall(branch)
                    visitors    = max(0, int(bf * mult * hourly_frac * random.uniform(0.7, 1.3)))

                row = session.execute(
                    text("SELECT tellers_active FROM staff_schedules WHERE branch_id=:bid AND date=:d LIMIT 1"),
                    {"bid": branch_id, "d": today},
                ).fetchone()
                tellers  = row.tellers_active if row else 5
                wait_time = calc_wait_time(today, visitors, tellers)

            slot_ts = now.replace(minute=0, second=0, microsecond=0)
            existing = session.execute(
                text("SELECT 1 FROM footfall_records WHERE branch_id=:bid AND timestamp=:ts LIMIT 1"),
                {"bid": branch_id, "ts": slot_ts},
            ).fetchone()

            if not existing:
                session.execute(text("""
                    INSERT INTO footfall_records
                        (id, branch_id, timestamp, visitor_count, hour_of_day,
                         day_of_week, is_holiday, wait_time_minutes, service_time_minutes)
                    VALUES
                        (:id, :bid, :ts, :vc, :hod, :dow, false, :wt, :st)
                """), {
                    "id":  str(uuid.uuid4()),
                    "bid": branch_id,
                    "ts":  slot_ts,
                    "vc":  visitors,
                    "hod": hour,
                    "dow": today.weekday(),
                    "wt":  wait_time,
                    "st":  round(random.uniform(3, 12), 1),
                })
                session.commit()

            payload = {
                "branch_id":          str(branch_id),
                "branch_code":        branch["code"],
                "branch_name":        branch["name"],
                "city":               branch["city"],
                "region":             branch["region"],
                "timestamp":          now.isoformat(),
                "footfall":           visitors,
                "wait_time_minutes":  wait_time,
                "is_open":            is_open,
            }
            redis_client.publish(f"branch:{branch_id}:updates", json.dumps(payload))

        except Exception as exc:
            session.rollback()
            logger.error(f"Live tick error for {branch['code']}: {exc}")


# ---------------------------------------------------------------------------
# Credentials summary
# ---------------------------------------------------------------------------
def print_credentials() -> None:
    sep = "=" * 74
    lines = [
        "",
        sep,
        "  HABIB METRO ANALYTICS — SEEDED CREDENTIALS",
        sep,
        f"  {'ROLE':<30} {'EMAIL':<38} {'PASSWORD'}",
        "-" * 74,
        f"  {'ADMIN':<30} {'admin@habibmetro.com':<38} Admin2025!",
        f"  {'ADMIN (secondary)':<30} {'admin2@habibmetro.com':<38} Admin2025!",
        f"  {'EXECUTIVE (CEO)':<30} {'exec@habibmetro.com':<38} Exec2025!",
        "-" * 74,
        f"  {'REG. MGR — South':<30} {'rm.south@habibmetro.com':<38} Regional2025!",
        f"  {'REG. MGR — Central':<30} {'rm.central@habibmetro.com':<38} Regional2025!",
        f"  {'REG. MGR — North':<30} {'rm.north@habibmetro.com':<38} Regional2025!",
        f"  {'REG. MGR — East':<30} {'rm.east@habibmetro.com':<38} Regional2025!",
        f"  {'REG. MGR — West':<30} {'rm.west@habibmetro.com':<38} Regional2025!",
        "-" * 74,
        f"  {'BRANCH MGR — Karachi (KHI-001)':<30} {'bm.khi@habibmetro.com':<38} Manager2025!",
        f"  {'BRANCH MGR — Lahore (LHR-001)':<30} {'bm.lhr@habibmetro.com':<38} Manager2025!",
        f"  {'BRANCH MGR — Islamabad (ISB-001)':<30} {'bm.isb@habibmetro.com':<38} Manager2025!",
        f"  {'BRANCH MGR — Peshawar (PSH-001)':<30} {'bm.psh@habibmetro.com':<38} Manager2025!",
        f"  {'BRANCH MGR — Quetta (QTA-001)':<30} {'bm.qta@habibmetro.com':<38} Manager2025!",
        "-" * 74,
        f"  {'ANALYST':<30} {'analyst@habibmetro.com':<38} Analyst2025!",
        sep,
        "",
    ]
    for line in lines:
        logger.info(line)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    logger.info("Habib Metro Simulator — waiting 20 s for services to start...")
    time.sleep(20)

    logger.info(f"Connecting to DB: {SYNC_DB_URL.split('@')[-1]}")
    engine      = create_engine(SYNC_DB_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    wait_for_db(engine)

    session = SessionLocal()
    try:
        if not is_seeded(session):
            logger.info("Database empty — seeding 25 branches, 14 users, 180 days of data …")

            try:
                bid_map = seed_branches(session)
                logger.info(f"  Branches seeded: {len(bid_map)}")
            except Exception as exc:
                session.rollback()
                logger.error(f"Branch seeding failed: {exc}", exc_info=True)
                raise

            try:
                seed_users(session, bid_map)
                logger.info("  Users seeded: 14")
            except Exception as exc:
                session.rollback()
                logger.error(f"User seeding failed: {exc}", exc_info=True)
                raise

            try:
                logger.info("  Seeding historical data (25 branches × 180 days) — this takes a few minutes …")
                seed_all_history(session, bid_map)
                logger.info("  Historical data seed complete.")
            except Exception as exc:
                session.rollback()
                logger.error(f"Historical seed failed: {exc}", exc_info=True)
                raise

        else:
            logger.info("Database already seeded — resuming live simulation.")
            rows    = session.execute(text("SELECT id, code FROM branches")).fetchall()
            bid_map = {row.code: str(row.id) for row in rows}

        print_credentials()

        # Load per-branch per-hour per-DOW averages from historical footfall data.
        # If the CSV hasn't been seeded yet, this returns {} and live_tick falls back
        # to hardcoded constants — re-load can be triggered by restarting the container
        # after running seed_from_csv.py.
        branch_avgs = load_baseline_averages(session)

        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        redis_client.ping()
        logger.info("Redis connected.")

        logger.info(f"Live simulation started — {SIM_INTERVAL}s ticks across {len(BRANCHES)} branches.")
        scheduler = BlockingScheduler(timezone="UTC")
        scheduler.add_job(
            lambda: live_tick(session, redis_client, bid_map, branch_avgs),
            "interval",
            seconds=SIM_INTERVAL,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()

    except (KeyboardInterrupt, SystemExit):
        logger.info("Simulator shutting down.")
    finally:
        session.close()


if __name__ == "__main__":
    main()
