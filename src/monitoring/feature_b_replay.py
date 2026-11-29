"""Feature B (Answer Feedback) student-grouped historical replay, OCR monitoring, and drift suite."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.common.params import get_seed
from src.monitoring.drift import (
    evaluate_alerts,
    evaluate_drift_suite,
    evaluate_verified_performance,
    load_monitoring_thresholds,
    write_monitoring_reports,
)
from src.monitoring.schemas import FEATURE_B_SCHEMA, validate_dataframe_quality

REPO_ROOT = Path(__file__).resolve().parents[2]
FEATURE_B_MODEL_FEATURES = [
    "tfidf_cos",
    "coverage",
    "max_point_hit",
    "n_words",
    "log_words",
    "question_mean_mark",
    "max_mark",
]


def _ocr_quality_metrics(
    batch: pd.DataFrame, ocr_conf_warn: float, empty_warn: float, cov_warn: float
) -> dict[str, Any]:
    n_rows = int(len(batch))
    non_missing = batch[batch["is_missing"] == 0] if "is_missing" in batch.columns else batch
    ocr_coverage = round(float(len(non_missing) / max(n_rows, 1)), 4)
    empty_rate = round(float((batch["n_words"] <= 0).mean()) if "n_words" in batch.columns and n_rows else 0.0, 4)
    conf_series = pd.to_numeric(batch.get("ocr_conf"), errors="coerce").dropna()
    mean_conf = round(float(conf_series.mean()), 4) if len(conf_series) else 0.0
    low_conf_rate = round(float((conf_series < ocr_conf_warn).mean()), 4) if len(conf_series) else 1.0
    ocr_healthy = bool(
        ocr_coverage >= cov_warn and empty_rate <= (1.0 - cov_warn) and mean_conf >= (ocr_conf_warn - 0.25)
    )
    return {
        "n_rows": n_rows,
        "ocr_coverage": ocr_coverage,
        "empty_answer_rate": empty_rate,
        "mean_ocr_conf": mean_conf,
        "low_conf_rate": low_conf_rate,
        "ocr_healthy": ocr_healthy,
        "empty_warning_triggered": empty_rate > empty_warn,
        "coverage_warning_triggered": ocr_coverage < cov_warn,
        "confidence_warning_triggered": mean_conf < ocr_conf_warn,
    }


def _evaluate_feature_b_alert(
    drift: dict[str, Any],
    quality_dict: dict[str, Any],
    perf: dict[str, float],
    ocr_stats: dict[str, Any],
    max_mae: float,
) -> dict[str, Any]:
    reasons: list[str] = []
    severity = "OK"

    if not quality_dict.get("healthy", True):
        reasons.append("Feature B schema/data-quality check failed")
        severity = "CRITICAL"
    if ocr_stats["coverage_warning_triggered"]:
        reasons.append(f"OCR coverage {ocr_stats['ocr_coverage']} below warning threshold")
        if severity == "OK":
            severity = "WARNING"
    if ocr_stats["empty_warning_triggered"]:
        reasons.append(f"Empty answer rate {ocr_stats['empty_answer_rate']} above warning threshold")
        if severity == "OK":
            severity = "WARNING"
    if ocr_stats["confidence_warning_triggered"]:
        reasons.append(f"Mean OCR confidence {ocr_stats['mean_ocr_conf']} below threshold")
        if severity == "OK":
            severity = "WARNING"
    if drift.get("drift_share", 0.0) >= 0.30:
        reasons.append(f"Feature B drift share {drift['drift_share']} >= 0.30")
        severity = "CRITICAL"
    elif drift.get("n_drifted_features", 0) > 0:
        reasons.append(f"Feature B drift detected in {drift['drifted_features']}")
        if severity == "OK":
            severity = "WARNING"
    if perf.get("mae", 0.0) > max_mae:
        reasons.append(f"Verified-label MAE {perf['mae']} > {max_mae}")
        severity = "CRITICAL"

    return {"severity": severity, "triggered": len(reasons) > 0, "reasons": reasons}


def run_feature_b_replay(
    features_path: Path | None = None,
    model_path: Path | None = None,
    report_dir: Path | None = None,
    log_mlflow: bool = True,
) -> dict[str, Any]:
    """Run student-grouped historical replay and controlled drift scenarios for Feature B."""
    seed = get_seed()
    cfg = load_monitoring_thresholds()
    fb_cfg = cfg["feature_b"]
    max_mae = float(cfg["retraining_triggers"]["feature_b_max_mae"])

    feat_file = features_path or (REPO_ROOT / "data" / "answer_feedback" / "processed" / "features.csv")
    cand_model_file = model_path or (REPO_ROOT / "models" / "answer_feedback" / "answer_model.joblib")
    if not cand_model_file.is_file():
        cand_model_file = REPO_ROOT / "models" / "answer_model.joblib"
    out_dir = report_dir or (REPO_ROOT / "reports" / "monitoring")

    if not feat_file.is_file() or not cand_model_file.is_file():
        raise FileNotFoundError("Feature B features.csv or model not found for replay.")

    df = pd.read_csv(feat_file)
    students = sorted(df["student_id"].unique())
    split_idx = max(1, int(0.6 * len(students)))
    ref_students = set(students[:split_idx])
    cur_students = set(students[split_idx:])

    ref_df = df[df["student_id"].isin(ref_students)].copy()
    cur_df = df[df["student_id"].isin(cur_students)].copy()
    stable_ctrl = ref_df.sample(n=min(150, len(ref_df)), random_state=seed).copy()

    # Controlled Feature B drift scenarios (explicitly simulated)
    ocr_deg = cur_df.copy()
    ocr_deg["ocr_conf"] = np.clip(ocr_deg["ocr_conf"].fillna(0.45) - 0.30, 0.0, 1.0)

    empty_surge = cur_df.copy()
    rng = np.random.default_rng(seed)
    mask = rng.random(len(empty_surge)) < 0.40
    empty_surge.loc[mask, ["tfidf_cos", "coverage", "max_point_hit", "n_words", "log_words"]] = 0.0
    empty_surge.loc[mask, "is_missing"] = 1

    tfidf_shift = cur_df.copy()
    tfidf_shift["tfidf_cos"] = np.clip(tfidf_shift["tfidf_cos"] + 0.35, 0.0, 1.0)
    tfidf_shift["n_words"] = tfidf_shift["n_words"] + 120
    tfidf_shift["log_words"] = np.log1p(tfidf_shift["n_words"])

    model = joblib.load(cand_model_file)
    scenarios: dict[str, Any] = {}
    for name, batch in [
        ("stable_control_batch", stable_ctrl),
        ("student_grouped_replay", cur_df),
        ("controlled_ocr_degradation", ocr_deg),
        ("controlled_empty_answer_surge", empty_surge),
        ("controlled_tfidf_text_shift", tfidf_shift),
    ]:
        quality = validate_dataframe_quality(batch, FEATURE_B_SCHEMA)
        drift = evaluate_drift_suite(ref_df, batch, FEATURE_B_SCHEMA)
        preds = np.clip(model.predict(batch), 0.0, batch["max_mark"].to_numpy())
        y_true = batch["mark"].to_numpy(dtype=float)
        perf = evaluate_verified_performance(y_true, preds, task="regression")
        perf["within_0_5_accuracy"] = round(float((np.abs(y_true - preds) <= 0.5).mean()), 4)
        ocr_stats = _ocr_quality_metrics(
            batch,
            ocr_conf_warn=float(fb_cfg["ocr_confidence_warning"]),
            empty_warn=float(fb_cfg["empty_answer_rate_warning"]),
            cov_warn=float(fb_cfg["ocr_coverage_warning"]),
        )
        # Keep base alert evaluator compatible while adding Feature B OCR checks
        _ = evaluate_alerts(drift, quality)
        alert = _evaluate_feature_b_alert(drift, quality.to_dict(), perf, ocr_stats, max_mae=max_mae)
        scenarios[name] = {
            "quality": quality.to_dict(),
            "ocr": ocr_stats,
            "drift": drift,
            "performance": perf,
            "alert": alert,
        }

    report = {
        "mode": "simulated_student_grouped_replay",
        "feature": "answer_feedback_mendeley",
        "seed": seed,
        "reference_students": len(ref_students),
        "replay_students": len(cur_students),
        "reference_rows": int(len(ref_df)),
        "scenarios": scenarios,
    }
    write_monitoring_reports(
        report,
        out_dir / "feature_b_replay_report.json",
        out_dir / "feature_b_replay_report.html",
    )

    if log_mlflow:
        _log_feature_b_replay_mlflow(report, out_dir)

    return report


def _log_feature_b_replay_mlflow(report: dict[str, Any], out_dir: Path) -> None:
    try:
        import mlflow

        uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(REPO_ROOT / 'mlflow_B.db').as_posix()}")
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("answer_feedback_monitoring")
        with mlflow.start_run(run_name="feature_b_student_grouped_replay"):
            mlflow.log_params(
                {
                    "mode": report["mode"],
                    "reference_students": report["reference_students"],
                    "replay_students": report["replay_students"],
                }
            )
            for name, sc in report["scenarios"].items():
                mlflow.log_metric(f"{name}_mae", sc["performance"]["mae"])
                mlflow.log_metric(f"{name}_drift_share", sc["drift"]["drift_share"])
            mlflow.log_artifact(str(out_dir / "feature_b_replay_report.json"))
            mlflow.log_artifact(str(out_dir / "feature_b_replay_report.html"))
    except Exception as exc:
        print(f"MLflow Feature B monitoring note: {exc}")


if __name__ == "__main__":
    rep = run_feature_b_replay()
    print("Feature B replay completed:", {k: v["alert"]["severity"] for k, v in rep["scenarios"].items()})
