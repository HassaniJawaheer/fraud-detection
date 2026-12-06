import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from xgboost import XGBClassifier

from fraud_detection.api import app, load_model
from fraud_detection.nodes import split_data
from fraud_detection.schema import FEATURES, Transaction, feature_frame, prepare_data


@pytest.fixture
def transaction():
    return {name: 0.0 for name in FEATURES}


@pytest.fixture
def model_dir(tmp_path, transaction):
    frame = pd.DataFrame([transaction, {name: 1.0 for name in FEATURES}])
    model = XGBClassifier(n_estimators=2, max_depth=1, n_jobs=1, tree_method="hist")
    model.fit(frame, [0, 1])
    model.save_model(tmp_path / "model.ubj")
    metadata = {"features": FEATURES, "threshold": 0.5, "model_version": "test-only"}
    (tmp_path / "metadata.json").write_text(json.dumps(metadata))
    return tmp_path


def test_feature_order(transaction):
    transaction["V1"] = 3.0
    frame = feature_frame(dict(reversed(list(transaction.items()))), FEATURES)
    assert list(frame.columns) == FEATURES
    assert frame.iloc[0]["V1"] == 3.0
    with pytest.raises(ValueError):
        feature_frame(transaction, list(reversed(FEATURES)))


def test_prepare_data(transaction):
    frame = pd.DataFrame([{**transaction, "Class": 0}, {**transaction, "Class": 1}])
    assert list(prepare_data(frame).columns) == FEATURES + ["Class"]
    for invalid in [frame.drop(columns="V1"), frame.assign(V1=np.nan),
                    frame.assign(Class=2), frame.assign(Amount=-1), frame.assign(V1=np.inf)]:
        with pytest.raises(ValueError):
            prepare_data(invalid)


def test_stratified_split(transaction):
    frame = pd.DataFrame([{**transaction, "Class": i % 10 == 0} for i in range(1000)])
    train, validation, test = split_data(frame, 42)
    assert [len(train), len(validation), len(test)] == [700, 150, 150]
    assert [int(f.Class.sum()) for f in (train, validation, test)] == [70, 15, 15]
    assert not (set(train.index) & set(validation.index) or set(train.index) & set(test.index)
                or set(validation.index) & set(test.index))


def test_model_loading_and_prediction(model_dir, transaction):
    model, metadata = load_model(model_dir)
    score = float(model.predict_proba(feature_frame(transaction, metadata["features"]))[0, 1])
    assert 0 <= score <= 1
    metadata["features"].reverse()
    (model_dir / "metadata.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError):
        load_model(model_dir)
    with pytest.raises(FileNotFoundError):
        load_model(model_dir / "missing")


def test_api(model_dir, transaction, monkeypatch):
    monkeypatch.setenv("MODEL_DIR", str(model_dir))
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/model/info").json()["features"] == FEATURES
        response = client.post("/predict", json=transaction)
        assert response.status_code == 200
        prediction = response.json()
        assert 0 <= prediction["fraud_score"] <= 1
        assert prediction["is_fraud"] == (prediction["fraud_score"] >= 0.5)
        assert prediction["model_version"] == "test-only"
        for invalid in [{}, {**transaction, "extra": 1}, {**transaction, "V1": "wrong"},
                        {**transaction, "Amount": -1}, {**transaction, "V1": True}]:
            assert client.post("/predict", json=invalid).status_code == 422
        assert client.get("/health").status_code == 200


@pytest.mark.parametrize("value", [float("inf"), float("nan"), "1", True])
def test_non_numeric_or_non_finite_input(transaction, value):
    with pytest.raises(ValidationError):
        Transaction(**{**transaction, "V1": value})


def test_real_artifact_if_available():
    directory = Path("artifacts")
    if not (directory / "model.ubj").exists():
        pytest.skip("Exécuter kedro run pour vérifier le modèle réel")
    model, metadata = load_model(directory)
    transaction = Transaction(**json.loads((directory / "example_transaction.json").read_text()))
    score = model.predict_proba(feature_frame(transaction.model_dump(), metadata["features"]))[0, 1]
    assert 0 <= score <= 1
