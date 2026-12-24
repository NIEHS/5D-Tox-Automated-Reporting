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
  // the three dots come up one after another; a screen reader is given the plain words instead
  box.innerHTML = '<span class="loading-ring" aria-hidden="true"></span>'
    + '<span class="loading-says" aria-label="Loading the data">Loading the data'
    + '<span class="loading-dots" aria-hidden="true"><i>.</i><i>.</i><i>.</i></span></span>';
  // Its looks travel with it. They were in common.css, and a browser holding an older copy of
  // that file showed the words bare, always, against the left edge of the page.
  const looks = document.createElement('style');
  looks.textContent = `
.loading { position: fixed; left: 50%; top: 38%; transform: translate(-50%, -50%); z-index: 1000; display: none; align-items: center;
  gap: 12px; padding: 14px 22px; background: #fff; border: 1px solid #cbd2d9; border-radius: 8px;
  box-shadow: 0 2px 10px rgba(16, 24, 40, .14); font: 15px system-ui, sans-serif; color: #323f4b; white-space: nowrap; }
.loading.on { display: flex; }
.loading-ring { width: 24px; height: 24px; border-radius: 50%; border: 3px solid #d9e2ec; border-top-color: #0b6e99; animation: loading-turn .8s linear infinite; }
.loading-dots i { font-style: normal; opacity: .15; animation: loading-dot 1.2s infinite; }
.loading-dots i:nth-child(2) { animation-delay: .2s; }
.loading-dots i:nth-child(3) { animation-delay: .4s; }
@keyframes loading-turn { to { transform: rotate(360deg); } }
@keyframes loading-dot { 0%, 60%, 100% { opacity: .15; } 30% { opacity: 1; } }
@media (prefers-reduced-motion: reduce) { .loading-ring { animation-duration: 2.4s; } .loading-dots i { animation: none; opacity: 1; } }`;
  document.head.append(looks);
  const attach = () => document.body ? document.body.append(box) : document.addEventListener('DOMContentLoaded', () => document.body.append(box));
  attach();

  let waiting = document.readyState === 'complete' ? 0 : 1;   // the page itself counts as one
  let timer = null, leaving = false;
  const show = () => { box.classList.add('on'); };
  // The spinner stays until the page has drawn what arrived, not only until it arrived. Reading a
  // large answer and drawing it hold the page's one thread, so "nothing is waiting" is checked
  // again after the browser has had the chance to paint twice and to run what was queued: by then
  // the drawing that followed the answer is done, or another request has started.
  const leave = () => {
    if (leaving) return;
    leaving = true;
    requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(() => {
      leaving = false;
      if (waiting > 0) return;
      clearTimeout(timer); timer = null; box.classList.remove('on');
    }, 60)));
  };
  const settle = () => {
    if (waiting > 0) { if (!timer && !box.classList.contains('on')) timer = setTimeout(() => { timer = null; if (waiting > 0) show(); }, 200); return; }
    leave();
  };
  if (waiting) { show(); window.addEventListener('load', () => { waiting -= 1; settle(); }); }
  const counted = (promise) => {
    waiting += 1; settle();
    const done = () => { waiting -= 1; settle(); };
    return promise.then((r) => { done(); return r; }, (e) => { done(); throw e; });
  };

  // a request, and then the reading of its answer: a large answer takes as long to read as to arrive
  const plain = window.fetch.bind(window);
  window.fetch = (...args) => counted(plain(...args));
  for (const how of ['json', 'text']) {
    const read = Response.prototype[how];
    Response.prototype[how] = function reading(...args) { return counted(read.apply(this, args)); };
  }
  // for a page that knows it is about to draw something slow without asking for anything
  window.loadingWhile = (work) => counted(Promise.resolve().then(work));
})();
