from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg2

from dotenv import load_dotenv


FEATURE_COLUMNS = [
    "med_inc",
    "house_age",
    "ave_rooms",
    "ave_bedrms",
    "population",
    "ave_occup",
    "latitude",
    "longitude",
]

TARGET_COLUMN = "med_house_val"
REQUIRED_COLUMNS = ["record_id", *FEATURE_COLUMNS, TARGET_COLUMN, "dataset_version"]
FORBIDDEN_COLUMNS = {"owner_email"}


def validate_training_dataframe(df: pd.DataFrame) -> None:
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Brak wymaganych kolumn w danych treningowych: {missing}")

    leaked = sorted(FORBIDDEN_COLUMNS.intersection(df.columns))
    if leaked:
        raise ValueError(f"Wykryto niedozwolone kolumny w zbiorze treningowym: {leaked}")

    if df.empty:
        raise ValueError("Tabela ai_curated.housing_training jest pusta.")

    features = df[FEATURE_COLUMNS]
    if features.isna().any().any():
        raise ValueError("Wykryto braki danych (NaN) w cechach wejściowych.")

    numeric_values = features.to_numpy(dtype=np.float64)
    if not np.isfinite(numeric_values).all():
        raise ValueError("Wykryto wartości nieskończone (inf) w cechach wejściowych.")


def load_training_data(expected_version: str | None = None) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:

    load_dotenv()
   
    host = os.getenv("PGHOST", "127.0.0.1")
    port = int(os.getenv("PGPORT", "5432"))
    dbname = os.getenv("POSTGRES_DB", "lab3_housing")
    user = os.getenv("TRAINER_PGUSER", "trainer_role")
    password = os.environ["TRAINER_PGPASSWORD"]

    query = """
        SELECT
            record_id,
            med_inc,
            house_age,
            ave_rooms,
            ave_bedrms,
            population,
            ave_occup,
            latitude,
            longitude,
            med_house_val,
            dataset_version
        FROM ai_curated.housing_training
        ORDER BY record_id
    """

    conn = psycopg2.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
    )
    try:
        df = pd.read_sql_query(query, conn)
    finally:
        conn.close()

    validate_training_dataframe(df)

    if expected_version is not None:
        versions = set(df["dataset_version"].unique())
        if versions != {expected_version}:
            raise ValueError(f"Niespójna wersja datasetu: {versions}, oczekiwano: {expected_version}")

    X = df[FEATURE_COLUMNS].copy()
    y = df[TARGET_COLUMN].copy()
    return X, y, df


if __name__ == "__main__":
    X, y, full_df = load_training_data(expected_version="california-housing-v1")
    print(f"Wczytano {len(full_df)} rekordów jako {os.getenv('TRAINER_PGUSER', 'trainer_role')}.")
    print("X shape:", X.shape, "| y shape:", y.shape)
