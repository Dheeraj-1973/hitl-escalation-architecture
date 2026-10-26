// Shared client state and small cross-view actions.
import { api } from './api.js';

export const state = {
  domains: [],
  policy: { threshold: 0.8, default_threshold: 0.8, demo_default_confidence: 0.9 },
  health: null,
  domain(id) { return this.domains.find((d) => d.id === id); },
};

export function navigate(hash) {
  if (location.hash === hash) window.dispatchEvent(new HashChangeEvent('hashchange'));
  else location.hash = hash;
}

export async function refreshPending() {
  try {
    const q = await api.queue();
    const el = document.getElementById('nav-pending');
    el.textContent = q.total;
    el.hidden = q.total === 0;
    return q.total;
  } catch { return null; }
}

export async function refreshPolicy() {
  state.policy = await api.policy();
  document.getElementById('policy-status').textContent = `Threshold: ${state.policy.threshold.toFixed(2)} (≥ proceeds)`;
  return state.policy;
}
