"""Lightweight in-process Prometheus metrics collector (no external deps)."""

from __future__ import annotations

from collections import defaultdict
from threading import Lock
from typing import Any


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = Lock()
        self.http_requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self.http_errors: dict[tuple[str, int], int] = defaultdict(int)
        self.duration_sum: dict[str, float] = defaultdict(float)
        self.duration_count: dict[str, int] = defaultdict(int)
        self.predictions: dict[str, int] = defaultdict(int)
        self.teacher_approvals: int = 0
        self.feedback_records: dict[str, int] = defaultdict(int)
        self.retraining_triggers: dict[str, int] = defaultdict(int)
        self.model_ready: int = 0

    def observe_request(self, method: str, path: str, status_code: int, duration_s: float) -> None:
        with self._lock:
            self.http_requests[(method, path, status_code)] += 1
            self.duration_sum[path] += duration_s
            self.duration_count[path] += 1
            if status_code >= 400:
                self.http_errors[(path, status_code)] += 1

    def observe_prediction(self, model_key: str) -> None:
        with self._lock:
            self.predictions[model_key] += 1

    def observe_teacher_approval(self) -> None:
        with self._lock:
            self.teacher_approvals += 1

    def observe_feedback(self, feature: str) -> None:
        with self._lock:
            self.feedback_records[feature] += 1

    def observe_retraining_trigger(self, decision: str) -> None:
        with self._lock:
            self.retraining_triggers[decision] += 1

    def set_model_readiness(self, ready: bool) -> None:
        with self._lock:
            self.model_ready = 1 if ready else 0

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            total_req = sum(self.http_requests.values())
            total_err = sum(self.http_errors.values())
            total_dur = sum(self.duration_sum.values())
            total_cnt = sum(self.duration_count.values())
            return {
                "mode": "live_api_metrics",
                "total_requests": total_req,
                "total_errors": total_err,
                "avg_latency_ms": round((total_dur / total_cnt) * 1000, 2) if total_cnt else 0.0,
                "predictions": dict(self.predictions),
                "teacher_approvals": self.teacher_approvals,
                "feedback_records": dict(self.feedback_records),
                "retraining_triggers": dict(self.retraining_triggers),
                "model_ready": bool(self.model_ready),
            }

    def render_prometheus(self) -> str:
        lines = [
            "# HELP http_requests_total Total HTTP requests",
            "# TYPE http_requests_total counter",
        ]
        with self._lock:
            for (method, path, status), count in sorted(self.http_requests.items()):
                lines.append(f'http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}')
            lines.extend(
                [
                    "# HELP http_errors_total Total HTTP error responses",
                    "# TYPE http_errors_total counter",
                ]
            )
            for (path, status), count in sorted(self.http_errors.items()):
                lines.append(f'http_errors_total{{path="{path}",status="{status}"}} {count}')
            lines.extend(
                [
                    "# HELP http_request_duration_seconds_sum Cumulative HTTP latency",
                    "# TYPE http_request_duration_seconds_sum counter",
                ]
            )
            for path, dur in sorted(self.duration_sum.items()):
                lines.append(f'http_request_duration_seconds_sum{{path="{path}"}} {dur:.6f}')
            lines.extend(
                [
                    "# HELP http_request_duration_seconds_count Total HTTP requests timed",
                    "# TYPE http_request_duration_seconds_count counter",
                ]
            )
            for path, cnt in sorted(self.duration_count.items()):
                lines.append(f'http_request_duration_seconds_count{{path="{path}"}} {cnt}')
            lines.extend(
                [
                    "# HELP model_predictions_total Total model predictions",
                    "# TYPE model_predictions_total counter",
                ]
            )
            for model_key, count in sorted(self.predictions.items()):
                lines.append(f'model_predictions_total{{model="{model_key}"}} {count}')
            lines.extend(
                [
                    "# HELP feedback_records_total Total verified feedback records",
                    "# TYPE feedback_records_total counter",
                ]
            )
            for feat, count in sorted(self.feedback_records.items()):
                lines.append(f'feedback_records_total{{feature="{feat}"}} {count}')
            lines.extend(
                [
                    "# HELP teacher_approvals_total Total teacher grade approvals",
                    "# TYPE teacher_approvals_total counter",
                    f"teacher_approvals_total {self.teacher_approvals}",
                    "# HELP model_readiness 1 if both serving models are ready",
                    "# TYPE model_readiness gauge",
                    f"model_readiness {self.model_ready}",
                ]
            )
        return "\n".join(lines) + "\n"


METRICS = MetricsRegistry()
