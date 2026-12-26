// Hugging Face Archive — client-side search only.
// Data is baked into the HTML by scripts/sync_hf.py during weekly sync.
// This script only filters the already-rendered cards; it does NOT fetch from HF API.

(function () {
  function setupSearch() {
    const input = document.getElementById('hf-search');
    if (!input) return;

    const grids = [
      document.getElementById('models-grid'),
      document.getElementById('datasets-grid'),
      document.getElementById('spaces-grid'),
    ].filter(Boolean);

    input.addEventListener('input', function () {
      const q = (input.value || '').trim().toLowerCase();
      grids.forEach(function (grid) {
        const items = grid.querySelectorAll('.entry');
        items.forEach(function (item) {
          const text = (item.textContent || '').toLowerCase();
          item.style.display = !q || text.includes(q) ? '' : 'none';
        });
      });

      // Optional: show a small status
      const results = document.getElementById('search-results');
      if (!results) return;
      if (!q) {
        results.innerHTML = '';
        return;
      }
      let visible = 0;
      grids.forEach(function (grid) {
        grid.querySelectorAll('.entry').forEach(function (item) {
          if (item.style.display !== 'none') visible += 1;
        });
      });
      results.innerHTML = '<p class="muted" style="margin:8px 0 0;font-size:12px;color:#69716d;">' + visible + ' result' + (visible === 1 ? '' : 's') + '</p>';
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', setupSearch);
  } else {
    setupSearch();
  }
})();
