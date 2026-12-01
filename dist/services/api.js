import { integrations } from '../config/integrations.js';

const API_BASE = String(integrations.api.baseUrl || '').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

async function request(path, options = {}) {
  if (!integrations.api.enabled || !API_BASE) {
    throw new ApiError('Backend API is not configured.');
  }
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), options.timeout || 15000);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: controller.signal,
      headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}) },
    });
    const contentType = response.headers.get('content-type') || '';
    const data = contentType.includes('json') ? await response.json() : await response.text();
    if (!response.ok) {
      const detail = data?.detail || data;
      throw new ApiError(typeof detail === 'string' ? detail : `Request failed (${response.status})`, response.status, detail);
    }
    return data;
  } catch (error) {
    if (error.name === 'AbortError') throw new ApiError('The request timed out. Please try again.');
    if (error instanceof ApiError) throw error;
    throw new ApiError('The backend is unavailable. Start the FastAPI server and try again.');
  } finally {
    window.clearTimeout(timeout);
  }
}

const json = (path, body, options = {}) => request(path, { ...options, method: 'POST', body: JSON.stringify(body) });

export const systemService = {
  health: () => request('/health'),
  readiness: () => request('/ready'),
  models: () => request('/api/v1/models'),
  metrics: (key = '') => request('/api/v1/monitoring/system', { headers: key ? { 'X-Monitoring-Key': key } : {} }),
};

export const assistantService = {
  // TODO: add a FastAPI assistant contract (question, source mode, files, citations, profile).
  chat: async () => { throw new ApiError('Assistant API is not configured yet.'); },
};

export const quizService = {
  // TODO: add a backend quiz generation and submission contract.
  generate: async () => { throw new ApiError('Quiz generation API is not configured yet.'); },
};

export const summaryService = {
  // TODO: add multipart document summary endpoint when the backend contract is available.
  generate: async () => { throw new ApiError('Summary API is not configured yet.'); },
};

export const studyPlanService = {
  // TODO: add persisted plan generation and task mutation endpoints.
  generate: async () => { throw new ApiError('Study plan API is not configured yet.'); },
};

export const profileService = {
  // TODO: add user-scoped learning profile endpoints. Browser storage is not used as a persistence substitute.
  get: async () => { throw new ApiError('Learning profile API is not configured yet.'); },
};

export const libraryService = {
  // TODO: add authenticated library/document CRUD endpoints.
  list: async () => { throw new ApiError('Study library API is not configured yet.'); },
};

export const evaluationService = {
  evaluate: (payload) => json('/api/v1/answer-feedback/evaluate', payload),
  approve: (payload) => json('/api/v1/answer-feedback/approve', payload),
};

export const hobbyService = {
  recommend: (payload) => json('/api/v1/hobby-learning/recommend', payload),
};

export const monitoringService = {
  summary: (key = '') => request('/api/v1/monitoring/summary', { headers: key ? { 'X-Monitoring-Key': key } : {} }),
  alerts: (key = '') => request('/api/v1/monitoring/alerts', { headers: key ? { 'X-Monitoring-Key': key } : {} }),
};

export { API_BASE };
