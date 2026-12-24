/* A spinner while data is on its way, for every page set (included before each page's own script).
 *
 * It watches the requests themselves: window.fetch is wrapped, so no page has to say when it is
 * loading, and a page added later gets the spinner by including this file. It also shows from the
 * first moment until the page has loaded, since the charting library alone is several megabytes.
 * A request that answers within a fifth of a second shows nothing, so quick ones do not flicker.
 */
'use strict';
(() => {
  const box = document.createElement('div');
  box.className = 'loading';
  box.setAttribute('role', 'status');
  box.setAttribute('aria-live', 'polite');
  box.innerHTML = '<span class="loading-ring" aria-hidden="true"></span><span class="loading-says">Loading the data\u2026</span>';
  const attach = () => document.body ? document.body.append(box) : document.addEventListener('DOMContentLoaded', () => document.body.append(box));
  attach();

  let waiting = document.readyState === 'complete' ? 0 : 1;   // the page itself counts as one
  let timer = null;
  const show = () => { box.classList.add('on'); };
  const settle = () => {
    if (waiting > 0) { if (!timer && !box.classList.contains('on')) timer = setTimeout(() => { timer = null; if (waiting > 0) show(); }, 200); return; }
    clearTimeout(timer); timer = null; box.classList.remove('on');
  };
  if (waiting) { show(); window.addEventListener('load', () => { waiting -= 1; settle(); }); }

  const plain = window.fetch.bind(window);
  window.fetch = (...args) => {
    waiting += 1; settle();
    const done = () => { waiting -= 1; settle(); };
    return plain(...args).then((r) => { done(); return r; }, (e) => { done(); throw e; });
  };
})();
