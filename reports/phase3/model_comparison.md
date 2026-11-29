# Phase 3 Champion vs Challenger Comparison

- **Evaluation Split:** `chronological_order_id_test_size_0.2` (`n=69372`)
- **Git Commit:** `e253e7c`
- **DVC Data Version:** `data/hobby_learning.dvc`
- **Challenger MLflow Run ID:** `5b9ebab758e846c4aedef75a931cbbff`

| Feature | Champion | Challenger | Primary Metric | Champion Result | Challenger Result | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| Feature A | `1.0.0-assistments` | `2.0.0-challenger` | ROC-AUC / F1 | 0.658968 / 0.818695 | 0.656146 / 0.817724 | **REJECTED** |
| Feature B | `1.0.0` | `N/A` | MAE | baseline | deferred | DEFERRED_MISSING_OCR_DATA |

## Gate Summary
- **Technical Gates Passed:** `False`
- **ROC-AUC Delta:** `-0.002822`
- **F1 Delta:** `-0.000971`
- **Reason:** Rejected for production promotion: challenger ROC-AUC 0.656146 < 0.80 (existing MOOCCubeX production model is 0.875).
- **Production Serving Model (`models/learning_model.joblib`):** Preserved untouched.
