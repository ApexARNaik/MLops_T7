# Phase 3 Champion vs Challenger Comparison

- **Evaluation Split:** `chronological_order_id_test_size_0.2` (`n=69372`)
- **Git Commit:** `5082b18`
- **DVC Data Version:** `data/hobby_learning.dvc`
- **Challenger MLflow Run ID:** `612730be370845a282c508a4f9600af0`

| Feature | Champion | Challenger | Primary Metric | Champion Result | Challenger Result | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| Feature A | `1.0.0-assistments` | `2.0.0-challenger` | ROC-AUC / F1 | 0.658968 / 0.818695 | 0.656146 / 0.817724 | **HOLD_PENDING_REVIEW** |
| Feature B | `1.0.0` | `N/A` | MAE | baseline | deferred | DEFERRED_MISSING_OCR_DATA |

## Gate Summary
- **Technical Gates Passed:** `True`
- **ROC-AUC Delta:** `-0.002822`
- **F1 Delta:** `-0.000971`
- **Reason:** All technical gates passed; awaiting explicit reviewer approval (no auto-promotion).
- **Production Serving Model (`models/learning_model.joblib`):** Preserved untouched.
