"""Serving-safe governance manifest, audit trail, and rollback store (stdlib only)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST_PATH = REPO_ROOT / "models" / "hobby_learning" / "governance_manifest.json"
DEFAULT_AUDIT_PATH = REPO_ROOT / "reports" / "phase3" / "governance_audit_trail.jsonl"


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


def save_governance_manifest(manifest: dict[str, Any], manifest_path: Path | None = None) -> None:
    target = _manifest_path(manifest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    target.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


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
    save_governance_manifest(manifest, manifest_path)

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
