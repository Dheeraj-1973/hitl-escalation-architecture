import { api } from '../api.js';
import { icon } from '../icons.js';
import { state, navigate, refreshPending } from '../store.js';
import { domainChip, emptyState, esc, fmtTime, loading, meter, opLabel, outcomeBadge, reasonList, setBusy, sourceLabel, toast } from '../ui.js';

const REVIEWER_KEY = 'hitl.reviewer';
const getReviewer = () => { try { return localStorage.getItem(REVIEWER_KEY) || ''; } catch { return ''; } };
const saveReviewer = (v) => { try { localStorage.setItem(REVIEWER_KEY, v); } catch { /* storage unavailable */ } };

let scenarioIndex = null;
async function scenarioHint(id) {
  if (!id) return null;
  if (!scenarioIndex) {
    try { scenarioIndex = Object.fromEntries((await api.scenarios()).map((s) => [s.id, s])); } catch { scenarioIndex = {}; }
  }
  return scenarioIndex[id]?.review_hint || null;
}

export async function renderReview(view, ctx) {
  view.innerHTML = loading('Loading review queue…');
  const [queue, resolved] = await Promise.all([api.queue(), api.evaluations({ review_status: 'resolved', limit: 6 })]);
  if (!ctx.isCurrent()) return;
  refreshPending();

  let selectedId = ctx.arg ? Number(ctx.arg) : queue.items[0]?.id;
  let selected = queue.items.find((e) => e.id === selectedId);
  if (!selected && selectedId) {
    try { selected = await api.evaluation(selectedId); } catch (err) { toast(err.message, 'error'); selected = null; }
  }

  view.innerHTML = `
    <div class="page-head">
      <div><h1>Human review</h1>
        <p>Escalated requests wait here. Confirm or correct the uncertain information, then resume or reject the workflow.</p></div>
      <div class="actions"><button class="btn" id="btn-refresh">${icon('refresh', 17)}Refresh</button></div>
    </div>
    <div class="review-layout">
      <section class="card" aria-label="Review queue">
        <div class="card-head"><h2>Awaiting review</h2><span class="badge ${queue.total ? 'badge-escalate' : 'badge-neutral'} num">${queue.total}</span></div>
        <div class="queue">
          ${queue.items.length ? queue.items.map((e) => {
            const d = state.domain(e.domain);
            return `<button class="queue-item" data-id="${e.id}" aria-current="${selected && e.id === selected.id}">
              <div class="q-meta"><span>${domainChip(d)}</span><span class="num">#${e.id}</span></div>
              <div class="q-text">${esc(e.request_text)}</div>
              <div class="q-meta"><span>${esc(opLabel(d, e.operation))}</span><span>${esc(fmtTime(e.created_at))}</span></div>
            </button>`;
          }).join('') : emptyState('Queue is clear', 'No escalated requests are waiting. Evaluate a request or run the demo scenarios to create some.',
            '<a class="btn btn-primary" href="#/evaluate">Evaluate a request</a>', 'checkCircle')}
        </div>
        ${resolved.items.length ? `<div class="card-head" style="border-top:1px solid var(--line)"><h3>Recently resolved</h3></div>
          <div class="queue">${resolved.items.map((e) => `<button class="queue-item" data-id="${e.id}" aria-current="${selected && e.id === selected.id}">
            <div class="q-meta"><span>${domainChip(state.domain(e.domain))}</span><span class="num">#${e.id}</span></div>
            <div class="q-text">${esc(e.request_text)}</div>
            <div class="q-meta">${outcomeBadge(e.final_outcome)}</div></button>`).join('')}</div>` : ''}
      </section>
      <section id="review-detail">${selected ? '' : `<div class="card">${emptyState('Nothing selected', queue.total ? 'Choose a case from the queue.' : 'There is nothing to review right now.', '', 'userCheck')}</div>`}</section>
    </div>`;

  view.querySelector('#btn-refresh').addEventListener('click', () => renderReview(view, ctx));
  view.querySelectorAll('.queue-item').forEach((b) => b.addEventListener('click', () => navigate(`#/review/${b.dataset.id}`)));
  if (selected) await drawDetail(view, selected, ctx, queue);
}

async function drawDetail(view, ev, ctx, queue) {
  const host = view.querySelector('#review-detail');
  const domain = state.domain(ev.domain);
  const hint = await scenarioHint(ev.scenario_id);
  if (!ctx.isCurrent()) return;
  const pending = ev.review_status === 'pending';
  const predicted = Object.fromEntries(ev.entities.map((e) => [e.name, e]));

  const header = `<div class="card-head"><div>
      <h2>Evaluation #${ev.id}</h2>
      <p>${domainChip(domain)} &nbsp; ${esc(opLabel(domain, ev.operation))}, received ${esc(fmtTime(ev.created_at))}</p></div>
      ${outcomeBadge(ev.final_outcome)}</div>`;

  if (ev.review_status === 'not_required') {
    host.innerHTML = `<div class="card">${header}<div class="card-body stack">
      <div class="quote">${esc(ev.request_text)}</div>
      <p class="muted">This request proceeded automatically, so it never needed human review.</p>
      <div><a class="btn" href="#/history/${ev.id}">View the full record</a></div></div></div>`;
    return;
  }

  if (!pending) {
    const r = ev.review;
    host.innerHTML = `<div class="card">${header}<div class="card-body stack">
      <div class="quote">${esc(ev.request_text)}</div>
      ${outcomePanel(ev, domain)}
      <div><span class="small muted">Original escalation reasons</span>${reasonList(ev.reasons)}</div>
      <div class="row"><a class="btn" href="#/history/${ev.id}">View the full record</a>
      ${queue.items.length ? `<a class="btn btn-primary" href="#/review/${queue.items[0].id}">Next case in queue</a>` : ''}</div>
      <p class="hint">Reviewed by ${esc(r?.reviewer)}.</p></div></div>`;
    return;
  }

  const drawForm = (opId) => {
    const op = domain.operations.find((o) => o.id === opId);
    const names = [...op.critical_entities, ...(op.conditional_required || []).flatMap((c) => c.require), ...op.optional_entities]
      .filter((n, i, a) => a.indexOf(n) === i);
    return names.map((n) => {
      const spec = domain.entities.find((e) => e.name === n);
      const p = predicted[n];
      const flagged = ev.reasons.some((r) => r.entity === n);
      const critical = op.critical_entities.includes(n);
      const val = p?.normalized_value ?? p?.value ?? '';
      return `<div class="correct-row">
        <div class="ent-name"><span style="font-weight:600">${esc(spec.label)}</span>
          <span class="row">${critical ? '<span class="badge badge-critical">Critical</span>' : '<span class="badge badge-neutral">Optional or conditional</span>'}
          ${flagged ? '<span class="badge badge-escalate">Flagged</span>' : ''}</span></div>
        <div class="pred"><div class="small muted">Predicted</div><div class="v">${p?.value ? esc(p.value) : '<span class="st-missing">missing</span>'}</div>
          ${meter(p?.value ? p.confidence : null, ev.threshold)}</div>
        <label class="field">Confirmed value
          ${spec.type === 'enum'
            ? `<select class="input" data-fix="${esc(n)}"><option value="">Not provided</option>${spec.options.map((o) => `<option ${o === val ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select>`
            : `<input class="input" data-fix="${esc(n)}" type="${spec.type === 'date' ? 'date' : spec.type === 'time' ? 'time' : spec.type === 'integer' ? 'number' : 'text'}" value="${esc(val)}" placeholder="${esc(spec.format_hint)}">`}
        </label></div>`;
    }).join('');
  };

  host.innerHTML = `<div class="card">${header}
    <div class="card-body stack">
      <div><div class="small muted" style="margin-bottom:6px">Original request</div><div class="quote">${esc(ev.request_text)}</div></div>
      <div><div class="small muted" style="margin-bottom:6px">Why it was escalated</div>${reasonList(ev.reasons)}</div>
      ${hint ? `<div class="hint-box">${icon('file', 16)} <b>Scenario ${esc(ev.scenario_id)} guidance:</b> ${esc(hint)}</div>` : ''}
      <hr class="sep">
      <div class="row" style="align-items:end">
        <label class="field" style="min-width:240px;flex:1">Confirmed operation
          <select class="input" id="fix-intent">${domain.operations.map((o) => `<option value="${esc(o.id)}" ${o.id === ev.operation ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select></label>
        <p class="hint" style="flex:2">Predicted ${esc(opLabel(domain, ev.operation))} with ${sourceLabel(ev.confidence_source).toLowerCase()} confidence ${ev.intent_confidence.toFixed(2)}. Values you confirm are treated as human-verified.</p>
      </div>
      <div class="correct-grid" id="fix-fields">${drawForm(ev.operation)}</div>
      <hr class="sep">
      <div class="grid g-2">
        <label class="field">Reviewer name<input class="input" id="reviewer" maxlength="80" value="${esc(getReviewer())}" placeholder="e.g. Support agent A"></label>
        <label class="field">Notes<input class="input" id="review-notes" maxlength="2000" placeholder="What did you confirm with the customer?"></label>
      </div>
      <div id="review-error"></div>
      <div class="row">
        <button class="btn btn-proceed btn-lg" id="btn-approve">${icon('check', 18)}Approve and resume workflow</button>
        <button class="btn btn-danger btn-lg" id="btn-reject">${icon('x', 18)}Reject request</button>
      </div>
      <p class="hint">Approving re-runs the same policy on the confirmed values. Missing or malformed critical values still block resumption; a triggered safety rule is recorded as acknowledged by you.</p>
    </div></div>`;

  host.querySelector('#fix-intent').addEventListener('change', (e) => {
    host.querySelector('#fix-fields').innerHTML = drawForm(e.target.value);
  });

  const submit = async (resolution, btn) => {
    const reviewer = host.querySelector('#reviewer').value.trim();
    const errBox = host.querySelector('#review-error');
    errBox.innerHTML = '';
    if (!reviewer) { toast('Enter your name as the reviewer.', 'warn'); host.querySelector('#reviewer').focus(); return; }
    saveReviewer(reviewer);
    const corrected = {};
    host.querySelectorAll('[data-fix]').forEach((el) => { corrected[el.dataset.fix] = el.value.trim() === '' ? null : el.value.trim(); });
    setBusy(btn, true, resolution === 'approve' ? 'Resuming…' : 'Rejecting…');
    try {
      const updated = await api.review(ev.id, {
        reviewer, resolution, notes: host.querySelector('#review-notes').value,
        corrected_intent: host.querySelector('#fix-intent').value, corrected_entities: corrected,
      });
      toast(resolution === 'approve' ? `Case #${ev.id} approved; the demo workflow resumed.` : `Case #${ev.id} rejected.`, resolution === 'approve' ? 'success' : 'warn');
      refreshPending();
      const fresh = await api.queue();
      host.innerHTML = `<div class="card">${header.replace(outcomeBadge(ev.final_outcome), outcomeBadge(updated.final_outcome))}<div class="card-body stack">
        ${outcomePanel(updated, domain)}
        <div class="row">${fresh.items.length ? `<a class="btn btn-primary" href="#/review/${fresh.items[0].id}">Review next case (${fresh.total} left)</a>` : '<span class="muted">The queue is now clear.</span>'}
        <a class="btn" href="#/history/${ev.id}">View record in history</a></div></div></div>`;
      view.querySelector(`.queue-item[data-id="${ev.id}"]`)?.remove();
    } catch (err) {
      errBox.innerHTML = `<div class="notice error">${icon('alert', 18)}<div>${esc(err.message)}</div></div>`;
      setBusy(btn, false);
    }
  };
  host.querySelector('#btn-approve').addEventListener('click', (e) => submit('approve', e.currentTarget));
  host.querySelector('#btn-reject').addEventListener('click', (e) => submit('reject', e.currentTarget));
}

function outcomePanel(ev, domain) {
  const r = ev.review;
  if (!r) return '';
  const approved = r.resolution === 'approve';
  const values = Object.entries(r.corrected_entities || {}).map(([k, v]) => {
    const spec = domain.entities.find((e) => e.name === k);
    const changed = (r.changed_entities || []).includes(k);
    return `<dt>${esc(spec?.label || k)}</dt><dd>${esc(v)} ${changed ? '<span class="badge badge-accent">corrected</span>' : ''}</dd>`;
  }).join('');
  return `<div class="outcome ${approved ? '' : 'rejected'}">
      <b>${approved ? 'Workflow resumed after human review.' : 'Request rejected by the reviewer.'}</b>
      ${approved ? ' This is a demonstration: no real booking, order or appointment was changed.' : ' No automated action was taken.'}
    </div>
    <dl class="kv">
      <dt>Reviewer</dt><dd>${esc(r.reviewer)}</dd>
      <dt>Reviewed</dt><dd>${esc(fmtTime(r.reviewed_at))}</dd>
      <dt>Operation</dt><dd>${esc(opLabel(domain, r.corrected_intent))}</dd>
      ${values}
      ${r.notes ? `<dt>Notes</dt><dd>${esc(r.notes)}</dd>` : ''}
    </dl>`;
}
