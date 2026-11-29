# MLops_T7

An MLOps course project for an AI-powered student study assistant. It combines
hobby-based learning recommendations with teacher-reviewed feedback on short
answers. Model outputs are estimates; teachers remain responsible for grades.

## Architecture

```text
Client
  -> FastAPI (`src/api`)
      -> shared request schemas (`src/common`)
      -> hobby-learning predictor (AT)
      -> answer-feedback predictor (AV)
      -> PDF rendering and OCR utilities (BA)
  -> committed model artifacts and metadata (`models/`, when supplied by AT/AV)
```

The API currently returns `503` for unavailable model integrations or missing
model artifacts; it does not fabricate predictions or model versions. The
model-owned prediction modules and artifacts must be supplied before the app
can become ready. No raw datasets or student PDFs are included in this repo.

## Local setup

Use Python 3.11 from the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

To install only the API and test dependencies, use
`python -m pip install -r requirements-serving.txt`. EasyOCR is a development
dependency; its model weights are fetched by EasyOCR when first used and are
not stored in this repository.

## Run and test

```powershell
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
python -m pytest -q
```

Swagger UI is at `http://127.0.0.1:8000/docs`. The API provides:

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/ready` | Checks both model files and metadata |
| GET | `/api/v1/models` | Reports model metadata and versions |
| POST | `/api/v1/hobby-learning/recommend` | Hobby-based recommendation |
| POST | `/api/v1/answer-feedback/evaluate` | Per-question answer evaluation |
| POST | `/api/v1/answer-feedback/approve` | Teacher approval or mark override |

JSON request bodies are the supported API input. Each response includes a
request ID; prediction/approval responses include model name and version.
Student answer text is not written to application logs. Blank, very short, or
low-confidence OCR answers are flagged for human review.

## Docker

```powershell
docker build -t study-assistant .
docker run --rm -p 8000:8000 study-assistant
```

The image uses Python 3.11, a non-root user, and the lightweight serving
requirements. `.dockerignore` excludes raw/interim datasets, PDFs, local
environments, secrets, and MLflow databases. Until model files and metadata
are committed, `/health` works and `/ready` correctly returns `503`.

## DVC and MLflow

DVC is initialized with remotes configured in `.dvc/config`. The unified pipeline
spans:

- Root [dvc.yaml](dvc.yaml) + [params.yaml](params.yaml): Feature A (`hobby_learning_baseline`, `hobby_learning_lr`, `hobby_learning_hgb`, `hobby_learning_threshold`)
- [src/answer_feedback/dvc.yaml](src/answer_feedback/dvc.yaml): Feature B (`features`, `train`)
- [data/hobby_learning.dvc](data/hobby_learning.dvc): Tracked Feature A dataset directory

To inspect and reproduce the pipelines from the repository root (once DVC remote cache is available):

```powershell
dvc dag
dvc status
dvc pull
dvc repro
```

Never add raw datasets or `*.db` files to Git.

The PRD specifies separate local MLflow tracking stores:

```text
sqlite:///mlflow_A.db  (hobby_learning)
sqlite:///mlflow_B.db  (answer_feedback)
```

For example, start the UI for one experiment store with:

```powershell
mlflow ui --backend-store-uri sqlite:///mlflow_A.db
```

MLflow is a development dependency, not a serving dependency. Registry versions
reported by the API must come from the model metadata produced by the training
workstreams.

## Data sources and limitations

- Hobby learning:
  - **Production serving artifact** (`models/learning_model.joblib`, `models/learning_meta.json`): MOOCCubeX slice (`roc_auc: 0.875`, `f1: 0.833`), historical provenance (`fast_run_learning_001`, marked `unverified_historical_run_id`).
  - **DVC-reproduced candidate** (`data/hobby_learning.dvc`, MD5 `65080c105693c7a8dd282a3c5d268b74.dir`): ASSISTments chronological split (`277,488` train / `69,372` test; `logistic_regression` `roc_auc: 0.6590`, `f1: 0.8187`). Registered in `sqlite:///mlflow_A.db` as `study-assistant-learning-model` (`@candidate`); not promoted because `roc_auc < 0.80`.
- Answer feedback: Dinesh K P, *A Dataset of Digitized Student Examination
  Papers, Answer Keys, and Manual Evaluations for Automated Grading Research*,
  Mendeley Data v1 (2026), DOI
  [10.17632/sf3kvjwknt.1](https://data.mendeley.com/datasets/sf3kvjwknt/1).
  Reproduced via `dvc repro src/answer_feedback/dvc.yaml` (`568` rows across `50` students and `15` questions; `266` OCR-extracted answers across `48` students in `data/answer_feedback/interim/answers_ocr.csv`). `baseline_tfidf_ridge` (`MAE: 0.5279 ± 0.0497`) outperformed `candidate_gradient_boosting` (`MAE: 0.5472 ± 0.0510`) and is registered in `sqlite:///mlflow_B.db` as `study-assistant-answer-scoring-model` (`v2`, `@champion`).

## Phase 3 Monitoring, Feedback, Retraining & Governance

- `src/monitoring/schemas.py`: Separate schemas for MOOCCubeX serving, ASSISTments candidate, and Feature B answer feedback, plus data-quality/outlier checks.
- `src/monitoring/drift.py` & `configs/monitoring_thresholds.yaml`: Calibrated KS + PSI numeric drift, Chi-square + unseen-category drift, verified-label performance, alerting, and JSON/HTML reporting (`reports/phase3/threshold_calibration.md`).
- `src/monitoring/replay.py`: Reproducible historical replay and controlled drift scenarios on `data/hobby_learning/processed/events.csv` (explicitly simulated, distinct from live production traffic), integrated into `dvc.yaml` (`hobby_learning_monitoring`) and logged to `sqlite:///mlflow_A.db` (`hobby_learning_monitoring` experiment).
- `src/monitoring/feedback_store.py`: Privacy-safe verified feedback capture (`POST /api/v1/hobby-learning/feedback`, `POST /api/v1/answer-feedback/approve` -> `reports/phase3/feedback_history.jsonl`) and explicit retraining trigger rules (`GET /api/v1/monitoring/retraining-triggers`).
- `src/hobby_learning/retrain_challenger.py`: Reproducible Feature A challenger retraining (`dvc.yaml` stage `hobby_learning_challenger_retrain`, logged to `sqlite:///mlflow_A.db`), preserving `models/learning_model.joblib`.
- `src/monitoring/governance.py` & `src/monitoring/lifecycle_demo.py`: Champion-vs-challenger comparison (`reports/phase3/model_comparison.md`), promotion gates (no auto-promotion), rollback (`POST /api/v1/monitoring/governance/rollback`), audit trail (`reports/phase3/governance_audit_trail.jsonl`), and end-to-end lifecycle demo (`reports/phase3/lifecycle_demo_report.md`).
- `src/monitoring/metrics.py` & API monitoring endpoints: `/metrics` (Prometheus text), `/api/v1/monitoring/summary`, `/alerts`, `/feedback`, `/retraining-triggers`, `/governance` (protected by `MONITORING_API_KEY` via `X-Monitoring-Key` when configured), structured privacy-safe JSON request logging, and the frontend **5. Monitoring & Drift** dashboard tab.
- Run manually: `python -m src.monitoring.calibration`, `python -m src.monitoring.replay`, `python -m src.monitoring.lifecycle_demo`
- **Live Deployments:**
  - Backend (Render): `https://ai-study-assistant-api-p2ne.onrender.com` (`/health`, `/ready`, `/api/v1/models`, `/metrics`, protected `/api/v1/monitoring/*`)
  - Frontend (Vercel): `https://ai-study-assistant-orpin-six.vercel.app` (5-tab UI including **5. Monitoring & Drift**)
- **Final Reports & Checklist:** `reports/phase3/final_phase3_report.md`, `reports/phase3/demo_guide_8_to_12_min.md`, `reports/phase3/final_requirements_checklist.md`, `docs/phase3/governance_and_model_cards.md`
  CC BY 4.0. Do not use `/Corrected_Pdf/` as model input.

OCR quality depends on handwriting and transcription quality. Low OCR
confidence, unknown questions, and blank or short answers need human review.
The hobby-to-music analogy is a hand-curated mapping, not a learned capability.
Teacher approval returns the estimate and override; durable approval storage
is not part of this sprint implementation.
No model metrics are reported here until the model workstreams provide
verifiable training outputs.

## Team ownership

- BA: shared schemas and API, OCR/document utilities, API tests, Docker, CI,
  serving/development configuration, and this README.
- AT: `src/hobby_learning/`, its data/tests, and `docs/readme_A.md`.
- AV: answer-feedback model code (except BA's OCR/document utilities), its
  data/tests, and `docs/readme_B.md`.

Coordinate interface changes before merging model integrations. Do not commit
secrets, `.env` files, raw data, student PDFs, or MLflow database files.
