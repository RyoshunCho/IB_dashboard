const API_BASE = '';
const DEFAULT_TIMEOUT = 30000;

function getToken() {
  try {
    return localStorage.getItem('ib_dashboard_token');
  } catch {
    return null;
  }
}

async function fetchJson(path, options = {}) {
  const controller = new AbortController();
  const timeout = options.timeout || DEFAULT_TIMEOUT;
  const timer = setTimeout(() => controller.abort(), timeout);

  const token = getToken();
  const headers = {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  try {
    const resp = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
    if (!resp.ok) {
      if (resp.status === 401) {
        localStorage.removeItem('ib_dashboard_token');
        throw new Error('登录已过期，请重新登录');
      }
      const err = await resp.text();
      throw new Error(`HTTP ${resp.status}: ${err}`);
    }
    return resp.json();
  } catch (e) {
    if (e.name === 'AbortError') {
      throw new Error('Request timeout');
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  // Auth
  login: (username, password) => fetchJson('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) }),
  register: (username, password) => fetchJson('/api/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) }),
  me: () => fetchJson('/api/auth/me'),

  // Dashboard
  accounts: () => fetchJson('/api/accounts'),
  dashboard: (alias) => fetchJson(`/api/dashboard/${alias}`),
  dashboardOverview: (alias) => fetchJson(`/api/dashboard/${alias}/overview`),
  dashboardPositions: (alias) => fetchJson(`/api/dashboard/${alias}/positions`),
  dashboardPerformance: (alias) => fetchJson(`/api/dashboard/${alias}/performance`),
  dashboardDetails: (alias) => fetchJson(`/api/dashboard/${alias}/details`),
  dashboardChanges: (alias) => fetchJson(`/api/dashboard/${alias}/changes`),

  // Upload
  uploadXml: (formData) => fetchJson('/api/upload/xml', { method: 'POST', body: formData }),

  // Settings (FlexQuery token + query_id)
  settingsGet: () => fetchJson('/api/settings'),
  settingsSave: (data) => fetchJson('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),

  // FlexQuery sync
  flexSync: () => fetchJson('/api/flex-sync', { method: 'POST' }),
  flexSyncStatus: (jobId) => fetchJson(`/api/flex-sync/status/${jobId}`),
  flexSyncLogs: () => fetchJson('/api/flex-sync/logs'),
  flexSyncLogDetail: (logId) => fetchJson(`/api/flex-sync/logs/${logId}`),

  // Market data
  marketUpdate: () => fetchJson('/api/market/update', { method: 'POST' }),
  marketUpdateStatus: (jobId) => fetchJson(`/api/market/update/status/${jobId}`),
  marketSettingsGet: () => fetchJson('/api/market/settings'),
  marketSettingsSave: (data) => fetchJson('/api/market/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  marketTest: (source, apiKey) => fetchJson(`/api/market/test/${source}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ api_key: apiKey }) }),
  marketTestYahooOption: () => fetchJson('/api/market/test/yahoo/option', { method: 'POST' }),

  // Webull auth
  webullStatus: () => fetchJson('/api/market/webull/status'),
  webullMfa: (email) => fetchJson('/api/market/webull/mfa', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email }) }),
  webullLogin: (data) => fetchJson('/api/market/webull/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  webullLogout: () => fetchJson('/api/market/webull/logout', { method: 'POST' }),
  webullToken: (data) => fetchJson('/api/market/webull/token', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
};
