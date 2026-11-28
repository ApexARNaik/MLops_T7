"""Independent held-out evaluation script (distinct from metadata/smoke tests)."""

from __future__ import annotations

from pathlib import Path

from sklearn.metrics import f1_score, mean_absolute_error, roc_auc_score
import pandas as pd

from src.common.models import load_serving_model

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    """Run independent held-out evaluation if held-out datasets are present."""
    events_path = REPO_ROOT / "data" / "hobby_learning" / "processed" / "events.csv"
    features_path = REPO_ROOT / "data" / "answer_feedback" / "processed" / "features.csv"

    if not events_path.is_file() or not features_path.is_file():
        print("BLOCKED: Mandatory held-out datasets not found locally. Run `dvc pull` after restoring DVC cache.")
        return 1

    if events_path.is_file():
        df_a = pd.read_csv(events_path)
        model_a = load_serving_model("learning")
        feature_cols = [
            "u_prev_n",
            "u_prev_rate",
            "u_prev_attempts_mean",
            "gap_hours",
            "n_concepts",
            "p_rate",
            "c_rate",
        ]
        if all(c in df_a.columns for c in feature_cols + ["correct"]):
            probs = model_a.predict_proba(df_a[feature_cols])[:, 1]
            preds = (probs >= 0.5).astype(int)
            print(
                f"Feature A held-out: f1={f1_score(df_a['correct'], preds):.4f}, roc_auc={roc_auc_score(df_a['correct'], probs):.4f}"
            )

    if features_path.is_file():
        df_b = pd.read_csv(features_path)
        model_b = load_serving_model("answer")
        if "mark" in df_b.columns:
            preds_b = model_b.predict(df_b)
            print(f"Feature B held-out: mae={mean_absolute_error(df_b['mark'], preds_b):.4f}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
