"""Reproducible historical replay & controlled drift experiments (Phase 3)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.common.params import get_seed, load_params
from src.monitoring.drift import (
    evaluate_alerts,
    evaluate_drift_suite,
    evaluate_verified_performance,
    write_monitoring_reports,
)
from src.monitoring.schemas import (
    FEATURE_A_CANDIDATE_SCHEMA,
    FEATURE_B_SCHEMA,
    validate_dataframe_quality,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def run_feature_a_replay(
    events_path: Path | None = None,
    model_path: Path | None = None,
    report_dir: Path | None = None,
    log_mlflow: bool = True,
) -> dict[str, Any]:
    """Run chronological historical replay + controlled drift scenarios on Feature A."""
    params = load_params()
    seed = get_seed()
    rng = np.random.default_rng(seed)

    events_file = events_path or (REPO_ROOT / "data" / "hobby_learning" / "processed" / "events.csv")
    cand_model_file = model_path or (REPO_ROOT / "models" / "hobby_learning" / "logistic_regression.joblib")
    out_dir = report_dir or (REPO_ROOT / "reports" / "monitoring")

    if not events_file.is_file() or not cand_model_file.is_file():
        raise FileNotFoundError("Feature A events.csv or candidate model not found for replay.")

    df = pd.read_csv(events_file).sort_values("order_id").reset_index(drop=True)
    n = len(df)
    ref_df = df.iloc[: int(0.6 * n)].copy()
    stable_control = ref_df.sample(n=min(20000, len(ref_df)), random_state=seed).copy()
    replay_clean = df.iloc[int(0.6 * n) : int(0.8 * n)].copy()
    replay_late = df.iloc[int(0.8 * n) :].copy()

    # Controlled drift scenarios (explicitly simulated)
    cov_shift = replay_late.copy()
    cov_shift["user_prev_accuracy"] = np.clip(cov_shift["user_prev_accuracy"] - 0.35, 0.0, 1.0)
    cov_shift["user_prev_hints_mean"] = cov_shift["user_prev_hints_mean"] + 2.5

    missing_inj = replay_late.copy()
    mask = rng.random(len(missing_inj)) < 0.45
    missing_inj.loc[mask, "user_skill_prev_accuracy"] = np.nan

    cat_shift = replay_late.copy()
    cat_shift["skill_name"] = "UNSEEN_SYNTHETIC_SKILL"

    model = joblib.load(cand_model_file)
    feature_cols = list(FEATURE_A_CANDIDATE_SCHEMA.numeric_features)

    scenarios: dict[str, Any] = {}
    for name, batch in [
        ("stable_control_batch", stable_control),
        ("historical_window_1", replay_clean),
        ("historical_window_2", replay_late),
        ("controlled_covariate_shift", cov_shift),
        ("controlled_missingness_45pct", missing_inj),
        ("controlled_unseen_category", cat_shift),
    ]:
        quality = validate_dataframe_quality(batch, FEATURE_A_CANDIDATE_SCHEMA)
        drift = evaluate_drift_suite(ref_df, batch, FEATURE_A_CANDIDATE_SCHEMA)
        probs = model.predict_proba(batch[feature_cols])[:, 1]
        preds = (probs >= 0.5).astype(int)
        perf = evaluate_verified_performance(batch["correct"].to_numpy(), preds, probs)
        alert = evaluate_alerts(drift, quality, perf)
        scenarios[name] = {
            "quality": quality.to_dict(),
            "drift": drift,
            "performance": perf,
            "alert": alert,
        }

    report = {
        "mode": "simulated_historical_replay",
        "feature": "hobby_learning_assistments_candidate",
        "seed": seed,
        "params_source": "params.yaml" if params else "defaults",
        "reference_rows": int(len(ref_df)),
        "scenarios": scenarios,
    }
    write_monitoring_reports(
        report,
        out_dir / "feature_a_replay_report.json",
        out_dir / "feature_a_replay_report.html",
    )

    if log_mlflow:
        _log_replay_to_mlflow(report, out_dir)

    return report


def _log_replay_to_mlflow(report: dict[str, Any], out_dir: Path) -> None:
    try:
        import mlflow

        uri = os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow_A.db")
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("hobby_learning_monitoring")
        with mlflow.start_run(run_name="feature_a_historical_replay"):
            mlflow.log_param("mode", report["mode"])
            mlflow.log_param("reference_rows", report["reference_rows"])
            for name, sc in report["scenarios"].items():
                mlflow.log_metric(f"{name}_drift_share", sc["drift"]["drift_share"])
                if "roc_auc" in sc["performance"]:
                    mlflow.log_metric(f"{name}_roc_auc", sc["performance"]["roc_auc"])
            mlflow.log_artifact(str(out_dir / "feature_a_replay_report.json"))
            mlflow.log_artifact(str(out_dir / "feature_a_replay_report.html"))
    except Exception as exc:
        print(f"MLflow monitoring logging note: {exc}")


def check_feature_b_monitoring_readiness() -> dict[str, Any]:
    """Validate Feature B monitoring schema/rubric readiness; defer missing-data replay."""
    rubric_path = REPO_ROOT / "data" / "answer_feedback" / "processed" / "rubric.json"
    ocr_path = REPO_ROOT / "data" / "answer_feedback" / "interim" / "answers_ocr.csv"
    return {
        "schema_name": FEATURE_B_SCHEMA.name,
        "rubric_present": rubric_path.is_file(),
        "ocr_dataset_present": ocr_path.is_file(),
        "status": "READY" if ocr_path.is_file() else "DEFERRED_MISSING_OCR_DATA",
    }


def main() -> int:
    report = run_feature_a_replay()
    b_status = check_feature_b_monitoring_readiness()
    print("Feature A replay completed:", {k: v["alert"]["severity"] for k, v in report["scenarios"].items()})
    print("Feature B monitoring status:", b_status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
