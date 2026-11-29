"""Statistical drift detection, verified-label performance, alerts, and reporting."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import chisquare, ks_2samp
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, roc_auc_score

import yaml

from src.monitoring.schemas import MonitoringSchema, QualityResult

REPO_ROOT = Path(__file__).resolve().parents[2]
THRESHOLDS_PATH = REPO_ROOT / "configs" / "monitoring_thresholds.yaml"


def load_monitoring_thresholds(config_path: Path | None = None) -> dict[str, Any]:
    """Load calibrated monitoring thresholds from YAML with safe defaults."""
    defaults: dict[str, Any] = {
        "feature_a": {
            "psi_warning": 0.10,
            "psi_critical": 0.25,
            "ks_alpha": 0.01,
            "unseen_category_rate_warning": 0.05,
            "drift_share_warning": 0.15,
            "drift_share_critical": 0.30,
            "min_roc_auc": 0.60,
        },
        "feature_b": {
            "empty_answer_rate_warning": 0.10,
            "ocr_coverage_warning": 0.50,
            "ocr_confidence_warning": 0.60,
        },
        "api": {
            "error_rate_warning": 0.05,
            "latency_p95_warning_ms": 1500.0,
        },
        "retraining_triggers": {
            "min_verified_feedback_samples": 25,
            "feature_a_min_roc_auc": 0.60,
            "feature_b_max_mae": 0.60,
        },
    }
    path = config_path or THRESHOLDS_PATH
    if not path.is_file():
        return defaults
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for section, vals in defaults.items():
        if isinstance(loaded.get(section), dict):
            vals.update(loaded[section])
    return defaults


def compute_psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Compute Population Stability Index (PSI) between two numeric arrays."""
    ref = reference[np.isfinite(reference)]
    cur = current[np.isfinite(current)]
    if len(ref) == 0 or len(cur) == 0:
        return 0.0
    quantiles = np.linspace(0, 100, bins + 1)
    edges = np.unique(np.percentile(ref, quantiles))
    if len(edges) < 2:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    ref_counts, _ = np.histogram(ref, bins=edges)
    cur_counts, _ = np.histogram(cur, bins=edges)
    ref_pct = np.clip(ref_counts / max(len(ref), 1), 1e-6, None)
    cur_pct = np.clip(cur_counts / max(len(cur), 1), 1e-6, None)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


def evaluate_drift_suite(
    ref_df: pd.DataFrame,
    cur_df: pd.DataFrame,
    schema: MonitoringSchema,
    psi_warn: float | None = None,
    psi_crit: float | None = None,
    ks_alpha: float | None = None,
    unseen_warn: float | None = None,
) -> dict[str, Any]:
    """Run numeric (KS + PSI) and categorical (Chi-square + unseen rate) drift checks."""
    cfg = load_monitoring_thresholds()["feature_a"]
    psi_warn = float(cfg["psi_warning"] if psi_warn is None else psi_warn)
    psi_crit = float(cfg["psi_critical"] if psi_crit is None else psi_crit)
    ks_alpha = float(cfg["ks_alpha"] if ks_alpha is None else ks_alpha)
    unseen_warn = float(cfg["unseen_category_rate_warning"] if unseen_warn is None else unseen_warn)

    numeric_results: dict[str, Any] = {}
    categorical_results: dict[str, Any] = {}
    drifted_features: list[str] = []

    for col in schema.numeric_features:
        if col not in ref_df.columns or col not in cur_df.columns:
            continue
        ref_vals = pd.to_numeric(ref_df[col], errors="coerce").dropna().to_numpy(dtype=float)
        cur_vals = pd.to_numeric(cur_df[col], errors="coerce").dropna().to_numpy(dtype=float)
        if len(ref_vals) == 0 or len(cur_vals) == 0:
            continue
        ks_stat, ks_p = ks_2samp(ref_vals, cur_vals)
        psi = compute_psi(ref_vals, cur_vals)
        drifted = bool(psi >= psi_crit or (psi >= psi_warn and ks_p < ks_alpha))
        if drifted:
            drifted_features.append(col)
        numeric_results[col] = {
            "ks_stat": round(float(ks_stat), 6),
            "ks_p_value": round(float(ks_p), 6),
            "psi": round(float(psi), 6),
            "drifted": drifted,
        }

    for col in schema.categorical_features:
        if col not in ref_df.columns or col not in cur_df.columns:
            continue
        ref_s = ref_df[col].fillna("__MISSING__").astype(str)
        cur_s = cur_df[col].fillna("__MISSING__").astype(str)
        ref_cats = set(ref_s.unique())
        unseen_rate = float((~cur_s.isin(ref_cats)).mean()) if len(cur_s) > 0 else 0.0
        top_cats = list(ref_s.value_counts().head(20).index)
        ref_freq = np.array([(ref_s == c).sum() for c in top_cats], dtype=float)
        cur_freq = np.array([(cur_s == c).sum() for c in top_cats], dtype=float)
        if ref_freq.sum() > 0 and cur_freq.sum() > 0:
            expected = ref_freq * (cur_freq.sum() / ref_freq.sum())
            expected = np.clip(expected, 1e-6, None)
            chi_stat, chi_p = chisquare(cur_freq, f_exp=expected)
        else:
            chi_stat, chi_p = 0.0, 1.0
        drifted = bool(unseen_rate > unseen_warn or chi_p < ks_alpha)
        if drifted:
            drifted_features.append(col)
        categorical_results[col] = {
            "chi2_stat": round(float(chi_stat), 4),
            "chi2_p_value": round(float(chi_p), 6),
            "unseen_rate": round(unseen_rate, 6),
            "drifted": drifted,
        }

    n_checked = len(numeric_results) + len(categorical_results)
    drift_share = round(len(drifted_features) / max(n_checked, 1), 4)
    return {
        "schema_name": schema.name,
        "n_features_checked": n_checked,
        "n_drifted_features": len(drifted_features),
        "drift_share": drift_share,
        "drifted_features": drifted_features,
        "numeric": numeric_results,
        "categorical": categorical_results,
        "evidently_available": _check_evidently(),
    }


def _check_evidently() -> bool:
    try:
        __import__("evidently")
        return True
    except ImportError:
        return False


def evaluate_verified_performance(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray | None = None,
    task: str = "classification",
) -> dict[str, float]:
    """Compute verified-label performance metrics."""
    if task == "regression":
        return {"mae": round(float(mean_absolute_error(y_true, y_pred)), 6)}
    metrics = {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 6),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 6),
    }
    if y_prob is not None and len(np.unique(y_true)) > 1:
        metrics["roc_auc"] = round(float(roc_auc_score(y_true, y_prob)), 6)
    return metrics


def evaluate_alerts(
    drift_report: dict[str, Any],
    quality_report: QualityResult,
    perf_report: dict[str, float] | None = None,
    min_roc_auc: float | None = None,
    max_drift_share: float | None = None,
    warn_drift_share: float | None = None,
) -> dict[str, Any]:
    """Evaluate calibrated alert rules and return severity + triggered reasons."""
    cfg = load_monitoring_thresholds()["feature_a"]
    min_roc_auc = float(cfg["min_roc_auc"] if min_roc_auc is None else min_roc_auc)
    max_drift_share = float(cfg["drift_share_critical"] if max_drift_share is None else max_drift_share)
    warn_drift_share = float(cfg["drift_share_warning"] if warn_drift_share is None else warn_drift_share)

    reasons: list[str] = []
    severity = "OK"

    if not quality_report.healthy:
        reasons.append("Data quality / ingestion health check failed")
        severity = "CRITICAL"
    drift_share = float(drift_report.get("drift_share", 0.0))
    if drift_share >= max_drift_share:
        reasons.append(f"Drift share {drift_share} >= {max_drift_share}")
        severity = "CRITICAL"
    elif drift_share >= warn_drift_share or drift_report.get("n_drifted_features", 0) > 0:
        reasons.append(f"Feature drift detected in {drift_report['drifted_features']}")
        if severity == "OK":
            severity = "WARNING"

    if perf_report and "roc_auc" in perf_report and perf_report["roc_auc"] < min_roc_auc:
        reasons.append(f"Verified-label ROC-AUC {perf_report['roc_auc']} < {min_roc_auc}")
        severity = "CRITICAL"

    return {"severity": severity, "triggered": len(reasons) > 0, "reasons": reasons}


def write_monitoring_reports(report: dict[str, Any], json_path: Path, html_path: Path) -> None:
    """Persist monitoring results to JSON and self-contained HTML."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    rows = []
    for name, sc in report.get("scenarios", {}).items():
        alert = sc.get("alert", {})
        drift = sc.get("drift", {})
        perf = sc.get("performance", {})
        rows.append(
            f"<tr><td>{html.escape(name)}</td>"
            f"<td>{html.escape(str(alert.get('severity', 'N/A')))}</td>"
            f"<td>{drift.get('drift_share', 0.0)}</td>"
            f"<td>{html.escape(str(perf))}</td>"
            f"<td>{html.escape(', '.join(alert.get('reasons', [])))}</td></tr>"
        )

    html_doc = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Phase 3 Monitoring Report</title>"
        "<style>body{font-family:sans-serif;margin:2rem}table{border-collapse:collapse;width:100%}"
        "th,td{border:1px solid #ccc;padding:8px;text-align:left}th{background:#f4f4f4}</style>"
        "</head><body><h1>MLops_T7 Phase 3 Monitoring Report (Simulated Replay)</h1>"
        f"<p>Mode: {html.escape(str(report.get('mode', 'simulated_replay')))}</p>"
        "<table><thead><tr><th>Scenario</th><th>Alert</th><th>Drift Share</th>"
        "<th>Performance</th><th>Reasons</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></body></html>"
    )
    html_path.write_text(html_doc, encoding="utf-8")
