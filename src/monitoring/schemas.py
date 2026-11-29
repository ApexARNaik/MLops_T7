"""Feature-specific monitoring schemas and data-quality / ingestion health checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MonitoringSchema:
    name: str
    distribution_source: str
    numeric_features: tuple[str, ...]
    categorical_features: tuple[str, ...] = ()
    target_column: str | None = None
    max_missing_rate: float = 0.15


FEATURE_A_SERVING_SCHEMA = MonitoringSchema(
    name="feature_a_serving_mooccubex",
    distribution_source="MOOCCubeX serving distribution (models/learning_model.joblib)",
    numeric_features=(
        "u_prev_n",
        "u_prev_rate",
        "u_prev_attempts_mean",
        "gap_hours",
        "n_concepts",
        "p_rate",
        "c_rate",
    ),
    target_column="correct",
)

FEATURE_A_CANDIDATE_SCHEMA = MonitoringSchema(
    name="feature_a_candidate_assistments",
    distribution_source="ASSISTments candidate distribution (data/hobby_learning/processed/events.csv)",
    numeric_features=(
        "user_prev_count",
        "user_prev_accuracy",
        "user_prev_attempts_mean",
        "user_prev_hints_mean",
        "user_skill_prev_count",
        "user_skill_prev_accuracy",
        "n_skill_components",
    ),
    categorical_features=("skill_name",),
    target_column="correct",
    max_missing_rate=0.35,
)

FEATURE_B_SCHEMA = MonitoringSchema(
    name="feature_b_answer_feedback",
    distribution_source="Mendeley short-answer distribution (Q21-Q35)",
    numeric_features=(
        "tfidf_cos",
        "coverage",
        "max_point_hit",
        "n_words",
        "log_words",
        "question_mean_mark",
        "max_mark",
        "ocr_conf",
    ),
    categorical_features=("qid",),
    target_column="mark",
    max_missing_rate=0.65,
)


@dataclass
class QualityResult:
    schema_name: str
    n_rows: int
    missing_columns: list[str] = field(default_factory=list)
    missing_rates: dict[str, float] = field(default_factory=dict)
    outlier_rates: dict[str, float] = field(default_factory=dict)
    duplicate_rows: int = 0
    healthy: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_name": self.schema_name,
            "n_rows": self.n_rows,
            "missing_columns": self.missing_columns,
            "missing_rates": self.missing_rates,
            "outlier_rates": self.outlier_rates,
            "duplicate_rows": self.duplicate_rows,
            "healthy": self.healthy,
        }


def validate_dataframe_quality(df: pd.DataFrame, schema: MonitoringSchema) -> QualityResult:
    """Validate schema, missingness, duplicates, and IQR outliers for a batch."""
    expected = list(schema.numeric_features) + list(schema.categorical_features)
    missing_cols = [c for c in expected if c not in df.columns]
    n_rows = int(len(df))
    missing_rates: dict[str, float] = {}
    outlier_rates: dict[str, float] = {}

    if n_rows > 0:
        for col in expected:
            if col in df.columns:
                missing_rates[col] = round(float(df[col].isna().mean()), 6)
        for col in schema.numeric_features:
            if col in df.columns:
                series = pd.to_numeric(df[col], errors="coerce").dropna()
                if len(series) >= 4:
                    q1, q3 = np.percentile(series, [25, 75])
                    iqr = q3 - q1
                    if iqr > 0:
                        outliers = ((series < q1 - 3.0 * iqr) | (series > q3 + 3.0 * iqr)).mean()
                        outlier_rates[col] = round(float(outliers), 6)
                    else:
                        outlier_rates[col] = 0.0
                else:
                    outlier_rates[col] = 0.0

    dup_rows = int(df.duplicated().sum()) if n_rows > 0 else 0
    max_miss = max(missing_rates.values(), default=0.0)
    healthy = (len(missing_cols) == 0) and (n_rows > 0) and (max_miss <= schema.max_missing_rate)

    return QualityResult(
        schema_name=schema.name,
        n_rows=n_rows,
        missing_columns=missing_cols,
        missing_rates=missing_rates,
        outlier_rates=outlier_rates,
        duplicate_rows=dup_rows,
        healthy=healthy,
    )
