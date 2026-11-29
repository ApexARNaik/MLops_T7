# Final Requirements Checklist (PRD v2 + Phase 3 Work Plan)

| Requirement | Status | Verification Evidence |
| --- | --- | --- |
| **PRD: Two-Track Inference API (`/recommend`, `/evaluate`, `/approve`)** | Done | Live Render `200` on `/recommend` & `/evaluate` (`v1.0.0`); `tests/api/test_api.py` passes |
| **PRD: Privacy-Safe Logging & Human Review Flagging** | Done | `tests/test_monitoring.py::test_calibrated_thresholds_and_privacy_safe_logging` verifies no raw answer/learner PII in logs |
| **PRD: DVC & MLflow Lineage (`mlflow_A.db`, `dvc.yaml`, `dvc.lock`)** | Done (Local) / Token Needed (DAGsHub) | `dvc.lock` updated; `mlflow.pyfunc.load_model("models:/study-assistant-learning-model@candidate")` loads (`run_id: 93c81c6c45d04bbcb5184e1efd82d04e`); DAGsHub push blocked on `DAGSHUB_USER_TOKEN` |
| **Phase 3 A: Feature-Specific Schemas, Drift & Quality Checks** | Done | `src/monitoring/schemas.py`, `src/monitoring/drift.py` (separate MOOCCubeX, ASSISTments, Feature B schemas) |
| **Phase 3 A8–A10: Prometheus Metrics, Dashboard & Calibrated Alerts** | Done | `/metrics` (`200` on Render), `configs/monitoring_thresholds.yaml` (`0/3` control FPs, `3/3` drift detections), `app/components/MonitoringDashboard.js` |
| **Phase 3 B: Structured Privacy-Safe Logging** | Done | JSON request middleware in `src/api/main.py`; SHA-256 `learner_hash` in `src/monitoring/feedback_store.py` |
| **Phase 3 C: Historical Replay & Controlled Drift Experiments** | Done | `src/monitoring/replay.py`, `reports/monitoring/feature_a_replay_report.{json,html}` |
| **Phase 3 D: Verified Feedback, Provenance & Retraining Triggers** | Done | Provenance check (`_ISSUED_PREDICTION_IDS` / `_ISSUED_ASSESSMENT_IDS`), `409` duplicate rejection, `.jsonl` gitignored, `evaluate_retraining_triggers` |
| **Phase 3 D2/E: Challenger Retraining, `0.80` Gate & Rollback** | Done | `src/hobby_learning/retrain_challenger.py`, `src/monitoring/governance.py` (`REJECTED` for `0.656 < 0.80`), isolated rollback `2.0.0-challenger -> 1.0.0-assistments`, fail-closed `403` on `/rollback` |
| **Phase 3 F/G: Model Cards, Datasheets, Risk Register & Decision Log** | Done | `docs/phase3/governance_and_model_cards.md`, `reports/phase3/final_phase3_report.md`, `reports/phase3/demo_guide_8_to_12_min.md` |
| **Phase 3 H / Deployment: CI/CD, Render & Vercel Live E2E** | Done | GitHub Actions `60121a1` passed all 4 jobs; live Vercel + Render verified in headless Chrome (`Models Ready (2)`, all 5 tabs, `0` JS errors) |
| **Feature B Recovery, DVC, MLflow & Phase 3 Monitoring** | Done | `dvc repro src/answer_feedback/dvc.yaml` (`baseline_tfidf_ridge` MAE `0.5279` vs `candidate_gradient_boosting` `0.5472`), `mlflow_B.db` `v2` `@champion`, `src/monitoring/feature_b_replay.py` (`OK` control/grouped, `WARNING` OCR, `CRITICAL` empty/TF-IDF), `src/monitoring/feature_b_governance.py` (`REJECTED` + isolated rollback) |
