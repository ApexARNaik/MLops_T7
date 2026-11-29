# Feature B Champion vs Challenger & Governance Report

- **Evaluation Protocol:** `5-fold GroupKFold (grouped by student_id, n=568, 50 students)`
- **Champion (`baseline_tfidf_ridge`):** MAE `0.5279`, RMSE `0.6618`, Within-0.5 `81.6%`
- **Challenger (`candidate_gradient_boosting`):** MAE `0.5472`, RMSE `0.6769`, Within-0.5 `80.9%`
- **MAE Delta:** `+0.0193`
- **Gate Decision:** **REJECTED** — Rejected: candidate_gradient_boosting MAE (0.5472) > baseline_tfidf_ridge (0.5279, delta=+0.0193).
- **Isolated Rollback Drill:** `2.0.0-gbr-candidate` → `1.0.0-tfidf-ridge`
- **Production Model (`models/answer_model.joblib`):** Preserved untouched.
