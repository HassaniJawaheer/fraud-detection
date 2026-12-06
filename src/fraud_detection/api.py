import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from xgboost import XGBClassifier

from fraud_detection.schema import FEATURES, Prediction, Transaction, feature_frame


def load_model(directory: Path):
    metadata = json.loads((directory / "metadata.json").read_text())
    if metadata["features"] != FEATURES:
        raise ValueError("Features des métadonnées incompatibles")
    if not 0 < metadata["threshold"] < 1 or not metadata["model_version"]:
        raise ValueError("Métadonnées invalides")
    model = XGBClassifier(n_jobs=int(os.getenv("MODEL_N_JOBS", "2")))
    model.load_model(directory / "model.ubj")
    if model.get_booster().feature_names != FEATURES:
        raise ValueError("Features du modèle incompatibles")
    return model, metadata


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.model, app.state.metadata = load_model(Path(os.getenv("MODEL_DIR", "artifacts")))
    yield


app = FastAPI(title="Détection de fraude", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "model_version": app.state.metadata["model_version"]}


@app.get("/model/info")
def model_info():
    return app.state.metadata


@app.post("/predict", response_model=Prediction)
def predict(transaction: Transaction):
    metadata = app.state.metadata
    frame = feature_frame(transaction.model_dump(), metadata["features"])
    score = float(app.state.model.predict_proba(frame)[0, 1])
    return Prediction(fraud_score=score, is_fraud=score >= metadata["threshold"],
                      model_version=metadata["model_version"])
