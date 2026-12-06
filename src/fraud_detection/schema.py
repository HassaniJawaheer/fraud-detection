from typing import Annotated

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, create_model

FEATURES = [*[f"V{i}" for i in range(1, 29)], "Amount"]
FiniteNumber = Annotated[float, Field(strict=True, allow_inf_nan=False)]
NonnegativeNumber = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=0)]

Transaction = create_model(
    "Transaction",
    __config__=ConfigDict(extra="forbid"),
    **{name: (NonnegativeNumber if name == "Amount" else FiniteNumber, ...)
       for name in FEATURES},
)


class Prediction(BaseModel):
    fraud_score: float = Field(ge=0, le=1, description="Score XGBoost non calibré")
    is_fraud: bool
    model_version: str


def feature_frame(values: dict, features: list[str]) -> pd.DataFrame:
    if features != FEATURES:
        raise ValueError("Ordre des features incompatible")
    return pd.DataFrame([[values[name] for name in features]], columns=features)


def prepare_data(frame: pd.DataFrame) -> pd.DataFrame:
    if set(frame.columns) != set(FEATURES + ["Class"]):
        raise ValueError("Colonnes inattendues")
    frame = frame[FEATURES + ["Class"]].apply(pd.to_numeric, errors="raise")
    if not np.isfinite(frame.to_numpy()).all():
        raise ValueError("Valeurs manquantes ou non finies")
    if set(frame["Class"].unique()) != {0, 1}:
        raise ValueError("Class doit contenir 0 et 1")
    if (frame[["Amount"]] < 0).any().any():
        raise ValueError("Amount doit être positif ou nul")
    frame["Class"] = frame["Class"].astype(int)
    return frame
