import os
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from sklearn.datasets import fetch_california_housing
from dotenv import load_dotenv

COLUMNS_SQL = [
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
]


def build_dataframe(limit: int = 1000) -> pd.DataFrame:
    data = fetch_california_housing(as_frame=True)
    df = data.frame.head(limit).copy()

    df = df.rename(
        columns={
            "MedInc": "med_inc",
            "HouseAge": "house_age",
            "AveRooms": "ave_rooms",
            "AveBedrms": "ave_bedrms",
            "Population": "population",
            "AveOccup": "ave_occup",
            "Latitude": "latitude",
            "Longitude": "longitude",
            "MedHouseVal": "med_house_val",
        }
    )

    # Proste filtry pod CHECK w PostgreSQL
    df = df[
        (df["med_inc"] > 0)
        & (df["house_age"] >= 0)
        & (df["ave_rooms"] > 0)
        & (df["ave_bedrms"] > 0)
        & (df["population"] > 0)
        & (df["ave_occup"] > 0)
        & (df["med_house_val"] > 0)
    ].reset_index(drop=True)

    df.insert(0, "record_id", [f"ca-{i:04d}" for i in range(len(df))])
    df["dataset_version"] = "california-housing-v1"
    df["owner_email"] = [f"owner_{i:04d}@example.invalid" for i in range(len(df))]
    return df


def main() -> None:
    limit = int(os.getenv("SEED_LIMIT", "1000"))
    df = build_dataframe(limit=limit)

    load_dotenv()
    
    conn = psycopg2.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=int(os.getenv("PGPORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "lab3_housing"),
        user=os.getenv("POSTGRES_USER", "lab3_admin"),
        password=os.environ["POSTGRES_PASSWORD"],
    )

    raw_cols = COLUMNS_SQL + ["owner_email"]
    raw_rows = [tuple(row) for row in df[raw_cols].itertuples(index=False, name=None)]
    curated_rows = [tuple(row) for row in df[COLUMNS_SQL].itertuples(index=False, name=None)]

    insert_raw_sql = f"""
        INSERT INTO ai_raw.housing_raw ({", ".join(raw_cols)})
        VALUES %s
        ON CONFLICT (record_id) DO NOTHING
    """
    insert_curated_sql = f"""
        INSERT INTO ai_curated.housing_training ({", ".join(COLUMNS_SQL)})
        VALUES %s
        ON CONFLICT (record_id) DO NOTHING
    """

    with conn:
        with conn.cursor() as cur:
            execute_values(cur, insert_raw_sql, raw_rows, page_size=500)
            execute_values(cur, insert_curated_sql, curated_rows, page_size=500)

    conn.close()
    print(f"Załadowano/zweryfikowano {len(df)} rekordów do ai_raw i ai_curated.")


if __name__ == "__main__":
    main()
