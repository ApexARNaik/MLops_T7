# StudySphere frontend

StudySphere is a zero-dependency, responsive ES-module frontend for the existing FastAPI study-assistant project.

## Run locally

From the repository root:

```powershell
python app/server.py
```

Open `http://localhost:3000`. The default backend URL is `http://127.0.0.1:8000`.

## Build

```powershell
node scripts/build_frontend.js
```

Set `VITE_API_BASE_URL` or `API_BASE_URL` for a production build. The build copies `app/` to `dist/` and validates the public API URL.

## Structure

```text
app/
├── index.html
├── app.js                         # shell, client-side routes, page interactions
├── styles.css                     # shared light/dark responsive design system
├── config.js                      # generated runtime API URL
├── config/
│   ├── integrations.js             # single source of truth for public URLs
│   └── INTEGRATIONS_SETUP.md
├── services/
│   └── api.js                      # timeout-aware backend adapters
└── components/                     # retained legacy API/MLOps components
```

## Backend contracts

The new shell reuses existing contracts for `/health`, `/ready`, `/api/v1/models`, hobby recommendation, answer evaluation, teacher approval, and monitoring. Assistant, quiz, summaries, study plans, profile memory, library, web research, artifact storage, and MLflow/DVC integrations expose explicit service placeholders and visible unavailable states until corresponding FastAPI contracts are added.

See `docs/FRONTEND_IMPLEMENTATION_HANDOFF.md` and `config/INTEGRATIONS_SETUP.md` for configuration, security, and remaining backend work. Never place private keys in frontend files.
