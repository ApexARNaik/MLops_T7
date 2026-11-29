# Phase 3 Governance, Model Cards, Datasheets, Risk Register & Decision Log

## 1. Model Cards

### Feature A — Hobby-Based Learning Recommendation
- **Production Serving Model:** `study-assistant-learning-model` (`v1.0.0`, `models/learning_model.joblib`, `models/learning_meta.json`)
  - **Architecture & Features:** Classifier trained on MOOCCubeX slice (`u_prev_n`, `u_prev_rate`, `u_prev_attempts_mean`, `gap_hours`, `n_concepts`, `p_rate`, `c_rate`).
  - **Verified Serving Metrics:** `roc_auc=0.875`, `f1=0.833`, `precision=0.857`, `recall=0.810` (`fast_run_learning_001`, provenance marked `unverified_historical_run_id`).
  - **Note:** Hobby-to-music/analogy mapping (`models/hobby_map.json`) is hand-curated, not a learned model.
- **ASSISTments Reference Candidate & Challenger:**
  - **Candidate (`1.0.0-assistments`):** `models/hobby_learning/logistic_regression.joblib` (`LogisticRegression`, `ROC-AUC=0.658968`, `F1=0.818695`, registered as `models:/study-assistant-learning-model@candidate` in `sqlite:///mlflow_A.db`).
  - **Challenger (`2.0.0-challenger`):** `models/hobby_learning/challenger_model.joblib` (`HistGradientBoostingClassifier`, `ROC-AUC=0.656146`, `F1=0.817724`).
  - **Status:** Both ASSISTments models are **rejected for production promotion** because `ROC-AUC < 0.80` (the production MOOCCubeX model's `0.875` bar is preserved).

### Feature B — Short-Answer Evaluation & Feedback
- **Production Serving Model:** `answer_model.joblib` (`v1.0.0`, `models/answer_meta.json`)
  - **Architecture & Features:** TF-IDF similarity, coverage, word-count features, and question mean mark with Ridge regression (`tfidf_cos`, `coverage`, `max_point_hit`, `n_words`, `log_words`, `question_mean_mark`, `max_mark`, `ocr_conf`).
  - **Human-in-the-Loop:** Estimates marks only; teacher approval/override (`/api/v1/answer-feedback/approve`) is authoritative. Blank, <3-word, or `ocr_conf < 0.60` answers are flagged `human_review_required: true`.
  - **Reproduced Pipeline & Monitoring:** Reproduced via `dvc repro src/answer_feedback/dvc.yaml` (`568` rows across `50` students, `15` questions; `266` OCR-extracted answers across `48` students). `baseline_tfidf_ridge` (`MAE=0.5279`, `RMSE=0.6618`, `Within-0.5=81.6%`) outperformed `candidate_gradient_boosting` (`MAE=0.5472`) and is registered in `sqlite:///mlflow_B.db` (`v2`, `@champion`). Student-grouped Phase 3 monitoring (`src/monitoring/feature_b_replay.py`) is `READY`.

---

## 2. Dataset Datasheets & Limitations

### MOOCCubeX / ASSISTments (Feature A)
- **Source:** MOOCCubeX user-problem slice (production model) and ASSISTments (`data/hobby_learning/processed/events.csv`, 346,860 chronological rows, DVC-tracked via `data/hobby_learning.dvc`).
- **Known Limitations & Bias:** Non-random MOOC/tutoring slices; not representative of all institutions, age groups, or offline classrooms. `correct` is the target and excluded from inference features to prevent target leakage.

### Mendeley Digitized Student Examination Dataset (Feature B)
- **Source:** Dinesh K P, *A Dataset of Digitized Student Examination Papers, Answer Keys, and Manual Evaluations for Automated Grading Research*, Mendeley Data v1 (2026), DOI `10.17632/sf3kvjwknt.1`, CC BY 4.0.
- **Known Limitations:** Fixed historical dataset (Q21–Q35); raw PDFs and `answers_ocr.csv` are excluded from Git. Earlier OCR validation recorded 15 extracted rows (2% coverage), so OCR coverage and confidence are tracked as first-class readiness metrics. `/Corrected_Pdf/` must never be used as model input.

---

## 3. End-to-End Lineage (Local vs DAGsHub)
- **Code:** Git (`ApexARNaik/MLops_T7`, branch `main`).
- **Data & Pipelines:** DVC (`dvc.yaml`, `dvc.lock`, `data/hobby_learning.dvc`). Remotes configured in `.dvc/config` (`origin` -> `https://dagshub.com/ApexARNaik/MLops_T7.dvc`, `dagshub` S3).
- **Experiment & Registry Tracking:**
  - **Local Store:** `sqlite:///mlflow_A.db` (`Default`, `hobby_learning`, `hobby_learning_monitoring` experiments; `models:/study-assistant-learning-model@candidate` verified loadable after relocation).
  - **DAGsHub Remote Status:** Configured in `.dvc/config` and `test_dagshub.py`; remote `dvc push` / remote MLflow sync requires `DAGSHUB_USER_TOKEN` credentials in the local environment (not committed to Git).

---

## 4. Risk Register

| Risk ID | Risk | Impact | Mitigation |
| --- | --- | --- | --- |
| R1 | Serving container crashes from training-only deps (`scipy`, `PyYAML`, `mlflow`) | High | Separated serving-safe `thresholds.py`, `governance_store.py`, `feedback_store.py` (stdlib-only) |
| R2 | Accidental promotion of lower-accuracy ASSISTments model over MOOCCubeX (`0.875`) | High | Hard `ROC-AUC >= 0.80` gate + `reviewer_approved=True` requirement (no auto-promotion) |
| R3 | Unverified or duplicate feedback corrupting retraining triggers | Medium | Provenance tracking (`_ISSUED_PREDICTION_IDS` / `_ISSUED_ASSESSMENT_IDS`) + `409` duplicate rejection |
| R4 | Student answer text or learner PII leaking into logs/Git | High | Structured JSON logging excludes answer text; `learner_id` SHA-256 hashed; `.jsonl` gitignored |
| R5 | Feature B OCR coverage/confidence degradation | Medium | Explicit `DEFERRED_MISSING_OCR_DATA` state; human review flags for `<3` words or `ocr_conf < 0.60` |

---

## 5. Decision Log

1. **D1 — Preserve `0.80` Production ROC-AUC Gate:** Rejected ASSISTments `2.0.0-challenger` (`0.656`) and `1.0.0-assistments` (`0.659`) for production promotion; kept `models/learning_model.joblib` (`0.875`) untouched.
2. **D2 — Stdlib-Only Serving Monitoring Layer:** Extracted `thresholds.py` and `governance_store.py` so `Dockerfile` (`requirements-serving.txt`) starts cleanly without `scipy` or `PyYAML`.
3. **D3 — Calibrated Drift Thresholds:** Selected `psi_warning=0.10`, `psi_critical=0.25`, `ks_alpha=0.01`, `drift_share_critical=0.30` after `0/3` false positives on 20k-row control splits and `3/3` detections on controlled drift.
4. **D4 — Fail-Closed Rollback Endpoint:** `POST /api/v1/monitoring/governance/rollback` requires `MONITORING_API_KEY` (`403` when unset or mismatched).
5. **D5 — Defer Feature B Experiments:** Missing `answers_ocr.csv` kept explicitly deferred rather than fabricated.

---

## 6. Responsible-Use & Privacy Compliance
- Predictions are **advisory estimates only**; teachers retain final grading authority.
- **Privacy-Safe Storage:** Application logs record only `request_id`, `method`, `path`, `status_code`, `duration_ms`, and `model_version`—never raw student answers or raw `learner_id`. Verified feedback hashes `learner_id` (`sha256[:12]`) and operational `.jsonl` files are excluded from Git via `.gitignore`.
