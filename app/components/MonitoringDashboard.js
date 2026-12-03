/**
 * Enhanced Model Monitoring Dashboard
 * Displays drift analysis for Feature A (Personalised Learning) and Feature B (Answer Evaluation)
 */
import { monitoringService, systemService } from '../services/api.js';

export class MonitoringDashboardComponent {
  constructor(containerId) {
    this.containerId = containerId;
    this.monitoringData = null;
    this.selectedModel = 'feature_a';
    this.isLoading = false;
  }

  async initialize() {
    this.isLoading = true;
    await this.fetchMonitoring();
  }

  async fetchMonitoring() {
    try {
      const response = await monitoringService.summary();
      this.monitoringData = response;
      this.render();
    } catch (error) {
      console.error('Failed to fetch monitoring data:', error);
      this.renderError(error.message);
    } finally {
      this.isLoading = false;
    }
  }

  async runDriftAnalysis() {
    this.isLoading = true;
    this.render();

    try {
      // Simulate drift analysis run - in production would call backend
      const response = await monitoringService.summary();
      this.monitoringData = response;
      this.monitoringData.last_analysis = new Date().toISOString();
      this.render();
    } catch (error) {
      console.error('Drift analysis failed:', error);
      this.renderError(error.message);
    } finally {
      this.isLoading = false;
    }
  }

  getDriftStatus(driftScore) {
    if (driftScore === null || driftScore === undefined) return 'unknown';
    if (driftScore < 0.05) return 'healthy';
    if (driftScore < 0.15) return 'warning';
    return 'critical';
  }

  renderDriftIndicator(driftScore) {
    const status = this.getDriftStatus(driftScore);
    const colors = {
      healthy: 'var(--success)',
      warning: 'var(--warning)',
      critical: 'var(--danger)',
      unknown: 'var(--muted)',
    };
    const labels = {
      healthy: 'Healthy',
      warning: 'Warning',
      critical: 'Critical',
      unknown: 'Unknown',
    };

    return `
      <div style="display:flex;align-items:center;gap:8px">
        <div style="width:12px;height:12px;border-radius:50%;background:${colors[status]};box-shadow:0 0 8px ${colors[status]}"></div>
        <span style="font-size:12px;font-weight:700;color:${colors[status]}">${labels[status]}</span>
        ${driftScore !== null && driftScore !== undefined ? `<span style="font-size:11px;color:var(--muted)">(${(driftScore * 100).toFixed(1)}%)</span>` : ''}
      </div>
    `;
  }

  renderModelSelector() {
    return `
      <div style="display:flex;gap:8px;margin-bottom:20px;border-bottom:1px solid var(--line);padding-bottom:14px">
        <button class="model-selector ${this.selectedModel === 'feature_a' ? 'active' : ''}"
                data-model="feature_a"
                style="padding:8px 14px;border:1px solid ${this.selectedModel === 'feature_a' ? 'var(--accent)' : 'var(--line)'};border-radius:8px;background:${this.selectedModel === 'feature_a' ? 'var(--accent-soft)' : 'transparent'};color:${this.selectedModel === 'feature_a' ? 'var(--accent)' : 'var(--ink)'};cursor:pointer;font-weight:700;font-size:12px">
          Feature A: Personalised Learning
        </button>
        <button class="model-selector ${this.selectedModel === 'feature_b' ? 'active' : ''}"
                data-model="feature_b"
                style="padding:8px 14px;border:1px solid ${this.selectedModel === 'feature_b' ? 'var(--accent)' : 'var(--line)'};border-radius:8px;background:${this.selectedModel === 'feature_b' ? 'var(--accent-soft)' : 'transparent'};color:${this.selectedModel === 'feature_b' ? 'var(--accent)' : 'var(--ink)'};cursor:pointer;font-weight:700;font-size:12px">
          Feature B: Answer Evaluation
        </button>
      </div>
    `;
  }

  renderOverallStatus() {
    const data = this.monitoringData || {};
    const featureData = this.selectedModel === 'feature_a' ? data.feature_a : data.feature_b;

    if (!featureData) {
      return `<div style="padding:20px;background:var(--surface-2);border-radius:9px;color:var(--muted);text-align:center;font-size:12px">No monitoring data available for this model</div>`;
    }

    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:20px">
        <div class="status-card" style="padding:16px;background:var(--surface-2);border-radius:9px;border-left:3px solid var(--accent)">
          <div style="font-size:11px;color:var(--muted);font-weight:700;margin-bottom:8px">DRIFT STATUS</div>
          ${this.renderDriftIndicator(featureData.drift_score)}
        </div>

        <div class="status-card" style="padding:16px;background:var(--surface-2);border-radius:9px;border-left:3px solid var(--accent)">
          <div style="font-size:11px;color:var(--muted);font-weight:700;margin-bottom:8px">PREDICTIONS MONITORED</div>
          <div style="font-size:24px;font-weight:700;color:var(--ink)">${featureData.predictions_count || 0}</div>
          <small style="color:var(--muted);font-size:11px">${featureData.last_updated ? `Updated ${new Date(featureData.last_updated).toLocaleDateString()}` : 'No recent data'}</small>
        </div>

        <div class="status-card" style="padding:16px;background:var(--surface-2);border-radius:9px;border-left:3px solid var(--accent)">
          <div style="font-size:11px;color:var(--muted);font-weight:700;margin-bottom:8px">MODEL PERFORMANCE</div>
          <div style="font-size:18px;font-weight:700;color:var(--accent)">${featureData.accuracy ? (featureData.accuracy * 100).toFixed(1) + '%' : '—'}</div>
          <small style="color:var(--muted);font-size:11px">Accuracy</small>
        </div>

        <div class="status-card" style="padding:16px;background:var(--surface-2);border-radius:9px;border-left:3px solid var(--accent)">
          <div style="font-size:11px;color:var(--muted);font-weight:700;margin-bottom:8px">FEATURES AT RISK</div>
          <div style="font-size:24px;font-weight:700;color:${featureData.drifting_features_count > 0 ? 'var(--warning)' : 'var(--success)'}">${featureData.drifting_features_count || 0}</div>
          <small style="color:var(--muted);font-size:11px">Drifting features</small>
        </div>
      </div>
    `;
  }

  renderFeatureDriftTable() {
    const data = this.monitoringData || {};
    const featureData = this.selectedModel === 'feature_a' ? data.feature_a : data.feature_b;

    if (!featureData || !featureData.features) {
      return '';
    }

    return `
      <div style="margin:20px 0">
        <h3 style="font-size:14px;font-weight:700;margin-bottom:12px">Feature-wise Drift Analysis</h3>
        <div style="overflow-x:auto">
          <table style="width:100%;font-size:12px;border-collapse:collapse">
            <thead>
              <tr style="border-bottom:2px solid var(--line)">
                <th style="text-align:left;padding:12px;font-weight:700;color:var(--muted)">Feature</th>
                <th style="text-align:left;padding:12px;font-weight:700;color:var(--muted)">PSI Score</th>
                <th style="text-align:left;padding:12px;font-weight:700;color:var(--muted)">KS Statistic</th>
                <th style="text-align:left;padding:12px;font-weight:700;color:var(--muted)">Status</th>
                <th style="text-align:left;padding:12px;font-weight:700;color:var(--muted)">Last Updated</th>
              </tr>
            </thead>
            <tbody>
              ${featureData.features.map(feature => `
                <tr style="border-bottom:1px solid var(--line);hover{background:var(--surface-2)}">
                  <td style="padding:12px;color:var(--ink)">${feature.name}</td>
                  <td style="padding:12px;color:var(--ink)">${(feature.psi || 0).toFixed(4)}</td>
                  <td style="padding:12px;color:var(--ink)">${(feature.ks_statistic || 0).toFixed(4)}</td>
                  <td style="padding:12px">
                    <span style="display:inline-block;padding:4px 8px;border-radius:6px;font-size:11px;font-weight:700;background:${feature.drift_detected ? 'color-mix(in srgb,var(--warning) 20%,var(--surface))' : 'color-mix(in srgb,var(--success) 20%,var(--surface))'};color:${feature.drift_detected ? 'var(--warning)' : 'var(--success)'}">
                      ${feature.drift_detected ? 'Drifting' : 'Stable'}
                    </span>
                  </td>
                  <td style="padding:12px;color:var(--muted);font-size:11px">${feature.last_checked ? new Date(feature.last_checked).toLocaleDateString() : '—'}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  renderPerformanceMetrics() {
    const data = this.monitoringData || {};
    const featureData = this.selectedModel === 'feature_a' ? data.feature_a : data.feature_b;

    if (!featureData) return '';

    const metrics = [
      { label: 'Accuracy', value: featureData.accuracy, format: 'percent' },
      { label: 'Precision', value: featureData.precision, format: 'percent' },
      { label: 'Recall', value: featureData.recall, format: 'percent' },
      { label: 'F1 Score', value: featureData.f1_score, format: 'percent' },
      { label: 'MAE', value: featureData.mae, format: 'number' },
      { label: 'RMSE', value: featureData.rmse, format: 'number' },
    ].filter(m => m.value !== null && m.value !== undefined);

    if (metrics.length === 0) {
      return `<div style="padding:16px;background:var(--surface-2);border-radius:9px;color:var(--muted);font-size:12px">No performance metrics available. Ground truth labels needed for calculation.</div>`;
    }

    return `
      <div style="margin:20px 0">
        <h3 style="font-size:14px;font-weight:700;margin-bottom:12px">Model Performance Metrics</h3>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px">
          ${metrics.map(metric => `
            <div style="padding:14px;background:var(--surface-2);border-radius:9px">
              <div style="font-size:11px;color:var(--muted);font-weight:700;margin-bottom:6px">${metric.label}</div>
              <div style="font-size:20px;font-weight:700;color:var(--accent)">
                ${metric.format === 'percent' ? (metric.value * 100).toFixed(2) + '%' : metric.value.toFixed(4)}
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  renderHistoricalTrends() {
    const data = this.monitoringData || {};
    const featureData = this.selectedModel === 'feature_a' ? data.feature_a : data.feature_b;

    if (!featureData || !featureData.history) {
      return '';
    }

    return `
      <div style="margin:20px 0">
        <h3 style="font-size:14px;font-weight:700;margin-bottom:12px">Historical Drift Trends</h3>
        <div style="padding:14px;background:var(--surface-2);border-radius:9px;overflow-x:auto">
          <table style="width:100%;font-size:11px;border-collapse:collapse">
            <thead>
              <tr style="border-bottom:1px solid var(--line)">
                <th style="text-align:left;padding:8px;color:var(--muted)">Date</th>
                <th style="text-align:left;padding:8px;color:var(--muted)">Drift Score</th>
                <th style="text-align:left;padding:8px;color:var(--muted)">Trend</th>
              </tr>
            </thead>
            <tbody>
              ${featureData.history.slice(-10).map((entry, idx, arr) => {
                const trend = idx > 0 && entry.drift_score > arr[idx - 1].drift_score ? '↑' : idx > 0 && entry.drift_score < arr[idx - 1].drift_score ? '↓' : '→';
                return `
                  <tr style="border-bottom:1px solid var(--line)">
                    <td style="padding:8px;color:var(--ink)">${new Date(entry.timestamp).toLocaleDateString()}</td>
                    <td style="padding:8px;color:var(--ink)">${(entry.drift_score * 100).toFixed(2)}%</td>
                    <td style="padding:8px;color:var(--ink);font-weight:700">${trend}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  renderActions() {
    return `
      <div style="display:flex;gap:8px;margin:20px 0">
        <button class="run-analysis-btn" data-action="run-drift-analysis"
                style="padding:10px 16px;background:var(--accent);color:#fff;border:0;border-radius:9px;cursor:pointer;font-weight:700;font-size:12px;transition:.2s">
          ${this.isLoading ? 'Analyzing...' : 'Run Drift Analysis'}
        </button>
        <button class="download-report-btn" data-action="download-report"
                style="padding:10px 16px;background:var(--surface-2);color:var(--ink);border:1px solid var(--line);border-radius:9px;cursor:pointer;font-weight:700;font-size:12px;transition:.2s">
          Download Report
        </button>
      </div>
    `;
  }

  renderContent() {
    if (this.isLoading && !this.monitoringData) {
      return `<div style="padding:40px;text-align:center;color:var(--muted)"><div style="font-size:14px;margin-bottom:12px">Loading monitoring data...</div><div style="animation:pulse .6s infinite"><span>⟳</span></div></div>`;
    }

    if (!this.monitoringData) {
      return `<div style="padding:40px;text-align:center;color:var(--muted)"><div style="font-size:14px">No monitoring data available</div><small>Run drift analysis to populate monitoring metrics</small></div>`;
    }

    return `
      ${this.renderModelSelector()}
      ${this.renderOverallStatus()}
      ${this.renderFeatureDriftTable()}
      ${this.renderPerformanceMetrics()}
      ${this.renderHistoricalTrends()}
      ${this.renderActions()}
    `;
  }

  renderError(errorMessage) {
    const container = document.getElementById(this.containerId);
    if (!container) return;

    container.innerHTML = `
      <div style="padding:20px;background:color-mix(in srgb,var(--danger) 10%,var(--surface));border-left:3px solid var(--danger);border-radius:9px;color:var(--danger);font-size:12px">
        <strong>Error loading monitoring data:</strong> ${this.escapeHtml(errorMessage)}
      </div>
    `;
  }

  render() {
    const container = document.getElementById(this.containerId);
    if (!container) return;

    container.innerHTML = this.renderContent();
    this.attachEventListeners();
  }

  attachEventListeners() {
    // Model selector
    document.querySelectorAll('.model-selector').forEach(btn => {
      btn.addEventListener('click', (e) => {
        this.selectedModel = btn.dataset.model;
        this.render();
      });
    });

    // Run drift analysis
    document.querySelector('[data-action="run-drift-analysis"]')?.addEventListener('click', () => {
      this.runDriftAnalysis();
    });

    // Download report (placeholder)
    document.querySelector('[data-action="download-report"]')?.addEventListener('click', () => {
      alert('Report download feature coming soon');
    });
  }

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
}
