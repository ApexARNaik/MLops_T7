"""Explicit candidate-to-production model promotion with quality-gate checks."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def promote_candidate(
    candidate_model: Path,
    candidate_meta: Path,
    target_model: Path,
    target_meta: Path,
    min_f1: float = 0.75,
    max_mae: float = 0.65,
) -> dict:
    """Promote a validated candidate artifact to production serving path."""
    meta = json.loads(candidate_meta.read_text(encoding="utf-8"))
    metrics = meta.get("metrics", {})
    if "f1" in metrics and float(metrics["f1"]) < min_f1:
        raise ValueError(f"Candidate F1 {metrics['f1']} below threshold {min_f1}")
    cv = metrics.get("cv_5fold", {})
    if "mean_mae" in cv and float(cv["mean_mae"]) > max_mae:
        raise ValueError(f"Candidate MAE {cv['mean_mae']} exceeds threshold {max_mae}")

    shutil.copy2(candidate_model, target_model)
    shutil.copy2(candidate_meta, target_meta)
    return meta
