/* A tour of the pages: stops that point at a part of a page and say what it is for.
 *
 * The stops are in tour_stops.js, page set by page set. This file shows them: it goes to the
 * stop's view, waits for what it points at, rings it, and puts the words beside it. The tour
 * crosses from one page set to the next, which is a new page, so where it stands is kept in the
 * browser for the length of the visit and picked up when the next page has loaded.
 *
 * A tour changes nothing: it does not choose rows, set filters or touch what is remembered.
 */
'use strict';
(() => {
  const STANDS = 'tggates.tour.at';
  const pages = window.TOUR_PAGES || [];
  const here = pages.findIndex((p) => location.pathname.endsWith(`/${p.path}`));
  let at = -1, ring, card, token = 0;

  const looks = document.createElement('style');
  looks.textContent = `
main, main * { scroll-margin-top: 100px; }   /* what the tour scrolls to is not left under the header, which stays in place */
.tour-button { margin-left: 14px; padding: 4px 12px; border: 1px solid #0b6e99; border-radius: 6px; background: #fff; color: #0b6e99; font: inherit; font-size: 13px; cursor: pointer; }
.tour-button:hover { background: #e6f0f5; }
.tour-ring { position: absolute; z-index: 900; border: 2px solid #0b6e99; border-radius: 8px; box-shadow: 0 0 0 9999px rgba(16, 24, 40, .45); pointer-events: none; transition: all .18s ease; }
.tour-card { position: absolute; z-index: 901; width: min(520px, calc(100vw - 32px)); padding: 16px 18px 12px; background: #fff; border-radius: 10px;
  box-shadow: 0 8px 30px rgba(16, 24, 40, .3); font: 14px/1.5 system-ui, sans-serif; color: #1f2933; }
.tour-card.middle { position: fixed; left: 50%; top: 30%; transform: translate(-50%, -30%); }
.tour-card h4 { margin: 0 0 6px; font-size: 16px; }
.tour-card p { margin: 0 0 10px; }
.tour-foot { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 4px; }
.tour-foot span { flex: 1 0 100%; color: #7b8794; font-size: 12px; }
.tour-foot .end { margin-right: auto; }
.tour-foot button { padding: 5px 12px; border: 1px solid #cbd2d9; border-radius: 6px; background: #fff; font: inherit; font-size: 13px; cursor: pointer; }
.tour-foot button.next { background: #0b6e99; border-color: #0b6e99; color: #fff; }
.tour-foot button:disabled { opacity: .4; cursor: default; }`;
  document.head.append(looks);

  const total = pages.reduce((n, p) => n + p.stops.length, 0);
  const before = (page) => pages.slice(0, page).reduce((n, p) => n + p.stops.length, 0);
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  async function find(selector) {
    for (let tries = 0; tries < 80; tries += 1) {          // up to twenty seconds: the data of a page can be slow
      const found = [...document.querySelectorAll(selector)].find((e) => e.offsetParent !== null);
      if (found) return found;
      await wait(250);
    }
    return null;
  }

  function end() {
    token += 1; at = -1;
    try { sessionStorage.removeItem(STANDS); } catch (e) { /* nothing was kept */ }
    if (ring) ring.remove(); if (card) card.remove(); ring = card = null;
    document.removeEventListener('keydown', keys);
  }
  function leave(page, stop) {
    try { sessionStorage.setItem(STANDS, JSON.stringify({ page, stop })); } catch (e) { /* the next page starts its own tour */ }
    location.href = `../${pages[page].path}`;
  }
  function move(by) {
    const next = at + by;
    if (next < 0) { if (here > 0) leave(here - 1, pages[here - 1].stops.length - 1); return; }
    if (next >= pages[here].stops.length) { if (here < pages.length - 1) leave(here + 1, 0); else end(); return; }
    show(next);
  }
  const keys = (ev) => {
    if (ev.key === 'Escape') end();
    else if (ev.key === 'ArrowRight') move(1);
    else if (ev.key === 'ArrowLeft') move(-1);
  };

  async function show(stop) {
    const mine = token += 1;
    at = stop;
    const s = pages[here].stops[stop];
    // a view that has written its own choices after its name (#endpoint?key=...) is still that view
    if (s.view && location.hash !== s.view && !location.hash.startsWith(`${s.view}?`)) location.hash = s.view;
    if (!card) {
      ring = document.createElement('div'); ring.className = 'tour-ring';
      card = document.createElement('div'); card.className = 'tour-card'; card.setAttribute('role', 'dialog'); card.setAttribute('aria-live', 'polite');
      document.body.append(ring, card);
      document.addEventListener('keydown', keys);
    }
    const number = before(here) + stop + 1;
    card.innerHTML = `<h4></h4><p></p><div class="tour-foot"><span>${number} of ${total} \u00b7 ${pages[here].name}</span>`
      + '<button class="first" title="Back to the first stop of the tour">\u21e4 Beginning</button><button class="end">End the tour</button>'
      + '<button class="back">Back</button><button class="next"></button></div>';
    card.querySelector('h4').textContent = s.title;
    card.querySelector('p').textContent = s.says;
    card.querySelector('.next').textContent = number === total ? 'Finish' : (stop === pages[here].stops.length - 1 ? `On to ${pages[here + 1].name}` : 'Next');
    card.querySelector('.back').disabled = number === 1;
    card.querySelector('.end').onclick = end;
    card.querySelector('.first').disabled = number === 1;
    card.querySelector('.first').onclick = () => { if (here === 0) show(0); else leave(0, 0); };
    card.querySelector('.back').onclick = () => move(-1);
    card.querySelector('.next').onclick = () => move(1);

    const target = s.at ? await find(s.at) : null;
    if (mine !== token) return;                             // the tour moved on while this stop was waiting
    if (!target) {                                          // nothing to point at: the words stand in the middle
      ring.style.display = 'none'; card.classList.add('middle'); card.style.left = card.style.top = '';
      card.querySelector('.next').focus();
      return;
    }
    // Placed, and placed again once the page has settled: a page still drawing its charts grows
    // under the ring, and a card put beside a part that has since moved points at nothing.
    for (const after of [60, 700, 1500]) {
      target.scrollIntoView({ block: s.block || 'center', behavior: 'instant' });
      await wait(after);
      if (mine !== token || !target.isConnected) return;
      place(target);
    }
  }

  function place(target) {
    const box = target.getBoundingClientRect(), pad = 6;
    const tall = Math.min(box.height, window.innerHeight * 0.5);       // a long part is ringed at its top
    ring.style.display = '';
    Object.assign(ring.style, { left: `${box.left + scrollX - pad}px`, top: `${box.top + scrollY - pad}px`,
      width: `${box.width + 2 * pad}px`, height: `${tall + 2 * pad}px` });
    card.classList.remove('middle');
    const room = card.offsetHeight + 24;
    const below = box.top + tall + room < window.innerHeight || box.top < room;
    const left = Math.max(16, Math.min(box.left + scrollX, scrollX + window.innerWidth - card.offsetWidth - 16));
    Object.assign(card.style, { left: `${left}px`, top: `${below ? box.top + scrollY + tall + pad + 12 : box.top + scrollY - pad - 12 - card.offsetHeight}px` });
    card.scrollIntoView({ block: 'nearest', behavior: 'instant' });
    if (!card.contains(document.activeElement)) card.querySelector('.next').focus({ preventScroll: true });
  }

  window.startTour = (stop = 0) => { if (here >= 0) show(stop); else { try { sessionStorage.setItem(STANDS, JSON.stringify({ page: 0, stop: 0 })); } catch (e) { /* */ } location.href = pages[0].path; } };

  const ready = () => {
    const header = document.querySelector('header.top');
    if (header && here >= 0) {
      const button = document.createElement('button');
      button.className = 'tour-button'; button.textContent = 'Tour'; button.title = `A tour of these pages, ${pages[here].stops.length} stops; it changes nothing`;
      button.onclick = () => window.startTour(0);
      header.append(button);
    }
    let stands = null;
    try { stands = JSON.parse(sessionStorage.getItem(STANDS)); } catch (e) { /* no tour under way */ }
    if (stands && stands.page === here) { try { sessionStorage.removeItem(STANDS); } catch (e) { /* */ } show(stands.stop); }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready); else ready();
})();
