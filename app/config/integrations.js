/**
 * StudySphere public integration configuration.
 *
 * Only public URLs and feature flags belong here. Never place API keys,
 * database credentials, storage secrets, or provider tokens in this file.
 * The production build may override api.baseUrl through API_BASE_URL or
 * VITE_API_BASE_URL; see INTEGRATIONS_SETUP.md.
 */
export const integrations = {
  api: {
    baseUrl: window.API_BASE_URL || 'http://127.0.0.1:8000',
    enabled: true,
  },
  webResearch: {
    providerName: 'PASTE_WEB_SEARCH_PROVIDER_NAME_HERE',
    enabled: false,
  },
  mlflow: {
    dashboardUrl: 'PASTE_MLFLOW_DASHBOARD_URL_HERE',
    enabled: false,
  },
  dvc: {
    repositoryUrl: 'PASTE_DVC_REPOSITORY_URL_HERE',
    documentationUrl: 'PASTE_DVC_DOCUMENTATION_URL_HERE',
    enabled: false,
  },
  artifacts: {
    storageDashboardUrl: 'PASTE_ARTIFACT_STORAGE_URL_HERE',
    enabled: false,
  },
  docker: {
    documentationUrl: 'PASTE_DOCKER_DOCUMENTATION_OR_REGISTRY_URL_HERE',
    enabled: false,
  },
  deployment: {
    frontendUrl: 'PASTE_FRONTEND_DEPLOYMENT_URL_HERE',
    backendUrl: 'PASTE_BACKEND_DEPLOYMENT_URL_HERE',
  },
};

export function normaliseUrl(value) {
  const raw = String(value || '').trim();
  if (!raw || raw.startsWith('PASTE_')) return null;
  try {
    const url = new URL(raw);
    if (!['http:', 'https:'].includes(url.protocol)) return null;
    return url.toString().replace(/\/$/, '');
  } catch {
    return null;
  }
}

export function configuredUrl(value) {
  return normaliseUrl(value);
}

export function integrationStatus(integration) {
  return Boolean(integration?.enabled);
}
