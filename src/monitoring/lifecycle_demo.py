"""End-to-end simulated Phase 3 lifecycle demonstration (replay -> drift -> alert -> retrain -> gate -> rollback)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.hobby_learning.retrain_challenger import retrain_feature_a_challenger
from src.monitoring.feedback_store import evaluate_retraining_triggers
from src.monitoring.governance import (
    append_audit_event,
    compare_feature_a_champion_challenger,
    load_governance_manifest,
    rollback_model_version,
)
from src.monitoring.replay import run_feature_a_replay

REPO_ROOT = Path(__file__).resolve().parents[2]


def run_lifecycle_demo(report_dir: Path | None = None) -> dict[str, Any]:
    """Execute one complete controlled Phase 3 lifecycle and record audit evidence."""
    out_dir = report_dir or (REPO_ROOT / "reports" / "phase3")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Replay & Drift Detection
    replay = run_feature_a_replay(log_mlflow=False)
    ctrl_alert = replay["scenarios"]["stable_control_batch"]["alert"]
    drift_alert = replay["scenarios"]["controlled_covariate_shift"]["alert"]

    # 2. Retraining Trigger Decisions
    synthetic_trigger = evaluate_retraining_triggers(
        feature="A",
        drift_detected=True,
        is_controlled_synthetic=True,
    )
    verified_trigger = evaluate_retraining_triggers(
        feature="A",
        drift_detected=True,
        is_controlled_synthetic=False,
        verified_feedback_count=30,
    )

    # 3. Reproducible Challenger Retraining (MLflow + DVC)
    challenger_meta = retrain_feature_a_challenger(log_mlflow=True)

    # 4. Champion vs Challenger Evaluation & Promotion Gate (no auto-promotion)
    comparison = compare_feature_a_champion_challenger(reviewer_approved=False)
    gate_decision = comparison["promotion_gates"]["decision"]

    append_audit_event(
        {
            "action": "LIFECYCLE_EVALUATION",
            "feature": "A",
            "challenger_version": challenger_meta["model_version"],
            "mlflow_run_id": challenger_meta["mlflow_run_id"],
            "decision": gate_decision,
            "production_model_preserved": True,
        }
    )

    # 5. Isolated Rollback Drill between two distinct candidate versions (2.0.0-challenger -> 1.0.0-assistments)
    import tempfile

    from src.monitoring.governance_store import save_governance_manifest

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_manifest = Path(tmp_dir) / "isolated_manifest.json"
        tmp_audit = Path(tmp_dir) / "isolated_audit.jsonl"
        isolated_manifest = load_governance_manifest()
        isolated_manifest["feature_a_candidate_active"] = {
            "model_name": challenger_meta["model_name"],
            "model_version": challenger_meta["model_version"],
            "artifact_path": "models/hobby_learning/challenger_model.joblib",
        }
        isolated_manifest["previous_approved_versions"] = [
            {
                "model_name": "LogisticRegression",
                "model_version": "1.0.0-assistments",
                "artifact_path": "models/hobby_learning/logistic_regression.joblib",
            },
            {
                "model_name": challenger_meta["model_name"],
                "model_version": challenger_meta["model_version"],
                "artifact_path": "models/hobby_learning/challenger_model.joblib",
            },
        ]
        save_governance_manifest(isolated_manifest, tmp_manifest)
        rollback_res = rollback_model_version(
            target_version="1.0.0-assistments",
            reason="Isolated Phase 3 rollback drill between distinct candidate versions",
            approver="phase3-lifecycle-demo",
            manifest_path=tmp_manifest,
            audit_path=tmp_audit,
        )

    report = {
        "mode": "simulated_end_to_end_lifecycle",
        "step_1_replay_control_alert": ctrl_alert,
        "step_2_replay_drift_alert": drift_alert,
        "step_3_trigger_synthetic": synthetic_trigger,
        "step_4_trigger_verified": verified_trigger,
        "step_5_challenger": {
            "model_version": challenger_meta["model_version"],
            "mlflow_run_id": challenger_meta["mlflow_run_id"],
            "metrics": challenger_meta["metrics"],
        },
        "step_6_comparison_gate": comparison["promotion_gates"],
        "step_7_rollback_drill": rollback_res["audit_entry"],
        "production_model_preserved": True,
    }

    (out_dir / "lifecycle_demo_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md = f"""# Phase 3 Simulated Lifecycle Demonstration Report

1. **Replay (Stable Control Batch):** Severity `{ctrl_alert["severity"]}` (triggered={ctrl_alert["triggered"]})
2. **Replay (Controlled Covariate Shift):** Severity `{drift_alert["severity"]}` — Reasons: {", ".join(drift_alert["reasons"])}
3. **Retraining Trigger (Controlled Synthetic Drift):** `{synthetic_trigger["decision"]}` — {synthetic_trigger["reason"]}
4. **Retraining Trigger (Verified Feedback >= 25):** `{verified_trigger["decision"]}` — {verified_trigger["reason"]}
5. **Challenger Retraining:** Version `{challenger_meta["model_version"]}`, MLflow Run `{challenger_meta["mlflow_run_id"]}`, ROC-AUC `{challenger_meta["metrics"]["roc_auc"]}`, F1 `{challenger_meta["metrics"]["f1_score"]}`
6. **Champion vs Challenger Gate:** `{gate_decision}` — {comparison["promotion_gates"]["reason"]}
7. **Isolated Rollback Drill:** Rolled back `{rollback_res["audit_entry"]["from_version"]}` → `{rollback_res["audit_entry"]["to_version"]}` (`action={rollback_res["audit_entry"]["action"]}`, approver=`{rollback_res["audit_entry"]["approver"]}`)
8. **Production Model (`models/learning_model.joblib`):** Preserved untouched.
"""
    (out_dir / "lifecycle_demo_report.md").write_text(md, encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_lifecycle_demo()
    print(
        "Lifecycle demo completed:",
        "gate=",
        res["step_6_comparison_gate"]["decision"],
        "rollback=",
        res["step_7_rollback_drill"]["to_version"],
    )
