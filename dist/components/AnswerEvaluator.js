import { integrations } from '../config/integrations.js';

/**
 * Answer Feedback & Scoring UI Component
 * Implements question selection, OCR confidence tuning, evaluation breakdown, and teacher handoff.
 */
export class AnswerEvaluatorComponent {
  constructor(containerId, options = {}) {
    this.container = document.getElementById(containerId);
    this.apiBaseUrl = options.apiBaseUrl || integrations.api.baseUrl;
    this.onSendToReview = options.onSendToReview || null;

    this.sampleQuestions = {
      Q21: {
        text: 'Define Supervised Learning.',
        reference: 'A type of ML where the model is trained on labeled data with known inputs and outputs.',
        max_mark: 2.0,
        full_sample: 'Supervised learning is where the model is trained on labeled data with known inputs and outputs.',
        partial_sample: 'It is a form of learning that uses data to predict things.',
      },
      Q22: {
        text: 'What is happening to M1? (Overfitting vs Generalization)',
        reference: 'Overfitting; the model memorized the training data but failed to generalize.',
        max_mark: 2.0,
        full_sample: 'The model suffers from overfitting because it memorized the training data and failed to generalize to test data.',
        partial_sample: 'The model has high variance.',
      },
      Q23: {
        text: 'Explain why L2 regularization helps avoid overfitting.',
        reference: 'Penalizes large weights by adding the sum of squared coefficients to the loss function.',
        max_mark: 2.0,
        full_sample: 'L2 regularization adds a penalty on the sum of squared weights, shrinking coefficient magnitudes.',
        partial_sample: 'It makes the model smaller.',
      },
      Q24: {
        text: 'Distinguish between Precision and Recall.',
        reference: 'Precision is true positives over predicted positives; recall is true positives over all actual positives.',
        max_mark: 2.0,
        full_sample: 'Precision measures true positives out of all predicted positives, while recall measures true positives out of all actual ground truth positives.',
        partial_sample: 'Precision is how accurate you are, recall is finding things.',
      },
    };
  }

  render() {
    if (!this.container) return;
    this.container.innerHTML = `
      <div class="evaluate-workspace">
        <!-- Input Form -->
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Assessment Details</h2>
              <p class="card-subtitle">Enter the assessment and student response for evaluation</p>
            </div>
          </div>

          <form id="answer-form" class="form-grid">
            <label>Assessment ID<input id="assessment_id" type="text" value="exam-session-001" required></label>

            <label>Select Question<select id="eval_qid">
              <option value="Q21">Q21: Define Supervised Learning</option>
              <option value="Q22">Q22: Overfitting Analysis (M1)</option>
              <option value="Q23">Q23: L2 Regularization Benefits</option>
              <option value="Q24">Q24: Precision vs. Recall</option>
            </select></label>

            <div id="question-prompt-box" class="question-display" style="grid-column:1/-1;padding:12px;background:var(--surface-2);border-radius:9px;border-left:3px solid var(--accent);font-size:13px;line-height:1.5;">
              <!-- Dynamic prompt details injected here -->
            </div>

            <label style="grid-column:1/-1;">Student Answer<textarea id="answer_text" placeholder="Enter the student's response here…" required></textarea></label>

            <div style="grid-column:1/-1;display:flex;gap:6px;flex-wrap:wrap;">
              <span style="font-size:11px;color:var(--muted);display:flex;align-items:center;">Quick fill:</span>
              <button type="button" class="button secondary" id="btn-prefill-full" style="font-size:11px;padding:6px 10px;">Full Score</button>
              <button type="button" class="button secondary" id="btn-prefill-partial" style="font-size:11px;padding:6px 10px;">Partial</button>
              <button type="button" class="button secondary" id="btn-prefill-blank" style="font-size:11px;padding:6px 10px;">Clear</button>
            </div>

            <div style="grid-column:1/-1;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <label style="font-weight:700;font-size:12px;margin:0;">OCR Confidence<span style="font-weight:400;color:var(--muted);font-size:11px;margin-left:6px;">Low values (&lt;0.60) require teacher review</span></label>
                <span id="ocr_confidence_display" class="tag success">0.95</span>
              </div>
              <input id="ocr_confidence" type="range" min="0.0" max="1.0" step="0.05" value="0.95" style="width:100%;accent-color:var(--accent);">
            </div>

            <button class="button primary" type="submit" id="btn-evaluate" style="grid-column:1/-1;">Evaluate Answer →</button>
          </form>
        </div>

        <!-- Result Card -->
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Evaluation Result</h2>
              <p class="card-subtitle">Marks, rubric alignment, and feedback</p>
            </div>
          </div>

          <div id="eval-result-content">
            <div class="empty">
              <div class="empty-icon">✓</div>
              <h3>Ready to evaluate</h3>
              <p>Fill in the assessment details and student answer, then click Evaluate Answer</p>
            </div>
          </div>
        </div>
      </div>
    `;

    this.bindEvents();
    this.updateQuestionPrompt();
  }

  bindEvents() {
    const qidSelect = document.getElementById('eval_qid');
    if (qidSelect) {
      qidSelect.addEventListener('change', () => this.updateQuestionPrompt());
    }

    const ocrSlider = document.getElementById('ocr_confidence');
    const ocrDisplay = document.getElementById('ocr_confidence_display');
    if (ocrSlider && ocrDisplay) {
      ocrSlider.addEventListener('input', (e) => {
        const val = parseFloat(e.target.value);
        ocrDisplay.textContent = val.toFixed(2);
        if (val < 0.6) {
          ocrDisplay.className = 'badge badge-warning';
        } else {
          ocrDisplay.className = 'badge badge-success';
        }
      });
    }

    document.getElementById('btn-prefill-full')?.addEventListener('click', () => {
      const qid = document.getElementById('eval_qid').value;
      document.getElementById('answer_text').value = this.sampleQuestions[qid]?.full_sample || '';
    });

    document.getElementById('btn-prefill-partial')?.addEventListener('click', () => {
      const qid = document.getElementById('eval_qid').value;
      document.getElementById('answer_text').value = this.sampleQuestions[qid]?.partial_sample || '';
    });

    document.getElementById('btn-prefill-blank')?.addEventListener('click', () => {
      document.getElementById('answer_text').value = '';
    });

    document.getElementById('answer-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      this.submitEvaluation();
    });
  }

  updateQuestionPrompt() {
    const qid = document.getElementById('eval_qid').value;
    const promptBox = document.getElementById('question-prompt-box');
    const q = this.sampleQuestions[qid];
    if (q && promptBox) {
      promptBox.innerHTML = `
        <strong>${qid}:</strong> ${q.text}<br/>
        <span style="color: var(--text-muted); font-size: 0.8rem;">
          <strong>Target Concept:</strong> ${q.reference} (Max: ${q.max_mark.toFixed(1)} marks)
        </span>
      `;
      // default prefill to full
      document.getElementById('answer_text').value = q.full_sample;
    }
  }

  escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async submitEvaluation() {
    const btn = document.getElementById('btn-evaluate');
    const resultContent = document.getElementById('eval-result-content');
    const badgesContainer = document.getElementById('eval-badges');

    const qid = document.getElementById('eval_qid').value;
    const text = document.getElementById('answer_text').value;
    const ocrConf = parseFloat(document.getElementById('ocr_confidence').value);
    const assessmentId = document.getElementById('assessment_id').value.trim();

    const payload = {
      assessment_id: assessmentId,
      answers: { [qid]: text },
      ocr_confidence: { [qid]: ocrConf },
    };

    btn.disabled = true;
    btn.innerHTML = '<span>Scoring response...</span>';
    resultContent.innerHTML = '<div class="alert alert-info">Executing scoring model and rubric matcher...</div>';
    badgesContainer.innerHTML = '';

    try {
      const response = await fetch(`${this.apiBaseUrl}/api/v1/answer-feedback/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errJson = await response.json().catch(() => ({}));
        const detailMsg = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail);
        throw new Error(detailMsg || `Server error ${response.status}`);
      }
      const resData = await response.json();
      this.renderEvaluationResult(resData, qid, assessmentId);
    } catch (err) {
      if (window.DEMO_MODE) {
        const demoData = this.simulateEvaluation(qid, text, ocrConf);
        this.renderEvaluationResult(demoData, qid, assessmentId, true);
      } else {
        resultContent.innerHTML = `
          <div class="alert alert-warning">
            <strong>Evaluation Error:</strong> ${this.escapeHtml(err.message)}
            <div style="font-size: 0.8rem; margin-top: 0.25rem; color: var(--text-muted);">
              Ensure backend server is running at <code>${this.escapeHtml(this.apiBaseUrl)}</code>.
            </div>
          </div>
        `;
      }
    } finally {
      btn.disabled = false;
      btn.innerHTML = '<span>Evaluate Answer</span>';
    }
  }

  simulateEvaluation(qid, text, ocrConf) {
    const words = (text || '').trim().split(/\s+/).filter(Boolean);
    const isBlank = words.length === 0;
    const isShort = words.length > 0 && words.length < 3;
    const isLowOcr = ocrConf < 0.6;
    const reviewReq = isBlank || isShort || isLowOcr;

    let mark = 0.0;
    let matched = [];
    let missing = [];

    if (qid === 'Q21') {
      if (text.toLowerCase().includes('labeled data')) matched.push('labeled data');
      else missing.push('labeled data');

      if (text.toLowerCase().includes('known input')) matched.push('known inputs and outputs');
      else missing.push('known inputs and outputs');

      mark = matched.length === 2 ? 2.0 : (matched.length === 1 ? 1.0 : 0.0);
    } else {
      mark = isBlank ? 0.0 : (words.length > 8 ? 2.0 : 1.0);
      matched = words.length > 5 ? ['core concept'] : [];
      missing = words.length <= 5 ? ['detailed justification'] : [];
    }

    return {
      request_id: 'local-eval-' + Math.random().toString(36).substring(2, 9),
      model_name: 'study-assistant-answer-scoring-model',
      model_version: '1.0.0',
      warnings: [],
      data: {
        results: [
          {
            qid: qid,
            estimated_mark: mark,
            max_mark: 2.0,
            approved_mark: null,
            status: 'pending_teacher_review',
            human_review_required: reviewReq,
            ocr_confidence: ocrConf,
            matched_points: matched,
            missing_points: missing,
            deduction_rationale: missing.length ? `Deducted for omission of: ${missing.join(', ')}` : 'Full marks awarded.',
            feedback_text: mark === 2.0 ? 'Excellent! All key rubric concepts were addressed.' : 'Partial credit awarded. Address missing elements for full marks.',
          },
        ],
      },
    };
  }

  renderEvaluationResult(res, qid, assessmentId, isSimulated = false) {
    const resultContent = document.getElementById('eval-result-content');
    const item = res.data?.results?.[0] || {};
    const reviewReq = item.human_review_required;

    let reviewAlert = '';
    if (isSimulated) {
      reviewAlert = `<div class="inline-status warning" style="margin-bottom:12px;"><strong>Demo Mode:</strong> Backend unreachable. This is a simulated response for testing.</div>`;
    }
    if (reviewReq) {
      reviewAlert += `<div class="inline-status warning" style="margin-bottom:12px;"><strong>⚠ Human Review Required:</strong> This answer was flagged for teacher review (${item.ocr_confidence < 0.6 ? 'low OCR confidence' : 'incomplete response'}).</div>`;
    }

    const scorePercentage = item.max_mark ? Math.round((item.estimated_mark / item.max_mark) * 100) : 0;
    const scoreColor = scorePercentage >= 75 ? 'var(--success)' : scorePercentage >= 50 ? 'var(--warning)' : 'var(--danger)';

    resultContent.innerHTML = `
      ${reviewAlert}

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:15px;margin-bottom:18px;">
        <div style="padding:15px;background:var(--surface-2);border-radius:9px;">
          <div style="font-size:11px;font-weight:700;color:var(--muted);margin-bottom:6px;text-transform:uppercase;letter-spacing:0.05em;">Mark</div>
          <div style="font-size:28px;font-weight:800;color:var(--accent);line-height:1;">
            ${(item.estimated_mark ?? 0).toFixed(1)}<span style="font-size:14px;color:var(--muted);font-weight:400;"> / ${item.max_mark || 2.0}</span>
          </div>
          <div style="font-size:11px;color:var(--muted);margin-top:6px;font-weight:500;">${scorePercentage}% score</div>
        </div>

        <div style="padding:15px;background:var(--surface-2);border-radius:9px;">
          <div style="font-size:11px;font-weight:700;color:var(--muted);margin-bottom:6px;text-transform:uppercase;letter-spacing:0.05em;">Status</div>
          <div style="display:flex;align-items:center;gap:8px;">
            <span class="tag ${reviewReq ? 'danger' : 'success'}">${reviewReq ? '⚠ Pending Review' : '✓ Evaluated'}</span>
            ${isSimulated ? '<span class="tag" style="background:var(--surface);color:var(--muted);">Demo</span>' : ''}
          </div>
        </div>
      </div>

      ${(item.matched_points && item.matched_points.length) ? `
        <div style="margin-bottom:15px;">
          <div style="font-size:12px;font-weight:700;margin-bottom:8px;color:var(--ink);">Matched Rubric Points</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${item.matched_points.map((p) => `<span class="tag success">✓ ${this.escapeHtml(p)}</span>`).join('')}
          </div>
        </div>
      ` : ''}

      ${(item.missing_points && item.missing_points.length) ? `
        <div style="margin-bottom:15px;">
          <div style="font-size:12px;font-weight:700;margin-bottom:8px;color:var(--ink);">Missing Elements</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${item.missing_points.map((p) => `<span class="tag danger">− ${this.escapeHtml(p)}</span>`).join('')}
          </div>
        </div>
      ` : ''}

      <div style="padding:12px;background:var(--surface-2);border-radius:9px;border-left:3px solid var(--accent);margin-bottom:15px;">
        <div style="font-size:11px;font-weight:700;color:var(--muted);margin-bottom:6px;text-transform:uppercase;letter-spacing:0.05em;">Feedback</div>
        <p style="margin:0;font-size:13px;line-height:1.5;">${this.escapeHtml(item.feedback_text || 'Assessment completed.')}</p>
        ${item.deduction_rationale ? `<p style="margin:6px 0 0;font-size:12px;color:var(--muted);">${this.escapeHtml(item.deduction_rationale)}</p>` : ''}
      </div>

      <div style="padding:12px;background:var(--surface-2);border-radius:9px;font-size:11px;line-height:1.6;margin-bottom:15px;">
        <div style="display:grid;grid-template-columns:max-content 1fr;gap:12px;">
          <span style="font-weight:700;color:var(--muted);">OCR Confidence:</span>
          <span style="color:var(--ink);">${(item.ocr_confidence * 100).toFixed(0)}% ${item.ocr_confidence < 0.6 ? '(requires review)' : '(acceptable)'}</span>
        </div>
      </div>

      <button type="button" id="btn-handoff-review" class="button primary" style="width:100%;">Forward to Teacher Review →</button>
    `;

    document.getElementById('btn-handoff-review')?.addEventListener('click', () => {
      if (typeof this.onSendToReview === 'function') {
        this.onSendToReview({
          assessment_id: assessmentId,
          qid: qid,
          estimated_mark: item.estimated_mark ?? 0.0,
          max_mark: item.max_mark || 2.0,
        });
      }
    });
  }
}

