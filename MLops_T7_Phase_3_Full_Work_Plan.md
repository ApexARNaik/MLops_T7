# Phase 3 Implementation Plan --- AI-Powered Student Study Assistant

**Repository:**
[ApexARNaik/MLops_T7](https://github.com/ApexARNaik/MLops_T7)\
**Project:** AI-Powered Student Study Assistant\
**Phase:** 3 --- Production Monitoring, Drift Detection, Feedback,
Retraining, Model Governance\
**Deployment:** Render (FastAPI backend) + Vercel (frontend)\
**MLOps workspace:** DAGsHub (Git, DVC and MLflow integration)\
**Cloud constraint:** No AWS, Azure, GCP or Kubernetes is required.

------------------------------------------------------------------------

## 0. Purpose and scope

This document defines the Phase 3 work required to extend the existing
Phase 1/2 project into a monitored and reproducible ML lifecycle.

The application contains **two separate prediction systems**, so Phase 3
must monitor them independently while presenting their status in one
dashboard.

### Feature A --- Hobby-based learning recommendation

-   Predicts whether a learner is likely to answer an exercise
    correctly.
-   Uses MOOCCubeX learner--problem interaction data.
-   The shipped model is a classification model.
-   Current model metadata lists features such as `u_prev_n`,
    `u_prev_rate`, `u_prev_attempts_mean`, `gap_hours`, `n_concepts`,
    `p_rate` and `c_rate`.
-   The hobby-to-analogy mapping is curated separately; do not describe
    it as a learned hobby model.

### Feature B --- Short-answer evaluation and feedback

-   Estimates marks for short answers using the answer key/rubric.
-   The shipped baseline uses TF-IDF/text similarity, word-count
    features and question-level mean marks with a Ridge model.
-   It uses examination data from the Mendeley dataset.
-   OCR is performed using EasyOCR before answers can be evaluated from
    PDFs.
-   Teacher approval/override is part of the application workflow.

### Existing infrastructure to retain

  -----------------------------------------------------------------------
  Existing component                  Phase 3 use
  ----------------------------------- -----------------------------------
  FastAPI (`src/api`)                 Add monitoring, feedback,
                                      model-version and admin endpoints

  Render                              Continue hosting the API; use its
                                      logs, health checks and deployment
                                      history

  Vercel                              Continue hosting the frontend; add
                                      monitoring and model-comparison
                                      views

  DAGsHub                             Central project workspace, Git
                                      repository integration, DVC remote
                                      and MLflow tracking

  DVC                                 Version datasets and simulation
                                      batches

  MLflow                              Track experiments, metrics,
                                      artifacts and model runs; use the
                                      registry if available/configured

  GitHub Actions                      Run tests, linting, monitoring
                                      checks and deployment quality gates

  Docker                              Reproducible local runs and
                                      container security checks

  PyTest                              Unit, integration, regression and
                                      monitoring tests
  -----------------------------------------------------------------------

**Do not introduce AWS, Kubernetes, a new database service, Kafka or a
complex streaming platform just for Phase 3.** A scheduled/batched
replay pipeline is sufficient for this coursework project.

------------------------------------------------------------------------

## 1. Important project-specific constraints

These constraints must guide all Phase 3 decisions.

1.  The repository README states that the root `dvc.yaml` currently has
    no pipeline stages. Phase 3 must create actual reproducible stages
    rather than assume they already exist.
2.  The README says raw datasets and student PDFs are not committed.
    Keep that policy. Store permitted data through DVC/DAGsHub and do
    not expose raw student answers in dashboards or logs.
3.  The current repository has model artifacts and metadata under
    `models/` and a `bundles/` area. First identify which artifact path
    is actually loaded by the deployed API. Choose one canonical
    production artifact location and avoid silently maintaining two
    competing copies.
4.  Feature A and Feature B have different input schemas and evaluation
    metrics. Never combine their raw drift scores into one
    undifferentiated metric.
5.  The Mendeley examination dataset is a fixed historical dataset. It
    is not a live feed of new student submissions. Use chronological or
    batch-based replay to simulate incoming records, and label it
    clearly as a simulation.
6.  OCR coverage is a known weakness. The existing OCR validation report
    recorded only 15 extracted answer rows and 2% coverage against the
    theoretical 750 student-question pairs. Treat OCR coverage and
    confidence as first-class monitoring metrics. Do not present this
    old report as the current live status without rerunning validation.
7.  The answer-feedback model's evaluation uses grouped splitting by
    student to avoid student-level leakage. Preserve grouped evaluation
    during retraining and challenger comparisons.
8.  Feature A's `is_correct` is the target, not an input feature. Any
    outcome fields such as current-row score/attempt results must not
    leak into inference features.
9.  The answer-feedback system estimates marks; teacher decisions remain
    authoritative. A teacher override is not automatically equivalent to
    a verified ground-truth label until the workflow records it as such.
10. The current data sources are not representative of every learner or
    institution. Governance documents must state this limitation.

------------------------------------------------------------------------

## 2. Phase 3 architecture

``` text
Historical / newly available records
              |
              v
      Ingestion / replay runner
              |
              v
       Schema + quality checks
              |
       +------+------+
       |             |
       v             v
 Feature A         Feature B
 monitoring        monitoring
       |             |
       |       OCR quality checks
       |       TF-IDF/text checks
       |             |
       +------+------+
              |
              v
       Drift and quality results
              |
              v
       Threshold / alert engine
              |
       +------+------------------+
       |                         |
       v                         v
 Monitoring API             DVC + DAGsHub
       |                    data snapshots
       v                    and reports
 Vercel dashboard                 |
                                  v
                           MLflow experiment
                           and model tracking
                                  |
                                  v
                       Retrain challenger models
                                  |
                                  v
                      Champion-vs-challenger tests
                                  |
                                  v
                       Approval / promotion gate
                                  |
                                  v
                     Render deployment + rollback
```

### Recommended tool choices

  -----------------------------------------------------------------------
  Need                    Recommended tool        Reason
  ----------------------- ----------------------- -----------------------
  Tabular data drift and  Evidently AI            Supports
  quality                                         reference/current
                                                  comparisons and
                                                  shareable reports

  Numeric/categorical     SciPy + pandas          Explicit, inspectable
  statistical checks                              tests and custom
                                                  metrics

  Text/TF-IDF drift       scikit-learn +          Matches the actual
                          Evidently/custom        Feature B
                          distribution checks     representation

  OCR monitoring          EasyOCR outputs +       Tracks confidence,
                          pandas                  coverage and extraction
                                                  failures

  API metrics             `prometheus-client`     Request count, latency,
                                                  errors and custom
                                                  counters

  Structured logs         Python `logging` with   Consistent
                          JSON formatter or       machine-readable logs
                          `structlog`             

  Experiment tracking     MLflow through DAGsHub  Existing project
                                                  tooling

  Data/model versioning   DVC with DAGsHub remote Existing project
                                                  tooling

  Dashboard               Existing Vercel         Avoids introducing
                          frontend + FastAPI      another deployed
                          monitoring endpoints    service

  Optional dashboard      Grafana (local Docker)  Useful for Prometheus
  alternative                                     metrics during
                                                  development/demo; not
                                                  required as a new cloud
                                                  service

  Alerts                  FastAPI threshold       Lightweight and
                          evaluator +             deployable on the
                          email/webhook or        existing backend
                          dashboard alert state   

  Testing                 PyTest                  Already used by the
                                                  project

  CI                      GitHub Actions          Existing CI pipeline

  Security checks         `pip-audit`, `bandit`,  Lightweight security
                          secret scanning         checks

  Deployment              Render + Vercel         Preserve current
                                                  hosting arrangement
  -----------------------------------------------------------------------

**Dashboard decision:** Build the required Phase 3 dashboard into the
existing Vercel frontend. It should consume authenticated/read-only
monitoring endpoints from FastAPI. Grafana may be run locally against
exported Prometheus metrics as an optional demonstration, but do not
make the project depend on a separately hosted Grafana server.

------------------------------------------------------------------------

# A. Monitoring

## A1. Data drift monitoring --- Feature A

**Goal:** Detect whether incoming learner/problem records differ from
the data distribution used to train the current learning model.

Monitor the actual inference features, not arbitrary columns from the
raw dataset.

### Features to monitor

-   `u_prev_n`
-   `u_prev_rate`
-   `u_prev_attempts_mean`
-   `gap_hours`
-   `n_concepts`
-   `p_rate`
-   `c_rate`

Also monitor relevant categorical/context fields if they are passed to
the prediction service, such as subject, topic or problem identifier.

### Implementation

1.  Export or reconstruct the training/reference feature dataset using
    the exact production preprocessing code.
2.  Save a versioned reference snapshot and its DVC version/hash.
3.  For each replay batch, build the same features using the same
    preprocessing code.
4.  Compare reference and current batches with Evidently AI.
5.  Add numeric distribution checks and missing-value checks.
6.  Save a JSON/HTML report and a compact metrics JSON for the
    dashboard.
7.  Record the batch ID, timestamp, model version, reference dataset
    version and current dataset version.

### Metrics

-   Feature-level drift status.
-   Share of features flagged as drifted.
-   Missing-value percentage per feature.
-   Mean, median, standard deviation and quantiles.
-   New/unseen category or problem-ID rate, where applicable.

**Tools:** Evidently AI, pandas, SciPy, DVC, DAGsHub.

**Deliverables:** - `src/monitoring/feature_a_drift.py` -
`reports/monitoring/feature_a/` -
`tests/monitoring/test_feature_a_drift.py`

## A2. Input/representation drift --- Feature B

The shipped answer-feedback model uses TF-IDF/text-derived features, not
a sentence-transformer embedding model. Therefore, do not claim to
monitor neural embedding drift unless the team actually adds and deploys
an embedding model.

Monitor:

-   TF-IDF vector sparsity / number of non-zero terms.
-   Vocabulary coverage and out-of-vocabulary token rate.
-   `tfidf_cos` distribution.
-   `n_words` and `log_words` distributions.
-   Question-level input distribution.
-   Text length and token-count distribution.
-   Empty or near-empty extracted answer rate.

### Implementation

1.  Reuse the exact text normalization and TF-IDF vectorizer used by the
    deployed model.
2.  Save the fitted vectorizer/vocabulary version with the model
    artifact.
3.  Transform reference answers and replay/current answers using that
    same vectorizer.
4.  Compare feature distributions and vocabulary coverage.
5.  Report which questions show the largest shift.
6.  Distinguish OCR-caused text changes from genuine answer-content
    changes where possible.

**Important:** TF-IDF feature drift is not the same as semantic drift.
State this accurately in the report.

**Tools:** scikit-learn, pandas, Evidently AI or custom SciPy checks,
DVC, MLflow.

**Deliverables:** - `src/monitoring/feature_b_text_drift.py` -
`reports/monitoring/feature_b/` -
`tests/monitoring/test_feature_b_text_drift.py`

## A3. Topic, subject and question distribution monitoring

This project does not currently use a BERTopic-style topic model. Do not
add one just to satisfy a generic topic-drift requirement.

Instead, monitor the meaningful categories already present:

### Feature A

-   Subject/topic distribution, if available in the input/data schema.
-   Concept distribution.
-   Problem-ID distribution.
-   New or unseen problem/concept rate.

### Feature B

-   Question ID distribution (`Q21`--`Q35` for the documented
    short-answer dataset).
-   Question-wise answer volume.
-   Question-wise missing/blank answer rate.
-   Question-wise teacher-mark distribution, when labels are available.

### Implementation

1.  Create a reference count/proportion table for each categorical
    field.
2.  Calculate current batch proportions.
3.  Compare distributions using PSI or Jensen--Shannon divergence.
4.  Flag categories that disappear or newly appear.
5.  Plot reference and current distributions side by side.

**Tools:** pandas, SciPy, Evidently AI, Plotly/Chart.js in the Vercel
dashboard.

**Deliverables:** `src/monitoring/category_drift.py`, category drift
reports and tests.

## A4. Outlier and unsupported-input monitoring

For this application, an outlier is an unusual input or an input that
the existing model cannot reliably process. It is not automatically a
wrong answer.

### Feature A

-   Extremely large learner history counts.
-   Invalid or impossible rates outside `[0, 1]`.
-   Negative time gaps.
-   Unseen problem/concept identifiers.
-   Missing required inference features.

### Feature B

-   Empty answer text.
-   Extremely short or long extracted answers.
-   TF-IDF vectors with no known vocabulary terms.
-   Unusually low text similarity.
-   OCR confidence below the configured review threshold.
-   Unknown question IDs.

Track: - Outlier count and percentage. - Unsupported-input count. -
Rejected request count. - Low-confidence review count.

**Tools:** pandas, NumPy, Pydantic validation, PyTest.

**Deliverables:** `src/monitoring/outlier_checks.py`.

## A5. Data-quality monitoring

Create separate quality contracts for both feature pipelines.

### Feature A checks

-   Required fields present.
-   Correct data types.
-   `u_prev_rate`, `p_rate`, `c_rate` within valid ranges.
-   Non-negative attempts/history counts.
-   Valid timestamps and non-negative time gaps.
-   No duplicate event IDs, if event IDs are available.
-   Target leakage checks in training data.

### Feature B checks

-   Valid question IDs.
-   Empty answer detection.
-   Duplicate student-question pairs.
-   OCR confidence in `[0, 1]`.
-   Valid teacher marks within the question's maximum mark.
-   Missing answer-key/rubric entries.
-   Rejected PDF/OCR records.
-   Text length distribution.

### Output

Each batch must produce a quality summary containing: - Total records
received. - Valid records. - Invalid/rejected records. - Missing-field
count. - Duplicate count. - Empty-answer count. - OCR failure count. -
Reasons for rejection.

**Tools:** Pandera or Pydantic, pandas, PyTest, Evidently AI.

**Deliverable:** `src/monitoring/data_quality.py`.

## A6. Source and ingestion health

The existing historical datasets do not represent a live upstream API.
Monitor the ingestion/replay process honestly.

Track: - Last successful ingestion/replay time. - Number of records
read. - Number of records accepted/rejected. - Source file
availability. - File checksum/version. - Download or parsing failures. -
Processing duration. - Batch completion status.

For future real student submissions, track submission ingestion
separately from the historical replay runner.

**Tools:** Python logging, Render logs, FastAPI health endpoints, DVC.

**Deliverable:** `src/monitoring/source_health.py`.

## A7. Model-performance monitoring

Performance can only be calculated when a reliable ground-truth outcome
is available.

### Feature A

When actual exercise outcomes arrive, compare predicted correctness with
`is_correct`.

Track: - Accuracy. - Precision. - Recall. - F1 score. - ROC-AUC, where
both classes are represented. - Confusion matrix. - Calibration/Brier
score if predicted probabilities are available and enough labels exist.

Use a time-based or user-grouped evaluation design that avoids leakage.

### Feature B

When teacher-confirmed marks are available, compare estimated marks with
approved/verified marks.

Track: - MAE. - RMSE. - Exact-mark accuracy. - Within-0.5-mark
accuracy. - Within-1-mark accuracy. - Per-question MAE. - OCR-confidence
segment performance.

Do not treat the model's own prediction as ground truth. Do not
automatically treat an unreviewed estimate as a verified label.

### Cold-start handling

If no new verified outcomes have arrived: - Display
`Performance monitoring: waiting for verified labels`. - Continue
monitoring input drift and quality. - Use offline holdout/replay
evaluation for experiments. - Do not invent production accuracy.

**Tools:** scikit-learn, pandas, MLflow, Evidently AI, teacher approval
records.

**Deliverables:** `src/monitoring/performance.py`.

## A8. API/system monitoring

Instrument the existing FastAPI application.

Track: - Request count by endpoint. - Requests per minute. - HTTP 4xx
and 5xx counts. - Error rate. - Request latency (p50, p95, p99). -
`/health` status. - `/ready` status. - Model artifact load failures. -
Prediction failures by feature. - Current model version returned by each
endpoint.

Add a Prometheus metrics endpoint, for example `/metrics`, using
`prometheus-client`.

Do not include student answer text, learner identifiers or other
personal data in metric labels. Use bounded labels such as endpoint,
status code and feature name.

**Tools:** `prometheus-client`, FastAPI middleware, Render logs and
metrics.

**Deliverables:** `src/monitoring/api_metrics.py` and API integration
tests.

## A9. Monitoring dashboard

Add a monitoring section to the existing Vercel application.

Suggested sections:

1.  **Overall status:** API health, readiness, last monitoring run,
    active model versions.
2.  **Feature A:** data drift, feature-level drift, category
    distribution, input-quality issues.
3.  **Feature B:** TF-IDF drift, answer-length drift, OCR coverage, OCR
    confidence and missing-answer rate.
4.  **Model performance:** classification metrics and mark-estimation
    metrics, with a clear waiting-for-labels state.
5.  **System:** request volume, latency, error rate and health.
6.  **Alerts:** active warnings, severity, timestamp and resolution
    status.
7.  **Model lifecycle:** champion/challenger versions and last promotion
    decision.

### Dashboard implementation

-   Frontend: existing Vercel frontend in `app/`.
-   Backend: FastAPI monitoring endpoints.
-   Charts: use the frontend's existing chart approach if present;
    otherwise use Chart.js or Recharts.
-   Reports: store machine-readable summaries in a controlled reports
    location and version them through DVC when appropriate.
-   Do not expose raw student answers in dashboard responses.

Suggested API endpoints:

  Method   Endpoint                           Purpose
  -------- ---------------------------------- ----------------------------
  GET      `/api/v1/monitoring/summary`       Overall monitoring summary
  GET      `/api/v1/monitoring/feature-a`     Feature A metrics
  GET      `/api/v1/monitoring/feature-b`     Feature B and OCR metrics
  GET      `/api/v1/monitoring/performance`   Verified-label performance
  GET      `/api/v1/monitoring/system`        API/system metrics
  GET      `/api/v1/monitoring/alerts`        Alert history

Protect administrative/report endpoints appropriately. Do not expose
internal monitoring data publicly without access control.

## A10. Alerts

Implement a small threshold evaluator.

Alert levels: - **Info:** a metric changed but remains within the
expected range. - **Warning:** drift or quality issue requires
investigation. - **Critical:** API unavailable, severe quality failure,
or model readiness failure.

Each alert should contain: - Alert ID. - Feature (`A`, `B`, `API` or
`global`). - Metric name. - Observed value. - Threshold. - Severity. -
Timestamp. - Batch ID. - Suggested action. - Resolution status.

Alert examples: - Feature A: multiple important input features drift
beyond calibrated thresholds. - Feature B: OCR coverage falls below its
validated baseline. - Feature B: a large increase in empty answers or
unknown question IDs. - API: repeated 5xx responses or readiness
failure. - Performance: verified-label MAE/F1 degrades beyond the agreed
limit.

Use dashboard alerts first. Add email/webhook notifications only if the
team has a reliable endpoint and credentials.

**Tools:** Python threshold evaluator, FastAPI, Render logs, Vercel
dashboard.

**Deliverables:** `src/monitoring/alerts.py`, alert tests and
alert-history output.

------------------------------------------------------------------------

# B. Logging

## B1. Structured logging

Standardize logs across: - Data ingestion/replay. - Preprocessing. -
OCR. - Feature A prediction. - Feature B prediction. - Monitoring. -
Retraining. - Evaluation and promotion. - API requests and errors.

Use JSON logs with fields such as:

``` json
{
  "timestamp": "2026-11-28T10:00:00Z",
  "level": "INFO",
  "service": "study-assistant-api",
  "component": "feature_b",
  "event": "prediction_completed",
  "request_id": "generated-uuid",
  "model_name": "baseline_tfidf_ridge",
  "model_version": "1.0.0",
  "duration_ms": 120,
  "status": "success"
}
```

Use `request_id` for correlation across the frontend/API/pipeline. Do
not log raw request bodies.

**Tools:** Python `logging` JSON formatter or `structlog`, Render logs.

## B2. Prediction logging

Record metadata for each prediction:

-   Timestamp.
-   Request ID.
-   Feature name.
-   Model name and version.
-   Model artifact hash.
-   Code commit.
-   Input schema version.
-   Prediction result or safe summary.
-   Confidence/score if applicable.
-   Processing duration.
-   Warning/review-required status.

For Feature A, record the predicted class/probability and model version.

For Feature B, record estimated mark, maximum mark, question ID and
whether human review was requested. Avoid storing answer text in the
prediction log.

If a durable prediction audit store is needed, use a privacy-safe
metadata table/file with a retention policy. Do not use Render's
transient filesystem as the only permanent store.

**Tools:** Python logging, FastAPI middleware, DAGsHub/DVC for batch
artifacts; use a database only if the team already has one or explicitly
adds a suitable persistent store.

## B3. Privacy-safe logging

Never log: - Raw student answer text. - Uploaded PDF contents. - Student
names. - Student IDs or learner IDs. - Authentication tokens/API keys. -
Full request bodies.

Use pseudonymous or random correlation IDs only where necessary. Keep
personal identifiers out of monitoring labels and dashboard data.

Add tests that submit a sample answer and verify that the answer text
does not appear in captured logs.

**Tools:** logging filters, PyTest `caplog`, secret scanning.

------------------------------------------------------------------------

# C. Simulation and drift experiment

## C1. Build a historical replay pipeline

The project must demonstrate how monitoring behaves as if new batches
arrive over time.

### Feature A replay

Use the available MOOCCubeX event data.

-   Establish the training/reference period.
-   Split later records into chronological batches (weekly if timestamps
    and sample sizes support it; otherwise use meaningful
    fixed-size/time windows).
-   Build features with the same production feature-generation code.
-   Process one batch at a time.
-   Save the batch ID, date/window and DVC version.
-   Run monitoring after each batch.

Do not randomly shuffle records before creating chronological replay
batches.

### Feature B replay

Use the Mendeley examination records.

-   Create batches by student or another defensible grouping that
    prevents the same student's records from leaking between train and
    evaluation.
-   Keep question IDs and teacher marks attached to the correct records.
-   Replay answer/OCR records in batches.
-   Because the dataset is small, weekly windows may not be
    statistically meaningful. Use student batches or clearly labelled
    simulation rounds instead.
-   If OCR extraction is incomplete, report missing coverage; do not
    fabricate answer text.

### Replay runner

Create a command such as:

``` bash
python -m src.simulation.replay --feature all --mode historical
```

The runner should: 1. Load a selected historical batch. 2. Validate its
schema. 3. Run the relevant feature pipeline. 4. Run monitoring. 5. Save
reports and metrics. 6. Update alert state. 7. Record the batch and
model versions.

**Tools:** Python, pandas, DVC, DAGsHub, Evidently AI.

**Deliverables:** `src/simulation/replay.py`, replay configuration and
DVC stages.

## C2. Real historical drift test

Compare: - Feature A reference/training period against later MOOCCubeX
records. - Feature B reference/training records against
held-out/replayed student records.

Report: - Which fields drifted. - Which did not drift. -
Magnitude/statistical evidence. - Batch sizes. - Statistical test
used. - Limitations due to small sample size or dataset coverage.

**Important:** A valid result may be "no significant drift detected." Do
not change data or thresholds to force a positive drift result.

**Deliverable:** `reports/phase3/real_drift_analysis.md` plus Evidently
reports.

## C3. Controlled drift experiments

Create separate reproducible test scenarios.

### Feature A scenarios

-   Increase the frequency of a selected concept/problem category.
-   Shift one or more numeric feature distributions.
-   Introduce missing values into a monitored feature.
-   Add an unseen category/problem identifier.

### Feature B scenarios

-   Remove or heavily reduce answers for selected question IDs.
-   Increase blank/near-empty answer frequency.
-   Artificially shorten or lengthen answer text.
-   Replace terms with out-of-vocabulary terms.
-   Lower OCR confidence values.
-   Create a skewed question distribution.

Each scenario must: 1. Start from a copy of a real replay batch. 2.
Apply a documented transformation. 3. Save the transformation
configuration/seed. 4. Run the normal monitoring pipeline. 5. Record
whether the expected alert was detected. 6. Keep the original batch
unchanged.

Do not use manipulated data for model promotion or report it as
real-world drift.

**Tools:** pandas, NumPy, Evidently AI, PyTest.

**Deliverables:** `src/simulation/inject_drift.py`, scenario configs and
a detection-results table.

## C4. Threshold calibration

Do not select thresholds solely because they make the demo look
impressive.

1.  Run monitoring on multiple reference-vs-reference splits.
2.  Observe natural variation in the metrics.
3.  Run known controlled-drift scenarios.
4.  Select thresholds that limit false alerts while detecting meaningful
    changes.
5.  Document sample sizes, selected metric, threshold, severity and
    rationale.
6.  Keep thresholds in a configuration file rather than hardcoding them
    throughout the code.

Example structure:

``` yaml
feature_a:
  drift_share_warning: null
  drift_share_critical: null

feature_b:
  empty_answer_rate_warning: null
  ocr_coverage_warning: null

api:
  error_rate_warning: null
  latency_p95_warning_ms: null
```

The `null` values are placeholders. Populate them only after
calibration.

**Deliverable:** `configs/monitoring_thresholds.yaml` and
`reports/phase3/threshold_calibration.md`.

------------------------------------------------------------------------

# D. Feedback and retraining

## D1. Define retraining triggers

Not every alert should cause retraining.

  -----------------------------------------------------------------------
  Event                               Action
  ----------------------------------- -----------------------------------
  API outage                          Investigate service/deployment; do
                                      not retrain

  Missing fields or invalid schema    Fix ingestion/preprocessing; do not
                                      retrain

  OCR confidence/coverage drop        Investigate OCR/layout/data
                                      extraction; do not automatically
                                      retrain the scoring model

  Input drift without verified labels Investigate and collect labels;
                                      schedule evaluation, not automatic
                                      promotion

  Performance degradation on verified Candidate retraining may be
  labels                              triggered

  Sufficient new reviewed/labelled    Retrain and evaluate challenger
  data                                

  Controlled synthetic drift alert    Demonstration only; never promote a
                                      model trained on the manipulated
                                      demo batch
  -----------------------------------------------------------------------

Write explicit rules for each feature because Feature A classification
and Feature B mark regression have different quality metrics.

## D2. Retraining pipeline

Create separate repeatable retraining entry points:

``` bash
python -m src.hobby_learning.train
python -m src.answer_feedback.train
```

The pipeline should: 1. Load a specified DVC data version. 2. Validate
the data contract. 3. Reuse the existing feature/preprocessing logic. 4.
Use fixed random seeds. 5. Apply leakage-safe train/validation/test
splits. 6. Train a challenger model. 7. Evaluate against the existing
champion. 8. Log parameters, metrics and artifacts to MLflow/DAGsHub. 9.
Save model metadata and artifact hash. 10. Produce a promotion
recommendation.

Feature A must preserve user-group/time-aware evaluation and exclude
target leakage.

Feature B must preserve student-grouped evaluation and must not use
corrected PDFs or teacher annotations as model input.

**Tools:** scikit-learn, joblib, MLflow, DAGsHub, DVC, PyTest.

**Deliverables:** retraining modules and reproducible DVC stages.

## D3. User/teacher feedback loop

Use the existing teacher approval workflow for Feature B.

Capture: - Prediction ID/request ID. - Question ID. - Estimated mark. -
Approved/overridden mark. - Whether the teacher accepted the estimate. -
Review timestamp. - Model version.

For Feature A, if the application can receive the actual exercise
outcome later, record the verified outcome against the prediction ID. Do
not treat a predicted probability as feedback.

Keep feedback storage privacy-safe. Store only the minimum required
metadata and approved labels; do not store raw answers in logs. Any
retention of answer text for retraining must be explicitly documented,
access-controlled and consistent with the dataset's licence/privacy
policy.

**Tools:** existing FastAPI approval endpoint, Pydantic schemas,
privacy-safe persistence, MLflow for retraining runs.

## D4. Full lifecycle demonstration

Run one controlled end-to-end lifecycle:

1.  Load a new historical replay batch.
2.  Run schema and quality checks.
3.  Calculate Feature A and Feature B drift.
4.  Trigger a warning using a controlled scenario if natural drift is
    not present.
5.  Show the alert in the dashboard.
6.  Explain whether retraining is justified.
7.  Trigger the relevant challenger training pipeline.
8.  Log the run in MLflow/DAGsHub.
9.  Evaluate champion vs challenger.
10. Promote only if all gates pass.
11. Deploy the approved model artifact through Render.
12. Verify `/ready`, `/api/v1/models` and both prediction endpoints.
13. Demonstrate rollback using a known previous model version.

Clearly distinguish a real historical drift result from the controlled
drift used for the demonstration.

------------------------------------------------------------------------

# E. Model comparison and promotion

## E1. Champion vs challenger

Maintain independent champion/challenger pairs for the two models.

### Feature A metrics

-   F1.
-   Precision.
-   Recall.
-   ROC-AUC.
-   Accuracy.
-   Calibration metric if probability quality is evaluated.

### Feature B metrics

-   MAE.
-   RMSE.
-   Exact-mark accuracy.
-   Within-0.5-mark accuracy.
-   Within-1-mark accuracy.
-   Per-question error.

Evaluate both versions on the same frozen evaluation dataset and same
split. Record the DVC data version and code commit.

Do not compare scores from different splits and claim that the
difference is caused by the model.

## E2. Promotion gates

A challenger can be promoted only if:

-   Required input/output contract tests pass.
-   Model artifact loads successfully.
-   No target leakage is detected.
-   No critical data-quality issue exists.
-   The relevant primary metric meets the agreed minimum.
-   It is not materially worse than the champion on important secondary
    metrics.
-   Per-question/per-group regressions are reviewed.
-   The model metadata and lineage are complete.
-   A reviewer approves the promotion.

Use separate promotion configurations for Feature A and Feature B. Do
not invent a single universal threshold for both models.

## E3. Model registry and deployment

Use MLflow through DAGsHub for run tracking and model artifacts. If the
DAGsHub MLflow registry is available and configured for the repository,
use it for model versions/stages. Otherwise, use the existing model
metadata JSON as the deployment manifest and record the MLflow run ID.

The Render API should load one explicitly selected production
artifact/version. Avoid downloading arbitrary "latest" models on every
request.

The Vercel frontend should display the active version returned by
`/api/v1/models`.

## E4. Rollback

Keep the previous known-good model artifact and metadata available.

Rollback procedure: 1. Select the previous approved version. 2. Update
the deployment manifest/configuration to that exact version. 3. Redeploy
the Render backend. 4. Verify `/ready`. 5. Verify `/api/v1/models`. 6.
Run a smoke prediction for Feature A and Feature B. 7. Record the
rollback reason, timestamp, version and approver.

Do not rely on Render's transient filesystem to preserve model
artifacts.

## E5. Comparison report

Produce a report with one row per model version:

  ------------------------------------------------------------------------
  Feature     Champion    Challenger   Primary     Result      Decision
                                       metric                  
  ----------- ----------- ------------ ----------- ----------- -----------
  Feature A   version     version      F1 /        measured    Promote /
                                       ROC-AUC     values      Reject

  Feature B   version     version      MAE         measured    Promote /
                                                   values      Reject
  ------------------------------------------------------------------------

Include: - Data version. - Code commit. - MLflow run ID. - Evaluation
split. - Metrics and uncertainty/variation where available. - Promotion
gate results. - Final decision and reason.

**Deliverable:** `reports/phase3/model_comparison.md` and
machine-readable CSV/JSON.

------------------------------------------------------------------------

# F. Traceability and auditability

## F1. End-to-end lineage

For every prediction or replay batch, be able to trace:

``` text
Prediction/request ID
    -> feature name
    -> model name/version
    -> model artifact hash
    -> MLflow run ID
    -> code commit
    -> DVC data version
    -> preprocessing/schema version
    -> prediction timestamp
```

Add the relevant metadata to model manifests and monitoring reports.

## F2. Version history

Track: - Raw/reference data versions through DVC. - Processed/replay
data versions through DVC. - Model artifacts and metadata through MLflow
plus the approved deployment manifest. - Source code through Git commit
SHA. - Monitoring configuration through Git. - Threshold configuration
through Git. - Deployment version through Render deployment history.

Never commit raw student PDFs, secrets, `.env` files or MLflow SQLite
database files.

## F3. Audit trail of decisions

Record: - Model candidate version. - Previous champion version. -
Evaluation result. - Gate outcomes. - Decision:
promote/reject/rollback. - Reason. - Reviewer/approver role. -
Timestamp. - Related MLflow run ID and Git commit.

A simple append-only JSON/CSV audit artifact is acceptable for the
coursework demonstration, provided access and retention are documented.
If stronger multi-user audit guarantees are required, use a persistent
database with access controls.

## F4. Reproducibility proof

A second team member should be able to:

1.  Clone the repository.
2.  Install the documented Python 3.11 environment.
3.  Authenticate to DAGsHub if needed.
4.  Pull the required DVC data version.
5.  Run the documented DVC pipeline.
6.  Recreate the model and evaluation outputs.
7.  Compare metrics and artifact hashes.

For deterministic algorithms, use fixed seeds and pinned dependencies.
If exact binary hashes are not stable across platforms/library versions,
document that and demonstrate metric-level reproducibility instead.

## F5. Experiment tracking

Every training/retraining run must log:

-   Feature/model name.
-   Parameters and random seed.
-   Dataset version/hash.
-   Git commit.
-   Preprocessing version.
-   Evaluation split.
-   Metrics.
-   Model artifact.
-   Metadata manifest.
-   Promotion decision, if evaluated.

Use separate MLflow experiments for the two features, for example: -
`hobby_learning` - `answer_feedback`

**Tools:** DAGsHub, MLflow, DVC, Git, JSON metadata manifests.

------------------------------------------------------------------------

# G. Governance

## G1. Model cards

Create two separate model cards.

### Feature A model card

Include: - Intended purpose: estimate exercise correctness
probability. - Intended users and use cases. - Prohibited use: treating
probability as a definitive measure of a learner's ability. - Training
data: MOOCCubeX slice. - Features and target. - Evaluation metrics. -
Known dataset/population limitations. - Model version and artifact
lineage. - Human interpretation requirements.

### Feature B model card

Include: - Intended purpose: assist with short-answer feedback/mark
estimation. - Teacher remains final authority. - Training data and
licence. - TF-IDF/Ridge approach. - OCR dependency and confidence
limitations. - Evaluation metrics and grouped split method. - Known
question-level and OCR coverage limitations. - Version and lineage.

**Deliverables:** `docs/governance/model_card_feature_a.md` and
`docs/governance/model_card_feature_b.md`.

## G2. Dataset datasheets

Create a datasheet for each data source.

### MOOCCubeX

-   Source and citation.
-   Collection context.
-   Selected files/slice.
-   Data fields used.
-   Preprocessing.
-   Language/population limitations.
-   Licence/terms and permitted use.
-   Known missingness and sampling limitations.

### Mendeley examination dataset

-   Dataset DOI and citation.
-   CC BY 4.0 attribution.
-   Number of students/questions/records used.
-   Role of answer key and teacher marks.
-   OCR extraction process.
-   Explicit exclusion of `/Corrected_Pdf/` from model input.
-   Privacy/anonymisation limitations.
-   Known OCR coverage gaps.

**Deliverables:** `docs/governance/datasheet_mooccubex.md` and
`docs/governance/datasheet_mendeley.md`.

## G3. Risk register

Create a table with: - Risk ID. - Risk description. - Likelihood. -
Impact. - Severity. - Mitigation. - Owner. - Status.

Include at least: - OCR misreads handwritten answers. - Low OCR
coverage. - Model bias from narrow training populations. - Data
leakage. - Incorrect teacher-feedback association. - Stale model
artifact. - Drift false positives. - Drift not detected. - Privacy
leakage in logs. - Unauthorised model promotion. - Render service
downtime. - Dependency vulnerabilities.

**Deliverable:** `docs/governance/risk_register.md`.

## G4. Decision log

Record major choices and why: - Why two monitoring pipelines are
maintained. - Why TF-IDF drift is used instead of embedding drift. - Why
question/concept categories replace BERTopic monitoring. - Why replay
simulation is used. - Why a warning does not always trigger
retraining. - Why teacher-approved labels are required for
answer-feedback performance monitoring. - Why the existing Vercel
frontend hosts the dashboard. - Why Render remains the backend host.

**Deliverable:** `docs/governance/decision_log.md`.

## G5. Bias and limitations statement

Explicitly state: - MOOCCubeX is a Chinese-language MOOC dataset and is
not representative of every learner. - The Mendeley examination dataset
is small and specific to its source exam. - OCR performance varies with
handwriting, scan quality and layout. - The answer-feedback model may
perform differently across questions. - Historical replay does not prove
performance on future real-world submissions. - Predictions are
estimates and must not replace teacher judgement.

**Deliverable:** `docs/governance/bias_and_limitations.md`.

## G6. Responsible-use statement

The application is an educational support tool. It does not make final
grading decisions. Teachers retain authority over marks and feedback.
Learner predictions must not be used as the sole basis for high-impact
academic decisions.

Do not describe this system as a medical, financial or investment
advisory system; the generic disclaimer in other project templates does
not apply to this education product.

**Deliverable:** `docs/governance/responsible_use.md`.

## G7. Security practices

-   Keep API keys and DAGsHub credentials in environment
    variables/secrets.
-   Never commit `.env` or credentials.
-   Restrict CORS to the actual Vercel domains.
-   Validate API payloads with Pydantic.
-   Avoid exposing monitoring/admin endpoints without access control.
-   Run `pip-audit` for vulnerable Python dependencies.
-   Run `bandit` for common Python security issues.
-   Use GitHub secret scanning or an equivalent repository secret scan.
-   Keep the existing Docker non-root user.
-   Avoid mounting unnecessary host paths or granting elevated container
    permissions.
-   Pin production dependencies and rebuild images after security
    updates.

**Tools:** GitHub Actions, `pip-audit`, `bandit`, Docker, Render
environment variables.

## G8. Privacy compliance

-   Do not log names, student IDs, learner IDs, raw answers or PDF
    contents.
-   Do not place personal identifiers in Prometheus labels.
-   Keep only the minimum information needed for model evaluation and
    audit.
-   Use random request IDs for correlation.
-   Restrict access to any approved-label store.
-   Document data retention and deletion procedures.
-   Show aggregate metrics and anonymised excerpts only when permitted.
-   Respect the licences and terms of both source datasets.

**Deliverable:** `docs/governance/privacy_and_security.md`.

------------------------------------------------------------------------

# H. Final deliverables

## H1. Final project report

The report must cover:

1.  Existing project architecture and Phase 3 extension.
2.  Feature A and Feature B monitoring design.
3.  Data quality and OCR monitoring.
4.  Real historical drift experiment results.
5.  Controlled drift experiment results.
6.  Threshold calibration methodology.
7.  API/system monitoring.
8.  Logging and privacy.
9.  Feedback and retraining workflow.
10. Champion/challenger evaluation.
11. Promotion/rollback evidence.
12. DAGsHub, DVC and MLflow lineage.
13. Model cards, datasheets and risk register.
14. Limitations and lessons learned.

Do not claim successful live monitoring or retraining unless the
corresponding evidence exists.

**Deliverable:** `reports/phase3/final_phase3_report.md` (export to PDF
if required).

## H2. Final demonstration

Prepare a 8--12 minute walkthrough:

1.  Open the deployed Vercel application.
2.  Show the two application capabilities.
3.  Open the monitoring dashboard.
4.  Show current API health and model versions.
5.  Run one historical replay batch.
6.  Show the real drift report, including metrics that did not drift.
7.  Run a controlled drift scenario.
8.  Show the alert and explain the threshold.
9.  Show OCR coverage/confidence monitoring for Feature B.
10. Trigger challenger retraining.
11. Open the MLflow/DAGsHub run.
12. Show champion-vs-challenger comparison.
13. Demonstrate promotion or rejection.
14. Show rollback procedure or a recorded rollback.
15. Show model cards, datasheets and audit trail.

Prepare screen recordings and saved HTML/JSON reports as backups in case
Render, Vercel or the network is unavailable.

## H3. Team contribution evidence

Each team member must have: - Clearly assigned Phase 3 ownership. - Git
commits/PRs showing their implementation. - Tests and reports for their
part. - A short explanation/demo of their work. - Evidence of the
monitoring/retraining workflow they contributed to.

Use GitHub issues or a project board to assign work. Do not make all
commits under one person's account.

------------------------------------------------------------------------

# 3. Suggested repository structure

Add to the current repository without unnecessarily moving existing
application code.

``` text
MLops_T7/
├── app/                              # Existing Vercel frontend
│   └── ...                           # Add monitoring dashboard views
├── src/
│   ├── api/
│   │   └── ...                       # Add monitoring/feedback routes
│   ├── hobby_learning/
│   │   └── ...                       # Existing Feature A code
│   ├── answer_feedback/
│   │   └── ...                       # Existing Feature B and OCR code
│   ├── monitoring/
│   │   ├── feature_a_drift.py
│   │   ├── feature_b_text_drift.py
│   │   ├── category_drift.py
│   │   ├── data_quality.py
│   │   ├── outlier_checks.py
│   │   ├── source_health.py
│   │   ├── performance.py
│   │   ├── api_metrics.py
│   │   └── alerts.py
│   ├── simulation/
│   │   ├── replay.py
│   │   └── inject_drift.py
│   └── retraining/
│       ├── retrain_feature_a.py
│       ├── retrain_feature_b.py
│       ├── compare_models.py
│       ├── promotion.py
│       └── rollback.py
├── configs/
│   ├── monitoring_thresholds.yaml
│   ├── replay.yaml
│   └── promotion_gates.yaml
├── reports/
│   └── phase3/
│       ├── real_drift_analysis.md
│       ├── threshold_calibration.md
│       ├── model_comparison.md
│       └── final_phase3_report.md
├── docs/
│   └── governance/
│       ├── model_card_feature_a.md
│       ├── model_card_feature_b.md
│       ├── datasheet_mooccubex.md
│       ├── datasheet_mendeley.md
│       ├── risk_register.md
│       ├── decision_log.md
│       ├── bias_and_limitations.md
│       ├── responsible_use.md
│       └── privacy_and_security.md
├── tests/
│   ├── monitoring/
│   ├── simulation/
│   ├── retraining/
│   └── api/
├── dvc.yaml                          # Add reproducible Phase 3 stages
└── .github/
    └── workflows/
        └── ...                       # Extend existing CI
```

This is a proposed structure. Reuse existing modules and tests wherever
they already provide the same functionality.

------------------------------------------------------------------------

# 4. DVC pipeline stages to add

The existing README says `dvc.yaml` has no stages. Add explicit stages
after confirming the actual data paths and scripts.

Suggested logical stages:

``` text
prepare_reference_data
        |
        v
build_replay_batches
        |
        v
validate_batch
        |
        v
monitor_feature_a
        |
        v
monitor_feature_b
        |
        v
generate_monitoring_report
        |
        v
train_challenger (manual/conditional)
        |
        v
evaluate_challenger
        |
        v
promotion_decision
```

Do not make retraining run automatically on every `dvc repro`. Keep the
training/promotion stages separately invokable or gated, so a drift
alert cannot silently replace a production model.

Use DVC to track permitted data snapshots and report artifacts. Use
DAGsHub as the configured remote. Never put raw student PDFs or private
data into Git.

------------------------------------------------------------------------

# 5. Render and Vercel deployment plan

## Render backend

Keep the existing Render web service and `render.yaml`.

Add: - Monitoring routes. - Prometheus `/metrics` endpoint if
required. - Structured logs. - Monitoring/replay execution commands. -
Environment variables for DAGsHub/MLflow credentials where needed. -
Readiness checks for the active model artifacts.

**Important Render limitation:** Do not assume a free web service's
local filesystem is durable. Do not store the only copy of DVC data,
model history, prediction audit history or monitoring history on the
instance. Use DAGsHub/DVC for versioned artifacts and an explicitly
configured persistent store if durable operational records are required.

Run replay/retraining as manually invoked or scheduled jobs only after
checking Render's available plan and background-job support. For the
coursework demonstration, it is acceptable to run the replay/retraining
commands locally and publish the resulting versioned reports to DAGsHub.

## Vercel frontend

Keep the current Vercel deployment.

Add: - Monitoring dashboard page. - Feature A and Feature B monitoring
views. - Model version display. - Alert list. - Model comparison report
view. - Links to safe, non-sensitive reports.

Set the backend URL through the existing frontend environment variable
convention. Do not hardcode secrets or internal credentials in frontend
code.

## No AWS requirement

The complete Phase 3 can be demonstrated with: - GitHub - DAGsHub -
DVC - MLflow - Render - Vercel - Evidently AI - scikit-learn / pandas /
SciPy - PyTest - Docker - GitHub Actions

------------------------------------------------------------------------

# 6. Implementation order and dependencies

Follow this order to avoid building monitoring on top of unstable
data/model interfaces.

  -------------------------------------------------------------------------
  Order             Work package       Depends on        Completion
                                                         evidence
  ----------------- ------------------ ----------------- ------------------
  1                 Audit current      None              Confirmed champion
                    deployed model                       artifact for A and
                    paths, metadata                      B
                    and API contracts                    

  2                 Define             1                 Versioned
                    feature-specific                     reference
                    monitoring schemas                   snapshots
                    and reference                        
                    datasets                             

  3                 Implement          2                 Passing tests and
                    data-quality and                     batch quality
                    source-health                        report
                    checks                               

  4                 Implement Feature  2                 Feature A drift
                    A drift monitoring                   report

  5                 Implement Feature  2                 Feature B
                    B TF-IDF/OCR                         drift/OCR report
                    monitoring                           

  6                 Implement category 2                 Category/outlier
                    and outlier                          report
                    monitoring                           

  7                 Implement API      1                 Metrics endpoint
                    metrics and                          and privacy tests
                    structured logging                   

  8                 Implement replay   3--7              Reproducible
                    pipeline                             replay batches

  9                 Run real drift and 8                 Experiment reports
                    controlled drift                     and detection
                    experiments                          table

  10                Calibrate          9                 Threshold config
                    thresholds and                       and alert tests
                    implement alerts                     

  11                Add Vercel         3--10             Dashboard displays
                    monitoring                           real report data
                    dashboard                            

  12                Implement feedback 1                 Feedback records
                    capture and                          and performance
                    verified-label                       report
                    evaluation                           

  13                Implement          12                Reproducible
                    retraining                           challenger runs
                    pipelines                            

  14                Implement          13                Decision report
                    comparison,                          and rollback
                    promotion and                        evidence
                    rollback                             

  15                Complete           1--14             Model cards,
                    governance and                       datasheets, audit
                    lineage                              trail
                    documentation                        

  16                Final integration, 1--15             End-to-end
                    report and demo                      demonstration
  -------------------------------------------------------------------------

------------------------------------------------------------------------

# 7. Suggested team ownership

Adjust names to match the actual team. The split below follows the
existing Feature A / Feature B / Platform ownership.

  -----------------------------------------------------------------------
  Workstream                          Main responsibilities
  ----------------------------------- -----------------------------------
  Feature A owner                     Feature A data drift, category
                                      drift, performance monitoring,
                                      retraining and model card

  Feature B owner                     TF-IDF/text drift, OCR monitoring,
                                      teacher feedback, mark-performance
                                      monitoring, retraining and model
                                      card

  Platform/API owner                  Shared monitoring contracts, replay
                                      orchestration, API metrics/logging,
                                      dashboard API, alerts, deployment,
                                      CI and integration

  Shared responsibility               Threshold review,
                                      champion/challenger decision,
                                      governance, final report and demo
  -----------------------------------------------------------------------

Every workstream should add tests and documentation. Shared files such
as `dvc.yaml`, requirements files, API schemas and deployment
configuration should have one coordinating owner to prevent merge
conflicts.

------------------------------------------------------------------------

# 8. Definition of done --- Phase 3 checklist

## Monitoring

-   [ ] Feature A data drift is measured against a versioned reference
    dataset.
-   [ ] Feature B TF-IDF/text drift is measured using the deployed
    representation.
-   [ ] OCR coverage, confidence and extraction failures are monitored.
-   [ ] Subject/concept/question distributions are monitored where
    available.
-   [ ] Outlier and unsupported-input rates are recorded.
-   [ ] Data-quality checks run on every replay batch.
-   [ ] Source/replay health is recorded.
-   [ ] Performance metrics use verified labels only.
-   [ ] API request count, latency and errors are measured.
-   [ ] Vercel dashboard displays monitoring results.
-   [ ] Alerts are generated from documented thresholds.

## Logging

-   [ ] Pipeline/API/monitoring logs are structured.
-   [ ] Prediction metadata includes model version and request ID.
-   [ ] Raw answers and personal data do not appear in logs.
-   [ ] Privacy logging tests pass.

## Simulation and experiments

-   [ ] Historical replay runs in repeatable batches.
-   [ ] Real historical drift results are documented honestly.
-   [ ] Controlled drift scenarios are detected by the monitor.
-   [ ] Thresholds are calibrated and justified.

## Feedback and retraining

-   [ ] Retraining trigger rules are documented.
-   [ ] Both feature models have repeatable retraining entry points.
-   [ ] Teacher/verified outcome feedback is captured safely.
-   [ ] One complete lifecycle demonstration is recorded.

## Model comparison and promotion

-   [ ] Champion and challenger use the same evaluation data.
-   [ ] Feature-specific promotion gates are implemented.
-   [ ] Promotion decisions are recorded.
-   [ ] Rollback to a previous approved version is demonstrated.
-   [ ] Side-by-side comparison report is generated.

## Traceability and governance

-   [ ] Prediction-to-model/data/code lineage is available.
-   [ ] Data/model/code/threshold versions are recorded.
-   [ ] Promotion/rejection decisions have an audit trail.
-   [ ] Another team member reproduces a run.
-   [ ] MLflow runs and artifacts are searchable in DAGsHub.
-   [ ] Both model cards and both dataset datasheets exist.
-   [ ] Risk register and decision log exist.
-   [ ] Bias, limitations, responsible-use and privacy statements exist.
-   [ ] Security/dependency checks are included in CI.

## Final delivery

-   [ ] Final report is complete.
-   [ ] Live demo and recorded backup are ready.
-   [ ] Each member can explain and demonstrate their own contribution.

------------------------------------------------------------------------

# 9. Final implementation principles

1.  Monitor the two models separately because their features, outputs
    and evaluation metrics are different.
2.  Monitor what the deployed models actually consume. Do not add
    embedding or topic-model claims that are not supported by the
    implementation.
3.  Treat OCR quality as a major operational metric, not just a
    preprocessing detail.
4.  Do not claim production performance without verified outcomes.
5.  Historical replay is a simulation, not proof of a live data feed.
6.  A drift alert is a reason to investigate, not an automatic
    instruction to retrain.
7.  Never promote a challenger solely because it was trained more
    recently.
8.  Keep Render and Vercel as the deployment platforms; DAGsHub remains
    the MLOps workspace.
9.  Keep all thresholds, model versions and experiment outputs
    traceable.
10. Prefer a small, working, reproducible lifecycle over a large stack
    of tools that the team cannot reliably demonstrate.

**The Phase 3 success criterion is not simply that drift charts exist.
It is that the team can show a reproducible chain from a new/replayed
batch, through quality and drift monitoring, to a justified retraining
decision, model evaluation, promotion or rejection, and a recoverable
deployment.**
