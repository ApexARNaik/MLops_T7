"""Champion vs Challenger comparison, promotion gates, versioning, rollback, and audit trails."""

from __future__ import annotations

import csv
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from src.common.params import load_params
from src.hobby_learning.train import FEATURE_COLUMNS, TARGET_COLUMN

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST_PATH = REPO_ROOT / "models" / "hobby_learning" / "governance_manifest.json"
DEFAULT_AUDIT_PATH = REPO_ROOT / "reports" / "phase3" / "governance_audit_trail.jsonl"


def _git_commit_short() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
    except Exception:
        return "unknown"


def _manifest_path(path: Path | None = None) -> Path:
    if path is not None:
        return path
    env_p = os.getenv("GOVERNANCE_MANIFEST_PATH", "").strip()
    return Path(env_p) if env_p else DEFAULT_MANIFEST_PATH


def _audit_path(path: Path | None = None) -> Path:
    if path is not None:
        return path
    env_p = os.getenv("GOVERNANCE_AUDIT_PATH", "").strip()
    return Path(env_p) if env_p else DEFAULT_AUDIT_PATH


def append_audit_event(event: dict[str, Any], audit_path: Path | None = None) -> dict[str, Any]:
    target = _audit_path(audit_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), **event}
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return entry


def load_audit_trail(audit_path: Path | None = None, limit: int = 50) -> list[dict[str, Any]]:
    target = _audit_path(audit_path)
    if not target.is_file():
        return []
    items: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return items[-limit:]


def load_governance_manifest(manifest_path: Path | None = None) -> dict[str, Any]:
    target = _manifest_path(manifest_path)
    if target.is_file():
        return json.loads(target.read_text(encoding="utf-8"))
    return {
        "feature_a_serving_champion": {
            "model_name": "study-assistant-learning-model",
            "model_version": "1.0.0",
            "artifact_path": "models/learning_model.joblib",
            "schema": "MOOCCubeX",
            "preserved": True,
        },
        "feature_a_candidate_active": {
            "model_name": "LogisticRegression",
            "model_version": "1.0.0-assistments",
            "artifact_path": "models/hobby_learning/logistic_regression.joblib",
        },
        "previous_approved_versions": [
            {
                "model_name": "LogisticRegression",
                "model_version": "1.0.0-assistments",
                "artifact_path": "models/hobby_learning/logistic_regression.joblib",
            }
        ],
        "feature_b_status": "DEFERRED_MISSING_OCR_DATA",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def _save_manifest(manifest: dict[str, Any], manifest_path: Path | None = None) -> None:
    target = _manifest_path(manifest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    target.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def _eval_binary_classifier(model: Any, x_test: pd.DataFrame, y_test: Any) -> dict[str, float]:
    y_prob = model.predict_proba(x_test)[:, 1]
    y_pred = (y_prob >= 0.5).astype(int)
    return {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 6),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 6),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 6),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 6),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 6),
        "brier_score": round(float(brier_score_loss(y_test, y_prob)), 6),
    }


def evaluate_promotion_gates(
    champion_metrics: dict[str, float],
    challenger_metrics: dict[str, float],
    *,
    artifact_loads: bool = True,
    contract_passed: bool = True,
    no_leakage: bool = True,
    quality_healthy: bool = True,
    lineage_complete: bool = True,
    reviewer_approved: bool = False,
) -> dict[str, Any]:
    """Evaluate Feature A promotion gates (Section E2). Never auto-promotes without reviewer."""
    roc_delta = round(challenger_metrics["roc_auc"] - champion_metrics["roc_auc"], 6)
    f1_delta = round(challenger_metrics["f1_score"] - champion_metrics["f1_score"], 6)

    checks = {
        "artifact_loads": artifact_loads,
        "contract_passed": contract_passed,
        "no_leakage": no_leakage,
        "quality_healthy": quality_healthy,
        "primary_roc_auc_min_0_65": challenger_metrics["roc_auc"] >= 0.65,
        "primary_f1_min_0_75": challenger_metrics["f1_score"] >= 0.75,
        "non_regression_roc_auc": roc_delta >= -0.005,
        "non_regression_f1": f1_delta >= -0.01,
        "lineage_complete": lineage_complete,
        "reviewer_approved": reviewer_approved,
    }
    technical_gates_passed = all(v for k, v in checks.items() if k != "reviewer_approved")
    eligible_for_promotion = technical_gates_passed

    if not technical_gates_passed:
        decision = "REJECTED"
        reason = "One or more technical promotion gates failed."
    elif reviewer_approved:
        decision = "PROMOTED"
        reason = "All technical gates passed and reviewer approved promotion."
    else:
        decision = "HOLD_PENDING_REVIEW"
        reason = "All technical gates passed; awaiting explicit reviewer approval (no auto-promotion)."

    return {
        "decision": decision,
        "eligible_for_promotion": eligible_for_promotion,
        "technical_gates_passed": technical_gates_passed,
        "roc_auc_delta": roc_delta,
        "f1_delta": f1_delta,
        "checks": checks,
        "reason": reason,
    }


def compare_feature_a_champion_challenger(
    *,
    events_path: Path | None = None,
    champion_path: Path | None = None,
    challenger_path: Path | None = None,
    challenger_meta_path: Path | None = None,
    report_dir: Path | None = None,
    reviewer_approved: bool = False,
) -> dict[str, Any]:
    """Compare Feature A champion vs challenger on the same frozen chronological split."""
    params = load_params()
    test_size = float(params.get("hobby_learning", {}).get("test_size", 0.2))
    events_file = events_path or (REPO_ROOT / "data" / "hobby_learning" / "processed" / "events.csv")
    champ_file = champion_path or (REPO_ROOT / "models" / "hobby_learning" / "logistic_regression.joblib")
    chal_file = challenger_path or (REPO_ROOT / "models" / "hobby_learning" / "challenger_model.joblib")
    chal_meta_file = challenger_meta_path or (REPO_ROOT / "models" / "hobby_learning" / "challenger_metadata.json")

    if not events_file.is_file() or not champ_file.is_file() or not chal_file.is_file():
        raise FileNotFoundError("Events dataset, champion model, or challenger model not found.")

    df = pd.read_csv(events_file).sort_values("order_id").reset_index(drop=True)
    split_idx = int(len(df) * (1.0 - test_size))
    test_df = df.iloc[split_idx:].copy()
    x_test = test_df[FEATURE_COLUMNS]
    y_test = test_df[TARGET_COLUMN].to_numpy(dtype=int)

    champ_model = joblib.load(champ_file)
    chal_model = joblib.load(chal_file)
    champ_metrics = _eval_binary_classifier(champ_model, x_test, y_test)
    chal_metrics = _eval_binary_classifier(chal_model, x_test, y_test)

    chal_meta = json.loads(chal_meta_file.read_text(encoding="utf-8")) if chal_meta_file.is_file() else {}
    gates = evaluate_promotion_gates(
        champ_metrics,
        chal_metrics,
        lineage_complete=bool(chal_meta.get("mlflow_run_id") or chal_meta.get("git_commit")),
        reviewer_approved=reviewer_approved,
    )

    comparison = {
        "feature": "A",
        "evaluation_split": f"chronological_order_id_test_size_{test_size}",
        "n_test_samples": int(len(test_df)),
        "git_commit": _git_commit_short(),
        "data_version": "data/hobby_learning.dvc",
        "champion": {
            "model_name": "LogisticRegression",
            "model_version": "1.0.0-assistments",
            "artifact_path": str(champ_file.relative_to(REPO_ROOT)).replace("\\", "/"),
            "metrics": champ_metrics,
        },
        "challenger": {
            "model_name": chal_meta.get("model_name", "study-assistant-learning-challenger"),
            "model_version": chal_meta.get("model_version", "2.0.0-challenger"),
            "mlflow_run_id": chal_meta.get("mlflow_run_id"),
            "artifact_path": str(chal_file.relative_to(REPO_ROOT)).replace("\\", "/"),
            "metrics": chal_metrics,
        },
        "promotion_gates": gates,
        "feature_b": {
            "champion_version": "1.0.0",
            "challenger_version": None,
            "decision": "DEFERRED_MISSING_OCR_DATA",
        },
    }

    out_dir = report_dir or (REPO_ROOT / "reports" / "phase3")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "model_comparison.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    csv_path = out_dir / "model_comparison.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "feature",
                "champion_version",
                "challenger_version",
                "primary_metric",
                "champion_val",
                "challenger_val",
                "decision",
            ]
        )
        writer.writerow(
            [
                "Feature A",
                comparison["champion"]["model_version"],
                comparison["challenger"]["model_version"],
                "ROC-AUC / F1",
                f"{champ_metrics['roc_auc']} / {champ_metrics['f1_score']}",
                f"{chal_metrics['roc_auc']} / {chal_metrics['f1_score']}",
                gates["decision"],
            ]
        )
        writer.writerow(["Feature B", "1.0.0", "N/A", "MAE", "baseline", "deferred", "DEFERRED_MISSING_OCR_DATA"])

    md_text = f"""# Phase 3 Champion vs Challenger Comparison

- **Evaluation Split:** `{comparison["evaluation_split"]}` (`n={comparison["n_test_samples"]}`)
- **Git Commit:** `{comparison["git_commit"]}`
- **DVC Data Version:** `{comparison["data_version"]}`
- **Challenger MLflow Run ID:** `{comparison["challenger"]["mlflow_run_id"]}`

| Feature | Champion | Challenger | Primary Metric | Champion Result | Challenger Result | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| Feature A | `{comparison["champion"]["model_version"]}` | `{comparison["challenger"]["model_version"]}` | ROC-AUC / F1 | {champ_metrics["roc_auc"]} / {champ_metrics["f1_score"]} | {chal_metrics["roc_auc"]} / {chal_metrics["f1_score"]} | **{gates["decision"]}** |
| Feature B | `1.0.0` | `N/A` | MAE | baseline | deferred | DEFERRED_MISSING_OCR_DATA |

## Gate Summary
- **Technical Gates Passed:** `{gates["technical_gates_passed"]}`
- **ROC-AUC Delta:** `{gates["roc_auc_delta"]:+}`
- **F1 Delta:** `{gates["f1_delta"]:+}`
- **Reason:** {gates["reason"]}
- **Production Serving Model (`models/learning_model.joblib`):** Preserved untouched.
"""
    (out_dir / "model_comparison.md").write_text(md_text, encoding="utf-8")
    return comparison


def rollback_model_version(
    *,
    target_version: str,
    reason: str,
    approver: str,
    manifest_path: Path | None = None,
    audit_path: Path | None = None,
) -> dict[str, Any]:
    """Roll back active candidate manifest to a previously approved version with audit logging."""
    manifest = load_governance_manifest(manifest_path)
    previous = manifest.get("previous_approved_versions", [])
    match = next((v for v in previous if v.get("model_version") == target_version), None)
    if match is None:
        raise ValueError(f"Approved version '{target_version}' not found in rollback history.")

    prev_active = manifest.get("feature_a_candidate_active")
    manifest["feature_a_candidate_active"] = match
    _save_manifest(manifest, manifest_path)

    audit_entry = append_audit_event(
        {
            "action": "ROLLBACK",
            "feature": "A",
            "from_version": (prev_active or {}).get("model_version"),
            "to_version": target_version,
            "reason": reason,
            "approver": approver,
        },
        audit_path=audit_path,
    )
    return {"manifest": manifest, "audit_entry": audit_entry}
