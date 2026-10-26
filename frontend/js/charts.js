// Dependency-free SVG charts (works offline).
import { esc } from './ui.js';

const PROCEED = '#12804c';
const ESCALATE = '#c05208';

// Horizontal stacked bars: rows = [{label, color, proceed, escalate}]
export function stackedBars(rows) {
  const rowH = 38, labelW = 170, w = 640, right = 64;
  const h = rows.length * rowH + 10;
  const max = Math.max(1, ...rows.map((r) => r.proceed + r.escalate));
  const scale = (w - labelW - right) / max;
  const bars = rows.map((r, i) => {
    const y = i * rowH + 8;
    const pw = r.proceed * scale, ew = r.escalate * scale, total = r.proceed + r.escalate;
    return `
      <rect x="0" y="${y + 9}" width="9" height="9" rx="2.5" fill="${esc(r.color)}"/>
      <text x="16" y="${y + 18}" class="lbl">${esc(r.label)}</text>
      <rect x="${labelW}" y="${y + 4}" width="${w - labelW - right}" height="20" rx="5" fill="#f0f3f8"/>
      ${pw ? `<rect x="${labelW}" y="${y + 4}" width="${pw}" height="20" rx="5" fill="${PROCEED}"><title>${r.proceed} proceed</title></rect>` : ''}
      ${ew ? `<rect x="${labelW + pw}" y="${y + 4}" width="${ew}" height="20" rx="5" fill="${ESCALATE}"><title>${r.escalate} escalate</title></rect>` : ''}
      ${pw && ew ? `<rect x="${labelW + pw - 1}" y="${y + 4}" width="2" height="20" fill="#fff"/>` : ''}
      <text x="${w - right + 10}" y="${y + 18}" class="lbl" style="font-variant-numeric:tabular-nums">${total}</text>`;
  }).join('');
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Decisions by domain">${bars}</svg>`;
}

// Simple horizontal bars: rows = [{label, count}]
export function hBars(rows, color = ESCALATE) {
  const rowH = 34, labelW = 210, w = 640, right = 48;
  const h = rows.length * rowH + 6;
  const max = Math.max(1, ...rows.map((r) => r.count));
  const scale = (w - labelW - right) / max;
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Escalation reasons">${rows.map((r, i) => {
    const y = i * rowH + 4;
    return `<text x="0" y="${y + 17}" class="lbl">${esc(r.label)}</text>
      <rect x="${labelW}" y="${y + 5}" width="${Math.max(3, r.count * scale)}" height="17" rx="4" fill="${color}" opacity="0.88"><title>${r.count}</title></rect>
      <text x="${labelW + r.count * scale + 8}" y="${y + 18}" class="lbl" style="font-variant-numeric:tabular-nums">${r.count}</text>`;
  }).join('')}</svg>`;
}

// Line chart over thresholds. series = [{name, color, dashed, values:[0..1|null]}], xs = [thresholds]
export function lineChart(xs, series, marker) {
  const w = 640, h = 260, l = 44, r = 16, t = 16, b = 36;
  const x = (v) => l + ((v - xs[0]) / (xs[xs.length - 1] - xs[0])) * (w - l - r);
  const y = (v) => t + (1 - v) * (h - t - b);
  const grid = [0, 0.25, 0.5, 0.75, 1].map((g) => `
    <line x1="${l}" x2="${w - r}" y1="${y(g)}" y2="${y(g)}" class="gridline"/>
    <text x="${l - 8}" y="${y(g) + 4}" text-anchor="end">${Math.round(g * 100)}%</text>`).join('');
  const xt = xs.map((v) => `<text x="${x(v)}" y="${h - 12}" text-anchor="middle">${v.toFixed(2)}</text>`).join('');
  const mk = marker !== undefined ? `
    <line x1="${x(marker)}" x2="${x(marker)}" y1="${t}" y2="${h - b}" stroke="#15203a" stroke-width="1.6" stroke-dasharray="5 4" opacity=".7"/>
    <text x="${x(marker) + 6}" y="${t + 11}" style="fill:#15203a;font-weight:650">active ${marker.toFixed(2)}</text>` : '';
  const lines = series.map((s) => {
    const pts = xs.map((v, i) => (s.values[i] === null || s.values[i] === undefined ? null : [x(v), y(s.values[i])])).filter(Boolean);
    if (!pts.length) return '';
    const d = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
    return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2.5" ${s.dashed ? 'stroke-dasharray="6 5"' : ''} stroke-linejoin="round"/>
      ${pts.map((p) => `<circle cx="${p[0]}" cy="${p[1]}" r="3.2" fill="#fff" stroke="${s.color}" stroke-width="2"/>`).join('')}`;
  }).join('');
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Threshold sweep">${grid}${xt}${mk}${lines}</svg>`;
}
