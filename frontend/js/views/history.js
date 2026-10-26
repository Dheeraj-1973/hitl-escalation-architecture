import { api } from '../api.js';
import { icon } from '../icons.js';
import { state, refreshPending } from '../store.js';
import {
  checklist, confirmDialog, decisionBadge, domainChip, emptyState, esc, fmtTime, loading, meter, openDrawer,
  opLabel, outcomeBadge, reasonList, sourceLabel, toast,
} from '../ui.js';

const PAGE = 15;
const filters = { domain: '', decision: '', review_status: '', search: '', offset: 0 };

export async function renderHistory(view, ctx) {
  view.innerHTML = `
    <div class="page-head">
      <div><h1>Evaluation history</h1><p>Every evaluated request with its scores, decision, reasons and review outcome. Export the records for analysis.</p></div>
      <div class="actions">
        <a class="btn" id="exp-csv" download>${icon('download', 17)}Export CSV</a>
        <a class="btn" id="exp-json" download>${icon('download', 17)}Export JSON</a>
        <button class="btn btn-danger" id="btn-clear">${icon('trash', 17)}Delete all records</button>
      </div>
    </div>
    <section class="card">
      <div class="filters">
        <label class="field">Domain<select class="input" id="f-domain"><option value="">All domains</option>
          ${state.domains.map((d) => `<option value="${esc(d.id)}">${esc(d.name)}</option>`).join('')}</select></label>
        <label class="field">Decision<select class="input" id="f-decision"><option value="">Any decision</option><option>PROCEED</option><option>ESCALATE</option></select></label>
        <label class="field">Review<select class="input" id="f-review"><option value="">Any status</option>
          <option value="pending">Awaiting review</option><option value="resolved">Reviewed</option><option value="not_required">Not required</option></select></label>
        <label class="field search">Search<input class="input" id="f-search" type="search" placeholder="Words in the request or operation"></label>
      </div>
      <div id="table-host">${loading('Loading records…')}</div>
    </section>`;

  const $ = (s) => view.querySelector(s);
  $('#f-domain').value = filters.domain;
  $('#f-decision').value = filters.decision;
  $('#f-review').value = filters.review_status;
  $('#f-search').value = filters.search;

  const syncExport = () => {
    $('#exp-csv').href = api.exportUrl('csv', filters.domain);
    $('#exp-json').href = api.exportUrl('json', filters.domain);
  };
  syncExport();

  const load = async () => {
    const host = $('#table-host');
    try {
      const page = await api.evaluations({ ...filters, limit: PAGE });
      if (!ctx.isCurrent()) return;
      host.innerHTML = table(page);
      host.querySelectorAll('tbody tr').forEach((tr) => {
        const open = () => { history.replaceState(null, '', `#/history/${tr.dataset.id}`); showDetail(Number(tr.dataset.id)); };
        tr.addEventListener('click', open);
        tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
      });
      host.querySelector('#prev')?.addEventListener('click', () => { filters.offset = Math.max(0, filters.offset - PAGE); load(); });
      host.querySelector('#next')?.addEventListener('click', () => { filters.offset += PAGE; load(); });
    } catch (err) {
      host.innerHTML = `<div class="card-body"><div class="notice error">${icon('alert', 18)}<div>${esc(err.message)}</div></div></div>`;
    }
  };

  const onFilter = () => {
    filters.domain = $('#f-domain').value;
    filters.decision = $('#f-decision').value;
    filters.review_status = $('#f-review').value;
    filters.offset = 0;
    syncExport();
    load();
  };
  ['#f-domain', '#f-decision', '#f-review'].forEach((s) => $(s).addEventListener('change', onFilter));
  let timer;
  $('#f-search').addEventListener('input', (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { filters.search = e.target.value.trim(); filters.offset = 0; load(); }, 280);
  });

  $('#btn-clear').addEventListener('click', async () => {
    const ok = await confirmDialog('Delete all evaluation records?', 'This removes every stored evaluation and review from the database. The domain rules and demo scenarios are kept.', 'Delete all records');
    if (!ok) return;
    try {
      const res = await api.clearEvaluations();
      toast(`Deleted ${res.deleted} record${res.deleted === 1 ? '' : 's'}.`);
      filters.offset = 0;
      refreshPending();
      load();
    } catch (err) { toast(err.message, 'error'); }
  });

  await load();
  if (ctx.arg) showDetail(Number(ctx.arg));
}

function table(page) {
  if (!page.total) {
    const filtered = filters.domain || filters.decision || filters.review_status || filters.search;
    return emptyState(filtered ? 'No matching records' : 'No evaluations stored yet',
      filtered ? 'Try clearing one of the filters.' : 'Evaluate a request or run the demo scenarios from the Overview page.',
      filtered ? '' : '<a class="btn btn-primary" href="#/evaluate">Evaluate a request</a>', 'list');
  }
  const rows = page.items.map((e) => {
    const d = state.domain(e.domain);
    return `<tr data-id="${e.id}" tabindex="0" aria-label="Open evaluation ${e.id}">
      <td class="num muted">#${e.id}</td>
      <td class="req-cell"><div class="truncate" title="${esc(e.request_text)}">${esc(e.request_text)}</div>
        <div class="sub">${domainChip(d)}<span>${esc(opLabel(d, e.operation))}</span></div></td>
      <td>${decisionBadge(e.decision)}</td>
      <td>${outcomeBadge(e.final_outcome)}</td>
      <td class="muted small" style="white-space:nowrap">${esc(sourceLabel(e.confidence_source))}${e.scenario_id ? `<div class="code">${esc(e.scenario_id)}</div>` : ''}</td>
      <td class="num small muted" style="white-space:nowrap">${esc(fmtTime(e.created_at))}</td>
    </tr>`;
  }).join('');
  const from = filters.offset + 1, to = filters.offset + page.items.length;
  return `<div class="table-wrap"><table class="data">
    <thead><tr><th>ID</th><th>Request</th><th>Decision</th><th>Outcome</th><th>Scores</th><th>Time</th></tr></thead>
    <tbody>${rows}</tbody></table></div>
    <div class="pager"><span class="num">Showing ${from}–${to} of ${page.total}</span>
      <div class="row"><button class="btn btn-sm" id="prev" ${filters.offset === 0 ? 'disabled' : ''}>${icon('chevronLeft', 16)}Previous</button>
      <button class="btn btn-sm" id="next" ${to >= page.total ? 'disabled' : ''}>Next${icon('chevronRight', 16)}</button></div></div>`;
}

async function showDetail(id) {
  let ev;
  try { ev = await api.evaluation(id); } catch (err) { toast(err.message, 'error'); return; }
  const d = state.domain(ev.domain);
  const r = ev.review;
  const entityRows = ev.entities.map((e) => `<tr>
      <td><b>${esc(e.label)}</b><div class="hint">${e.critical ? 'Critical' : 'Not required'}</div></td>
      <td><span class="code">${e.value ? esc(e.value) : 'missing'}</span>${e.normalized_value && e.normalized_value !== e.value ? `<div class="hint">normalised: ${esc(e.normalized_value)}</div>` : ''}</td>
      <td style="min-width:170px">${meter(e.value ? e.confidence : null, ev.threshold)}</td></tr>`).join('');
  const { panel, close } = openDrawer(`Evaluation #${ev.id}`, `
    <div class="row">${decisionBadge(ev.decision)} ${outcomeBadge(ev.final_outcome)} <span class="spacer"></span><span class="muted small num">${esc(new Date(ev.created_at).toLocaleString())}</span></div>
    <div class="quote">${esc(ev.request_text)}</div>
    <div class="card card-pad"><dl class="kv">
      <dt>Domain</dt><dd>${domainChip(d)}</dd>
      <dt>Operation</dt><dd>${esc(opLabel(d, ev.operation))}</dd>
      <dt>Intent confidence</dt><dd class="num">${ev.intent_confidence.toFixed(2)}</dd>
      <dt>Threshold</dt><dd class="num">${ev.threshold.toFixed(2)}</dd>
      <dt>Confidence source</dt><dd>${esc(sourceLabel(ev.confidence_source))}${ev.scenario_id ? ` (scenario ${esc(ev.scenario_id)})` : ''}</dd>
      ${ev.expected_decision ? `<dt>Documented decision</dt><dd>${esc(ev.expected_decision)} ${ev.expected_decision === ev.decision ? '<span class="badge badge-proceed">matches</span>' : '<span class="badge badge-danger">differs</span>'}</dd>` : ''}
    </dl></div>
    <div class="card"><div class="card-head"><h3>Entities and confidence</h3></div>
      <div class="table-wrap"><table class="data plain"><thead><tr><th>Entity</th><th>Value</th><th>Confidence</th></tr></thead><tbody>${entityRows || '<tr><td colspan="3" class="muted">No entities</td></tr>'}</tbody></table></div></div>
    <div class="card card-pad stack" style="gap:10px"><h3>Decision explanation</h3><p class="explain">${esc(ev.explanation)}</p>
      ${ev.reasons.length ? reasonList(ev.reasons) : ''}
      <details><summary class="small" style="cursor:pointer;font-weight:600">All ${ev.checks.length} checks</summary><div style="margin-top:8px">${checklist(ev.checks)}</div></details></div>
    ${r ? `<div class="card card-pad stack" style="gap:10px"><h3>Human review</h3>
      <dl class="kv"><dt>Resolution</dt><dd>${r.resolution === 'approve' ? 'Approved, workflow resumed' : 'Rejected'}</dd>
      <dt>Reviewer</dt><dd>${esc(r.reviewer)}</dd><dt>Reviewed</dt><dd>${esc(new Date(r.reviewed_at).toLocaleString())}</dd>
      <dt>Operation</dt><dd>${esc(opLabel(d, r.corrected_intent))}</dd>
      ${Object.entries(r.corrected_entities).map(([k, v]) => `<dt>${esc(d.entities.find((x) => x.name === k)?.label || k)}</dt><dd>${esc(v)}${r.changed_entities.includes(k) ? ' <span class="badge badge-accent">corrected</span>' : ''}</dd>`).join('')}
      ${r.notes ? `<dt>Notes</dt><dd>${esc(r.notes)}</dd>` : ''}</dl></div>`
      : ev.review_status === 'pending' ? `<a class="btn btn-primary" href="#/review/${ev.id}" id="go-review">${icon('userCheck', 17)}Open in human review</a>` : ''}
  `);
  panel.querySelector('#go-review')?.addEventListener('click', () => close());
}
