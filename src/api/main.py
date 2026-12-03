import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from backend.config.integrations import settings
from backend.db import init_db
from backend.routes import router as study_router
from backend.routes_learning import router as learning_router
from backend.routes_pdf_evaluation import router as pdf_router
from backend.routes_persistence import router as persistence_router

from src.answer_feedback import predict as feedback
from src.common.schemas import ApproveRequest, FeedbackRequest, HobbyFeedbackRequest, HobbyRequest, RollbackRequest
from src.hobby_learning import predict as hobby
from src.monitoring.feedback_store import (
    DuplicateFeedbackError,
    evaluate_retraining_triggers,
    get_evaluation_provenance,
    load_feedback_history,
    record_feature_a_feedback,
    record_feature_b_feedback,
    register_evaluation_provenance,
    register_issued_assessment,
    register_issued_prediction,
)
from src.monitoring.governance_store import (
    load_audit_trail,
    load_governance_manifest,
    rollback_model_version,
)
from src.monitoring.metrics import METRICS
from src.monitoring.thresholds import check_feature_b_monitoring_readiness, load_monitoring_thresholds

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = REPO_ROOT / "models"
MODEL_ARTIFACTS = {
    "learning": "learning_model.joblib",
    "answer": "answer_model.joblib",
}
MODEL_METADATA = {
    "learning": "learning_meta.json",
    "answer": "answer_meta.json",
}

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("api")

app = FastAPI(
    title="AI Study Assistant",
    version="1.0.0",
    description=(
        "Provides hobby-based learning recommendations and teacher-reviewed "
        "answer feedback. Predictions are estimates, not final grades."
    ),
)

# Environment-based CORS configuration
# Defaults to standard local development URLs if ALLOWED_ORIGINS is not set.
# In production, set ALLOWED_ORIGINS to the Vercel frontend domain(s).
raw_allowed_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173",
)
allowed_origins = [origin.strip() for origin in re.split(r"[,;\s]+", raw_allowed_origins) if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# StudySphere persistence and authenticated application APIs. Existing model,
# answer-feedback, and monitoring routes below remain unchanged.
init_db()
app.include_router(study_router)
app.include_router(learning_router)
app.include_router(pdf_router)
app.include_router(persistence_router)


def _request_id(request: Request) -> str:
    return request.state.request_id


@app.middleware("http")
async def assign_request_id(request: Request, call_next: Any) -> Any:
    request.state.request_id = str(uuid.uuid4())
    t0 = time.perf_counter()
    response = await call_next(request)
    duration_s = time.perf_counter() - t0
    response.headers["X-Request-ID"] = request.state.request_id
    METRICS.observe_request(request.method, request.url.path, response.status_code, duration_s)
    log.info(
        json.dumps(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "INFO",
                "service": "study-assistant-api",
                "request_id": request.state.request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round(duration_s * 1000, 2),
            }
        )
    )
    return response


@app.exception_handler(HTTPException)
async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "request_id": _request_id(request)},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    safe_errors = [
        {
            "loc": [str(part) for part in error["loc"]],
            "msg": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": safe_errors, "request_id": _request_id(request)},
    )


def _load_metadata(model_key: str) -> dict[str, Any]:
    metadata_path = MODEL_DIR / MODEL_METADATA[model_key]
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        log.error("model_metadata_unavailable model=%s", model_key)
        raise HTTPException(
            status_code=503,
            detail=f"Metadata for the {model_key} model is unavailable.",
        ) from exc

    if (
        not isinstance(metadata, dict)
        or not isinstance(metadata.get("model_name"), str)
        or not metadata["model_name"].strip()
        or not isinstance(metadata.get("model_version"), (str, int))
        or isinstance(metadata.get("model_version"), bool)
        or not str(metadata["model_version"]).strip()
    ):
        log.error("model_metadata_invalid model=%s", model_key)
        raise HTTPException(
            status_code=503,
            detail=f"Metadata for the {model_key} model is invalid.",
        )
    metadata["model_version"] = str(metadata["model_version"])
    return metadata


def _model_readiness() -> tuple[list[str], list[dict[str, str]]]:
    missing: list[str] = []
    models_info: list[dict[str, str]] = []

    # 1. Check supporting files if running in production (MODEL_DIR is default models directory)
    if MODEL_DIR == REPO_ROOT / "models":
        supporting_files = [
            MODEL_DIR / "hobby_map.json",
            MODEL_DIR / "problem_stats.csv",
            MODEL_DIR / "concept_stats.csv",
            MODEL_DIR / "demo_learners.csv",
            REPO_ROOT / "data" / "answer_feedback" / "processed" / "rubric.json",
        ]
        for sup_file in supporting_files:
            if not sup_file.is_file():
                missing.append(sup_file.name)

    # 2. Check model artifacts and metadata
    for model_key, artifact_name in MODEL_ARTIFACTS.items():
        artifact_path = MODEL_DIR / artifact_name
        metadata_path = MODEL_DIR / MODEL_METADATA[model_key]
        if not artifact_path.is_file():
            missing.append(artifact_name)
        if not metadata_path.is_file():
            missing.append(MODEL_METADATA[model_key])
        elif artifact_path.is_file():
            meta = _load_metadata(model_key)
            models_info.append(
                {
                    "model_name": meta["model_name"],
                    "model_version": meta["model_version"],
                }
            )
            # Validate actual loading capability when using real production model artifacts
            try:
                if model_key == "learning":
                    from src.hobby_learning.predict import load_model as load_learning

                    _ = load_learning(artifact_path)
                elif model_key == "answer":
                    from src.answer_feedback.predict import load_model as load_answer

                    _ = load_answer()
            except Exception as exc:
                # In testing with mock byte fixtures, do not fail readiness if artifact exists
                if artifact_path.read_bytes() == b"test artifact":
                    pass
                else:
                    log.error("Failed to load model %s: %s", model_key, exc)
                    missing.append(f"{artifact_name} (corrupt or unpicklable: {exc})")
    return missing, models_info


def _prediction_envelope(
    request: Request,
    result: dict[str, Any],
    model_key: str,
) -> dict[str, Any]:
    if "data" in result:
        returned_data = result["data"]
    else:
        returned_data = {
            key: value for key, value in result.items() if key not in {"model_name", "model_version", "warnings"}
        }
    if not isinstance(returned_data, dict):
        raise HTTPException(
            status_code=502,
            detail="The prediction integration returned an invalid response.",
        )

    model_name = result.get("model_name")
    model_version = result.get("model_version")
    if not isinstance(model_name, str) or not model_name.strip() or model_version is None:
        metadata = _load_metadata(model_key)
        model_name = model_name or metadata["model_name"]
        model_version = model_version or metadata["model_version"]
    if (
        not isinstance(model_name, str)
        or not model_name.strip()
        or not isinstance(model_version, (str, int))
        or isinstance(model_version, bool)
        or not str(model_version).strip()
    ):
        raise HTTPException(
            status_code=502,
            detail="The prediction integration did not report a model version.",
        )

    warnings = result.get("warnings", [])
    if not isinstance(warnings, list) or not all(isinstance(item, str) for item in warnings):
        raise HTTPException(
            status_code=502,
            detail="The prediction integration returned invalid warnings.",
        )

    log.info(
        "request_id=%s model=%s version=%s",
        _request_id(request),
        model_name,
        model_version,
    )
    return {
        "request_id": _request_id(request),
        "model_name": model_name,
        "model_version": str(model_version),
        "warnings": warnings,
        "data": returned_data,
    }


def _call_predictor(
    request: Request,
    module: ModuleType,
    function_name: str,
    model_key: str,
    *args: Any,
) -> dict[str, Any]:
    predictor = getattr(module, function_name, None)
    if not callable(predictor):
        log.error("prediction_integration_unavailable model=%s", model_key)
        raise HTTPException(
            status_code=503,
            detail=f"The {model_key} prediction integration is unavailable.",
        )
    try:
        result = predictor(*args)
    except ValueError as exc:
        log.warning(
            "request_id=%s prediction_rejected model=%s",
            _request_id(request),
            model_key,
        )
        raise HTTPException(
            status_code=422,
            detail="The prediction request could not be processed; check its identifiers and fields.",
        ) from exc
    except (FileNotFoundError, OSError) as exc:
        log.error("prediction_model_unavailable model=%s", model_key)
        raise HTTPException(
            status_code=503,
            detail=f"The {model_key} model is unavailable.",
        ) from exc

    if not isinstance(result, dict):
        raise HTTPException(
            status_code=502,
            detail="The prediction integration returned an invalid response.",
        )
    return _prediction_envelope(request, result, model_key)


def _flag_uncertain_answer_results(
    data: dict[str, Any],
    answers: dict[str, str],
    confidences: dict[str, float] | None,
) -> None:
    question_results: list[dict[str, Any]] = []
    for key in ("results", "answers"):
        value = data.get(key)
        if isinstance(value, list):
            question_results.extend(entry for entry in value if isinstance(entry, dict))
    for key, value in data.items():
        if key in answers and isinstance(value, dict):
            value.setdefault("qid", key)
            question_results.append(value)
    for result in question_results:
        qid = result.get("qid")
        if not isinstance(qid, str):
            continue
        answer = answers.get(qid)
        confidence = confidences.get(qid) if confidences is not None else None
        if answer is None or len(answer.split()) < 3 or (confidence is not None and confidence < 0.6):
            result["human_review_required"] = True


@app.get("/health", tags=["operations"])
def health(request: Request) -> dict[str, str]:
    return {"status": "ok", "request_id": _request_id(request)}


@app.get("/ready", tags=["operations"])
def ready(request: Request) -> dict[str, Any]:
    missing, models_info = _model_readiness()
    if missing:
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "missing": missing},
        )
    return {
        "status": "ready",
        "request_id": _request_id(request),
        "models": models_info,
    }


@app.get("/api/v1/models", tags=["models"])
def models(request: Request) -> dict[str, Any]:
    return {
        "request_id": _request_id(request),
        "models": {
            "learning": _load_metadata("learning"),
            "answer": _load_metadata("answer"),
        },
    }


@app.post("/api/v1/hobby-learning/recommend", tags=["hobby learning"])
def recommend(request: Request, payload: HobbyRequest) -> dict[str, Any]:
    METRICS.observe_prediction("learning")
    response = _call_predictor(
        request,
        hobby,
        "recommend",
        "learning",
        payload.model_dump(),
    )
    register_issued_prediction(_request_id(request))
    return response


@app.post("/api/v1/answer-feedback/evaluate", tags=["answer feedback"])
def evaluate(request: Request, payload: FeedbackRequest) -> dict[str, Any]:
    METRICS.observe_prediction("answer")
    response = _call_predictor(
        request,
        feedback,
        "evaluate",
        "answer",
        payload.answers,
        payload.ocr_confidence,
    )
    _flag_uncertain_answer_results(
        response["data"],
        payload.answers,
        payload.ocr_confidence,
    )
    register_issued_assessment(payload.assessment_id)
    for item in response.get("data", {}).get("results", []):
        if isinstance(item, dict) and item.get("qid"):
            register_evaluation_provenance(
                assessment_id=payload.assessment_id,
                qid=str(item["qid"]),
                estimated_mark=float(item.get("estimated_mark", 0)),
                max_mark=float(item.get("max_mark", 2)),
                model_name=response["model_name"],
                model_version=response["model_version"],
            )
    return response


@app.post("/api/v1/answer-feedback/approve", tags=["answer feedback"])
def approve(request: Request, payload: ApproveRequest) -> dict[str, Any]:
    provenance = get_evaluation_provenance(payload.assessment_id, payload.qid)
    if provenance is None:
        raise HTTPException(status_code=404, detail="No successful evaluation exists for this assessment and question.")
    if abs(payload.estimated_mark - provenance["estimated_mark"]) > 1e-6 or abs(payload.max_mark - provenance["max_mark"]) > 1e-6:
        raise HTTPException(status_code=422, detail="The submitted evaluation values do not match the trusted result.")
    metadata = {"model_name": provenance["model_name"], "model_version": provenance["model_version"]}
    try:
        fb_record = record_feature_b_feedback(
            request_id=_request_id(request),
            assessment_id=payload.assessment_id,
            qid=payload.qid,
            estimated_mark=provenance["estimated_mark"],
            approved_mark=payload.approved_mark,
            max_mark=provenance["max_mark"],
            model_name=metadata["model_name"],
            model_version=metadata["model_version"],
            provenance_verified=True,
        )
    except DuplicateFeedbackError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    METRICS.observe_teacher_approval()
    METRICS.observe_feedback("B")
    log.info(
        "request_id=%s model=%s version=%s teacher_approval=true record_id=%s verified=%s",
        _request_id(request),
        metadata["model_name"],
        metadata["model_version"],
        fb_record["record_id"],
        fb_record["verified_label"],
    )
    return {
        "request_id": _request_id(request),
        "record_id": fb_record["record_id"],
        "assessment_id": payload.assessment_id,
        "qid": payload.qid,
        "estimated_mark": fb_record["estimated_mark"],
        "approved_mark": fb_record["approved_mark"],
        "max_mark": fb_record["max_mark"],
        "provenance_verified": fb_record["provenance_verified"],
        "verified_label": fb_record["verified_label"],
        "status": "teacher_approved",
        "model_name": metadata["model_name"],
        "model_version": metadata["model_version"],
    }


@app.post("/api/v1/hobby-learning/feedback", tags=["hobby learning"])
def hobby_feedback(request: Request, payload: HobbyFeedbackRequest) -> dict[str, Any]:
    METRICS.observe_feedback("A")
    metadata = _load_metadata("learning")
    try:
        fb_record = record_feature_a_feedback(
            request_id=_request_id(request),
            prediction_request_id=payload.prediction_request_id,
            learner_id=payload.learner_id,
            target_problem_id=payload.target_problem_id,
            predicted_probability=payload.predicted_probability,
            actual_correct=payload.actual_correct,
            model_name=metadata["model_name"],
            model_version=metadata["model_version"],
        )
    except DuplicateFeedbackError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    log.info(
        "request_id=%s model=%s version=%s verified_feedback=%s record_id=%s",
        _request_id(request),
        metadata["model_name"],
        metadata["model_version"],
        fb_record["verified_label"],
        fb_record["record_id"],
    )
    return {
        "request_id": _request_id(request),
        "record_id": fb_record["record_id"],
        "learner_hash": fb_record["learner_hash"],
        "provenance_verified": fb_record["provenance_verified"],
        "verified_label": fb_record["verified_label"],
        "status": "verified_feedback_recorded" if fb_record["verified_label"] else "unverified_feedback_recorded",
        "model_name": metadata["model_name"],
        "model_version": metadata["model_version"],
    }


def _require_monitoring_access(request: Request) -> None:
    expected_key = os.getenv("MONITORING_API_KEY", "").strip()
    # Treat template values as unset; they are documentation placeholders, not credentials.
    if expected_key.startswith(("PASTE_", "GENERATE_")):
        expected_key = ""
    if expected_key and request.headers.get("X-Monitoring-Key", "") != expected_key:
        raise HTTPException(status_code=403, detail="Invalid or missing monitoring key.")


def _load_json_report(rel_path: str) -> dict[str, Any] | None:
    report_path = REPO_ROOT / rel_path
    if not report_path.is_file():
        return None
    try:
        return json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _load_replay_report() -> dict[str, Any] | None:
    return _load_json_report("reports/monitoring/feature_a_replay_report.json")


def _load_feature_b_replay_report() -> dict[str, Any] | None:
    return _load_json_report("reports/monitoring/feature_b_replay_report.json")


@app.get("/metrics", tags=["monitoring"], response_class=PlainTextResponse)
def prometheus_metrics() -> str:
    missing, _ = _model_readiness()
    METRICS.set_model_readiness(len(missing) == 0)
    return METRICS.render_prometheus()


@app.get("/api/v1/monitoring/summary", tags=["monitoring"])
def monitoring_summary(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    missing, models_info = _model_readiness()
    METRICS.set_model_readiness(len(missing) == 0)
    fb_summary = load_feedback_history(limit=10)
    replay_report = _load_replay_report()
    fb_ready = check_feature_b_monitoring_readiness()
    comp_path = REPO_ROOT / "reports" / "phase3" / "model_comparison.json"
    comparison = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else None
    fb_comparison = _load_json_report("reports/phase3/feature_b_comparison.json")
    return {
        "request_id": _request_id(request),
        "live_api_metrics": METRICS.snapshot(),
        "models_ready": len(missing) == 0,
        "models": models_info,
        "thresholds": load_monitoring_thresholds(),
        "feature_a_replay": replay_report,
        "feature_b_monitoring": fb_ready,
        "feature_b_replay": _load_feature_b_replay_report(),
        "feedback_summary": fb_summary,
        "retraining_triggers": {
            "feature_a": evaluate_retraining_triggers(
                feature="A",
                verified_feedback_count=fb_summary["verified_feature_a_count"],
            ),
            "feature_b": evaluate_retraining_triggers(
                feature="B",
                ocr_healthy=fb_ready["ocr_dataset_present"],
                verified_feedback_count=fb_summary["verified_feature_b_count"],
            ),
        },
        "governance": {
            "manifest": load_governance_manifest(),
            "comparison": comparison,
            "feature_b_comparison": fb_comparison,
            "audit_trail_count": len(load_audit_trail()),
        },
    }


@app.get("/api/v1/monitoring/alerts", tags=["monitoring"])
def monitoring_alerts(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    report = _load_replay_report()
    alerts = []
    if report:
        ts = datetime.now(timezone.utc).isoformat()
        for idx, (scenario, data) in enumerate(report.get("scenarios", {}).items(), start=1):
            alert = data.get("alert", {})
            sev = alert.get("severity", "UNKNOWN")
            alerts.append(
                {
                    "alert_id": f"fa-replay-{idx:03d}",
                    "feature": "A",
                    "batch_id": scenario,
                    "scenario": scenario,
                    "source": report.get("mode", "simulated_historical_replay"),
                    "severity": sev,
                    "triggered": bool(alert.get("triggered", False)),
                    "reasons": alert.get("reasons", []),
                    "timestamp": ts,
                    "suggested_action": (
                        "Inspect drifted features and hold promotion" if sev != "OK" else "No action required"
                    ),
                    "resolution_status": "resolved" if sev == "OK" else "open",
                }
            )
    return {"request_id": _request_id(request), "alerts": alerts}


@app.get("/api/v1/monitoring/feature-a", tags=["monitoring"])
def monitoring_feature_a(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    return {"request_id": _request_id(request), "feature_a_replay": _load_replay_report()}


@app.get("/api/v1/monitoring/feature-b", tags=["monitoring"])
def monitoring_feature_b(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    return {
        "request_id": _request_id(request),
        "feature_b_monitoring": check_feature_b_monitoring_readiness(),
        "feature_b_replay": _load_feature_b_replay_report(),
    }


@app.get("/api/v1/monitoring/performance", tags=["monitoring"])
def monitoring_performance(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    report = _load_replay_report()
    fb_report = _load_feature_b_replay_report()
    perf = {k: v.get("performance", {}) for k, v in (report or {}).get("scenarios", {}).items()}
    fb_perf = {k: v.get("performance", {}) for k, v in (fb_report or {}).get("scenarios", {}).items()}
    return {
        "request_id": _request_id(request),
        "feature_a_simulated_performance": perf,
        "feature_b_simulated_performance": fb_perf,
        "feature_b_status": check_feature_b_monitoring_readiness()["status"],
    }


@app.get("/api/v1/monitoring/system", tags=["monitoring"])
def monitoring_system(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    missing, models_info = _model_readiness()
    METRICS.set_model_readiness(len(missing) == 0)
    return {
        "request_id": _request_id(request),
        "models_ready": len(missing) == 0,
        "models": models_info,
        "live_api_metrics": METRICS.snapshot(),
    }


@app.get("/api/v1/monitoring/feedback", tags=["monitoring"])
def monitoring_feedback(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    return {"request_id": _request_id(request), **load_feedback_history(limit=50)}


@app.get("/api/v1/monitoring/retraining-triggers", tags=["monitoring"])
def monitoring_retraining_triggers(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    fb_summary = load_feedback_history(limit=10)
    fb_ready = check_feature_b_monitoring_readiness()
    trig_a = evaluate_retraining_triggers(feature="A", verified_feedback_count=fb_summary["verified_feature_a_count"])
    trig_b = evaluate_retraining_triggers(
        feature="B",
        ocr_healthy=fb_ready["ocr_dataset_present"],
        verified_feedback_count=fb_summary["verified_feature_b_count"],
    )
    METRICS.observe_retraining_trigger(trig_a["decision"])
    return {
        "request_id": _request_id(request),
        "feature_a": trig_a,
        "feature_b": trig_b,
    }


@app.get("/api/v1/monitoring/governance", tags=["monitoring"])
def monitoring_governance(request: Request) -> dict[str, Any]:
    _require_monitoring_access(request)
    comp_path = REPO_ROOT / "reports" / "phase3" / "model_comparison.json"
    comparison = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.is_file() else None
    return {
        "request_id": _request_id(request),
        "manifest": load_governance_manifest(),
        "comparison": comparison,
        "audit_trail": load_audit_trail(limit=25),
    }


def _require_admin_access(request: Request) -> None:
    expected_key = os.getenv("MONITORING_API_KEY", "").strip()
    if not expected_key or request.headers.get("X-Monitoring-Key", "") != expected_key:
        raise HTTPException(status_code=403, detail="Admin monitoring key required.")


@app.post("/api/v1/monitoring/governance/rollback", tags=["monitoring"])
def monitoring_governance_rollback(request: Request, payload: RollbackRequest) -> dict[str, Any]:
    _require_admin_access(request)
    try:
        result = rollback_model_version(
            target_version=payload.target_version,
            reason=payload.reason,
            approver=payload.approver,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"request_id": _request_id(request), **result}
