# Phase 3 Threshold Calibration Report

## Calibrated Configuration (`configs/monitoring_thresholds.yaml`)
- **Feature A:** `psi_warning=0.1`, `psi_critical=0.25`, `ks_alpha=0.01`, `unseen_category_rate_warning=0.05`, `drift_share_warning=0.15`, `drift_share_critical=0.3`, `min_roc_auc=0.6`
- **Feature B (Deferred):** `empty_answer_rate_warning=0.1`, `ocr_coverage_warning=0.5`, `ocr_confidence_warning=0.6`
- **API:** `error_rate_warning=0.05`, `latency_p95_warning_ms=1500.0`

## Calibration Results (Reference Rows: 208116)
- **False positives on stable control splits:** 0 / 3
- **True positives on controlled drift scenarios:** 3 / 3

| Scenario | Type | Rows | Max PSI | Drift Share | Quality Healthy | Alert Severity |
| --- | --- | ---: | ---: | ---: | --- | --- |
| stable_control_seed_42 | control | 20000 | 0.000719 | 0.0 | True | OK |
| stable_control_seed_101 | control | 20000 | 0.000968 | 0.0 | True | OK |
| stable_control_seed_202 | control | 20000 | 0.000634 | 0.0 | True | OK |
| controlled_covariate_shift | controlled_drift | 69372 | 12.437415 | 0.625 | True | CRITICAL |
| controlled_missingness_45pct | controlled_drift | 69372 | 0.582251 | 0.625 | False | CRITICAL |
| controlled_unseen_category | controlled_drift | 69372 | 0.582251 | 0.625 | True | CRITICAL |

## Rationale
- Across 3 independent 20,000-row reference-vs-reference control samples, natural PSI variation remained below `0.002` and `drift_share` remained `0.0`.
- Requiring `psi >= 0.25` (critical) or `(psi >= 0.10 and ks_p < 0.01)` prevents large-N KS p-value false alarms on stable control batches while reliably flagging simulated covariate shifts, 45% missingness injections, and unseen category surges.
