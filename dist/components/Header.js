import { integrations } from '../config/integrations.js';

/**
 * Header & System Status Component
 * Displays application branding, API readiness indicator, and current request tracking ID.
 */
export class HeaderComponent {
  constructor(containerId, options = {}) {
    this.container = document.getElementById(containerId);
    this.apiBaseUrl = options.apiBaseUrl || integrations.api.baseUrl;
    this.status = { ready: false, text: 'Connecting...', models: [] };
  }

  render() {
    if (!this.container) return;
    this.container.innerHTML = `
      <nav class="navbar">
        <div class="container nav-content">
          <div class="nav-brand">
            <div class="brand-icon">AI</div>
            <div class="brand-text">
              <h1>Student Study Assistant</h1>
              <p>MLOps Serving Console & Demonstration UI</p>
            </div>
          </div>
          <div class="nav-status">
            <span id="system-status-badge" class="status-badge ${this.status.ready ? 'ready' : 'error'}">
              <span class="status-dot"></span>
              <span id="system-status-text">${this.status.text}</span>
            </span>
          </div>
        </div>
      </nav>
    `;
  }

  async checkHealth() {
    const badge = document.getElementById('system-status-badge');
    const textEl = document.getElementById('system-status-text');
    try {
      const readyRes = await fetch(`${this.apiBaseUrl}/ready`);
      if (readyRes.ok) {
        const data = await readyRes.json();
        this.status = { ready: true, text: `Models Ready (${data.models ? data.models.length : 2})`, models: data.models };
        if (badge && textEl) {
          badge.className = 'status-badge ready';
          textEl.textContent = this.status.text;
        }
        return;
      }
      // If /ready returned non-ok (e.g. 503), check if API /health is at least healthy
      const healthRes = await fetch(`${this.apiBaseUrl}/health`).catch(() => null);
      if (healthRes && healthRes.ok) {
        this.status = { ready: false, text: 'API Healthy (Models Not Ready)', models: [] };
        if (badge && textEl) {
          badge.className = 'status-badge warning';
          textEl.textContent = this.status.text;
        }
        return;
      }
      throw new Error('API unreachable');
    } catch (e) {
      this.status = { ready: false, text: 'API Offline', models: [] };
      if (badge && textEl) {
        badge.className = 'status-badge error';
        textEl.textContent = this.status.text;
      }
    }
  }
}

