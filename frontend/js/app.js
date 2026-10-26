// App shell: shared state, hash router, sidebar status.
import { api } from './api.js';
import { state, refreshPending, refreshPolicy } from './store.js';
import { hydrateIcons } from './icons.js';
import { errorBox, esc } from './ui.js';
import { renderOverview } from './views/overview.js';
import { renderEvaluate } from './views/evaluate.js';
import { renderReview } from './views/review.js';
import { renderHistory } from './views/history.js';
import { renderRules } from './views/rules.js';
import { renderAbout } from './views/about.js';

const routes = {
  overview: renderOverview,
  evaluate: renderEvaluate,
  review: renderReview,
  history: renderHistory,
  rules: renderRules,
  about: renderAbout,
};

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, '') || 'overview';
  const [path, query] = raw.split('?');
  const [name, arg] = path.split('/');
  return { name: routes[name] ? name : 'overview', arg, query: new URLSearchParams(query || '') };
}

let renderToken = 0;
async function render() {
  const { name, arg, query } = parseHash();
  const token = ++renderToken;
  document.querySelectorAll('#nav a').forEach((a) => {
    a.classList.toggle('active', a.dataset.route === name);
    if (a.dataset.route === name) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  document.getElementById('shell').classList.remove('nav-open');
  const view = document.getElementById('view');
  try {
    await routes[name](view, { arg, query, isCurrent: () => token === renderToken });
  } catch (err) {
    if (token !== renderToken) return;
    view.innerHTML = `<div class="page-head"><div><h1>Something went wrong</h1></div></div>${errorBox(err.message)}
      <div style="margin-top:14px"><button class="btn" id="retry">Try again</button></div>`;
    view.querySelector('#retry').addEventListener('click', () => { bootstrap(); });
  }
  if (token === renderToken) window.scrollTo({ top: 0 });
}

async function bootstrap() {
  const dot = document.getElementById('api-dot');
  const status = document.getElementById('api-status');
  try {
    const [health, domains] = await Promise.all([api.health(), api.domains()]);
    state.health = health;
    state.domains = domains;
    await refreshPolicy();
    dot.className = 'status-dot ok';
    status.textContent = 'API connected';
    const dbEl = document.getElementById('db-status');
    dbEl.innerHTML = `Database: ${esc(health.database_label)}`;
    if (health.database === 'sqlite') dot.className = 'status-dot warn';
    refreshPending();
  } catch (err) {
    dot.className = 'status-dot down';
    status.textContent = 'API offline';
    document.getElementById('view').innerHTML = `<div class="page-head"><div><h1>Backend not reachable</h1>
      <p>The dashboard needs the FastAPI backend running on port 8000.</p></div></div>
      ${errorBox(err.message)}
      <div class="card card-pad" style="margin-top:16px"><p>In PowerShell, from the project folder:</p>
      <pre class="code" style="display:block;padding:12px;margin-top:8px">cd backend
.\\.venv\\Scripts\\Activate.ps1
uvicorn app.main:app --reload --port 8000</pre>
      <button class="btn btn-primary" id="retry" style="margin-top:12px">Retry connection</button></div>`;
    document.getElementById('retry').addEventListener('click', bootstrap);
    return;
  }
  render();
}

window.addEventListener('hashchange', render);
document.getElementById('menu-btn').addEventListener('click', () => {
  const shell = document.getElementById('shell');
  shell.classList.toggle('nav-open');
  document.getElementById('menu-btn').setAttribute('aria-expanded', shell.classList.contains('nav-open'));
});
hydrateIcons();
bootstrap();
