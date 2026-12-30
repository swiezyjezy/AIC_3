from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import joblib
from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]

load_dotenv()

def resolve_model_path() -> Path:
    raw = os.getenv("MODEL_PATH")
    if not raw:
        return ROOT_DIR / "models" / "model.pkl"
    path = Path(raw)
    return path if path.is_absolute() else (ROOT_DIR / path)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class HousingFeatures(BaseModel):
    med_inc: float = Field(..., gt=0)
    house_age: float = Field(..., ge=0)
    ave_rooms: float = Field(..., gt=0)
    ave_bedrms: float = Field(..., gt=0)
    population: float = Field(..., gt=0)
    ave_occup: float = Field(..., gt=0)
    latitude: float = Field(..., ge=32.0, le=43.0)
    longitude: float = Field(..., ge=-125.0, le=-113.0)
    dataset_version: str = Field(default="california-housing-v1")


class PredictResponse(BaseModel):
    request_id: str
    predicted_med_house_val: float
    audit_logged: bool


class CosmosAuditLogger:
    def __init__(self) -> None:
        endpoint = os.getenv("COSMOS_ENDPOINT")
        database_name = os.getenv("COSMOS_DATABASE", "lab3_audit")
        container_name = os.getenv("COSMOS_CONTAINER", "prediction_logs")
        self.partition_key_field = os.getenv("COSMOS_PARTITION_KEY_FIELD", "dataset_version")

        if not endpoint:
            raise RuntimeError("Brak COSMOS_ENDPOINT w środowisku.")

        credential = DefaultAzureCredential()
        client = CosmosClient(url=endpoint, credential=credential)
        self.container = client.get_database_client(database_name).get_container_client(
            container_name
        )

    def write_audit(self, record: dict) -> None:
        # Wyłącznie create_item() — bez upsert_item(), aby zachować historię append-only
        self.container.create_item(body=record)


app = FastAPI(title="Lab 3 Housing Prediction API")
model = None
model_path: Path | None = None
audit_logger: CosmosAuditLogger | None = None
strict_audit = env_bool("COSMOS_STRICT_AUDIT", default=True)


@app.on_event("startup")
def startup() -> None:
    global model, model_path, audit_logger, strict_audit

    strict_audit = env_bool("COSMOS_STRICT_AUDIT", default=True)
    model_path = resolve_model_path()

    if model_path.is_file():
        model = joblib.load(model_path)

    try:
        audit_logger = CosmosAuditLogger()
    except Exception as exc:
        print(f"[WARN] Cosmos DB nie zainicjalizowany na starcie: {exc}")
        audit_logger = None


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "model_loaded": model is not None,
        "model_path": str(model_path) if model_path else None,
        "cosmos_ready": audit_logger is not None,
        "strict_audit": strict_audit,
    }


@app.post("/predict", response_model=PredictResponse)
def predict(features: HousingFeatures) -> PredictResponse:
    if model is None:
        raise HTTPException(
            status_code=503,
            detail=f"Brak załadowanego modelu w {model_path}.",
        )

    row = [[
        features.med_inc,
        features.house_age,
        features.ave_rooms,
        features.ave_bedrms,
        features.population,
        features.ave_occup,
        features.latitude,
        features.longitude,
    ]]

    prediction = float(model.predict(row)[0])
    request_id = str(uuid4())

    payload = features.model_dump(exclude={"dataset_version"})
    audit_item = {
        "id": request_id,
        "request_id": request_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": features.dataset_version,
        "features": payload,
        "predicted_med_house_val": prediction,
        "model_path": str(model_path) if model_path else None,
        "source": "fastapi-local",
    }

    if audit_logger is not None:
        partition_field = audit_logger.partition_key_field
        if partition_field not in audit_item:
            audit_item[partition_field] = features.dataset_version

    audit_logged = False
    if audit_logger is not None:
        try:
            audit_logger.write_audit(audit_item)
            audit_logged = True
        except CosmosHttpResponseError as exc:
            if strict_audit:
                raise HTTPException(
                    status_code=502,
                    detail=f"Błąd zapisu audytu do Cosmos DB: {exc.message}",
                ) from exc
            print(f"[WARN] Nie udało się zapisać logu do Cosmos DB: {exc.message}")
    elif strict_audit:
        raise HTTPException(
            status_code=503,
            detail="Audyt Cosmos DB jest wymagany, ale logger nie jest gotowy.",
        )

    return PredictResponse(
        request_id=request_id,
        predicted_med_house_val=prediction,
        audit_logged=audit_logged,
    )
