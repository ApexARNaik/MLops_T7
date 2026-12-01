# StudySphere integration setup

`integrations.js` is the single source of truth for frontend-facing URLs and public feature flags. Values beginning with `PASTE_` are intentionally treated as **Not configured** and the corresponding action stays disabled.

## Public configuration

| Setting | Value to paste | Where to obtain it | Used by |
| --- | --- | --- | --- |
| `api.baseUrl` | Public FastAPI origin, without a route | Your deployed API URL or local `http://127.0.0.1:8000` | All real API calls and System Health |
| `webResearch.providerName` | Display name only | The backend web research provider | Assistant source selector (backend contract still required) |
| `mlflow.dashboardUrl` | Public MLflow UI URL | MLflow deployment | MLflow page |
| `dvc.repositoryUrl` | Public source/DVC repository URL | Git provider | DVC & Data page |
| `dvc.documentationUrl` | DVC documentation URL | DVC docs or project runbook | DVC & Data page |
| `artifacts.storageDashboardUrl` | Public artifact dashboard URL | Your approved storage service | Artifacts page |
| `docker.documentationUrl` | Docker registry or documentation URL | Registry or deployment runbook | Docker & Deployment page |
| `deployment.frontendUrl` | Public frontend URL | Vercel or other host | Docker & Deployment page |
| `deployment.backendUrl` | Public backend URL | Render or other host | Docker & Deployment page |

Only `http://` and `https://` URLs are accepted. Do not put credentials, signed private URLs, database connection strings, or provider API keys in this file.

## Build-time API URL

For a production static build, set `VITE_API_BASE_URL` or `API_BASE_URL` in the deployment environment. The existing `scripts/build_frontend.js` validates the value and injects it into `config.js`. The repository's current backend contracts are documented in `README.md`:

- `GET /health`
- `GET /ready`
- `GET /api/v1/models`
- `POST /api/v1/hobby-learning/recommend`
- `POST /api/v1/answer-feedback/evaluate`
- `POST /api/v1/answer-feedback/approve`
- `GET/POST /api/v1/monitoring/*`

The assistant, quiz, summaries, plan, profile, and library service interfaces are intentionally present in `app/services/api.js`, but remain unavailable until matching FastAPI contracts are added. The UI reports this state rather than inventing results.

## Private credentials

Store LLM keys, web-search keys, database credentials, vector database credentials, auth signing secrets, and storage credentials in backend environment variables or your deployment secret manager. Never expose them through browser JavaScript or `VITE_*` variables.
