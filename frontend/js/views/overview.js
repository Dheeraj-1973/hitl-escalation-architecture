import { api } from '../api.js';
import { stackedBars, hBars, lineChart } from '../charts.js';
import { icon } from '../icons.js';
import { state, navigate, refreshPending } from '../store.js';
import { emptyState, esc, loading, pct, setBusy, toast } from '../ui.js';

export async function renderOverview(view, ctx) {
  view.innerHTML = loading('Loading overview…');
  const [stats, sweep] = await Promise.all([api.stats(), api.sweep()]);
  if (!ctx.isCurrent()) return;
  const t = state.policy.threshold;
  const byDomain = Object.fromEntries(stats.by_domain.map((d) => [d.domain, d]));

  const domainCards = state.domains.map((d) => {
    const s = byDomain[d.id] || { total: 0, proceed: 0, escalate: 0 };
    const pw = s.total ? (s.proceed / s.total) * 100 : 0;
    return `<button class="domain-card" style="--dc:${esc(d.color)}" data-domain="${esc(d.id)}" aria-label="Evaluate a ${esc(d.name)} request">
      <div class="d-icon">${icon(d.icon, 22)}</div>
      <div><h3>${esc(d.name)}</h3><p class="tag">${esc(d.tagline)}</p></div>
      <div class="ops">${d.operations.map((o) => `<span>${esc(o.label)}</span>`).join('')}</div>
      <div class="foot"><span class="num">${s.total} evaluation${s.total === 1 ? '' : 's'}${s.total ? `, ${pct(s.escalate / s.total)} escalated` : ''}</span>
        <span class="mini-split" title="Proceed vs escalate"><span class="p" style="width:${pw}%"></span><span class="e" style="width:${s.total ? 100 - pw : 0}%"></span></span></div>
    </button>`;
  }).join('');

  const hasData = stats.total > 0;
  const xs = sweep.points.map((p) => p.threshold);
  const labeled = stats.labeled;

  view.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Human-in-the-Loop Escalation Architecture for NLU Deployments</h1>
        <p>Every request passes the same confidence-aware policy before an automated action runs. It either proceeds, or it is escalated to a person with the reason attached.</p>
      </div>
      <div class="actions">
        <button class="btn" id="run-all">${icon('layers', 17)}Run all demo scenarios</button>
        <a class="btn btn-primary" href="#/evaluate">${icon('play', 17)}Evaluate a request</a>
      </div>
    </div>

    <section class="grid g-4" aria-label="Summary statistics">
      <div class="card kpi"><div class="label">Evaluations stored</div><div class="value">${stats.total}</div><div class="sub">across ${state.domains.length} domains</div></div>
      <div class="card kpi proceed"><div class="label">Automated coverage</div><div class="value">${pct(stats.automated_coverage)}</div><div class="sub num">${stats.proceed} proceeded automatically</div></div>
      <div class="card kpi escalate"><div class="label">Escalation rate</div><div class="value">${pct(stats.escalation_rate)}</div><div class="sub num">${stats.escalate} sent to human review</div></div>
      <div class="card kpi"><div class="label">Awaiting review</div><div class="value">${stats.pending_reviews}</div><div class="sub num">${stats.resolved_reviews} resolved so far</div></div>
    </section>

    <h2 style="margin:28px 0 12px">Service domains</h2>
    <section class="grid g-4">${domainCards}</section>

    ${hasData ? `
    <section class="grid g-2" style="margin-top:22px">
      <div class="card">
        <div class="card-head"><div><h2>Decisions by domain</h2><p>Proceeded versus escalated, per domain</p></div>
          <div class="legend"><span><i style="background:#12804c"></i>Proceed</span><span><i style="background:#c05208"></i>Escalate</span></div></div>
        <div class="card-body">${stackedBars(stats.by_domain.map((d) => ({ label: d.name, color: d.color, proceed: d.proceed, escalate: d.escalate })))}</div>
      </div>
      <div class="card">
        <div class="card-head"><div><h2>Why requests were escalated</h2><p>Failed checks, counted once per evaluation</p></div></div>
        <div class="card-body">${stats.reasons.length ? hBars(stats.reasons.map((r) => ({ label: r.label, count: r.count }))) : '<p class="muted">No escalations yet.</p>'}</div>
      </div>
    </section>

    <section class="card" style="margin-top:22px">
      <div class="card-head"><div><h2>Threshold sensitivity of the stored data</h2>
        <p>Replays the stored confidence values through the same policy at other thresholds. Simulated inputs only, so this describes the demo data, not a measured result.</p></div></div>
      <div class="card-body grid" style="grid-template-columns:minmax(0,2fr) minmax(220px,1fr);align-items:center">
        <div>${lineChart(xs, [
          { name: 'Automated coverage', color: '#12804c', values: sweep.points.map((p) => p.automated_coverage) },
          { name: 'Unsafe automation (labelled)', color: '#b42318', values: sweep.points.map((p) => p.unsafe_automation_rate) },
          { name: 'Unnecessary escalation (labelled)', color: '#2456d3', dashed: true, values: sweep.points.map((p) => p.unnecessary_escalation_rate) },
        ], t)}
          <div class="legend" style="margin-top:6px"><span><i class="line" style="background:#12804c"></i>Automated coverage</span><span><i class="line" style="background:#b42318"></i>Unsafe automation</span><span><i class="line" style="background:#2456d3"></i>Unnecessary escalation</span></div>
        </div>
        <dl class="kv">
          <dt>Labelled records</dt><dd class="num">${labeled.records}</dd>
          <dt>Unsafe automation</dt><dd class="num">${labeled.unsafe_automation} (${pct(labeled.unsafe_automation_rate)})</dd>
          <dt>Unnecessary escalation</dt><dd class="num">${labeled.unnecessary_escalation} (${pct(labeled.unnecessary_escalation_rate)})</dd>
          <dt>Scenario agreement</dt><dd class="num">${stats.scenario_agreement.matching_expected} / ${stats.scenario_agreement.records}</dd>
          <dd style="grid-column:1/-1" class="muted small">Labels exist only for demo scenarios, whose ground truth was written by hand. Unsafe automation means the system proceeded on a wrong prediction.</dd>
        </dl>
      </div>
    </section>` : `
    <section class="card" style="margin-top:22px">${emptyState('No evaluations yet',
      'Run the 23 documented demo scenarios to populate the charts, or evaluate your own request.',
      '<button class="btn btn-primary" id="run-all-empty">Run all demo scenarios</button>', 'layers')}</section>`}
  `;

  view.querySelectorAll('[data-domain]').forEach((b) => b.addEventListener('click', () => navigate(`#/evaluate?domain=${b.dataset.domain}`)));
  const runAll = async (btn) => {
    setBusy(btn, true, 'Running scenarios…');
    try {
      const res = await api.runAllScenarios();
      toast(`Evaluated ${res.count} scenarios; ${res.matching_expected} matched the documented decision.`);
      refreshPending();
      renderOverview(view, ctx);
    } catch (err) {
      toast(err.message, 'error');
      setBusy(btn, false);
    }
  };
  view.querySelector('#run-all')?.addEventListener('click', (e) => runAll(e.currentTarget));
  view.querySelector('#run-all-empty')?.addEventListener('click', (e) => runAll(e.currentTarget));
}
