"""Privacy-safe verified feedback store, provenance checks, duplicate prevention, and triggers."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from src.monitoring.thresholds import load_monitoring_thresholds

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FEEDBACK_PATH = REPO_ROOT / "reports" / "phase3" / "feedback_history.jsonl"

_PROVENANCE_LOCK = Lock()
_ISSUED_PREDICTION_IDS: set[str] = set()
_ISSUED_ASSESSMENT_IDS: set[str] = set()
_EVALUATION_PROVENANCE: dict[tuple[str, str], dict[str, Any]] = {}


class DuplicateFeedbackError(ValueError):
    """Raised when feedback for the same prediction/assessment item is submitted twice."""


def register_issued_prediction(request_id: str) -> None:
    with _PROVENANCE_LOCK:
        _ISSUED_PREDICTION_IDS.add(request_id)


def register_issued_assessment(assessment_id: str) -> None:
    with _PROVENANCE_LOCK:
        _ISSUED_ASSESSMENT_IDS.add(assessment_id)


def register_evaluation_provenance(
    *, assessment_id: str, qid: str, estimated_mark: float, max_mark: float,
    model_name: str, model_version: str, user_id: int | None = None,
) -> None:
    with _PROVENANCE_LOCK:
        _EVALUATION_PROVENANCE[(assessment_id, qid)] = {
            "estimated_mark": round(float(estimated_mark), 4),
            "max_mark": round(float(max_mark), 4),
            "model_name": model_name,
            "model_version": str(model_version),
            "user_id": user_id,
        }


def get_evaluation_provenance(assessment_id: str, qid: str) -> dict[str, Any] | None:
    with _PROVENANCE_LOCK:
        record = _EVALUATION_PROVENANCE.get((assessment_id, qid))
        return dict(record) if record else None


def _feedback_path(path: Path | None = None) -> Path:
    if path is not None:
        return path
    env_path = os.getenv("FEEDBACK_HISTORY_PATH", "").strip()
    return Path(env_path) if env_path else DEFAULT_FEEDBACK_PATH


def _read_records(target: Path) -> list[dict[str, Any]]:
    if not target.is_file():
        return []
    records: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def _append_record(record: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    target = _feedback_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    return record


def record_feature_b_feedback(
    *,
    request_id: str,
    assessment_id: str,
    qid: str,
    estimated_mark: float,
    approved_mark: float,
    max_mark: float,
    model_name: str,
    model_version: str,
    provenance_verified: bool | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Record privacy-safe teacher approval/override with duplicate and provenance checks."""
    target = _feedback_path(path)
    with _PROVENANCE_LOCK:
        existing = _read_records(target)
        if any(
            r.get("feature") == "B" and r.get("assessment_id") == assessment_id and r.get("qid") == qid for r in existing
        ):
            raise DuplicateFeedbackError(f"Duplicate feedback for assessment '{assessment_id}' question '{qid}'.")

        is_verified = (
            provenance_verified if provenance_verified is not None else (assessment_id in _ISSUED_ASSESSMENT_IDS)
        )
        accepted = abs(float(estimated_mark) - float(approved_mark)) < 1e-6
        record = {
            "record_id": f"fb-b-{uuid.uuid4().hex[:12]}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "feature": "B",
            "request_id": request_id,
            "assessment_id": assessment_id,
            "qid": qid,
            "estimated_mark": round(float(estimated_mark), 4),
            "approved_mark": round(float(approved_mark), 4),
            "max_mark": round(float(max_mark), 4),
            "accepted": accepted,
            "provenance_verified": bool(is_verified),
            "verified_label": bool(is_verified),
            "model_name": model_name,
            "model_version": str(model_version),
        }
        return _append_record(record, path=target)


def record_feature_a_feedback(
    *,
    request_id: str,
    prediction_request_id: str,
    learner_id: str,
    target_problem_id: str,
    predicted_probability: float,
    actual_correct: int,
    model_name: str,
    model_version: str,
    provenance_verified: bool | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Record privacy-safe Feature A outcome with provenance check and duplicate prevention."""
    target = _feedback_path(path)
    existing = _read_records(target)
    if any(r.get("feature") == "A" and r.get("prediction_request_id") == prediction_request_id for r in existing):
        raise DuplicateFeedbackError(f"Duplicate feedback for prediction_request_id '{prediction_request_id}'.")

    with _PROVENANCE_LOCK:
        is_verified = (
            provenance_verified
            if provenance_verified is not None
            else (prediction_request_id in _ISSUED_PREDICTION_IDS)
        )

    learner_hash = hashlib.sha256(learner_id.encode("utf-8")).hexdigest()[:12]
    record = {
        "record_id": f"fb-a-{uuid.uuid4().hex[:12]}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "feature": "A",
        "request_id": request_id,
        "prediction_request_id": prediction_request_id,
        "learner_hash": learner_hash,
        "target_problem_id": target_problem_id,
        "predicted_probability": round(float(predicted_probability), 6),
        "actual_correct": int(actual_correct),
        "provenance_verified": bool(is_verified),
        "verified_label": bool(is_verified),
        "model_name": model_name,
        "model_version": str(model_version),
    }
    return _append_record(record, path=target)


def load_feedback_history(path: Path | None = None, limit: int = 100) -> dict[str, Any]:
    """Read auditable feedback history and compute privacy-safe aggregate stats."""
    records = _read_records(_feedback_path(path))
    fa = [r for r in records if r.get("feature") == "A"]
    fb = [r for r in records if r.get("feature") == "B"]
    fa_verified = [r for r in fa if r.get("verified_label")]
    fb_verified = [r for r in fb if r.get("verified_label")]
    fb_overrides = sum(1 for r in fb if not r.get("accepted", True))
    fa_acc = (
        round(
            sum(1 for r in fa_verified if (r.get("predicted_probability", 0.5) >= 0.5) == bool(r.get("actual_correct")))
            / len(fa_verified),
            4,
        )
        if fa_verified
        else None
    )

    return {
        "total_records": len(records),
        "feature_a_count": len(fa),
        "feature_b_count": len(fb),
        "verified_feature_a_count": len(fa_verified),
        "verified_feature_b_count": len(fb_verified),
        "feature_b_override_rate": round(fb_overrides / len(fb), 4) if fb else 0.0,
        "feature_a_verified_accuracy": fa_acc,
        "records": records[-limit:],
    }


def evaluate_retraining_triggers(
    *,
    feature: str,
    api_healthy: bool = True,
    schema_healthy: bool = True,
    ocr_healthy: bool = True,
    drift_detected: bool = False,
    is_controlled_synthetic: bool = False,
    verified_roc_auc: float | None = None,
    verified_mae: float | None = None,
    verified_feedback_count: int = 0,
) -> dict[str, Any]:
    """Evaluate explicit Phase 3 retraining trigger rules (Section D1)."""
    cfg = load_monitoring_thresholds()["retraining_triggers"]
    min_samples = int(cfg["min_verified_feedback_samples"])
    min_roc_auc = float(cfg["feature_a_min_roc_auc"])
    max_mae = float(cfg["feature_b_max_mae"])

    if not api_healthy:
        return {
            "feature": feature,
            "decision": "DO_NOT_RETRAIN",
            "should_retrain": False,
            "reason": "API outage or service error; investigate deployment before retraining.",
        }
    if not schema_healthy:
        return {
            "feature": feature,
            "decision": "DO_NOT_RETRAIN",
            "should_retrain": False,
            "reason": "Invalid schema or missing fields; fix ingestion/preprocessing first.",
        }
    if feature.upper() == "B" and not ocr_healthy:
        return {
            "feature": feature,
            "decision": "DO_NOT_RETRAIN",
            "should_retrain": False,
            "reason": "OCR coverage/confidence drop; investigate extraction before retraining scoring model.",
        }
    if is_controlled_synthetic:
        return {
            "feature": feature,
            "decision": "DEMO_ONLY_NO_PROMOTION",
            "should_retrain": False,
            "reason": "Controlled synthetic drift alert is for demonstration only; never promote on manipulated data.",
        }

    if feature.upper() == "A" and verified_roc_auc is not None and verified_roc_auc < min_roc_auc:
        return {
            "feature": feature,
            "decision": "TRIGGER_CHALLENGER_RETRAINING",
            "should_retrain": True,
            "reason": f"Verified ROC-AUC {verified_roc_auc:.4f} < {min_roc_auc:.4f}.",
        }
    if feature.upper() == "B" and verified_mae is not None and verified_mae > max_mae:
        return {
            "feature": feature,
            "decision": "TRIGGER_CHALLENGER_RETRAINING",
            "should_retrain": True,
            "reason": f"Verified MAE {verified_mae:.4f} > {max_mae:.4f}.",
        }
    if verified_feedback_count >= min_samples:
        return {
            "feature": feature,
            "decision": "TRIGGER_CHALLENGER_RETRAINING",
            "should_retrain": True,
            "reason": f"Sufficient verified feedback collected ({verified_feedback_count} >= {min_samples}).",
        }
    if drift_detected:
        return {
            "feature": feature,
            "decision": "COLLECT_LABELS_AND_EVALUATE",
            "should_retrain": False,
            "reason": "Input drift detected without sufficient verified labels; collect labels and schedule evaluation.",
        }
    return {
        "feature": feature,
        "decision": "NO_ACTION",
        "should_retrain": False,
        "reason": "No drift or verified-label degradation detected.",
    }
