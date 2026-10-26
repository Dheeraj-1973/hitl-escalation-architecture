import { api } from '../api.js';
import { icon } from '../icons.js';
import { state, refreshPolicy } from '../store.js';
import { esc, setBusy, toast } from '../ui.js';

const TYPE_LABEL = { reference: 'Reference code', date: 'Date', time: 'Time', integer: 'Whole number', enum: 'Fixed choice', text: 'Free text' };

export async function renderRules(view) {
  await refreshPolicy();
  const p = state.policy;
  view.innerHTML = `
    <div class="page-head">
      <div><h1>Domains and rules</h1>
        <p>All four domains share one decision engine. What differs is configuration: operations, critical entities, value formats and safety rules, read from <span class="code">backend/app/data/domains.json</span>.</p></div>
    </div>

    <section class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1.2fr)">
      <div class="card">
        <div class="card-head"><div><h2>Escalation threshold</h2><p>Applied to the intent and to every critical entity</p></div></div>
        <div class="card-body stack" style="gap:14px">
          <div class="row" style="align-items:end">
            <label class="field" style="flex:1">Threshold (0 to 1)
              <input class="input num" id="thr" type="number" min="0" max="1" step="0.01" value="${p.threshold.toFixed(2)}"></label>
            <button class="btn btn-primary" id="thr-save">Save threshold</button>
            <button class="btn" id="thr-reset">Reset to ${p.default_threshold.toFixed(2)}</button>
          </div>
          <input type="range" id="thr-range" min="0" max="1" step="0.01" value="${p.threshold}" aria-label="Threshold slider" style="width:100%">
          <p class="hint">A score equal to the threshold passes. Each evaluation stores the threshold it used, so changing it never rewrites history. The project baseline is ${p.default_threshold.toFixed(2)}.</p>
        </div>
      </div>
      <div class="card">
        <div class="card-head"><div><h2>Policy, in order</h2><p>Any failed check escalates the request</p></div></div>
        <div class="card-body"><ol class="policy-steps">
          <li>The predicted intent must be an operation of the selected domain.</li>
          <li>Intent confidence must be at least the threshold.</li>
          <li>Every critical entity, including conditional ones that are triggered, must have a value.</li>
          <li>Each critical value must be well-formed for its type (for example a booking reference must match its pattern).</li>
          <li>Each critical value's confidence must be at least the threshold. The value and its confidence are separate inputs.</li>
          <li>Configured safety rules, such as bulk-quantity limits, must pass.</li>
        </ol></div>
      </div>
    </section>

    ${state.domains.map((d) => `
    <section class="card" style="margin-top:20px">
      <div class="card-head" style="border-top:4px solid ${esc(d.color)};border-radius:14px 14px 0 0">
        <div class="row"><span style="color:${esc(d.color)}">${icon(d.icon, 22)}</span><div><h2>${esc(d.name)}</h2><p>${esc(d.tagline)}</p></div></div>
        <a class="btn btn-sm" href="#/evaluate?domain=${esc(d.id)}">Try this domain</a>
      </div>
      <div class="card-body">
        ${d.operations.map((o) => `<div class="rule-op">
          <div><h3>${esc(o.label)}</h3><p class="hint">${esc(o.description)}</p></div>
          <div class="stack" style="gap:8px">
            <div class="ent-tags"><span class="small muted" style="min-width:90px">Critical</span>${o.critical_entities.map((n) => `<span class="badge badge-critical">${esc(label(d, n))}</span>`).join('')}</div>
            ${o.optional_entities.length ? `<div class="ent-tags"><span class="small muted" style="min-width:90px">Optional</span>${o.optional_entities.map((n) => `<span class="badge badge-neutral">${esc(label(d, n))}</span>`).join('')}</div>` : ''}
            ${(o.conditional_required || []).map((c) => `<div class="ent-tags"><span class="small muted" style="min-width:90px">Conditional</span><span class="small">${esc(label(d, c.require.join(', ')))} required when ${esc(label(d, c.when_entity))} is "${esc(c.equals)}"</span></div>`).join('')}
            ${(o.safety_rules || []).map((s) => `<div class="ent-tags"><span class="small muted" style="min-width:90px">Safety rule</span><span class="small">${esc(label(d, s.entity))} at most ${s.value}: ${esc(s.message)}</span></div>`).join('')}
          </div></div>`).join('')}
        <details style="margin-top:12px"><summary class="small" style="cursor:pointer;font-weight:600">Entity formats (${d.entities.length})</summary>
          <div class="table-wrap" style="margin-top:8px"><table class="data plain"><thead><tr><th>Entity</th><th>Type</th><th>Accepted format</th><th>Example</th></tr></thead><tbody>
          ${d.entities.map((e) => `<tr><td><b>${esc(e.label)}</b><div class="hint code">${esc(e.name)}</div></td><td>${TYPE_LABEL[e.type]}</td>
            <td class="small">${esc(e.format_hint)}${e.options.length ? `<div class="hint">${esc(e.options.join(', '))}</div>` : ''}</td><td class="code">${esc(e.example)}</td></tr>`).join('')}
          </tbody></table></div></details>
      </div>
    </section>`).join('')}`;

  const num = view.querySelector('#thr');
  const range = view.querySelector('#thr-range');
  range.addEventListener('input', () => { num.value = Number(range.value).toFixed(2); });
  num.addEventListener('input', () => { range.value = num.value; });
  const save = async (value, btn) => {
    if (Number.isNaN(value) || value < 0 || value > 1) { toast('The threshold must be between 0 and 1.', 'warn'); return; }
    setBusy(btn, true, 'Saving…');
    try {
      await api.setPolicy(value);
      await refreshPolicy();
      toast(`Threshold saved: ${state.policy.threshold.toFixed(2)}. New evaluations will use it.`);
      renderRules(view);
    } catch (err) { toast(err.message, 'error'); setBusy(btn, false); }
  };
  view.querySelector('#thr-save').addEventListener('click', (e) => save(Number(num.value), e.currentTarget));
  view.querySelector('#thr-reset').addEventListener('click', (e) => save(p.default_threshold, e.currentTarget));
}

function label(d, names) {
  return names.split(', ').map((n) => d.entities.find((e) => e.name === n)?.label || n).join(', ');
}
