from __future__ import annotations

import os
import joblib
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
MODEL_PATH = Path(ROOT_DIR / "models" / "model.pkl")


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


app = FastAPI(title="Lab 3 Housing Prediction API")
model = None


@app.on_event("startup")
def startup() -> None:
    global model
    model = joblib.load(MODEL_PATH)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "model_loaded": model is not None,
        "model_path": str(MODEL_PATH),
    }


@app.post("/predict", response_model=PredictResponse)
def predict(features: HousingFeatures) -> PredictResponse:
    if model is None:
        raise HTTPException(
            status_code=503,
            detail=f"Brak załadowanego modelu w {MODEL_PATH}.",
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
    return PredictResponse(
        request_id=str(uuid4()),
        predicted_med_house_val=prediction,
    )
