// Hugging Face Archive — client-side JavaScript
// Fetches models, datasets and spaces from HuggingFace API (CORS-enabled)
// and renders them as a static gallery.

/* Configuration */
const USERNAME = 'ajeet9843';
const BASE = 'https://huggingface.co/api';

// Helpers
function el(tag, attrs = {}, text = '') {
  const e = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}
function cls(...cs) { return cs.filter(Boolean).join(' '); }

// Render one model card
function renderModel(m) {
  const card = el('div', { class: 'entry' });
  const title = el('h3', {}, m.id || m.modelId || 'Untitled');
  const meta = el('div', { class: 'muted' });
  const sdk = m.cardData?.library_name || m.pipeline_tag || '';
  const tags = (m.tags || []).slice(0, 5).join(' ');
  meta.textContent = [sdk, tags].filter(Boolean).join(' | ');
  const desc = el('p', {}, m.cardData?.short_description || m.cardData?.language || '');
  card.append(title, meta, desc);
  title.onclick = () => window.open(`https://huggingface.co/${m.id}`, '_blank');
  return card;
}

// Render one dataset card
function renderDataset(d) {
  const card = el('div', { class: 'entry' });
  const title = el('h3', {}, d.id || 'Untitled');
  const meta = el('div', { class: 'muted' });
  meta.textContent = (d.tags || []).slice(0, 3).join(' ');
  const desc = el('p', {}, d.cardData?.short_description || '');
  card.append(title, meta, desc);
  title.onclick = () => window.open(`https://huggingface.co/${d.id}`, '_blank');
  return card;
}

// Render one space card
function renderSpace(s) {
  const card = el('div', { class: 'entry' });
  const title = el('h3', {}, s.id || 'Untitled');
  const meta = el('div', { class: 'muted' });
  const sdk = s.sdk || '';
  const stage = s.runtime?.stage || '';
  meta.textContent = [sdk, stage].filter(Boolean).join(' | ');
  const desc = el('p', {}, s.cardData?.short_description || '');
  card.append(title, meta, desc);
  title.onclick = () => window.open(`https://hf.space/${s.subdomain}`, '_blank');
  return card;
}

// Fetch from HF API with error handling + retry
let fetchInFlight = false;
async function fetchJSON(url) {
  if (fetchInFlight) return null; // prevent double-spam
  fetchInFlight = true;
  try {
    const res = await fetch(url, { credentials: 'omit' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  } catch (err) {
    console.error('HuggingFace fetch error:', err);
    throw err;
  } finally {
    fetchInFlight = false;
  }
}

// Render grids
function renderGrid(id, items, renderer) {
  const grid = document.getElementById(id);
  if (!grid) return;
  grid.innerHTML = '';
  if (!items || items.length === 0) {
    grid.append(el('p', { class: 'empty-state' }, 'No items found.'));
    return;
  }
  items.slice(0, 20).forEach(item => grid.append(renderer(item)));
}

// Search filter
function setupSearch(inputId, gridId, renderer) {
  const input = document.getElementById(inputId);
  const grid = document.getElementById(gridId);
  if (!input || !grid) return;
  input.addEventListener('input', (e) => {
    const q = e.target.value.trim().toLowerCase();
    const items = grid.querySelectorAll('.entry');
    items.forEach(item => {
      const text = item.textContent.toLowerCase();
      item.style.display = text.includes(q) ? '' : 'none';
    });
  });
}

// Main
async function init() {
  try {
    // Fetch all three categories in parallel
    const [modelsRes, datasetsRes, spacesRes] = await Promise.all([
      fetchJSON(`${BASE}/users/${USERNAME}/models?limit=100`),
      fetchJSON(`${BASE}/users/${USERNAME}/datasets?limit=100`),
      fetchJSON(`${BASE}/users/${USERNAME}/spaces?limit=100`),
    ]);

    // If any failed, show fallback (rate-limited anonymous access)
    const hasData = modelsRes && datasetsRes && spacesRes;
    if (!hasData) {
      const msg = 'Failed to load HuggingFace data. The API may be rate-limiting anonymous access. <a href="javascript:window.location.reload()" style="color:var(--accent);text-decoration:underline;">Refresh</a> when the rate window resets.';
      ['models-grid','datasets-grid','spaces-grid'].forEach(id => {
        const g = document.getElementById(id);
        if (g) g.innerHTML = `<p class="empty-state">${msg}</p>`;
      });
      return;
    }

    renderGrid('models-grid', modelsRes, renderModel);
    renderGrid('datasets-grid', datasetsRes, renderDataset);
    renderGrid('spaces-grid', spacesRes, renderSpace);

    // Setup client-side search for each grid
    setupSearch('hf-search', 'models-grid', renderModel);
    setupSearch('hf-search', 'datasets-grid', renderDataset);
    setupSearch('hf-search', 'spaces-grid', renderSpace);
  } catch (err) {
    console.error('HuggingFace archive fetch error:', err);
    const msg = 'Failed to load HuggingFace data. <a href="javascript:window.location.reload()" style="color:var(--accent);text-decoration:underline;">Refresh</a> to retry.';
    ['models-grid','datasets-grid','spaces-grid'].forEach(id => {
      const g = document.getElementById(id);
      if (g) g.innerHTML = `<p class="empty-state">${msg}</p>`;
    });
  }
}

init();