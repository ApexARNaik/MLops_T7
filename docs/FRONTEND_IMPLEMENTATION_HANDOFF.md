# StudySphere frontend implementation handoff

## 1. Architecture

The existing zero-dependency ES-module frontend in `app/` was retained and evolved into a responsive StudySphere single-page workspace. `app/app.js` owns lightweight routing and page state; `app/styles.css` owns shared design tokens and responsive layout; `app/config/integrations.js` owns public URLs and integration flags; `app/services/api.js` owns timeout-aware API calls and service adapters.

This is intentionally not a React/Vite rewrite. It preserves the existing static build and Python development server.

## 2. Page structure

Student workspace pages: Home, Study Assistant, Quizzes, Summaries, Study Plan, Evaluate Answer, My Learning Profile, and My Study Library.

Platform (MLOps) pages: MLflow, DVC & Data, Artifacts, Docker & Deployment, and System Health.

Home is assistant-first and contains no analytics dashboard. Existing backend monitoring is isolated under System Health.

## 3. Component organisation

The prior component modules remain in `app/components/` for the existing evaluator/monitoring UI contract and are not removed. The new shell uses shared primitives in `app/app.js` for cards, empty states, integration status, chat, upload zones, and forms. `app/services/api.js` centralises request, timeout, JSON, and error handling.

## 4. API service architecture

Real endpoints currently wired:

- `systemService`: `/health`, `/ready`, `/api/v1/models`, `/api/v1/monitoring/system`
- `hobbyService.recommend`: `/api/v1/hobby-learning/recommend`
- `evaluationService.evaluate`: `/api/v1/answer-feedback/evaluate`
- `evaluationService.approve`: `/api/v1/answer-feedback/approve`
- `monitoringService`: `/api/v1/monitoring/summary`, `/api/v1/monitoring/alerts`

The service adapters use a 15-second timeout, parse backend error details, and show unavailable states without fabricating model output.

## 5. Backend endpoints reused

The contracts were read from `src/api/main.py` and `src/common/schemas.py`. The frontend preserves the existing JSON contracts for hobby recommendation, answer evaluation, teacher approval, health/readiness, model metadata, and monitoring.

## 6. Missing backend endpoints

The current FastAPI app does not expose assistant chat, document upload/retrieval, web research, quiz generation/submission, summary generation, study-plan persistence, user-scoped profile/memory, library CRUD, artifact CRUD, or MLflow/DVC service APIs. Service interfaces and visible TODOs are in `app/services/api.js`. The UI labels these capabilities as unavailable rather than claiming they work.

Recommended backend work checklist:

- [ ] Add authentication and a user identity boundary.
- [ ] Add persisted, user-scoped learning profile and memory CRUD.
- [ ] Add document upload, extraction, indexing, and source metadata endpoints.
- [ ] Add assistant chat with source mode, citations, profile context, and conversation persistence.
- [ ] Add quiz generation, submission, results, and saved quiz endpoints.
- [ ] Add summary multipart processing and saved summary endpoints.
- [ ] Add study-plan generation and task mutation endpoints.
- [ ] Extend answer evaluation with multipart PDF/image upload and optional marking scheme while retaining current JSON contract.
- [ ] Add library CRUD and signed download/view URLs.
- [ ] Add authenticated MLflow/DVC/artifact metadata adapters if those services are to be live in the browser.

## 7. Integration configuration

Edit `app/config/integrations.js` for public integration links. Read `app/config/INTEGRATIONS_SETUP.md` before changing values. Missing/invalid links render as “Not configured” and do not create broken navigation.

The API base URL can be injected at build time using `VITE_API_BASE_URL` or `API_BASE_URL`, as supported by the existing `scripts/build_frontend.js`.

## 8. Private credentials

Use backend deployment secrets and `.env` based on `.env.example`. Do not add keys to JavaScript, `VITE_*` variables, or this repository. `.gitignore` already excludes `.env` and `.env.*`.

## 9. Run locally

Backend:

```powershell
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Frontend in a second terminal:

```powershell
python app/server.py
```

Open `http://localhost:3000`. The static server serves `app/` and the default API URL is `http://127.0.0.1:8000`.

## 10. Build and deploy

Build the existing static bundle:

```powershell
node scripts/build_frontend.js
```

For production, set `VITE_API_BASE_URL` or `API_BASE_URL` and run the build. Vercel uses the existing `vercel.json` and copies `app/` to `dist/`. Set backend `ALLOWED_ORIGINS` to the deployed frontend origin.

## 11. Real, demo-only, and awaiting integration

Real when the backend is reachable: health, readiness, model metadata, monitoring, hobby recommendation, answer evaluation, and teacher approval. The new StudySphere forms and navigation are real UI interactions, validation, and error states. Assistant, quiz, summary, plan, profile persistence, library, web research, MLflow, DVC, artifacts, and deployment integrations are awaiting backend or public URL configuration. No fake responses are used in the new experience.

## 12. Validation notes

The static build was designed to remain dependency-free. Validate with `node scripts/build_frontend.js`, then run `python -m pytest -q` and launch both servers. The existing tests should be run against the unchanged backend; any unavailable model artifact/readiness response is an expected runtime state documented by the repository.
