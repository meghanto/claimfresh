/* Accessible coordinator shortcuts. This file changes only the browser view. */
(function () {
  'use strict';
  const storageKey = 'claimfresh-accessibility-v1';
  const root = document.documentElement;
  let query = '';
  let scheduled = false;

  function safeGet() {
    try { return JSON.parse(localStorage.getItem(storageKey) || '{}'); } catch (_) { return {}; }
  }
  function safeSet(value) {
    try { localStorage.setItem(storageKey, JSON.stringify(value)); } catch (_) {}
  }
  function applyPreferences(next) {
    root.classList.toggle('cf-text-large', !!next.text);
    root.classList.toggle('cf-spacing-wide', !!next.spacing);
    root.classList.toggle('cf-contrast-high', !!next.contrast);
    safeSet(next);
    document.querySelectorAll('#cf-accessibility [data-cf-pref]').forEach(button => {
      button.setAttribute('aria-pressed', String(!!next[button.dataset.cfPref]));
    });
  }
  function prefs() { return Object.assign({text:false, spacing:false, contrast:false}, safeGet()); }

  function queueSearch() {
    const list = document.getElementById('worklist');
    if (!list) return;
    const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const jobs = Array.from(list.querySelectorAll('.job'));
    let visible = 0;
    jobs.forEach(job => {
      const match = words.every(word => searchText(job).includes(word));
      job.classList.toggle('cf-hidden-job', !match);
      if (match) visible++;
    });
    list.querySelectorAll('h3').forEach(heading => {
      let item = heading.nextElementSibling, any = false;
      while (item && item.tagName !== 'H3') { if (item.matches('.job') && !item.classList.contains('cf-hidden-job')) any = true; item = item.nextElementSibling; }
      heading.hidden = !any;
    });
    let empty = list.querySelector('.cf-queue-empty');
    if (!visible && jobs.length) {
      if (!empty) { empty = document.createElement('p'); empty.className = 'cf-queue-empty'; list.append(empty); }
      if (!empty.textContent) empty.textContent = 'No offers match this search.';
    } else if (empty) empty.remove();
  }
  function searchText(job) {
    let text = job.textContent.toLowerCase();
    // The visible queue remains compact. Its search index includes the pallet,
    // item and rack details that a coordinator commonly has in hand.
    try {
      const id = job.dataset.id;
      const offer = [...S.proposed, ...S.offers].find(item => (item.id || item.partner_id) === id);
      if (!offer) return text;
      const pallets = new Map((S.pallets || []).map(pallet => [pallet.id, pallet]));
      offer.lines.forEach(line => {
        const pallet = pallets.get(line.pallet_id) || {};
        text += ' ' + [line.item, line.pallet_id, pallet.location, pallet.item].filter(Boolean).join(' ').toLowerCase();
      });
    } catch (_) { /* Queue search still works before application data is ready. */ }
    return text;
  }
  function queueTools() {
    const top = document.getElementById('worktop');
    const list = document.getElementById('worklist');
    if (!top || !list || top.querySelector('.cf-queue-tools')) return;
    const tools = document.createElement('div');
    tools.className = 'cf-queue-tools';
    tools.innerHTML = '<label for="cf-queue-search">Find an offer, food, pallet or town<input id="cf-queue-search" type="search" autocomplete="off" placeholder="Search today’s queue"></label><button type="button" class="btn small" data-cf-clear>Clear</button>';
    top.append(tools);
    const field = tools.querySelector('input');
    field.value = query;
    field.addEventListener('input', () => { query = field.value; queueSearch(); });
    tools.querySelector('[data-cf-clear]').addEventListener('click', () => { query = ''; field.value = ''; queueSearch(); field.focus(); });
    queueSearch();
  }
  function keyboardQueue(event) {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.target.closest('input, textarea, select, button:not(.job)')) return;
    if (!['ArrowDown', 'ArrowUp', 'Enter'].includes(event.key)) return;
    const list = document.getElementById('worklist');
    if (!list || !document.body.classList.contains('working') || document.querySelector('dialog:modal')) return;
    const jobs = Array.from(list.querySelectorAll('.job:not(.cf-hidden-job)'));
    if (!jobs.length) return;
    const current = jobs.findIndex(job => job.getAttribute('aria-pressed') === 'true');
    if (event.key === 'Enter') { jobs[Math.max(current, 0)].click(); return; }
    event.preventDefault();
    const index = Math.max(0, Math.min(jobs.length - 1, (current < 0 ? 0 : current) + (event.key === 'ArrowDown' ? 1 : -1)));
    jobs[index].click();
    const active = list.querySelector('.job[aria-pressed=true]');
    active?.focus({preventScroll:true}); active?.scrollIntoView({block:'nearest'});
  }
  function accessibilityPanel() {
    const dialog = document.getElementById('preferences');
    if (!dialog || dialog.querySelector('#cf-accessibility')) return;
    const panel = document.createElement('section');
    panel.id = 'cf-accessibility';
    panel.setAttribute('aria-label', 'Accessibility');
    panel.innerHTML = '<h3>Accessibility</h3><p class="small dim" style="margin:0">These display choices stay in this browser.</p><div class="cf-choice"><button class="btn small" type="button" data-cf-pref="text" aria-pressed="false">Larger text</button><button class="btn small" type="button" data-cf-pref="spacing" aria-pressed="false">More spacing</button><button class="btn small" type="button" data-cf-pref="contrast" aria-pressed="false">Higher contrast</button></div>';
    dialog.append(panel);
    panel.addEventListener('click', event => {
      const button = event.target.closest('[data-cf-pref]');
      if (!button) return;
      const next = prefs(); next[button.dataset.cfPref] = !next[button.dataset.cfPref]; applyPreferences(next);
    });
    applyPreferences(prefs());
  }
  function messageActions() {
    document.querySelectorAll('textarea.msg:not([data-draft])').forEach(textarea => {
      const container = textarea.parentElement;
      if (!container || container.querySelector('.cf-message-actions')) return;
      const actions = document.createElement('div'); actions.className = 'cf-message-actions';
      const update = () => {
        const text = textarea.value.trim();
        const subject = 'Same-day food offer from Montgomery County Food Bank';
        actions.innerHTML = '';
        [['Open email draft', 'mailto:?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(text)], ['Open text draft', 'sms:?&body=' + encodeURIComponent(text)]].forEach(([label, href]) => {
          const link = document.createElement('a'); link.className = 'btn small'; link.href = href; link.textContent = label; link.title = 'Opens your device’s draft. Add the recipient and send it yourself.'; actions.append(link);
        });
        const note = document.createElement('span'); note.className = 'small dim'; note.textContent = 'Adds no recipient and sends nothing.'; actions.append(note);
      };
      update(); textarea.addEventListener('input', update);
      container.append(actions);
    });
  }
  function decorate() { queueTools(); queueSearch(); accessibilityPanel(); messageActions(); }
  function schedule() { if (!scheduled) { scheduled = true; requestAnimationFrame(() => { scheduled = false; decorate(); }); } }
  window.ClaimFreshConvenience = {refresh: schedule, applyPreferences};
  document.addEventListener('keydown', keyboardQueue);
  new MutationObserver(schedule).observe(document.body, {childList:true, subtree:true});
  document.addEventListener('DOMContentLoaded', () => { applyPreferences(prefs()); decorate(); });
  if (document.readyState !== 'loading') { applyPreferences(prefs()); decorate(); }
}());
