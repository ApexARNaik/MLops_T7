import { integrations } from '../config/integrations.js';

const API_BASE = String(integrations.api.baseUrl || '').replace(/\/$/, '');
const AUTH_KEY = 'studysphere-access-token';

export class ApiError extends Error {
  constructor(message, status = 0, detail = null) { super(message); this.name = 'ApiError'; this.status = status; this.detail = detail; }
}

function authHeaders() {
  const token = window.localStorage.getItem(AUTH_KEY);
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request(path, options = {}) {
  if (!integrations.api.enabled || !API_BASE) throw new ApiError('Backend API is not configured.');
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), options.timeout || 15000);
  try {
    const response = await fetch(`${API_BASE}${path}`, { ...options, signal: controller.signal, headers: { Accept: 'application/json', ...authHeaders(), ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}) } });
    const contentType = response.headers.get('content-type') || '';
    const data = contentType.includes('json') ? await response.json() : await response.text();
    if (!response.ok) { const detail = data?.detail || data; throw new ApiError(typeof detail === 'string' ? detail : `Request failed (${response.status})`, response.status, detail); }
    return data;
  } catch (error) {
    if (error.name === 'AbortError') throw new ApiError('The request timed out. Please try again.');
    if (error instanceof ApiError) throw error;
    throw new ApiError('The backend is unavailable. Start the FastAPI server and try again.');
  } finally { window.clearTimeout(timeout); }
}

const json = (path, body, options = {}) => request(path, { ...options, method: 'POST', body: JSON.stringify(body) });
const patch = (path, body) => request(path, { method: 'PATCH', body: JSON.stringify(body) });

function uploadFile(path, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest(); xhr.open('POST', `${API_BASE}${path}`); xhr.setRequestHeader('Accept', 'application/json');
    const token = window.localStorage.getItem(AUTH_KEY); if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    xhr.upload.onprogress = (event) => { if (event.lengthComputable && onProgress) onProgress(event.loaded / event.total); };
    xhr.onload = () => { let data = {}; try { data = JSON.parse(xhr.responseText); } catch { /* error below */ } if (xhr.status >= 200 && xhr.status < 300) resolve(data); else reject(new ApiError(data.detail || `Upload failed (${xhr.status})`, xhr.status, data.detail)); };
    xhr.onerror = () => reject(new ApiError('The upload failed because the backend is unavailable.'));
    const form = new FormData(); form.append('file', file); xhr.send(form);
  });
}

export const authService = {
  register: async (payload) => { const data = await json('/api/v1/auth/register', payload); window.localStorage.setItem(AUTH_KEY, data.access_token); return data; },
  login: async (payload) => { const data = await json('/api/v1/auth/login', payload); window.localStorage.setItem(AUTH_KEY, data.access_token); return data; },
  logout: () => window.localStorage.removeItem(AUTH_KEY),
};
export const systemService = { health: () => request('/health'), readiness: () => request('/ready'), models: () => request('/api/v1/models'), metrics: (key = '') => request('/api/v1/monitoring/system', { headers: key ? { 'X-Monitoring-Key': key } : {} }), integrations: () => request('/api/v1/integrations/status') };
export const assistantService = { chat: (payload) => json('/api/v1/assistant/chat', payload), conversations: () => request('/api/v1/assistant/conversations'), conversation: (id) => request(`/api/v1/assistant/conversations/${id}`), deleteConversation: (id) => request(`/api/v1/assistant/conversations/${id}`, { method: 'DELETE' }), newConversation: () => json('/api/v1/assistant/new-conversation', {}) };
export const quizService = { generate: (payload) => json('/api/v1/quizzes/generate', payload), list: () => request('/api/v1/quizzes'), get: (id) => request(`/api/v1/quizzes/${id}`), submit: (id, payload) => json(`/api/v1/quizzes/${id}/submit`, payload), results: (id) => request(`/api/v1/quizzes/${id}/results`) };
export const summaryService = { generate: (payload) => json('/api/v1/summaries/generate', payload), list: () => request('/api/v1/summaries'), get: (id) => request(`/api/v1/summaries/${id}`) };
export const studyPlanService = { generate: (payload) => json('/api/v1/study-plans/generate', payload), list: () => request('/api/v1/study-plans'), get: (id) => request(`/api/v1/study-plans/${id}`), update: (id, payload) => patch(`/api/v1/study-plans/${id}`, payload), progress: (id, payload) => json(`/api/v1/study-plans/${id}/progress`, payload) };
export const profileService = { get: () => request('/api/v1/learning-profile'), update: (payload) => patch('/api/v1/learning-profile', payload), feedback: (payload) => json('/api/v1/learning-profile/feedback', payload), history: () => request('/api/v1/learning-profile/history'), clearMemory: () => request('/api/v1/learning-profile/memory', { method: 'DELETE' }) };
export const libraryService = { list: () => request('/api/v1/materials'), get: (id) => request(`/api/v1/materials/${id}`), remove: (id) => request(`/api/v1/materials/${id}`, { method: 'DELETE' }), reprocess: (id) => json(`/api/v1/materials/${id}/reprocess`, {}), upload: (file, onProgress) => uploadFile('/api/v1/materials/upload', file, onProgress) };
export const evaluationService = { evaluate: (payload) => json('/api/v1/answer-feedback/evaluate', payload), approve: (payload) => json('/api/v1/answer-feedback/approve', payload) };
export const pdfSheetService = { uploadQuestionPaper: (file, onProgress) => uploadFile('/api/v1/pdf-sheet/upload-question-paper', file, onProgress), uploadAnswerSheet: (file, onProgress) => uploadFile('/api/v1/pdf-sheet/upload-answer-sheet', file, onProgress), evaluate: (payload) => json('/api/v1/pdf-sheet/evaluate', payload), getEvaluation: (id) => request(`/api/v1/pdf-sheet/evaluation/${id}`), generateReport: (id) => json(`/api/v1/pdf-sheet/generate-report/${id}`, {}) };
export const persistenceService = { newConversation: () => json('/api/v1/conversations/new', {}), listConversations: () => request('/api/v1/conversations'), recentConversations: () => request('/api/v1/conversations/recent'), getConversation: (id) => request(`/api/v1/conversations/${id}`), addMessage: (id, role, content, sources) => json(`/api/v1/conversations/${id}/message`, { role, content, sources }), renameConversation: (id, title) => json(`/api/v1/conversations/${id}/title`, { title }, { method: 'PATCH' }), deleteConversation: (id) => request(`/api/v1/conversations/${id}`, { method: 'DELETE' }), searchConversations: (query) => request(`/api/v1/conversations/search/${encodeURIComponent(query)}`), findRelevantConversations: (query) => request(`/api/v1/conversations/relevant/${encodeURIComponent(query)}`), uploadFile: (file, onProgress) => uploadFile('/api/v1/materials/upload', file, onProgress), listFiles: () => request('/api/v1/materials'), getFileInfo: (id) => request(`/api/v1/materials/${id}`), downloadFile: (id) => request(`/api/v1/materials/download/${id}`), deleteFile: (id) => request(`/api/v1/materials/${id}`, { method: 'DELETE' }), searchFiles: (query) => request(`/api/v1/materials/search/${encodeURIComponent(query)}`) };
export const hobbyService = { recommend: (payload) => json('/api/v1/hobby-learning/recommend', payload) };
export const monitoringService = { summary: (key = '') => request('/api/v1/monitoring/summary', { headers: key ? { 'X-Monitoring-Key': key } : {} }), alerts: (key = '') => request('/api/v1/monitoring/alerts', { headers: key ? { 'X-Monitoring-Key': key } : {} }) };
export { API_BASE };
