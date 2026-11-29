# Deployment Setup Guide: Render Backend, Vercel Frontend & DAGsHub

**Project:** AI-Powered Student Study Assistant (`ApexARNaik/MLops_T7`)  
**Backend:** FastAPI on Render Web Services (`https://ai-study-assistant-api-p2ne.onrender.com`)  
**Frontend:** Zero-dependency static SPA on Vercel (`https://ai-study-assistant-orpin-six.vercel.app`)  
**MLOps Tracking:** DVC + MLflow via DAGsHub

---

## 1. Render Backend Setup (Step-by-Step)
1. Log into the [Render Dashboard](https://dashboard.render.com) and click **New → Blueprint** (or open your existing `ai-study-assistant-api` Web Service).
2. Connect GitHub repository **`ApexARNaik/MLops_T7`** on branch **`main`**.
3. Render reads [`render.yaml`](../render.yaml) automatically:
   - **Runtime:** Python (`PYTHON_VERSION=3.11.9`)
   - **Build Command:** `pip install --no-cache-dir -r requirements-serving.txt`
   - **Start Command:** `uvicorn src.api.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
4. Under **Environment → Environment Variables**, set:
   - `ALLOWED_ORIGINS` = `https://ai-study-assistant-orpin-six.vercel.app,https://ai-study-assistant.vercel.app,http://localhost:3000` (never use `*` in production)
   - `MONITORING_API_KEY` = `<strong-random-secret>` (required for `POST /api/v1/monitoring/governance/rollback` and to protect `GET /api/v1/monitoring/*`)
5. Deploy and verify `https://ai-study-assistant-api-p2ne.onrender.com/health` and `/ready` return HTTP `200`.

---

## 2. Vercel Frontend Setup (Step-by-Step)
1. Log into the [Vercel Dashboard](https://vercel.com) and click **Add New → Project**.
2. Import **`ApexARNaik/MLops_T7`**.
3. Configure **Build & Development Settings** (also defined in [`vercel.json`](../vercel.json)):
   - **Root Directory:** `./`
   - **Framework Preset:** `Other`
   - **Build Command:** `node scripts/build_frontend.js`
   - **Output Directory:** `dist`
4. Under **Settings → Environment Variables**, add:
   - `VITE_API_BASE_URL` = `https://ai-study-assistant-api-p2ne.onrender.com` (no trailing slash)
5. Deploy and verify:
   - `https://ai-study-assistant-orpin-six.vercel.app/` returns HTTP `200`
   - `https://ai-study-assistant-orpin-six.vercel.app/config.js` contains `window.API_BASE_URL = 'https://ai-study-assistant-api-p2ne.onrender.com';`
6. Ensure `ALLOWED_ORIGINS` in Render includes `https://ai-study-assistant-orpin-six.vercel.app`.

---

## 3. DAGsHub Setup (DVC Remote & MLflow)
1. Open `https://dagshub.com/ApexARNaik/MLops_T7`.
2. Generate a personal access token under **User Settings → Tokens**.
3. In your local shell (never commit tokens to Git):
   ```powershell
   $env:DAGSHUB_USER_TOKEN = "<your-token>"
   dvc remote modify --local origin auth basic
   dvc remote modify --local origin user ApexARNaik
   dvc remote modify --local origin password $env:DAGSHUB_USER_TOKEN
   dvc push
   ```
4. For remote MLflow logging:
   ```powershell
   $env:MLFLOW_TRACKING_URI = "https://dagshub.com/ApexARNaik/MLops_T7.mlflow"
   $env:MLFLOW_TRACKING_USERNAME = "ApexARNaik"
   $env:MLFLOW_TRACKING_PASSWORD = $env:DAGSHUB_USER_TOKEN
   ```

---

## 4. Live URL Diagnostic Findings (2026-11-29)
- `https://ai-study-assistant-api.onrender.com`: `/health` timed out and `/ready`, `/api/v1/models`, `/api/v1/monitoring/summary` returned HTTP `404` with `x-render-routing` header — indicating the Render service is not currently provisioned/active at that URL.
- `https://ai-study-assistant.vercel.app`: `/` returned HTTP `200` (9,924 bytes), but `/config.js` returned HTTP `404`, indicating that domain is serving a different/older build rather than `MLops_T7/dist`.
- **Action Required:** Push local changes to `main`, connect/redeploy the Render Blueprint and Vercel project using the exact steps above, and re-run the deployment verification checklist.
