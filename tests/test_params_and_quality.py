"""Regression tests for params.yaml consumption, model quality, and API contracts."""

import json
import time
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from src.answer_feedback import train as answer_train
from src.answer_feedback.predict import evaluate
from src.api.main import app
from src.common.models import load_serving_model
from src.common.params import get_seed, load_params
from src.hobby_learning import threshold_experiment, train as hobby_train

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_params_yaml_loaded_and_consumed():
    params = load_params()
    assert params.get("seed") == 42
    assert get_seed() == 42
    assert hobby_train.DEFAULT_SEED == 42
    assert answer_train.RANDOM_SEED == 42
    assert answer_train.N_FOLDS == int(params["answer_feedback"]["cv_folds"])
    assert threshold_experiment.THRESHOLDS == list(params["hobby_learning"]["threshold_grid"])


def test_params_yaml_override_takes_effect(tmp_path):
    custom_params = tmp_path / "params.yaml"
    custom_params.write_text("seed: 123\nhobby_learning:\n  threshold_grid: [0.25, 0.75]\n", encoding="utf-8")
    loaded = load_params(custom_params)
    assert get_seed(custom_params) == 123
    assert loaded["hobby_learning"]["threshold_grid"] == [0.25, 0.75]


def test_hobby_learning_model_quality_and_no_leakage():
    meta = json.loads((REPO_ROOT / "models" / "learning_meta.json").read_text(encoding="utf-8"))
    assert meta["model_name"] == "study-assistant-learning-model"
    assert "score" not in meta["features"]
    assert "attempts" not in meta["features"]
    metrics = meta["metrics"]
    assert metrics["f1"] >= 0.75
    assert metrics["roc_auc"] >= 0.80

    model = load_serving_model("learning")
    sample = pd.DataFrame(
        [
            {
                "u_prev_n": 5,
                "u_prev_rate": 0.8,
                "u_prev_attempts_mean": 1.1,
                "gap_hours": 2.0,
                "n_concepts": 2,
                "p_rate": 0.75,
                "c_rate": 0.72,
            }
        ]
    )
    prob = float(model.predict_proba(sample)[0][1])
    assert 0.0 <= prob <= 1.0


def test_answer_feedback_model_quality_and_bounds():
    meta = json.loads((REPO_ROOT / "models" / "answer_meta.json").read_text(encoding="utf-8"))
    assert meta["model_name"] == "study-assistant-answer-scoring-model"
    assert meta.get("algorithm") == "baseline_question_mean"
    cv = meta["metrics"]["cv_5fold"]
    assert cv["mean_mae"] <= 0.65
    assert cv["mean_within_0.5_accuracy"] >= 0.75

    res = evaluate({"Q21": "Photosynthesis converts light energy into chemical energy."})
    item = res["data"]["results"][0]
    assert 0.0 <= item["estimated_mark"] <= item["max_mark"] <= 2.0
    assert item["status"] == "pending_teacher_review"
    assert item["approved_mark"] is None


def test_api_warm_latency_and_privacy(caplog):
    client = TestClient(app)
    secret_text = "UNIQUE_STUDENT_SECRET_ANSWER_XYZ"
    t0 = time.perf_counter()
    resp = client.post(
        "/api/v1/answer-feedback/evaluate",
        json={"assessment_id": "A_PRIV", "answers": {"Q21": secret_text}},
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert resp.status_code == 200
    assert elapsed_ms < 5000
    assert secret_text not in caplog.text


def test_answer_feedback_mlflow_packaging_isolated(tmp_path):
    import mlflow
    import mlflow.pyfunc
    import mlflow.sklearn
    from mlflow.models.signature import infer_signature
    from src.answer_feedback.train import BaselineQuestionMeanModel

    df = pd.DataFrame({"qid": ["Q21", "Q21", "Q22"], "mark": [2.0, 1.5, 1.0]})
    model = BaselineQuestionMeanModel().fit(df, df["mark"])
    sig = infer_signature(df[["qid"]], model.predict(df[["qid"]]))

    mlflow.set_tracking_uri(f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("isolated_test_exp")
    with mlflow.start_run() as run:
        mlflow.sklearn.log_model(
            model,
            artifact_path="mlflow_model",
            signature=sig,
            serialization_format="cloudpickle",
        )
        run_id = run.info.run_id

    loaded = mlflow.pyfunc.load_model(f"runs:/{run_id}/mlflow_model")
    preds = loaded.predict(df[["qid"]])
    assert len(preds) == 3

