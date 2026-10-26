import { API_BASE } from '../api.js';
import { icon } from '../icons.js';
import { state } from '../store.js';
import { esc } from '../ui.js';

export async function renderAbout(view) {
  const h = state.health || {};
  view.innerHTML = `
    <div class="page-head"><div>
      <h1>Human-in-the-Loop Escalation Architecture for NLU Deployments</h1>
      <p>Final-year B.Tech capstone project. A confidence-aware middleware layer that decides whether an automated action may proceed or must go to a person.</p>
    </div></div>

    <section class="grid g-2">
      <div class="card card-pad prose">
        <h2>What it does</h2>
        <p>A natural-language request is interpreted into an intent and entities, each with a confidence score. One reusable policy checks the intent, the presence and format of critical entities, their confidence against a configurable threshold (0.80 by default), and domain safety rules.</p>
        <p>The outcome is <b>PROCEED</b> when every check passes, or <b>ESCALATE</b> with the failed checks listed. Escalated cases enter a review queue where a person confirms or corrects the values and resumes or rejects the workflow. Every decision is stored for later analysis.</p>
      </div>
      <div class="card card-pad prose">
        <h2>Honest scope</h2>
        <ul>
          <li>Confidence scores are simulated or user-provided. No trained NLU model is used, and the app does not compute probabilities from text.</li>
          <li>The interpreter is rule-based (keywords and regular expressions). It assigns the same default score to every value it extracts.</li>
          <li>Travel, food, shopping and appointment actions are demonstrations. No real booking, order or appointment is ever changed.</li>
          <li>Ground truth for the 23 demo scenarios was written by hand, so the unsafe-automation figures describe the demo data only.</li>
        </ul>
      </div>
    </section>

    <section class="card" style="margin-top:20px">
      <div class="card-head"><div><h2>Architecture</h2><p>Browser dashboard, FastAPI service, domain-agnostic engine, PostgreSQL storage</p></div></div>
      <div class="card-body"><img class="arch-img" src="assets/architecture.svg" alt="Architecture: the dashboard calls the FastAPI API; routes use the demo interpreter, the decision engine with the domain registry, the review service, and SQLAlchemy models stored in PostgreSQL."></div>
    </section>

    <section class="grid g-3" style="margin-top:20px">
      <div class="card card-pad prose"><h3>${icon('layers', 17)} Technology</h3>
        <ul><li>Python, FastAPI, Pydantic</li><li>SQLAlchemy 2 with PostgreSQL (SQLite fallback)</li><li>Vanilla JavaScript modules, no build step</li><li>pytest for automated tests</li></ul></div>
      <div class="card card-pad prose"><h3>${icon('database', 17)} This installation</h3>
        <ul><li>API version ${esc(h.version || '—')}</li><li>Database: ${esc(h.database_label || '—')}</li><li>Threshold: ${state.policy.threshold.toFixed(2)}</li><li>${state.domains.length} domains, ${state.domains.reduce((n, d) => n + d.operations.length, 0)} operations</li></ul></div>
      <div class="card card-pad prose"><h3>${icon('search', 17)} Research direction</h3>
        <p>How does critical-entity-based escalation behave across service domains, and how do domain-specific uncertainty patterns shift the balance between automated coverage and unsafe actions at a fixed threshold? See <span class="code">docs/RESEARCH_FOUNDATION.md</span>.</p></div>
    </section>

    <p class="hint" style="margin-top:18px">API documentation is available at <a href="${API_BASE}/docs" target="_blank" rel="noopener">/docs</a> when the backend is running.</p>`;
}
