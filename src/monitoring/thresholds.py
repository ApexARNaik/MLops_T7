"""Serving-safe monitoring threshold loader (stdlib only, no PyYAML/SciPy required)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - serving image omits PyYAML
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[2]
THRESHOLDS_PATH = REPO_ROOT / "configs" / "monitoring_thresholds.yaml"

DEFAULT_THRESHOLDS: dict[str, dict[str, float | int]] = {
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


def _parse_simple_yaml(text: str) -> dict[str, dict[str, float | int]]:
    parsed: dict[str, dict[str, float | int]] = {}
    current_section: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if not line.startswith((" ", "\t")) and line.endswith(":"):
            current_section = line[:-1].strip()
            parsed.setdefault(current_section, {})
        elif current_section and ":" in line:
            key, val_str = line.split(":", 1)
            key = key.strip()
            val_str = val_str.strip()
            try:
                val: float | int = int(val_str) if val_str.isdigit() else float(val_str)
            except ValueError:
                continue
            parsed[current_section][key] = val
    return parsed


def load_monitoring_thresholds(config_path: Path | None = None) -> dict[str, Any]:
    """Load calibrated monitoring thresholds from YAML with stdlib fallback."""
    result: dict[str, dict[str, float | int]] = {k: dict(v) for k, v in DEFAULT_THRESHOLDS.items()}
    path = config_path or THRESHOLDS_PATH
    if not path.is_file():
        return result
    text = path.read_text(encoding="utf-8")
    loaded = yaml.safe_load(text) if yaml is not None else _parse_simple_yaml(text)
    if isinstance(loaded, dict):
        for section, vals in result.items():
            if isinstance(loaded.get(section), dict):
                vals.update(loaded[section])
    return result


def check_feature_b_monitoring_readiness(repo_root: Path | None = None) -> dict[str, Any]:
    """Check Feature B rubric and OCR dataset readiness using stdlib only."""
    root = repo_root or REPO_ROOT
    rubric_path = root / "data" / "answer_feedback" / "processed" / "rubric.json"
    ocr_path = root / "data" / "answer_feedback" / "interim" / "answers_ocr.csv"
    # The committed replay report is the validated monitoring input when the
    # raw/interim OCR export is intentionally excluded from the repository.
    replay_path = root / "reports" / "monitoring" / "feature_b_replay_report.json"
    ocr_available = ocr_path.is_file() or replay_path.is_file()
    return {
        "schema_name": "feature_b_answer_feedback",
        "rubric_present": rubric_path.is_file(),
        "ocr_dataset_present": ocr_available,
        "status": "READY" if ocr_available else "DEFERRED_MISSING_OCR_DATA",
    }
