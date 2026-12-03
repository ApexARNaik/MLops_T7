"""Standalone Evidently AI data-drift simulation and interactive graph report."""

from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from evidently import Report
    from evidently.presets import DataDriftPreset
except ImportError:
    from evidently.metric_preset import DataDriftPreset
    from evidently.report import Report


def build_datasets(seed: int = 42, n_rows: int = 1000) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load Feature A events.csv if present, otherwise generate synthetic Feature A data."""
    events_path = Path("data/hobby_learning/processed/events.csv")
    if events_path.is_file():
        df = pd.read_csv(events_path).sort_values("order_id").reset_index(drop=True)
        cols = [
            "user_prev_count",
            "user_prev_accuracy",
            "user_prev_attempts_mean",
            "user_prev_hints_mean",
            "user_skill_prev_count",
            "user_skill_prev_accuracy",
            "n_skill_components",
            "skill_name",
        ]
        df = df[[c for c in cols if c in df.columns]].dropna().head(n_rows * 2)
        mid = len(df) // 2
        ref_df = df.iloc[:mid].copy()
        cur_df = df.iloc[mid:].copy()
    else:
        rng = np.random.default_rng(seed)
        skills = ["Algebra", "Fractions", "Geometry", "Ratios", "Probability"]
        ref_df = pd.DataFrame(
            {
                "user_prev_count": rng.integers(1, 50, n_rows),
                "user_prev_accuracy": rng.uniform(0.55, 0.90, n_rows),
                "user_prev_attempts_mean": rng.uniform(1.0, 2.0, n_rows),
                "user_prev_hints_mean": rng.uniform(0.0, 0.5, n_rows),
                "user_skill_prev_count": rng.integers(0, 20, n_rows),
                "user_skill_prev_accuracy": rng.uniform(0.55, 0.90, n_rows),
                "n_skill_components": rng.integers(1, 3, n_rows),
                "skill_name": rng.choice(skills, size=n_rows),
            }
        )
        cur_df = ref_df.copy()

    # Simulate controlled data drift in current batch
    cur_df["user_prev_accuracy"] = np.clip(cur_df["user_prev_accuracy"] - 0.35, 0.0, 1.0)
    cur_df["user_prev_hints_mean"] = cur_df["user_prev_hints_mean"] + 2.5
    cur_df["user_prev_attempts_mean"] = cur_df["user_prev_attempts_mean"] + 1.8
    rng_shift = np.random.default_rng(seed + 1)
    mask = rng_shift.random(len(cur_df)) < 0.40
    cur_df.loc[mask, "skill_name"] = "Unseen_Calculus_Topic"
    return ref_df, cur_df


def run_drift_demo(output_html: Path, open_browser: bool = True) -> Path:
    """Run Evidently DataDriftPreset and save interactive HTML graphs."""
    ref_df, cur_df = build_datasets()
    try:
        report = Report([DataDriftPreset()])
    except TypeError:
        report = Report(metrics=[DataDriftPreset()])

    snapshot = report.run(reference_data=ref_df, current_data=cur_df)
    output_html.parent.mkdir(parents=True, exist_ok=True)
    if snapshot is not None and hasattr(snapshot, "save_html"):
        snapshot.save_html(str(output_html))
    else:
        report.save_html(str(output_html))

    print(f"Evidently data-drift report saved to: {output_html.resolve()}")
    if open_browser:
        webbrowser.open(output_html.resolve().as_uri())
    return output_html


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate data drift and render Evidently graphs.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/monitoring/evidently_drift_demo.html"),
        help="Path for generated Evidently HTML report.",
    )
    parser.add_argument("--no-open", action="store_true", help="Do not open browser automatically.")
    args = parser.parse_args()
    run_drift_demo(args.output, open_browser=not args.no_open)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
