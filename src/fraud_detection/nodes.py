import json
import platform
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import optuna
import pandas as pd
from sklearn.datasets import fetch_openml
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

from fraud_detection.schema import FEATURES


def load_data(data_path: str) -> pd.DataFrame:
    path = Path(data_path)
    if path.exists():
        return pd.read_csv(path)
    dataset = fetch_openml(data_id=1597, as_frame=True)
    frame = dataset.frame
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    frame.to_csv(temporary, index=False)
    temporary.replace(path)
    return frame


def split_data(frame: pd.DataFrame, seed: int):
    train, remaining = train_test_split(
        frame, test_size=0.3, stratify=frame["Class"], random_state=seed)
    validation, test = train_test_split(
        remaining, test_size=0.5, stratify=remaining["Class"], random_state=seed)
    return train, validation, test


def optimize(train, validation, params):
    if not 1 <= params["n_trials"] <= 10 or params["timeout"] <= 0:
        raise ValueError("n_trials doit être entre 1 et 10 et timeout > 0")
    if not 0 < params["threshold"] < 1:
        raise ValueError("Seuil invalide")
    counts = train["Class"].value_counts()
    fixed = dict(tree_method="hist", device="cpu", random_state=params["seed"],
                 n_jobs=params["n_jobs"], scale_pos_weight=float(counts[0] / counts[1]),
                 objective="binary:logistic", eval_metric="aucpr")

    def objective(trial):
        chosen = dict(
            max_depth=trial.suggest_int("max_depth", 3, 6),
            learning_rate=trial.suggest_float("learning_rate", 0.03, 0.2, log=True),
            min_child_weight=trial.suggest_float("min_child_weight", 1, 10),
            subsample=trial.suggest_float("subsample", 0.7, 1.0),
            colsample_bytree=trial.suggest_float("colsample_bytree", 0.7, 1.0),
            reg_lambda=trial.suggest_float("reg_lambda", 1, 10, log=True))
        model = XGBClassifier(**fixed, **chosen, n_estimators=600, early_stopping_rounds=30)
        model.fit(train[FEATURES], train["Class"],
                  eval_set=[(validation[FEATURES], validation["Class"])], verbose=False)
        trial.set_user_attr("n_estimators", model.best_iteration + 1)
        return float(average_precision_score(
            validation["Class"], model.predict_proba(validation[FEATURES])[:, 1]))

    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=params["seed"]))
    study.optimize(objective, n_trials=params["n_trials"], timeout=params["timeout"])
    return {
        "hyperparameters": {**fixed, **study.best_params,
                            "n_estimators": study.best_trial.user_attrs["n_estimators"]},
        "validation_average_precision": study.best_value,
        "trials": [{"number": t.number, "value": t.value, "params": t.params,
                    "n_estimators": t.user_attrs.get("n_estimators"),
                    "duration_seconds": t.duration.total_seconds()} for t in study.trials],
    }


def train_final(train, selection):
    model = XGBClassifier(**selection["hyperparameters"])
    model.fit(train[FEATURES], train["Class"])
    return model


def evaluate(model, test, threshold):
    scores = model.predict_proba(test[FEATURES])[:, 1]
    predictions = scores >= threshold
    target = test["Class"]
    return {
        "average_precision": float(average_precision_score(target, scores)),
        "roc_auc": float(roc_auc_score(target, scores)),
        "precision": float(precision_score(target, predictions, zero_division=0)),
        "recall": float(recall_score(target, predictions, zero_division=0)),
        "f1": float(f1_score(target, predictions, zero_division=0)),
        "confusion_matrix": confusion_matrix(target, predictions, labels=[0, 1]).tolist(),
        "test_rows": len(test), "test_frauds": int(target.sum()),
    }


def save_artifacts(model, selection, metrics, train, validation, test, params):
    directory = Path(params["artifact_dir"])
    directory.mkdir(parents=True, exist_ok=True)
    created = datetime.now(timezone.utc)
    metadata = {
        "model_version": created.strftime("%Y%m%dT%H%M%S%fZ"),
        "created_at": created.isoformat(), "python_version": platform.python_version(),
        "features": FEATURES,
        "threshold": params["threshold"], "score_calibrated": False,
        "dataset": {"openml_id": 1597, "name": "ULB Credit Card Fraud Detection"},
        "seed": params["seed"],
        "split": {name: {"rows": len(frame), "frauds": int(frame["Class"].sum())}
                  for name, frame in [("train", train), ("validation", validation), ("test", test)]},
        "training_parameters": params,
        "versions": {name: version(name) for name in ["xgboost-cpu", "scikit-learn", "pandas", "optuna", "kedro"]},
        **selection,
    }
    model.save_model(directory / "model.ubj")
    for name, value in [("metadata", metadata), ("metrics", metrics)]:
        (directory / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n")
    (directory / "example_transaction.json").write_text(
        json.dumps(test.iloc[0][FEATURES].to_dict(), indent=2) + "\n")
    return str(directory)
