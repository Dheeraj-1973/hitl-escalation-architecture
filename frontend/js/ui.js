// Shared UI helpers: escaping, formatting, badges, toasts, drawers and modals.
import { icon } from './icons.js';

export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const pct = (v, digits = 0) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(digits)}%`);
export const conf = (v) => (v === null || v === undefined ? '—' : Number(v).toFixed(2));

export function fmtTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleString(undefined, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}

export function decisionBadge(decision) {
  if (decision === 'PROCEED') return `<span class="badge badge-proceed badge-dot">PROCEED</span>`;
  if (decision === 'ESCALATE') return `<span class="badge badge-escalate badge-dot">ESCALATE</span>`;
  return `<span class="badge badge-neutral">${esc(decision)}</span>`;
}

const OUTCOMES = {
  AUTO_PROCEEDED: ['Auto-proceeded', 'badge-proceed'],
  PENDING_REVIEW: ['Awaiting review', 'badge-escalate'],
  RESUMED_AFTER_REVIEW: ['Resumed after review', 'badge-accent'],
  REJECTED_BY_REVIEWER: ['Rejected by reviewer', 'badge-danger'],
};
export function outcomeBadge(outcome) {
  const [label, cls] = OUTCOMES[outcome] || [outcome, 'badge-neutral'];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

const SOURCES = { simulated: 'Simulated', scenario: 'Scenario', 'user-provided': 'User-provided' };
export const sourceLabel = (s) => SOURCES[s] || s;

export function domainChip(domain) {
  if (!domain) return '';
  return `<span class="domain-chip"><i style="background:${esc(domain.color)}"></i>${esc(domain.name)}</span>`;
}

export function opLabel(domain, opId) {
  const op = domain?.operations.find((o) => o.id === opId);
  return op ? op.label : opId;
}

export function toast(message, kind = 'success') {
  const host = document.getElementById('toasts');
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  const ic = kind === 'error' ? 'xCircle' : kind === 'warn' ? 'alert' : 'checkCircle';
  el.innerHTML = `${icon(ic, 18)}<div>${esc(message)}</div>`;
  host.appendChild(el);
  setTimeout(() => el.remove(), kind === 'error' ? 6500 : 3800);
}

export function setBusy(btn, busy, label) {
  if (!btn) return;
  if (busy) {
    btn.dataset.label = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span>${esc(label || 'Working…')}`;
  } else {
    btn.disabled = false;
    if (btn.dataset.label) btn.innerHTML = btn.dataset.label;
  }
}

export function loading(text = 'Loading…') {
  return `<div class="loading"><span class="spinner"></span>${esc(text)}</div>`;
}

export function emptyState(title, body, actionHtml = '', ic = 'sparkle') {
  return `<div class="empty"><div class="ring">${icon(ic, 26)}</div><h3>${esc(title)}</h3><p>${esc(body)}</p>${actionHtml}</div>`;
}

export function errorBox(message) {
  return `<div class="notice error">${icon('alert', 18)}<div>${esc(message)}</div></div>`;
}

let closeCurrent = null;
function overlayShell(inner, cls) {
  closeCurrent?.();
  const overlay = document.createElement('div');
  overlay.className = 'overlay';
  const panel = document.createElement('div');
  panel.className = cls;
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-modal', 'true');
  panel.innerHTML = inner;
  document.body.append(overlay, panel);
  const close = () => { overlay.remove(); panel.remove(); document.removeEventListener('keydown', onKey); closeCurrent = null; };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  overlay.addEventListener('click', close);
  document.addEventListener('keydown', onKey);
  panel.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', close));
  closeCurrent = close;
  setTimeout(() => panel.querySelector('button, input, [tabindex]')?.focus(), 30);
  return { panel, close };
}

export function openDrawer(title, bodyHtml) {
  return overlayShell(`<div class="drawer-head"><h2 style="flex:1">${esc(title)}</h2><button class="btn btn-ghost btn-sm" data-close aria-label="Close">${icon('x', 18)}</button></div><div class="drawer-body">${bodyHtml}</div>`, 'drawer');
}

export function confirmDialog(title, message, confirmLabel, danger = true) {
  return new Promise((resolve) => {
    const { panel, close } = overlayShell(
      `<h2>${esc(title)}</h2><p class="muted">${esc(message)}</p>
       <div class="row" style="justify-content:flex-end"><button class="btn" data-close>Cancel</button>
       <button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" id="confirm-ok">${esc(confirmLabel)}</button></div>`, 'modal');
    panel.querySelector('[data-close]').addEventListener('click', () => resolve(false));
    panel.querySelector('#confirm-ok').addEventListener('click', () => { close(); resolve(true); });
  });
}

// Confidence meter with a threshold tick. Read-only variant used in review/history.
export function meter(value, threshold) {
  const has = value !== null && value !== undefined;
  const w = has ? Math.max(0, Math.min(1, value)) * 100 : 0;
  const below = has && value < threshold;
  return `<div class="meter-wrap"><div class="meter" aria-hidden="true">
      <div class="meter-track"><div class="meter-fill ${has ? (below ? 'below' : '') : 'none'}" style="width:${w}%"></div></div>
      <div class="tick" style="left:${threshold * 100}%"></div>
    </div><span class="num small ${below ? 'st-low' : has ? 'st-ok' : 'st-missing'}" style="text-align:right;font-weight:650">${has ? conf(value) : 'none'}</span></div>`;
}

export function checklist(checks) {
  return `<ul class="checklist">${checks.map((c) => `
    <li><span class="${c.passed ? 'ok' : 'bad'}">${icon(c.passed ? 'check' : 'x', 16)}</span>
      <div><div>${esc(c.label)}</div><div class="detail">${esc(c.detail)}</div></div></li>`).join('')}</ul>`;
}

export function reasonList(reasons) {
  const labels = {
    INTENT_UNSUPPORTED: 'Unsupported intent', INTENT_LOW_CONFIDENCE: 'Low intent confidence',
    MISSING_CRITICAL_ENTITY: 'Missing critical information', INVALID_ENTITY_VALUE: 'Malformed value',
    LOW_ENTITY_CONFIDENCE: 'Low entity confidence', SAFETY_RULE: 'Safety rule',
  };
  return `<ul class="reason-list">${reasons.map((r) => `<li><b>${esc(labels[r.code] || r.code)}</b>${esc(r.message)}</li>`).join('')}</ul>`;
}
