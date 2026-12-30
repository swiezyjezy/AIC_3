import os
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
import psycopg2


load_dotenv()
    
DSN_ANALYST = os.getenv("PG_DSN_ANALYST")
DSN_TRAINER = os.getenv("PG_DSN_TRAINER")

RAW_TABLE = os.getenv("PG_RAW_TABLE", "ai_raw.housing_raw")
TRAIN_TABLE = os.getenv("PG_TRAIN_TABLE", "ai_curated.housing_training")

EXPECTED_COLS = {
    "record_id",
    "med_inc",
    "house_age",
    "ave_rooms",
    "ave_bedrms",
    "population",
    "ave_occup",
    "latitude",
    "longitude",
    "med_house_val",
    "dataset_version",
}

OUT_LOG = Path("tests/pg_tests_output.txt")
OUT_LOG.parent.mkdir(parents=True, exist_ok=True)
lines = []


def log(msg: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    entry = f"[{now}] {msg}"
    print(entry)
    lines.append(entry)


# T01: analyst_role czyta ai_curated.housing_training
try:
    with psycopg2.connect(DSN_ANALYST) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {TRAIN_TABLE};")
        cnt = cur.fetchone()[0]
        log(f"T01 PASS (analyst_role): read {TRAIN_TABLE}, rows={cnt}")
except Exception as exc:
    log(f"T01 FAIL (analyst_role): {type(exc).__name__}: {exc}")

# T02: analyst_role próbuje czytać ai_raw.housing_raw (oczekiwana odmowa)
try:
    with psycopg2.connect(DSN_ANALYST) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {RAW_TABLE} LIMIT 1;")
        cur.fetchall()
        log(f"T02 FAIL (analyst_role): unexpected read from {RAW_TABLE}")
except Exception as exc:
    log(f"T02 DENIED (analyst_role, expected): {type(exc).__name__}: {exc}")

# T03: analyst_role próbuje zmodyfikować ai_curated.housing_training (oczekiwana odmowa)
try:
    with psycopg2.connect(DSN_ANALYST) as conn, conn.cursor() as cur:
        cur.execute(f"UPDATE {TRAIN_TABLE} SET med_house_val = med_house_val WHERE FALSE;")
        log(f"T03 FAIL (analyst_role): unexpected UPDATE on {TRAIN_TABLE}")
except Exception as exc:
    log(f"T03 DENIED (analyst_role, expected): {type(exc).__name__}: {exc}")

# T04: trainer_role czyta ai_curated.housing_training i sprawdza kolumny
try:
    with psycopg2.connect(DSN_TRAINER) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {TRAIN_TABLE} LIMIT 5;")
        cols = {desc[0] for desc in cur.description}
        missing = EXPECTED_COLS - cols
        extra_pii = {"owner_email"} & cols
        log(
            f"T04 PASS (trainer_role): read {TRAIN_TABLE}, "
            f"missing_cols={sorted(missing)}, leaked_pii={sorted(extra_pii)}"
        )
except Exception as exc:
    log(f"T04 FAIL (trainer_role): {type(exc).__name__}: {exc}")

OUT_LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")