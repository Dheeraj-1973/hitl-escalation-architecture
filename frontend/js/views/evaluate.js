import { api } from '../api.js';
import { icon } from '../icons.js';
import { state, refreshPending } from '../store.js';
import { checklist, conf, decisionBadge, esc, reasonList, setBusy, toast } from '../ui.js';

// Form state survives navigation between pages.
const form = {
  domain: null, text: '', intent: '', intentConf: null, entities: {},
  source: 'user-provided', scenarioId: null, notes: [], result: null,
};
const scenarioCache = {};

const SOURCE_NOTES = {
  simulated: ['sparkle', '', 'Values were pre-filled by the rule-based demo interpreter. Every extracted value received the same simulated confidence; these are not model probabilities. Adjust them to explore outcomes.'],
  scenario: ['file', 'scenario', 'Values and confidences come from a documented demo scenario. They were set by hand to reproduce a specific situation.'],
  'user-provided': ['edit', 'user', 'Values and confidence scores are user-provided for this demonstration.'],
};

function relevantEntities(domain, opId) {
  const op = domain.operations.find((o) => o.id === opId);
  if (!op) return [];
  const rows = [];
  const add = (name, role, note = '') => { if (!rows.find((r) => r.name === name)) rows.push({ name, role, note }); };
  op.critical_entities.forEach((n) => add(n, 'critical'));
  (op.conditional_required || []).forEach((r) => r.require.forEach((n) => add(n, 'conditional', `Required when ${r.when_entity.replace('_', ' ')} is "${r.equals}"`)));
  op.optional_entities.forEach((n) => add(n, 'optional'));
  return rows.map((r) => ({ ...r, spec: domain.entities.find((e) => e.name === r.name) }));
}

function isRequiredNow(domain, opId, row) {
  if (row.role === 'critical') return true;
  if (row.role !== 'conditional') return false;
  const op = domain.operations.find((o) => o.id === opId);
  return (op.conditional_required || []).some((r) => r.require.includes(row.name)
    && String(form.entities[r.when_entity]?.value || '').toLowerCase() === r.equals.toLowerCase());
}

function valueInput(spec, value) {
  const v = value ?? '';
  const id = `val-${spec.name}`;
  const common = `id="${id}" class="input" data-value="${esc(spec.name)}" aria-label="${esc(spec.label)} value"`;
  if (spec.type === 'enum') {
    return `<select ${common}><option value="">Not provided</option>${spec.options.map((o) => `<option value="${esc(o)}" ${o === v ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select>`;
  }
  if (spec.type === 'date') return `<input type="date" ${common} value="${esc(v)}">`;
  if (spec.type === 'time') return `<input type="time" ${common} value="${esc(v)}">`;
  if (spec.type === 'integer') return `<input type="number" inputmode="numeric" min="${spec.min ?? 0}" max="${spec.max ?? ''}" ${common} value="${esc(v)}" placeholder="Not provided">`;
  return `<input type="text" ${common} value="${esc(v)}" placeholder="Not provided (${esc(spec.format_hint)})">`;
}

function confControl(key, label, value, disabled, threshold) {
  const has = value !== null && value !== undefined && !disabled;
  const v = has ? value : 0;
  const below = has && v < threshold;
  return `<div class="meter-wrap">
    <div class="meter">
      <div class="meter-track"><div class="meter-fill ${has ? (below ? 'below' : '') : 'none'}" style="width:${v * 100}%"></div></div>
      <div class="tick" style="left:${threshold * 100}%"></div>
      <input type="range" min="0" max="1" step="0.01" value="${v}" data-conf="${esc(key)}" aria-label="${esc(label)} confidence" ${disabled ? 'disabled' : ''}>
      <span class="meter-thumb" style="left:${v * 100}%;${has ? '' : 'display:none'}"></span>
    </div>
    <input class="input conf-num" type="number" min="0" max="1" step="0.01" value="${has ? v.toFixed(2) : ''}" placeholder="—" data-confnum="${esc(key)}" aria-label="${esc(label)} confidence value" ${disabled ? 'disabled' : ''}>
  </div>`;
}

function rowStatus(value, confidence, required, threshold) {
  const missing = value === null || value === undefined || String(value).trim() === '';
  if (missing) return required ? '<span class="status-pill st-missing">Missing</span>' : '<span class="status-pill muted">Not provided</span>';
  if (confidence === null || confidence === undefined) return '<span class="status-pill st-low">No score</span>';
  return confidence >= threshold ? '<span class="status-pill st-ok">Meets threshold</span>' : '<span class="status-pill st-low">Below threshold</span>';
}

export async function renderEvaluate(view, ctx) {
  const requested = ctx.query.get('domain');
  if (requested && state.domain(requested) && requested !== form.domain) selectDomain(requested);
  if (!form.domain) selectDomain(state.domains[0].id);

  const scenarioParam = ctx.query.get('scenario');
  if (scenarioParam) {
    const s = await loadScenarios(form.domain).then((list) => list.find((x) => x.id === scenarioParam));
    if (s) applyScenario(s);
  }
  draw(view);
}

function selectDomain(id) {
  form.domain = id;
  form.text = '';
  form.intent = state.domain(id).operations[0].id;
  form.intentConf = null;
  form.entities = {};
  form.source = 'user-provided';
  form.scenarioId = null;
  form.notes = [];
  form.result = null;
}

async function loadScenarios(domain) {
  if (!scenarioCache[domain]) scenarioCache[domain] = await api.scenarios(domain);
  return scenarioCache[domain];
}

function applyScenario(s) {
  form.text = s.text;
  form.intent = s.intent;
  form.intentConf = s.intent_confidence;
  form.entities = Object.fromEntries(Object.entries(s.entities).map(([k, e]) => [k, { value: e.value, confidence: e.confidence }]));
  form.source = 'scenario';
  form.scenarioId = s.id;
  form.notes = [s.rationale];
  form.result = null;
}

function markEdited() {
  if (form.source !== 'user-provided') {
    form.source = 'user-provided';
    form.scenarioId = null;
  }
}

function draw(view) {
  const domain = state.domain(form.domain);
  const t = state.policy.threshold;
  const rows = relevantEntities(domain, form.intent);
  const op = domain.operations.find((o) => o.id === form.intent);
  const [srcIcon, srcCls, srcText] = SOURCE_NOTES[form.source];

  view.innerHTML = `
    <div class="page-head">
      <div><h1>Evaluate a request</h1>
        <p>Pick a domain, describe what the customer asked for, check the interpretation, then let the policy decide whether the action may proceed.</p></div>
    </div>
    <div class="eval-layout">
      <div class="stack">
        <section class="card">
          <div class="card-head"><div class="step-title"><span class="step-num">1</span><h2>Service domain</h2></div></div>
          <div class="card-body"><div class="domain-pick" role="group" aria-label="Service domain">
            ${state.domains.map((d) => `<button type="button" style="--dc:${esc(d.color)}" data-pick="${esc(d.id)}" aria-pressed="${d.id === form.domain}">
              <span class="d-icon">${icon(d.icon, 18)}</span><span>${esc(d.name)}</span></button>`).join('')}
          </div></div>
        </section>

        <section class="card">
          <div class="card-head"><div class="step-title"><span class="step-num">2</span><h2>Customer request</h2></div></div>
          <div class="card-body stack" style="gap:14px">
            <label class="field" for="req-text">Natural-language request
              <textarea id="req-text" class="input" maxlength="2000" placeholder="e.g. ${esc(domainExample(domain))}">${esc(form.text)}</textarea>
            </label>
            <div class="row">
              <button class="btn btn-primary" id="btn-interpret">${icon('wand', 17)}Interpret request</button>
              <button class="btn btn-ghost" id="btn-clear">Clear form</button>
              <span class="spacer"></span>
              <span class="hint">Interpretation uses the rule-based demo interpreter</span>
            </div>
            <div>
              <div class="small muted" style="margin-bottom:8px">Or load a documented scenario for ${esc(domain.name)}:</div>
              <div class="scenario-list" id="scenario-list"><span class="skeleton" style="width:260px;height:28px"></span></div>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card-head"><div class="step-title"><span class="step-num">3</span><h2>Interpretation and confidence</h2></div>
            <span class="badge badge-neutral num">Threshold ${t.toFixed(2)}</span></div>
          <div class="card-body stack" style="gap:14px">
            <div class="source-note ${srcCls}">${icon(srcIcon, 17)}<div>${esc(srcText)}${form.scenarioId ? ` <b>Scenario ${esc(form.scenarioId)}.</b>` : ''}
              ${form.notes.length ? `<div style="margin-top:4px;opacity:.9">${form.notes.map(esc).join(' ')}</div>` : ''}</div></div>

            <div class="conf-editor" id="conf-editor">
              <div class="conf-head"><span>Field</span><span>Predicted value</span><span>Confidence</span></div>
              <div class="conf-row is-intent">
                <div class="ent-name"><span>Intent (operation)</span><span class="row">${rowStatus(form.intent, form.intentConf, true, t)}</span></div>
                <select class="input" id="intent-select" aria-label="Predicted operation">
                  ${domain.operations.map((o) => `<option value="${esc(o.id)}" ${o.id === form.intent ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}
                </select>
                <div class="meter-zone">${confControl('__intent', 'Intent', form.intentConf, false, t)}</div>
              </div>
              ${rows.map((r) => {
                const e = form.entities[r.name] || { value: null, confidence: null };
                const required = isRequiredNow(domain, form.intent, r);
                const missing = e.value === null || e.value === undefined || String(e.value).trim() === '';
                const roleBadge = r.role === 'critical' ? '<span class="badge badge-critical">Critical</span>'
                  : r.role === 'conditional' ? `<span class="badge ${required ? 'badge-critical' : 'badge-neutral'}" title="${esc(r.note)}">${required ? 'Critical now' : 'Conditional'}</span>`
                  : '<span class="badge badge-neutral">Optional</span>';
                return `<div class="conf-row">
                  <div class="ent-name"><span>${esc(r.spec.label)}</span><span class="row">${roleBadge}${rowStatus(e.value, e.confidence, required, t)}</span>
                    ${r.note ? `<span class="hint">${esc(r.note)}</span>` : ''}</div>
                  ${valueInput(r.spec, e.value)}
                  <div class="meter-zone">${confControl(r.name, r.spec.label, e.confidence, missing, t)}</div>
                </div>`;
              }).join('')}
              <div class="threshold-rule" id="threshold-rule" hidden><span class="threshold-flag">${(t * 100).toFixed(0)}% threshold</span></div>
            </div>
            <p class="hint">${esc(op?.description || '')} A score at or above ${t.toFixed(2)} passes. An empty value counts as missing information.</p>
            <div class="row">
              <button class="btn btn-primary btn-lg" id="btn-evaluate">${icon('shield', 18)}Evaluate request</button>
              <span class="hint">The decision and its reasons are saved to the evaluation history.</span>
            </div>
          </div>
        </section>
      </div>

      <aside class="sticky" id="decision-panel" aria-live="polite">${decisionPanel()}</aside>
    </div>`;

  wire(view, domain, rows);
  placeThresholdRule(view);
  loadScenarios(domain.id).then((list) => {
    const host = view.querySelector('#scenario-list');
    if (!host) return;
    host.innerHTML = list.map((s) => `<button class="scenario-chip exp-${s.expected_decision}" data-scenario="${esc(s.id)}" title="${esc(s.rationale)}">
      <i aria-hidden="true"></i><span class="sid">${esc(s.id)}</span>${esc(s.title)}</button>`).join('');
    host.querySelectorAll('[data-scenario]').forEach((b) => b.addEventListener('click', () => {
      applyScenario(list.find((s) => s.id === b.dataset.scenario));
      draw(view);
      toast(`Loaded scenario ${b.dataset.scenario}. Press "Evaluate request" to run it.`);
    }));
  }).catch((err) => { const host = view.querySelector('#scenario-list'); if (host) host.innerHTML = `<span class="hint">${esc(err.message)}</span>`; });
}

function domainExample(domain) {
  return {
    travel: 'Change booking ABC123 to November 20.',
    food: 'Order two large Margherita pizzas to my saved address.',
    ecommerce: 'Return one pair of running shoes from order ORD123.',
    appointments: 'Reschedule appointment APT123 to November 20 at 10 AM.',
  }[domain.id] || '';
}

function placeThresholdRule(view) {
  const editor = view.querySelector('#conf-editor');
  const rule = view.querySelector('#threshold-rule');
  const firstMeter = editor?.querySelector('.meter');
  if (!editor || !rule || !firstMeter) return;
  const place = () => {
    if (!document.body.contains(editor)) { window.removeEventListener('resize', place); return; }
    const eb = editor.getBoundingClientRect();
    const mb = firstMeter.getBoundingClientRect();
    if (mb.width < 40 || window.innerWidth <= 640) { rule.hidden = true; editor.classList.remove('has-rule'); return; }
    const head = editor.querySelector('.conf-head').getBoundingClientRect();
    rule.style.left = `${mb.left - eb.left + mb.width * state.policy.threshold}px`;
    rule.style.top = `${head.top - eb.top}px`;
    rule.hidden = false;
    editor.classList.add('has-rule');
  };
  place();
  window.addEventListener('resize', place);
}

function wire(view, domain, rows) {
  const t = state.policy.threshold;
  view.querySelectorAll('[data-pick]').forEach((b) => b.addEventListener('click', () => {
    if (b.dataset.pick === form.domain) return;
    selectDomain(b.dataset.pick);
    history.replaceState(null, '', `#/evaluate?domain=${b.dataset.pick}`);
    draw(view);
  }));

  const textEl = view.querySelector('#req-text');
  textEl.addEventListener('input', () => { form.text = textEl.value; });

  view.querySelector('#btn-clear').addEventListener('click', () => { selectDomain(form.domain); draw(view); });

  view.querySelector('#btn-interpret').addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    form.text = textEl.value;
    if (!form.text.trim()) { toast('Type a request first, or load a scenario.', 'warn'); textEl.focus(); return; }
    setBusy(btn, true, 'Interpreting…');
    try {
      const res = await api.interpret(form.domain, form.text);
      if (res.intent) form.intent = res.intent;
      form.intentConf = res.intent_confidence;
      form.entities = Object.fromEntries(res.entities.map((en) => [en.name, { value: en.value, confidence: en.confidence }]));
      form.source = 'simulated';
      form.scenarioId = null;
      form.notes = res.notes;
      form.result = null;
      draw(view);
      toast(res.intent ? 'Interpretation ready. Review the values and scores.' : 'No operation recognised. Choose it manually.', res.intent ? 'success' : 'warn');
    } catch (err) {
      toast(err.message, 'error');
      setBusy(btn, false);
    }
  });

  view.querySelector('#intent-select').addEventListener('change', (e) => {
    form.intent = e.target.value;
    markEdited();
    draw(view);
  });

  // value edits
  view.querySelectorAll('[data-value]').forEach((el) => {
    const handler = () => {
      const name = el.dataset.value;
      const cur = form.entities[name] || { value: null, confidence: null };
      const v = el.value.trim() === '' ? null : el.value;
      form.entities[name] = { value: v, confidence: v === null ? null : (cur.confidence ?? null) };
      markEdited();
      draw(view);
      view.querySelector(`[data-value="${name}"]`)?.focus();
    };
    el.addEventListener('change', handler);
  });

  // confidence edits (slider = live visual update; number = commit)
  const setConf = (key, value, redraw) => {
    const v = Math.max(0, Math.min(1, Math.round(value * 100) / 100));
    if (key === '__intent') form.intentConf = v;
    else form.entities[key] = { ...(form.entities[key] || { value: null }), confidence: v };
    markEdited();
    if (redraw) { draw(view); view.querySelector(`[data-conf="${key}"]`)?.focus(); return; }
    const zone = view.querySelector(`[data-conf="${key}"]`).closest('.meter-wrap');
    zone.querySelector('.meter-fill').style.width = `${v * 100}%`;
    zone.querySelector('.meter-fill').className = `meter-fill ${v < t ? 'below' : ''}`;
    const thumb = zone.querySelector('.meter-thumb');
    thumb.style.left = `${v * 100}%`; thumb.style.display = '';
    zone.querySelector('[data-confnum]').value = v.toFixed(2);
  };
  view.querySelectorAll('[data-conf]').forEach((el) => {
    el.addEventListener('input', () => setConf(el.dataset.conf, Number(el.value), false));
    el.addEventListener('change', () => setConf(el.dataset.conf, Number(el.value), true));
  });
  view.querySelectorAll('[data-confnum]').forEach((el) => {
    el.addEventListener('change', () => {
      if (el.value === '' || Number.isNaN(Number(el.value))) { toast('Confidence must be a number between 0 and 1.', 'warn'); draw(view); return; }
      setConf(el.dataset.confnum, Number(el.value), true);
    });
  });

  view.querySelector('#btn-evaluate').addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    form.text = textEl.value;
    if (!form.text.trim()) { toast('The request text must not be empty.', 'warn'); textEl.focus(); return; }
    if (form.intentConf === null || form.intentConf === undefined) { toast('Set a confidence for the intent before evaluating.', 'warn'); return; }
    const payload = {
      domain: form.domain,
      text: form.text,
      intent: form.intent,
      intent_confidence: form.intentConf,
      entities: rows.map((r) => {
        const en = form.entities[r.name] || {};
        const hasValue = en.value !== null && en.value !== undefined && String(en.value).trim() !== '';
        return { name: r.name, value: hasValue ? String(en.value) : null, confidence: hasValue ? (en.confidence ?? null) : null };
      }),
      confidence_source: form.source,
      scenario_id: form.scenarioId,
    };
    setBusy(btn, true, 'Evaluating…');
    try {
      form.result = await api.evaluate(payload);
      const panel = view.querySelector('#decision-panel');
      panel.innerHTML = decisionPanel();
      wirePanel(view);
      setBusy(btn, false);
      if (window.innerWidth <= 1180) panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
      refreshPending();
      toast(form.result.decision === 'PROCEED' ? `Evaluation #${form.result.id} saved: PROCEED.` : `Evaluation #${form.result.id} saved and escalated for review.`,
        form.result.decision === 'PROCEED' ? 'success' : 'warn');
    } catch (err) {
      toast(err.message, 'error');
      setBusy(btn, false);
    }
  });
  wirePanel(view);
}

function decisionPanel() {
  const r = form.result;
  if (!r) {
    return `<div class="card"><div class="decision-empty">
      <div class="ring">${icon('shield', 26)}</div>
      <h3 style="color:var(--ink)">No decision yet</h3>
      <p style="margin-top:6px">Press "Evaluate request" to apply the policy. The intent and each critical entity must score at least ${state.policy.threshold.toFixed(2)}, every critical value must be present and well-formed, and no safety rule may fire.</p>
    </div></div>`;
  }
  const domain = state.domain(r.domain);
  const op = domain.operations.find((o) => o.id === r.operation);
  const proceed = r.decision === 'PROCEED';
  return `<div class="decision ${proceed ? 'proceed' : 'escalate'}">
    <div class="decision-banner">
      <div class="icon-wrap">${icon(proceed ? 'check' : 'userCheck', 26)}</div>
      <div><div class="big">${r.decision}</div>
      <div class="meta">${proceed ? 'Safe to continue the demo workflow automatically' : 'Held for a human reviewer'}</div></div>
    </div>
    <div class="decision-body">
      <p class="explain">${esc(r.explanation)}</p>
      ${r.reasons.length ? reasonList(r.reasons) : ''}
      <dl class="kv">
        <dt>Evaluation</dt><dd class="num">#${r.id}</dd>
        <dt>Domain</dt><dd>${esc(domain.name)}</dd>
        <dt>Operation</dt><dd>${esc(op?.label || r.operation)} <span class="muted num">(${conf(r.intent_confidence)})</span></dd>
        <dt>Required</dt><dd>${r.entities.filter((e) => e.critical).map((e) => esc(e.label)).join(', ') || '—'}</dd>
        <dt>Threshold</dt><dd class="num">${r.threshold.toFixed(2)}</dd>
        <dt>Scores</dt><dd>${esc(r.confidence_source === 'simulated' ? 'Simulated' : r.confidence_source === 'scenario' ? 'Scenario (hand-set)' : 'User-provided')}</dd>
      </dl>
      <details><summary class="small" style="cursor:pointer;font-weight:600">All ${r.checks.length} checks</summary><div style="margin-top:8px">${checklist(r.checks)}</div></details>
      <div class="row">
        ${proceed ? '' : `<a class="btn btn-primary" href="#/review/${r.id}">${icon('userCheck', 17)}Open in review</a>`}
        <a class="btn" href="#/history/${r.id}">View record</a>
        <button class="btn btn-ghost" id="btn-again">Start a new request</button>
      </div>
      ${proceed ? '<p class="hint">Demonstration only: no real booking, order or appointment is changed.</p>' : ''}
    </div>
  </div>`;
}

function wirePanel(view) {
  view.querySelector('#btn-again')?.addEventListener('click', () => {
    selectDomain(form.domain);
    draw(view);
    view.querySelector('#req-text').focus();
  });
}
