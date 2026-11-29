"""Reproducible Feature A challenger retraining pipeline using DVC data and MLflow."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.common.params import get_seed, load_params
from src.hobby_learning.train import FEATURE_COLUMNS, TARGET_COLUMN

REPO_ROOT = Path(__file__).resolve().parents[2]


def _git_commit_short() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
    except Exception:
        return "unknown"


def retrain_feature_a_challenger(
    events_path: Path | None = None,
    output_dir: Path | None = None,
    log_mlflow: bool = True,
) -> dict[str, Any]:
    """Train a reproducible Feature A challenger on chronological events.csv split."""
    params = load_params()
    seed = get_seed()
    test_size = float(params.get("hobby_learning", {}).get("test_size", 0.2))

    events_file = events_path or (REPO_ROOT / "data" / "hobby_learning" / "processed" / "events.csv")
    if not events_file.is_file():
        raise FileNotFoundError(f"Feature A events.csv not found at {events_file}")

    df = pd.read_csv(events_file).sort_values("order_id").reset_index(drop=True)
    split_idx = int(len(df) * (1.0 - test_size))
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()

    x_train = train_df[FEATURE_COLUMNS]
    y_train = train_df[TARGET_COLUMN].to_numpy(dtype=int)
    x_test = test_df[FEATURE_COLUMNS]
    y_test = test_df[TARGET_COLUMN].to_numpy(dtype=int)

    pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "clf",
                HistGradientBoostingClassifier(
                    max_iter=120,
                    learning_rate=0.08,
                    max_depth=6,
                    random_state=seed,
                ),
            ),
        ]
    )
    pipeline.fit(x_train, y_train)

    y_prob = pipeline.predict_proba(x_test)[:, 1]
    y_pred = (y_prob >= 0.5).astype(int)

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 6),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 6),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 6),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 6),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 6),
        "brier_score": round(float(brier_score_loss(y_test, y_prob)), 6),
    }

    out_dir = output_dir or (REPO_ROOT / "models" / "hobby_learning")
    out_dir.mkdir(parents=True, exist_ok=True)
    model_path = out_dir / "challenger_model.joblib"
    meta_path = out_dir / "challenger_metadata.json"
    joblib.dump(pipeline, model_path)

    mlflow_run_id: str | None = None
    if log_mlflow:
        mlflow_run_id = _log_challenger_to_mlflow(pipeline, x_test.head(5), metrics, seed, out_dir)

    metadata = {
        "model_name": "study-assistant-learning-challenger",
        "model_version": "2.0.0-challenger",
        "model_type": "HistGradientBoostingClassifier",
        "seed": seed,
        "git_commit": _git_commit_short(),
        "mlflow_run_id": mlflow_run_id,
        "dataset_identifier": "data/hobby_learning/processed/events.csv",
        "split": f"chronological_order_id_test_size_{test_size}",
        "n_train_samples": int(len(train_df)),
        "n_test_samples": int(len(test_df)),
        "features": FEATURE_COLUMNS,
        "target_column": TARGET_COLUMN,
        "metrics": metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "auto_promoted": False,
    }
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def _log_challenger_to_mlflow(
    pipeline: Any,
    sample_input: pd.DataFrame,
    metrics: dict[str, float],
    seed: int,
    out_dir: Path,
) -> str | None:
    try:
        import mlflow
        import mlflow.sklearn

        uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(REPO_ROOT / 'mlflow_A.db').as_posix()}")
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("hobby_learning")
        with mlflow.start_run(run_name="feature_a_challenger_hgb") as run:
            mlflow.log_params({"model_type": "HistGradientBoostingClassifier", "seed": seed, "max_iter": 120})
            mlflow.log_metrics(metrics)
            mlflow.sklearn.log_model(
                sk_model=pipeline,
                name="model",
                input_example=sample_input.astype(float),
                serialization_format="cloudpickle",
            )
            return run.info.run_id
    except Exception as exc:
        print(f"MLflow challenger logging note: {exc}")
        return None


if __name__ == "__main__":
    meta = retrain_feature_a_challenger()
    print("Challenger trained:", meta["model_version"], "metrics:", meta["metrics"])
