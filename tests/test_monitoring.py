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
    assert b_status["ocr_dataset_present"] is True
    assert b_status["status"] == "READY"


def test_monitoring_api_endpoints_and_prometheus(monkeypatch):
    monkeypatch.setenv("MONITORING_API_KEY", "")
    from fastapi.testclient import TestClient

    from src.api.main import app

    client = TestClient(app)
    r_sum = client.get("/api/v1/monitoring/summary")
    assert r_sum.status_code == 200
    body = r_sum.json()
    assert "live_api_metrics" in body
    assert "feature_b_monitoring" in body

    r_alerts = client.get("/api/v1/monitoring/alerts")
    assert r_alerts.status_code == 200
    alerts = r_alerts.json()["alerts"]
    if alerts:
        assert "alert_id" in alerts[0]
        assert "feature" in alerts[0]
        assert "resolution_status" in alerts[0]

    assert client.get("/api/v1/monitoring/feature-a").status_code == 200
    assert client.get("/api/v1/monitoring/feature-b").status_code == 200
    assert client.get("/api/v1/monitoring/performance").status_code == 200
    assert client.get("/api/v1/monitoring/system").status_code == 200

    r_prom = client.get("/metrics")
    assert r_prom.status_code == 200
    assert "http_requests_total" in r_prom.text
    assert "model_readiness" in r_prom.text

    monkeypatch.setenv("MONITORING_API_KEY", "secret-mon-key")
    assert client.get("/api/v1/monitoring/summary").status_code == 403
    assert (
        client.get("/api/v1/monitoring/summary", headers={"X-Monitoring-Key": "secret-mon-key"}).status_code
        == 200
    )


def test_calibrated_thresholds_and_privacy_safe_logging(caplog, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from src.api.main import app
    from src.monitoring.drift import load_monitoring_thresholds

    cfg = load_monitoring_thresholds()
    assert cfg["feature_a"]["psi_warning"] == 0.10
    assert cfg["feature_a"]["psi_critical"] == 0.25

    monkeypatch.setenv("FEEDBACK_HISTORY_PATH", str(tmp_path / "feedback.jsonl"))
    client = TestClient(app)
    secret_answer = "UNIQUE_RAW_STUDENT_ANSWER_TEXT_DO_NOT_LOG"
    secret_learner = "UNIQUE_LEARNER_PII_999"

    with caplog.at_level("INFO"):
        client.post(
            "/api/v1/answer-feedback/evaluate",
            json={"assessment_id": "a1", "answers": {"Q21": secret_answer}},
        )
        client.post(
            "/api/v1/hobby-learning/feedback",
            json={
                "prediction_request_id": "req-123",
                "learner_id": secret_learner,
                "target_problem_id": "P1",
                "predicted_probability": 0.8,
                "actual_correct": 1,
            },
        )
    assert secret_answer not in caplog.text
    assert secret_learner not in caplog.text


def test_feedback_triggers_governance_and_rollback(monkeypatch, tmp_path):
    monkeypatch.setenv("MONITORING_API_KEY", "")
    from fastapi.testclient import TestClient

    from src.api.main import app
    from src.monitoring.feedback_store import evaluate_retraining_triggers
    from src.monitoring.governance import evaluate_promotion_gates, rollback_model_version

    fb_file = tmp_path / "feedback_history.jsonl"
    manifest_file = tmp_path / "manifest.json"
    audit_file = tmp_path / "audit.jsonl"
    monkeypatch.setenv("FEEDBACK_HISTORY_PATH", str(fb_file))
    monkeypatch.setenv("GOVERNANCE_MANIFEST_PATH", str(manifest_file))
    monkeypatch.setenv("GOVERNANCE_AUDIT_PATH", str(audit_file))

    # Trigger rules
    assert evaluate_retraining_triggers(feature="A", api_healthy=False)["decision"] == "DO_NOT_RETRAIN"
    assert evaluate_retraining_triggers(feature="A", is_controlled_synthetic=True)["decision"] == "DEMO_ONLY_NO_PROMOTION"
    assert evaluate_retraining_triggers(feature="A", drift_detected=True)["decision"] == "COLLECT_LABELS_AND_EVALUATE"
    assert evaluate_retraining_triggers(feature="A", verified_feedback_count=30)["should_retrain"] is True
    assert evaluate_retraining_triggers(feature="B", ocr_healthy=False)["decision"] == "DO_NOT_RETRAIN"

    # Promotion gates: preserve 0.80 production ROC-AUC bar and never auto-promote
    champ = {"roc_auc": 0.66, "f1_score": 0.82}
    chal_prod_ready = {"roc_auc": 0.81, "f1_score": 0.84}
    chal_assistments = {"roc_auc": 0.72, "f1_score": 0.84}
    assert evaluate_promotion_gates(champ, chal_prod_ready, reviewer_approved=False)["decision"] == "HOLD_PENDING_REVIEW"
    assert evaluate_promotion_gates(champ, chal_prod_ready, reviewer_approved=True)["decision"] == "PROMOTED"
    assert evaluate_promotion_gates(champ, chal_assistments, reviewer_approved=True)["decision"] == "REJECTED"

    # Feedback provenance, duplicate prevention, and rollback security
    client = TestClient(app)
    r_rec = client.post(
        "/api/v1/hobby-learning/recommend",
        json={
            "learner_id": "learner-42",
            "subject": "Math",
            "topic": "Algebra",
            "hobby": "music",
            "target_problem_id": "P_1",
        },
    )
    assert r_rec.status_code == 422
    issued_req_id = r_rec.json()["request_id"]

    # A failed prediction must not be treated as an issued prediction.
    r_unver = client.post(
        "/api/v1/hobby-learning/feedback",
        json={
            "prediction_request_id": "unissued-req-999",
            "learner_id": "learner-42",
            "target_problem_id": "prob-1",
            "predicted_probability": 0.75,
            "actual_correct": 1,
        },
    )
    assert r_unver.status_code == 200
    assert r_unver.json()["verified_label"] is False

    # Failed /recommend request is not valid provenance.
    r_failed_fb = client.post(
        "/api/v1/hobby-learning/feedback",
        json={
            "prediction_request_id": issued_req_id,
            "learner_id": "learner-42",
            "target_problem_id": "prob-failed",
            "predicted_probability": 0.75,
            "actual_correct": 1,
        },
    )
    assert r_failed_fb.status_code == 200
    assert r_failed_fb.json()["verified_label"] is False

    # Verified provenance (issued by /recommend)
    r_success = client.post(
        "/api/v1/hobby-learning/recommend",
        json={
            "learner_id": "learner-42",
            "subject": "Mathematics",
            "topic": "ratios",
            "hobby": "Music",
            "target_problem_id": "P_1",
        },
    )
    assert r_success.status_code == 200
    issued_success_id = r_success.json()["request_id"]
    r_fb = client.post(
        "/api/v1/hobby-learning/feedback",
        json={
            "prediction_request_id": issued_success_id,
            "learner_id": "learner-42",
            "target_problem_id": "prob-1",
            "predicted_probability": 0.75,
            "actual_correct": 1,
        },
    )
    assert r_fb.status_code == 200
    assert r_fb.json()["verified_label"] is True
    assert "learner_hash" in r_fb.json()
    assert "learner-42" not in fb_file.read_text(encoding="utf-8")

    # Duplicate submission blocked with 409
    r_dup = client.post(
        "/api/v1/hobby-learning/feedback",
        json={
            "prediction_request_id": issued_success_id,
            "learner_id": "learner-42",
            "target_problem_id": "prob-1",
            "predicted_probability": 0.75,
            "actual_correct": 1,
        },
    )
    assert r_dup.status_code == 409

    r_hist = client.get("/api/v1/monitoring/feedback")
    assert r_hist.status_code == 200
    assert r_hist.json()["feature_a_count"] == 3
    assert r_hist.json()["verified_feature_a_count"] == 1

    r_trig = client.get("/api/v1/monitoring/retraining-triggers")
    assert r_trig.status_code == 200
    assert "feature_a" in r_trig.json()

    # Rollback fails closed without MONITORING_API_KEY
    monkeypatch.setenv("MONITORING_API_KEY", "test-required-key")
    r_rb_denied = client.post(
        "/api/v1/monitoring/governance/rollback",
        json={"target_version": "1.0.0-assistments", "reason": "Test", "approver": "qa"},
    )
    assert r_rb_denied.status_code == 403

    rb = rollback_model_version(
        target_version="1.0.0-assistments",
        reason="Test rollback",
        approver="qa-reviewer",
        manifest_path=manifest_file,
        audit_path=audit_file,
    )
    assert rb["audit_entry"]["action"] == "ROLLBACK"
    monkeypatch.setenv("MONITORING_API_KEY", "")
    assert client.get("/api/v1/monitoring/governance").status_code == 200


def test_feature_b_replay_and_governance_reports():
    from fastapi.testclient import TestClient

    from src.api.main import app

    client = TestClient(app)
    r_fb = client.get("/api/v1/monitoring/feature-b").json()
    assert r_fb["feature_b_monitoring"]["status"] == "READY"
    scenarios = r_fb["feature_b_replay"]["scenarios"]
    assert scenarios["stable_control_batch"]["alert"]["severity"] == "OK"
    assert scenarios["controlled_empty_answer_surge"]["alert"]["severity"] == "CRITICAL"

    r_sum = client.get("/api/v1/monitoring/summary").json()
    fb_comp = r_sum["governance"]["feature_b_comparison"]
    assert fb_comp["decision"] == "REJECTED"
    assert fb_comp["production_model_preserved"] is True
