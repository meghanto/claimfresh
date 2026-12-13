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

  function queueSearch() { window.cfSearchFilter?.(query); }
  function queueTools() {
    const top = document.getElementById('worktop');
    const list = document.getElementById('worklist');
    if (!top || !list || top.querySelector('.cf-queue-tools')) return;
    const tools = document.createElement('div');
    tools.className = 'cf-queue-tools';
    tools.innerHTML = '<label for="cf-queue-search">Search today’s desk<input id="cf-queue-search" type="search" autocomplete="off" placeholder="Order, food, rack or partner"></label><button type="button" class="btn small" data-cf-clear>Clear</button>';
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
      if (!S?.live && container?.classList.contains('send-draft')) return;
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
      textarea.after(actions);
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
