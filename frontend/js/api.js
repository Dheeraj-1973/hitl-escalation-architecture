// Thin API client. When the dashboard is served by the backend (port 8000) the
// API is on the same origin. When served separately (e.g. port 5500) it calls
// http://localhost:8000. Override with ?api=http://host:port in the URL.
const params = new URLSearchParams(location.search);
const servedSeparately = location.protocol === 'file:' || location.port === '5500';
export const API_BASE = (params.get('api') || (servedSeparately ? 'http://localhost:8000' : '')).replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

async function request(method, path, body) {
  let res;
  try {
    res = await fetch(API_BASE + path, {
      method,
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError('Cannot reach the backend. Start it with "uvicorn app.main:app --port 8000" in the backend folder.', 0);
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) {
    const msg = (data && data.detail) ? (Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join('; ') : data.detail) : `Request failed (${res.status})`;
    throw new ApiError(msg, res.status);
  }
  return data;
}

const qs = (o) => {
  const p = new URLSearchParams();
  Object.entries(o || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, v); });
  const s = p.toString();
  return s ? `?${s}` : '';
};

export const api = {
  health: () => request('GET', '/api/health'),
  policy: () => request('GET', '/api/policy'),
  setPolicy: (threshold) => request('PUT', '/api/policy', { threshold }),
  domains: () => request('GET', '/api/domains'),
  interpret: (domain, text) => request('POST', '/api/interpret', { domain, text }),
  evaluate: (payload) => request('POST', '/api/evaluations', payload),
  evaluations: (filters) => request('GET', '/api/evaluations' + qs(filters)),
  evaluation: (id) => request('GET', `/api/evaluations/${id}`),
  clearEvaluations: () => request('DELETE', '/api/evaluations?confirm=true'),
  queue: () => request('GET', '/api/reviews/queue'),
  review: (id, payload) => request('POST', `/api/evaluations/${id}/review`, payload),
  scenarios: (domain) => request('GET', '/api/scenarios' + qs({ domain })),
  runScenario: (id) => request('POST', `/api/scenarios/${id}/run`),
  runAllScenarios: () => request('POST', '/api/scenarios/run-all'),
  stats: (domain) => request('GET', '/api/stats' + qs({ domain })),
  sweep: (domain) => request('GET', '/api/research/threshold-sweep' + qs({ domain })),
  exportUrl: (format, domain) => API_BASE + '/api/export' + qs({ format, domain }),
};
