# Phase 3 Demonstration Guide (8–12 Minutes)

**Target Audience:** Course evaluators / engineering reviewers  
**Live URLs:** Frontend `https://ai-study-assistant-orpin-six.vercel.app` | Backend `https://ai-study-assistant-api-p2ne.onrender.com` (or local `127.0.0.1:3000` / `127.0.0.1:8000`)

---

## Minute 0:00–1:30 — Architecture & Production Model Separation
1. Show `README.md` and `docs/phase3/governance_and_model_cards.md`.
2. Explain the two independent ML tracks:
   - **Feature A (Hobby Learning):** Deployed MOOCCubeX model (`models/learning_model.joblib`, `ROC-AUC = 0.875`) vs ASSISTments candidate (`1.0.0-assistments`, `ROC-AUC = 0.659`).
   - **Feature B (Answer Feedback):** Deployed Ridge model (`models/answer_model.joblib`) with teacher-authoritative approval and `DEFERRED_MISSING_OCR_DATA` status.
3. Highlight that `src/api/main.py` uses only `requirements-serving.txt` (zero `scipy`, `PyYAML`, or `mlflow` runtime dependencies).

## Minute 1:30–3:30 — Live API, Prometheus Metrics & Structured Privacy-Safe Logging
1. Open `http://127.0.0.1:8000/health`, `/ready`, and `/metrics`.
2. Point out Prometheus counters (`http_requests_total`, `http_request_duration_seconds_count`, `model_predictions_total`, `feedback_records_total`, `model_readiness`).
3. Submit a Feature A recommendation and Feature B evaluation in the UI (`http://127.0.0.1:3000`); show the terminal JSON structured log containing `request_id`, `status_code`, and `duration_ms` with **no raw student answer text or `learner_id`**.

## Minute 3:30–5:30 — Calibrated Drift Replay & Monitoring Dashboard
1. Open **Tab 5: Monitoring & Drift** in the frontend.
2. Show the calibrated thresholds (`psi_warning=0.10`, `psi_critical=0.25`, `drift_share_critical=0.30` from `configs/monitoring_thresholds.yaml`).
3. Contrast `stable_control_batch` (`OK`, `0%` drift, `0/3` false positives in `reports/phase3/threshold_calibration.md`) against `controlled_covariate_shift` (`CRITICAL`, `62.5%` drift) and `controlled_missingness_45pct` (`CRITICAL`).
4. Emphasize that replay is explicitly labeled `simulated_historical_replay`, distinct from live API traffic.

## Minute 5:30–7:30 — Verified Feedback, Provenance & Retraining Triggers
1. Show `POST /api/v1/hobby-learning/feedback` and `POST /api/v1/answer-feedback/approve`:
   - Provenance check: only requests matching an issued `/recommend` `request_id` or `/evaluate` `assessment_id` are marked `verified_label=true`.
   - Duplicate protection: resubmitting the same ID returns `409 Conflict`.
   - `learner_id` is SHA-256 hashed; operational `.jsonl` files are gitignored.
2. Show `GET /api/v1/monitoring/retraining-triggers` and explain why synthetic drift returns `DEMO_ONLY_NO_PROMOTION` while `>= 25` verified feedback records triggers challenger retraining.

## Minute 7:30–9:30 — Challenger Retraining, MLflow & `0.80` Promotion Gate
1. Show `dvc.yaml` (`hobby_learning_challenger_retrain`) and `mlflow ui --backend-store-uri sqlite:///mlflow_A.db`.
2. Show `reports/phase3/model_comparison.md`: Champion `1.0.0-assistments` (`0.658968`) vs Challenger `2.0.0-challenger` (`0.656146`) on the frozen 69,372-row chronological split.
3. Highlight the **Gate Decision: `REJECTED`** (`ROC-AUC < 0.80`), proving the system protects the `0.875` production MOOCCubeX model from regression.

## Minute 9:30–11:00 — Isolated Rollback Drill & Audit Trail
1. Show `reports/phase3/lifecycle_demo_report.md`: isolated rollback from `2.0.0-challenger` → `1.0.0-assistments` with `action=ROLLBACK`, approver, and timestamp.
2. Note that `POST /api/v1/monitoring/governance/rollback` fails closed (`403`) unless `MONITORING_API_KEY` is configured and supplied via `X-Monitoring-Key`.

## Minute 11:00–12:00 — Wrap-Up & Remaining External Blockers
- Summarize CI status (`Backend - Quality & Security`, `Frontend - Quality & Build`, `Security - Secret Scanning`, `Docker Build & Smoke Test`), PyTest results, and deferred Feature B OCR dataset.
