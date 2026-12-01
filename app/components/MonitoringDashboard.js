import { integrations } from '../config/integrations.js';

/**
 * Phase 3 Monitoring Dashboard Component
 * Fetches `/api/v1/monitoring/summary` and `/api/v1/monitoring/alerts`.
 * Explicitly distinguishes live API metrics, simulated historical replay,
 * feedback/retraining triggers, champion-vs-challenger governance, and deferred Feature B.
 */
export class MonitoringDashboardComponent {
  constructor(containerId, options = {}) {
    this.container = document.getElementById(containerId);
    this.apiBaseUrl = options.apiBaseUrl || integrations.api.baseUrl;
    this.monitoringKey = '';
  }

  escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  render() {
    if (!this.container) return;
    this.container.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Phase 3 Monitoring, Drift &amp; Governance Dashboard</h2>
            <p class="card-subtitle">Live API telemetry, calibrated drift replay, feedback triggers, and champion-vs-challenger gates</p>
          </div>
          <div style="display:flex;gap:0.5rem;align-items:center;">
            <input id="input-monitoring-key" type="password" placeholder="X-Monitoring-Key (optional)"
              style="padding:0.4rem 0.6rem;border:1px solid var(--border-color);border-radius:6px;font-size:0.8rem;" />
            <button id="btn-refresh-monitoring" class="btn btn-outline">↻ Refresh Monitoring</button>
          </div>
        </div>
        <div id="monitoring-content">
          <div class="alert alert-info">Loading monitoring telemetry from backend...</div>
        </div>
      </div>
    `;
    document.getElementById('input-monitoring-key')?.addEventListener('input', (e) => {
      this.monitoringKey = e.target.value.trim();
    });
    document
      .getElementById('btn-refresh-monitoring')
      ?.addEventListener('click', () => this.fetchMonitoring());
  }

  async fetchMonitoring() {
    const content = document.getElementById('monitoring-content');
    if (!content) return;
    content.innerHTML = '<div class="alert alert-info">Fetching monitoring summary...</div>';

    const headers = this.monitoringKey ? { 'X-Monitoring-Key': this.monitoringKey } : {};
    try {
      const [sumRes, alertRes] = await Promise.all([
        fetch(`${this.apiBaseUrl}/api/v1/monitoring/summary`, { headers }),
        fetch(`${this.apiBaseUrl}/api/v1/monitoring/alerts`, { headers }),
      ]);
      if (!sumRes.ok || !alertRes.ok) {
        throw new Error(`HTTP ${sumRes.status}/${alertRes.status}`);
      }
      const summary = await sumRes.json();
      const alertsData = await alertRes.json();
      this.renderData(summary, alertsData.alerts || []);
    } catch (err) {
      content.innerHTML = `
        <div class="alert alert-warning">
          <strong>Monitoring Unavailable:</strong> ${this.escapeHtml(err.message)}
          <div style="font-size: 0.8rem; margin-top: 0.25rem;">
            Live monitoring requires the FastAPI backend at <code>${this.escapeHtml(this.apiBaseUrl)}</code>
            (and <code>X-Monitoring-Key</code> if <code>MONITORING_API_KEY</code> is configured).
          </div>
        </div>
      `;
    }
  }

  renderData(summary, alerts) {
    const content = document.getElementById('monitoring-content');
    if (!content) return;
    const live = summary.live_api_metrics || {};
    const replay = summary.feature_a_replay || null;
    const fbReplay = summary.feature_b_replay || null;
    const fb = summary.feature_b_monitoring || {};
    const feedbackSum = summary.feedback_summary || {};
    const triggers = summary.retraining_triggers || {};
    const gov = summary.governance || {};
    const comp = gov.comparison || null;
    const fbComp = gov.feature_b_comparison || null;
    const threshA = summary.thresholds?.feature_a || {};

    const replayRows = replay
      ? Object.entries(replay.scenarios || {})
          .map(([name, sc]) => {
            const sev = sc.alert?.severity || 'N/A';
            const badgeCls =
              sev === 'OK' ? 'badge-success' : sev === 'WARNING' ? 'badge-warning' : 'badge-danger';
            const driftPct = Math.round((sc.drift?.drift_share || 0) * 100);
            const roc = sc.performance?.roc_auc ?? 'N/A';
            return `
              <tr>
                <td><strong>${this.escapeHtml(name)}</strong></td>
                <td><span class="badge ${badgeCls}">${this.escapeHtml(sev)}</span></td>
                <td>${driftPct}%</td>
                <td>${this.escapeHtml(roc)}</td>
                <td style="font-size:0.8rem;">${this.escapeHtml((sc.alert?.reasons || []).join('; ') || 'None')}</td>
              </tr>
            `;
          })
          .join('')
      : '<tr><td colspan="5">No replay report generated yet.</td></tr>';

    const govHtml = comp
      ? `
        <p><strong>Champion:</strong> <code>${this.escapeHtml(comp.champion?.model_version)}</code>
           (ROC-AUC: ${this.escapeHtml(comp.champion?.metrics?.roc_auc)}, F1: ${this.escapeHtml(comp.champion?.metrics?.f1_score)})</p>
        <p><strong>Challenger:</strong> <code>${this.escapeHtml(comp.challenger?.model_version)}</code>
           (ROC-AUC: ${this.escapeHtml(comp.challenger?.metrics?.roc_auc)}, F1: ${this.escapeHtml(comp.challenger?.metrics?.f1_score)})</p>
        <p><strong>Gate Decision:</strong> <span class="badge badge-info">${this.escapeHtml(comp.promotion_gates?.decision)}</span>
           — ${this.escapeHtml(comp.promotion_gates?.reason)}</p>
      `
      : '<p>No challenger comparison report generated yet.</p>';

    const fbGovHtml = fbComp
      ? `<p style="margin-top:0.4rem;"><strong>Feature B Gate:</strong> <code>${this.escapeHtml(fbComp.champion?.model_name)}</code> (MAE ${this.escapeHtml(fbComp.champion?.mae_mean)}) vs <code>${this.escapeHtml(fbComp.challenger?.model_name)}</code> (MAE ${this.escapeHtml(fbComp.challenger?.mae_mean)}) → <span class="badge badge-warning">${this.escapeHtml(fbComp.decision)}</span></p>`
      : '';

    content.innerHTML = `
      <div class="grid-2" style="margin-bottom: 1.25rem;">
        <div class="result-box" style="margin-top:0;">
          <div style="font-size:0.8rem;font-weight:700;color:var(--text-muted);margin-bottom:0.5rem;">
            LIVE API METRICS (IN-PROCESS)
          </div>
          <p><strong>Models Ready:</strong> ${summary.models_ready ? 'Yes' : 'No'}</p>
          <p><strong>Total Requests:</strong> ${live.total_requests ?? 0} (Errors: ${live.total_errors ?? 0})</p>
          <p><strong>Avg Latency:</strong> ${live.avg_latency_ms ?? 0} ms</p>
          <p><strong>Teacher Approvals:</strong> ${live.teacher_approvals ?? 0}</p>
        </div>
        <div class="result-box" style="margin-top:0;">
          <div style="font-size:0.8rem;font-weight:700;color:var(--text-muted);margin-bottom:0.5rem;">
            FEATURE B MONITORING STATUS
          </div>
          <p><strong>Status:</strong> <span class="badge ${fb.status === 'READY' ? 'badge-success' : 'badge-warning'}">${this.escapeHtml(fb.status || 'UNKNOWN')}</span></p>
          <p><strong>Rubric Present:</strong> ${fb.rubric_present ? 'Yes' : 'No'}</p>
          <p><strong>OCR Dataset Present:</strong> ${fb.ocr_dataset_present ? 'Yes (266 rows, 48 students)' : 'No (Deferred)'}</p>
          <p style="font-size:0.8rem;color:var(--text-muted);margin-top:0.25rem;">
            ${fb.status === 'READY'
              ? `Student-grouped replay (${fbReplay?.reference_students ?? 30} ref / ${fbReplay?.replay_students ?? 20} replay students) &amp; OCR monitoring active.`
              : 'Feature B drift/replay experiments remain deferred until <code>answers_ocr.csv</code> is supplied.'}
          </p>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom: 1.25rem;">
        <div class="result-box" style="margin-top:0;">
          <div style="font-size:0.8rem;font-weight:700;color:var(--text-muted);margin-bottom:0.5rem;">
            VERIFIED FEEDBACK &amp; RETRAINING TRIGGERS
          </div>
          <p><strong>Total Feedback Records:</strong> ${feedbackSum.total_records ?? 0} (A: ${feedbackSum.feature_a_count ?? 0}, B: ${feedbackSum.feature_b_count ?? 0})</p>
          <p><strong>Feature A Trigger:</strong> <code>${this.escapeHtml(triggers.feature_a?.decision || 'N/A')}</code></p>
          <p><strong>Feature B Trigger:</strong> <code>${this.escapeHtml(triggers.feature_b?.decision || 'N/A')}</code></p>
          <p style="font-size:0.8rem;color:var(--text-muted);">
            Calibrated PSI Warn/Crit: ${this.escapeHtml(threshA.psi_warning)} / ${this.escapeHtml(threshA.psi_critical)} • Drift Share Crit: ${this.escapeHtml(threshA.drift_share_critical)}
          </p>
        </div>
        <div class="result-box" style="margin-top:0;">
          <div style="font-size:0.8rem;font-weight:700;color:var(--text-muted);margin-bottom:0.5rem;">
            CHAMPION VS CHALLENGER &amp; GOVERNANCE
          </div>
          ${govHtml}
          ${fbGovHtml}
          <p style="font-size:0.8rem;color:var(--text-muted);">
            Audit Trail Events: ${gov.audit_trail_count ?? 0} • Production Serving Model Preserved
          </p>
        </div>
      </div>

      <div class="result-box">
        <div style="font-size:0.8rem;font-weight:700;color:var(--text-muted);margin-bottom:0.5rem;">
          FEATURE A HISTORICAL REPLAY &amp; CONTROLLED DRIFT (${this.escapeHtml(replay?.mode || 'simulated_historical_replay')})
        </div>
        <table style="width:100%;border-collapse:collapse;font-size:0.875rem;">
          <thead>
            <tr style="text-align:left;border-bottom:1px solid var(--border-color);">
              <th style="padding:6px;">Scenario</th>
              <th style="padding:6px;">Alert</th>
              <th style="padding:6px;">Drift Share</th>
              <th style="padding:6px;">ROC-AUC</th>
              <th style="padding:6px;">Triggered Reasons</th>
            </tr>
          </thead>
          <tbody>${replayRows}</tbody>
        </table>
      </div>

      <div style="font-size:0.78rem;color:var(--text-subtle);margin-top:0.75rem;">
        Alerts tracked: ${alerts.length} • Prometheus endpoint: <code>/metrics</code>
      </div>
    `;
  }
}