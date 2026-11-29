"""Feature B champion-vs-challenger evaluation, promotion gate, and isolated rollback drill."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd

from src.monitoring.feedback_store import evaluate_retraining_triggers
from src.monitoring.governance_store import load_governance_manifest, rollback_model_version, save_governance_manifest

REPO_ROOT = Path(__file__).resolve().parents[2]


def evaluate_feature_b_governance(
    comparison_csv: Path | None = None,
    report_dir: Path | None = None,
) -> dict[str, Any]:
    """Compare Feature B champion (TF-IDF Ridge) vs challenger (GBR) and run isolated rollback."""
    comp_file = comparison_csv or (REPO_ROOT / "docs" / "model_comparison_results.csv")
    if not comp_file.is_file():
        raise FileNotFoundError(f"Feature B comparison table not found: {comp_file}")

    df = pd.read_csv(comp_file)
    champ_row = df[df["model_name"] == "baseline_tfidf_ridge"].iloc[0]
    chal_row = df[df["model_name"] == "candidate_gradient_boosting"].iloc[0]

    champ_mae = float(str(champ_row["MAE"]).split("±")[0].strip())
    chal_mae = float(str(chal_row["MAE"]).split("±")[0].strip())
    champ_rmse = float(str(champ_row["RMSE"]).split("±")[0].strip())
    chal_rmse = float(str(chal_row["RMSE"]).split("±")[0].strip())
    champ_w05 = str(champ_row["Within_0.5_Acc"]).strip()
    chal_w05 = str(chal_row["Within_0.5_Acc"]).strip()
    mae_delta = round(chal_mae - champ_mae, 6)

    # Promotion gate: challenger must not regress MAE vs champion
    passed = mae_delta <= 0.0
    decision = "PROMOTE_ELIGIBLE" if passed else "REJECTED"
    reason = (
        "Challenger improved or matched champion MAE on student-grouped 5-fold CV."
        if passed
        else f"Rejected: candidate_gradient_boosting MAE ({chal_mae:.4f}) > baseline_tfidf_ridge ({champ_mae:.4f}, delta={mae_delta:+.4f})."
    )

    trigger_ocr = evaluate_retraining_triggers(feature="B", ocr_healthy=False)
    trigger_mae = evaluate_retraining_triggers(feature="B", ocr_healthy=True, verified_mae=0.65)

    # Isolated rollback drill between distinct Feature B versions
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_manifest = Path(tmp_dir) / "fb_manifest.json"
        tmp_audit = Path(tmp_dir) / "fb_audit.jsonl"
        manifest = load_governance_manifest()
        manifest["feature_a_candidate_active"] = {
            "model_name": "candidate_gradient_boosting",
            "model_version": "2.0.0-gbr-candidate",
            "artifact_path": "models/answer_feedback/answer_model.joblib",
        }
        manifest["previous_approved_versions"] = [
            {
                "model_name": "baseline_tfidf_ridge",
                "model_version": "1.0.0-tfidf-ridge",
                "artifact_path": "models/answer_model.joblib",
            },
            {
                "model_name": "candidate_gradient_boosting",
                "model_version": "2.0.0-gbr-candidate",
                "artifact_path": "models/answer_feedback/answer_model.joblib",
            },
        ]
        save_governance_manifest(manifest, tmp_manifest)
        rollback_res = rollback_model_version(
            target_version="1.0.0-tfidf-ridge",
            reason="Isolated Feature B rollback drill after candidate MAE regression",
            approver="phase3-feature-b-governance",
            manifest_path=tmp_manifest,
            audit_path=tmp_audit,
        )

    result = {
        "feature": "B",
        "evaluation_protocol": "5-fold GroupKFold (grouped by student_id, n=568, 50 students)",
        "champion": {
            "model_name": "baseline_tfidf_ridge",
            "model_version": "1.0.0",
            "mlflow_run_id": str(champ_row.get("run_id", "")),
            "mae_mean": round(champ_mae, 4),
            "rmse_mean": round(champ_rmse, 4),
            "within_0_5_acc": champ_w05,
        },
        "challenger": {
            "model_name": "candidate_gradient_boosting",
            "model_version": "2.0.0-gbr-candidate",
            "mlflow_run_id": str(chal_row.get("run_id", "")),
            "mae_mean": round(chal_mae, 4),
            "rmse_mean": round(chal_rmse, 4),
            "within_0_5_acc": chal_w05,
        },
        "mae_delta": mae_delta,
        "decision": decision,
        "reason": reason,
        "retraining_triggers": {
            "ocr_drop_rule": trigger_ocr,
            "verified_mae_degradation_rule": trigger_mae,
        },
        "isolated_rollback_drill": rollback_res["audit_entry"],
        "production_model_preserved": True,
    }

    out_dir = report_dir or (REPO_ROOT / "reports" / "phase3")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "feature_b_comparison.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    md = f"""# Feature B Champion vs Challenger & Governance Report

- **Evaluation Protocol:** `{result["evaluation_protocol"]}`
- **Champion (`baseline_tfidf_ridge`):** MAE `{result["champion"]["mae_mean"]}`, RMSE `{result["champion"]["rmse_mean"]}`, Within-0.5 `{result["champion"]["within_0_5_acc"]}`
- **Challenger (`candidate_gradient_boosting`):** MAE `{result["challenger"]["mae_mean"]}`, RMSE `{result["challenger"]["rmse_mean"]}`, Within-0.5 `{result["challenger"]["within_0_5_acc"]}`
- **MAE Delta:** `{mae_delta:+.4f}`
- **Gate Decision:** **{decision}** — {reason}
- **Isolated Rollback Drill:** `{rollback_res["audit_entry"]["from_version"]}` → `{rollback_res["audit_entry"]["to_version"]}`
- **Production Model (`models/answer_model.joblib`):** Preserved untouched.
"""
    (out_dir / "feature_b_comparison.md").write_text(md, encoding="utf-8")
    return result


if __name__ == "__main__":
    res = evaluate_feature_b_governance()
    print("Feature B governance completed:", res["decision"], "rollback:", res["isolated_rollback_drill"]["to_version"])
