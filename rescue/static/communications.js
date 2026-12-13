/* Unsent bilingual partner drafts and order-comment review for ClaimFresh. */
(function () {
  'use strict';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const state = () => typeof S === 'undefined' ? {} : S;
  const byId = id => (state().drafts || []).find(d => d.partner_id === id);
  const copy = async text => {
    try { await navigator.clipboard.writeText(text); return true; } catch (_) { return false; }
  };
  const launch = async (kind, subject, text, status) => {
    const url = kind === 'email'
      ? 'mailto:?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(text)
      : 'sms:?&body=' + encodeURIComponent(text);
    if (url.length > 1800) {
      const ok = await copy(text);
      status.textContent = ok ? 'This draft is too long for a reliable link. It was copied for you to paste.' : 'This draft is too long for a reliable link. Copy it and paste it into your message app.';
      return;
    }
    const a = document.createElement('a');
    a.href = url; a.hidden = true; document.body.append(a); a.click(); a.remove();
    status.textContent = 'A draft opened in your device. Add the recipient and send it yourself.';
  };
  function dialog(title, html) {
    const node = document.createElement('dialog');
    node.className = 'cf-comms';
    node.style.cssText = 'width:min(720px,94vw);max-height:90vh;border:2px solid var(--ink);border-radius:14px;color:var(--ink)';
    node.innerHTML = `<form method="dialog" class="row"><h2>${esc(title)}</h2><span class="grow"></span><button class="btn small">Close</button></form>${html}`;
    node.addEventListener('close', () => node.remove(), {once:true});
    document.body.append(node); node.showModal(); return node;
  }
  function addReview(target, kind, key, onResult) {
    if (!state().claude?.on) return;
    const version = state().version;
    const button = document.createElement('button'), note = document.createElement('p');
    button.className = 'btn small';
    button.textContent = kind === 'draft' ? 'Translate with Claude' : 'Summarize with Claude';
    note.className = 'small'; note.role = 'status';
    note.textContent = 'Sends this ' + kind + ' to Anthropic for review.';
    target.append(button, note);
    button.onclick = async () => {
      button.disabled = true; note.textContent = 'Waiting for Claude…';
      try {
        const result = await api('/api/language', {kind, key, version});
        if (result.error) { note.textContent = result.error; return; }
        note.textContent = 'Claude · Check against the original before use.';
        onResult(result.text);
      } catch { note.textContent = 'Connection lost. The original is unchanged.'; }
      finally { button.disabled = false; }
    };
  }
  function showDraft(id) {
    const draft = byId(id);
    if (!draft) return;
    const alert = draft.call_first ? '<p class="note warn">Call first is on file. Confirm today’s capacity before sending.</p>'
      : draft.unknown ? '<p class="note">Same-day capacity is unknown. Confirm today’s capacity before sending.</p>' : '';
    const node = dialog(`Draft for ${draft.partner_id}`, `${alert}
      <p class="small dim">This is a staff draft. It has no recipient and sends nothing. Review quantity, timing and space before sending.</p>
      <div class="row"><button class="btn small primary" data-language="english">English</button><button class="btn small" data-language="spanish">Español</button></div>
      <textarea class="msg" data-draft aria-label="Draft message">${esc(draft.english)}</textarea>
      <div class="row"><button class="btn small" data-send="email">Open email draft</button><button class="btn small" data-send="sms">Open text draft</button><button class="btn small" data-send="copy">Copy</button><span class="small dim" data-status></span></div>`);
    const textarea = node.querySelector('[data-draft]'), status = node.querySelector('[data-status]');
    const languages = node.querySelector('[data-language]').parentElement;
    const versions = {...draft};
    addReview(languages, 'draft', id, text => {
      versions.translation = text;
      let tab = languages.querySelector('[data-language=translation]');
      if (!tab) {
        tab = document.createElement('button'); tab.className = 'btn small';
        tab.dataset.language = 'translation'; tab.textContent = 'Español · Claude'; languages.append(tab);
      }
      tab.click();
    });
    node.addEventListener('click', async event => {
      const language = event.target.dataset.language;
      if (language) {
        textarea.value = versions[language];
        node.querySelectorAll('[data-language]').forEach(b => b.classList.toggle('primary', b.dataset.language === language));
      }
      const action = event.target.dataset.send;
      if (action === 'copy') status.textContent = await copy(textarea.value) ? 'Copied. Paste into your message app and add the recipient.' : 'Copy this draft and paste it into your message app.';
      if (action === 'email' || action === 'sms') launch(action, draft.subject, textarea.value, status);
    });
  }
  function showAll() {
    const drafts = state().drafts || [];
    const node = dialog('Partner drafts', `<p class="small dim">Review a bilingual draft, then choose a recipient in your own app. ClaimFresh sends nothing.</p>
      ${drafts.length ? `<div class="cf-comms-list">${drafts.map(d => `<article><div><b>${esc(d.partner_id)}</b> <span class="small dim">${esc(d.partner_label)}</span><br><span class="small">Reply by ${esc(d.answer_by)} · ${esc(d.trip)}</span>${d.call_first ? '<br><span class="chip warn">Call first</span>' : d.unknown ? '<br><span class="chip blue">Capacity unknown</span>' : ''}</div><button class="btn small" data-draft-id="${esc(d.partner_id)}">Review draft</button></article>`).join('')}</div>` : '<p>No current proposals have drafts.</p>'}`);
    node.addEventListener('click', event => { if (event.target.dataset.draftId) showDraft(event.target.dataset.draftId); });
  }
  function showComments() {
    const rows = state().order_comments || [];
    const node = dialog('Order comments to review', `<p class="small dim">Comments never create an offer. Keep partner quantities in their original units and review the order before acting.</p>
      ${rows.length ? `<div class="cf-comms-list">${rows.map(r => `<article><div><b>${esc(r.order_no)}</b> · ${esc(r.partner_id)}<br><span class="small">${esc(r.requested_date)} · ${esc(r.language)}</span><p>${esc(r.comment)}</p>${r.flags.map(f => `<p class="small note">${esc(f)}</p>`).join('')}${r.line_results?.length ? `<p class="small"><b>Order-line results</b> ${esc(r.line_results.join(', '))}</p>` : ''}</div></article>`).join('')}</div>` : '<p>No order comments fall inside the planning window.</p>'}`);
    const articles = [...node.querySelectorAll('article')];
    if (articles.length) {
      const label = document.createElement('label');
      label.innerHTML = '<input type="checkbox" checked> Show requests with possible inventory matches only';
      const filter = label.querySelector('input');
      filter.checked = rows.some(r => r.matches.length);
      const update = () => articles.forEach((a,i) => { a.style.display = filter.checked && !rows[i].matches.length ? 'none' : ''; });
      filter.onchange = update; articles[0].parentElement.before(label); update();
    }
    node.querySelectorAll('article > div').forEach((div, i) => {
      for (const match of rows[i].matches) {
        const p = document.createElement('p'); p.className = 'small'; p.textContent = match; div.append(p);
      }
      const output = document.createElement('p');
      addReview(div, 'comment', rows[i].order_no, text => { output.textContent = text; div.append(output); });
    });
  }
  function install() {
    const preferences = document.getElementById('preferences');
    if (!preferences || preferences.querySelector('[data-comms-open]')) return;
    const row = document.createElement('div'); row.className = 'row';
    row.innerHTML = '<button class="btn small" data-comms-open>Partner drafts</button><button class="btn small" data-comments-open>Order comments</button>';
    row.addEventListener('click', event => { if (event.target.dataset.commsOpen !== undefined) showAll(); if (event.target.dataset.commentsOpen !== undefined) showComments(); });
    preferences.append(row);
  }
  window.ClaimFreshCommunications = {showDraft, showAll, showComments, install};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install);
  else install();
}());
