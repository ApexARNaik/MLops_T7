"""Unit tests for Phase 3 monitoring schemas, drift, alerts, and Feature B readiness."""

import numpy as np
import pandas as pd

from src.monitoring.drift import (
    evaluate_alerts,
    evaluate_drift_suite,
    evaluate_verified_performance,
)
from src.monitoring.replay import check_feature_b_monitoring_readiness
from src.monitoring.schemas import (
    FEATURE_A_CANDIDATE_SCHEMA,
    FEATURE_A_SERVING_SCHEMA,
    FEATURE_B_SCHEMA,
    validate_dataframe_quality,
)


def test_monitoring_schemas_keep_distributions_separate():
    assert set(FEATURE_A_SERVING_SCHEMA.numeric_features) != set(
        FEATURE_A_CANDIDATE_SCHEMA.numeric_features
    )
    assert "qid" in FEATURE_B_SCHEMA.categorical_features


def test_data_quality_and_drift_alerts():
    rng = np.random.default_rng(42)
    n = 200
    ref = pd.DataFrame(
        {
            "user_prev_count": rng.integers(1, 50, n),
            "user_prev_accuracy": rng.uniform(0.5, 0.9, n),
            "user_prev_attempts_mean": rng.uniform(1.0, 2.0, n),
            "user_prev_hints_mean": rng.uniform(0.0, 0.5, n),
            "user_skill_prev_count": rng.integers(0, 20, n),
            "user_skill_prev_accuracy": rng.uniform(0.5, 0.9, n),
            "n_skill_components": rng.integers(1, 3, n),
            "skill_name": ["Algebra"] * n,
        }
    )

    clean = ref.copy()
    q_clean = validate_dataframe_quality(clean, FEATURE_A_CANDIDATE_SCHEMA)
    assert q_clean.healthy is True
    d_clean = evaluate_drift_suite(ref, clean, FEATURE_A_CANDIDATE_SCHEMA)
    assert d_clean["drift_share"] == 0.0
    a_clean = evaluate_alerts(d_clean, q_clean)
    assert a_clean["severity"] == "OK"

    shifted = ref.copy()
    shifted["user_prev_accuracy"] = shifted["user_prev_accuracy"] - 0.45
    shifted["user_prev_hints_mean"] = shifted["user_prev_hints_mean"] + 3.0
    shifted["skill_name"] = "UNSEEN_SKILL"
    d_shift = evaluate_drift_suite(ref, shifted, FEATURE_A_CANDIDATE_SCHEMA)
    assert d_shift["n_drifted_features"] >= 2
    a_shift = evaluate_alerts(d_shift, q_clean)
    assert a_shift["severity"] in {"WARNING", "CRITICAL"}


def test_verified_performance_and_feature_b_readiness():
    y_true = np.array([0, 1, 1, 0])
    y_pred = np.array([0, 1, 0, 0])
    y_prob = np.array([0.1, 0.9, 0.4, 0.2])
    cls_m = evaluate_verified_performance(y_true, y_pred, y_prob, task="classification")
    assert cls_m["accuracy"] == 0.75
    assert "roc_auc" in cls_m

    reg_m = evaluate_verified_performance(
        np.array([1.0, 2.0]), np.array([1.5, 1.5]), task="regression"
    )
    assert reg_m["mae"] == 0.5

    b_status = check_feature_b_monitoring_readiness()
    assert b_status["rubric_present"] is True
    assert b_status["status"] in {"READY", "DEFERRED_MISSING_OCR_DATA"}
