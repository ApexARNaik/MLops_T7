import { integrations } from '../config/integrations.js';

/**
 * Teacher Approval & Grade Override UI Component
 * Implements `/api/v1/answer-feedback/approve` with human-in-the-loop governance.
 */
export class TeacherReviewComponent {
  constructor(containerId, options = {}) {
    this.container = document.getElementById(containerId);
    this.apiBaseUrl = options.apiBaseUrl || integrations.api.baseUrl;
    this.currentData = {
      assessment_id: 'exam-session-001',
      qid: 'Q21',
      estimated_mark: 1.0,
      approved_mark: 2.0,
      max_mark: 2.0,
    };
  }

  setData(data) {
    this.currentData = { ...this.currentData, ...data };
    this.render();
  }

  render() {
    if (!this.container) return;
    this.container.innerHTML = `
      <div class="grid-2">
        <!-- Review Action Form -->
        <div class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Teacher Grade Verification</h2>
              <p class="card-subtitle">Review, adjust, and approve AI estimated scores</p>
            </div>
            <span class="badge badge-info">POST /api/v1/answer-feedback/approve</span>
          </div>

          <form id="approve-form">
            <div class="form-group">
              <label class="form-label" for="review_assessment_id">Assessment ID</label>
              <input type="text" id="review_assessment_id" class="form-input" value="${this.currentData.assessment_id}" required />
            </div>

            <div class="grid-2" style="gap: 1rem; margin-bottom: 1rem;">
              <div class="form-group" style="margin-bottom: 0;">
                <label class="form-label" for="review_qid">Question ID</label>
                <input type="text" id="review_qid" class="form-input" value="${this.currentData.qid}" required />
              </div>

              <div class="form-group" style="margin-bottom: 0;">
                <label class="form-label" for="review_max_mark">Max Allowed Mark</label>
                <input type="number" id="review_max_mark" class="form-input" value="${this.currentData.max_mark}" step="0.5" readonly />
              </div>
            </div>

            <div class="form-group">
              <label class="form-label" for="review_estimated_mark">AI Estimated Mark</label>
              <input type="number" id="review_estimated_mark" class="form-input" value="${this.currentData.estimated_mark}" step="0.5" readonly />
            </div>

            <div class="form-group">
              <label class="form-label" for="review_approved_mark">Final Teacher Approved Mark</label>
              <select id="review_approved_mark" class="form-select">
                <option value="0.0">0.0 (No credit)</option>
                <option value="0.5">0.5 (Minor effort / partial)</option>
                <option value="1.0">1.0 (Half credit)</option>
                <option value="1.5">1.5 (Substantial answer)</option>
                <option value="2.0">2.0 (Full credit)</option>
              </select>
              <p class="form-hint">Teacher override mark cannot exceed the maximum mark.</p>
            </div>

            <div class="form-group">
              <label class="form-label" for="teacher_notes">Teacher Observation Notes</label>
              <textarea id="teacher_notes" class="form-textarea" placeholder="Optional audit comment..."></textarea>
            </div>

            <button type="submit" id="btn-approve" class="btn btn-success" style="width: 100%;">
              <span>✓ Approve & Commit Grade</span>
            </button>
          </form>
        </div>

        <!-- Approval Confirmation Card -->
        <div class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Approval Audit Trail</h2>
              <p class="card-subtitle">Cryptographic and lineage record of teacher override</p>
            </div>
            <div id="approve-badges"></div>
          </div>

          <div id="approve-result-content">
            <div class="alert alert-info" style="margin-top: 0;">
              <span>Submit the teacher approval form to record final mark verification.</span>
            </div>
          </div>
        </div>
      </div>
    `;

    // pre-select approved mark
    const sel = document.getElementById('review_approved_mark');
    if (sel) sel.value = (this.currentData.approved_mark || 2.0).toFixed(1);

    this.bindEvents();
  }

  bindEvents() {
    document.getElementById('approve-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      this.submitApproval();
    });
  }

  escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async submitApproval() {
    const btn = document.getElementById('btn-approve');
    const resultContent = document.getElementById('approve-result-content');
    const badgesContainer = document.getElementById('approve-badges');

    const payload = {
      assessment_id: document.getElementById('review_assessment_id').value.trim(),
      qid: document.getElementById('review_qid').value.trim(),
      estimated_mark: parseFloat(document.getElementById('review_estimated_mark').value),
      approved_mark: parseFloat(document.getElementById('review_approved_mark').value),
      max_mark: parseFloat(document.getElementById('review_max_mark').value),
    };

    btn.disabled = true;
    btn.innerHTML = '<span>Committing approval...</span>';

    try {
      let resData;
      let isDemo = false;
      if (window.DEMO_MODE === true) {
        isDemo = true;
        resData = {
          request_id: 'demo-appr-' + Math.random().toString(36).substring(2, 9),
          assessment_id: payload.assessment_id,
          qid: payload.qid,
          estimated_mark: payload.estimated_mark,
          approved_mark: payload.approved_mark,
          max_mark: payload.max_mark,
          status: 'demo_preview_only',
          model_name: 'study-assistant-answer-scoring-model',
          model_version: '1.0.0',
        };
      } else {
        const response = await fetch(`${this.apiBaseUrl}/api/v1/answer-feedback/approve`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });

        if (!response.ok) {
          const errJson = await response.json().catch(() => ({}));
          const detail = typeof errJson.detail === 'string' ? errJson.detail : `Server error ${response.status}`;
          throw new Error(detail);
        }
        resData = await response.json();
      }

      const safeStatus = this.escapeHtml(resData.status);
      const safeAssessmentId = this.escapeHtml(resData.assessment_id);
      const safeQid = this.escapeHtml(resData.qid);
      const safeModelName = this.escapeHtml(resData.model_name);
      const safeModelVersion = this.escapeHtml(resData.model_version);
      const safeRequestId = this.escapeHtml(resData.request_id);

      badgesContainer.innerHTML = isDemo
        ? `<span class="badge badge-warning">DEMO MODE (Not Committed): ${safeStatus}</span>`
        : `<span class="badge badge-success">Status: ${safeStatus}</span>`;

      resultContent.innerHTML = `
        <div class="alert ${isDemo ? 'alert-warning' : 'alert-success'}" style="margin-top: 0;">
          <strong>${isDemo ? 'Demo Preview Only (Not Committed):' : 'Grade Approved!'}</strong>
          Score of ${resData.approved_mark.toFixed(1)} / ${resData.max_mark.toFixed(1)} ${isDemo ? 'simulated' : 'committed'} for ${safeQid}.
        </div>

        <div class="result-box">
          <div style="display: flex; justify-content: space-between; margin-bottom: 0.5rem;">
            <span style="color: var(--text-muted); font-size: 0.85rem;">Assessment ID:</span>
            <strong>${safeAssessmentId}</strong>
          </div>
          <div style="display: flex; justify-content: space-between; margin-bottom: 0.5rem;">
            <span style="color: var(--text-muted); font-size: 0.85rem;">Question:</span>
            <strong>${safeQid}</strong>
          </div>
          <div style="display: flex; justify-content: space-between; margin-bottom: 0.5rem;">
            <span style="color: var(--text-muted); font-size: 0.85rem;">AI Estimate:</span>
            <span>${resData.estimated_mark.toFixed(1)}</span>
          </div>
          <div style="display: flex; justify-content: space-between; margin-bottom: 0.5rem;">
            <span style="color: var(--text-muted); font-size: 0.85rem;">Teacher Final Mark:</span>
            <strong style="color: var(--success); font-size: 1.1rem;">${resData.approved_mark.toFixed(1)} / ${resData.max_mark.toFixed(1)}</strong>
          </div>
          <div style="display: flex; justify-content: space-between; margin-bottom: 0.5rem;">
            <span style="color: var(--text-muted); font-size: 0.85rem;">Governance Model:</span>
            <span>${safeModelName} (v${safeModelVersion})</span>
          </div>
        </div>

        <div style="font-size: 0.75rem; color: var(--text-subtle); margin-top: 1rem;">
          Audit Request ID: <code>${safeRequestId}</code>
        </div>
      `;
    } catch (err) {
      badgesContainer.innerHTML = `<span class="badge badge-warning">Approval Failed</span>`;
      resultContent.innerHTML = `
        <div class="alert alert-warning">
          <strong>Approval Error:</strong> ${this.escapeHtml(err.message)}
        </div>
      `;
    } finally {
      btn.disabled = false;
      btn.innerHTML = '<span>✓ Approve & Commit Grade</span>';
    }
  }
}

