/* Dense operational views that sit on top of ClaimFresh's existing data model. */
(function () {
  'use strict';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const number = value => Number(value || 0).toLocaleString('en-US');
  const total = rows => rows.reduce((sum, row) => sum + Number(row.cases || row.free || row.promised || 0), 0);
  const find = id => (S?.pallets || []).find(pallet => pallet.id === id) || (S?.past || []).find(pallet => pallet.id === id);

  function dialog(title, content, className = 'cf-desk-dialog') {
    const node = document.createElement('dialog');
    node.className = className;
    node.innerHTML = `<header class="cf-dialog-head"><h2>${esc(title)}</h2><button type="button" class="btn small" data-close>Close</button></header><section class="cf-dialog-body">${content}</section>`;
    node.addEventListener('click', event => { if (event.target.closest('[data-close]')) node.close(); });
    node.addEventListener('keydown', event => {
      if (event.key === 'Escape') { event.preventDefault(); node.close(); }
    });
    node.addEventListener('close', () => node.remove(), {once:true});
    document.body.append(node);
    node.showModal();
    return node;
  }

  function rowsFor(kind) {
    const pallets = [...(S?.pallets || []), ...(S?.past || [])];
    if (kind === 'available') return (S?.pallets || []).map(p => ({pallet:p, cases:p.free, detail:'Free in the export'}));
    if (kind === 'unplaced') return (S?.pallets || []).filter(p => p.unplaced).map(p => ({pallet:p, cases:p.unplaced.cases, detail:p.unplaced.reason || 'No current match'}));
    if (kind === 'checks') return (S?.checks || []).map(p => ({pallet:p, cases:p.promised || p.free, detail:p.date_assessment?.text || p.basis || 'Review'}));
    const wanted = kind === 'proposed' ? ['proposed'] : kind === 'offered' ? ['offered'] : ['accepted','confirmed'];
    const rows = [];
    pallets.forEach(pallet => (pallet.going || []).filter(line => wanted.includes(line.state)).forEach(line => {
      rows.push({pallet, cases:line.cases, detail:`${line.partner_id} · ${line.state}`});
    }));
    return rows;
  }

  function filterRows(node, query) {
    const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
    node.querySelectorAll('[data-drill-row]').forEach(row => {
      row.hidden = !terms.every(term => row.textContent.toLowerCase().includes(term));
    });
    const visible = [...node.querySelectorAll('[data-drill-row]')].filter(row => !row.hidden).length;
    node.querySelector('[data-results-count]').textContent = visible ? `${visible} matching record${visible === 1 ? '' : 's'}` : 'No records match this search.';
  }

  function drilldown(kind) {
    const rows = rowsFor(kind);
    const label = {available:'Available cases', proposed:'Proposed cases', offered:'Offers awaiting reply', accepted:'Accepted cases', unplaced:'Cases without a home', checks:'Loading checks'}[kind];
    const table = rows.map(({pallet, cases, detail}) => `<tr data-drill-row>
      <td><b>${esc(pallet.id)}</b><div class="small dim">${esc(pallet.location || 'Location missing')}</div></td>
      <td><b>${esc(pallet.item)}</b><div class="small dim">${esc(pallet.storage || '')}</div></td>
      <td class="n"><b>${number(cases)}</b></td><td>${esc(detail)}</td>
      <td>${kind === 'unplaced' ? `<button type="button" class="btn small" data-backups="${esc(pallet.id)}">Options</button>` : ''}</td>
    </tr>`).join('');
    const node = dialog(label, `<div class="cf-drill-tools noprint"><button type="button" class="btn small" data-back>Back to summary</button><label>Search records<input type="search" autocomplete="off" placeholder="Food, pallet, rack or partner"></label><button type="button" class="btn small" data-reset-search>Clear</button></div>
      <p class="small dim" data-results-count>${rows.length} record${rows.length === 1 ? '' : 's'} · ${number(total(rows))} cases</p>
      <div class="box cf-drill-table"><table><thead><tr><th>Pallet · rack</th><th>Food</th><th>Cases</th><th>Current detail</th><th></th></tr></thead><tbody>${table || '<tr><td colspan="5">No records in this group.</td></tr>'}</tbody></table></div>`);
    const input = node.querySelector('input');
    input?.addEventListener('input', () => filterRows(node, input.value));
    node.addEventListener('click', event => {
      if (event.target.closest('[data-back]')) { node.close(); setTimeout(summary, 0); }
      const button = event.target.closest('[data-backups]');
      if (button) backups(button.dataset.backups);
      if (event.target.closest('[data-reset-search]') && input) { input.value=''; filterRows(node, ''); input.focus(); }
    });
    input?.focus();
  }

  function backups(id) {
    const pallet = find(id);
    if (!pallet) return;
    const items = Array.isArray(pallet.backups) ? pallet.backups : [];
    const candidates = items.map(item => `<li><b>${esc(item.partner_id)}</b><br><span class="small">${esc(item.trip)} · Distribution ${esc(item.distribution)}</span></li>`).join('');
    dialog(`${id} · options`, `<p><b>${esc(pallet.item)}</b> · ${number(pallet.unplaced?.cases || pallet.free)} cases</p>
      <p class="small dim">${esc(pallet.unplaced?.reason || 'Review options with Programs and the warehouse.')}</p>
      ${candidates ? `<h3>Possible follow-up partners</h3><ul class="cf-backups">${candidates}</ul>` : '<p class="note">No current backup was calculated. Ask Programs about a mobile market, another food bank or a new partner offer.</p>'}
      <p class="small dim">These are suggestions. Staff confirm actual capacity, food condition and placement before acting.</p>`);
  }

  function metric(kind, label, cases, explanation) {
    return `<button type="button" class="cf-summary-card" data-summary-kind="${kind}"><span>${esc(label)}</span><b>${number(cases)} cases</b><small>${esc(explanation)}</small><em>Open records</em></button>`;
  }

  function summary() {
    const counts = S?.numbers?.cases_by || {};
    const unplaced = rowsFor('unplaced');
    const checks = rowsFor('checks');
    const content = `<p class="dim">A compact view of the morning. Every number opens the underlying pallet and partner records.</p>
      <section class="cf-summary-grid">
        ${metric('available','Available',S?.numbers?.cases || 0,'Free cases inside the planning window')}
        ${metric('proposed','Proposed',counts.proposed,'Awaiting staff review')}
        ${metric('offered','Offered',counts.offered,'Waiting for a partner reply')}
        ${metric('accepted','Accepted',counts.accepted,'Includes confirmed placements')}
        ${metric('unplaced','No home yet',total(unplaced),'Needs staff follow-up')}
        ${metric('checks','Loading checks',total(checks),'Open-order and label checks')}
      </section>
      <section class="cf-summary-note"><h3>Staff still decide</h3><p>Food condition, label interpretation, partner capacity, transport space and final placement stay with staff. ClaimFresh keeps a working list and handoff sheet.</p></section>
      <div class="row"><button type="button" class="btn small" data-calendar>Three-day review · ${S.calendar_review.filter(r=>r.gap).length} pallets need an earlier distribution</button>
      <button type="button" class="btn small" data-markets>Mobile markets · ${S.markets.length}</button>
      <button type="button" class="btn small" data-reset-display>Reset display choices</button></div>`;
    const node = dialog('Morning summary', content, 'cf-desk-dialog cf-summary-dialog');
    node.addEventListener('click', event => {
      const card = event.target.closest('[data-summary-kind]');
      if (card) { node.close(); setTimeout(() => drilldown(card.dataset.summaryKind), 0); }
      if (event.target.closest('[data-reset-display]')) {
        try { localStorage.removeItem('claimfresh-accessibility-v1'); } catch (_) {}
        window.ClaimFreshConvenience?.applyPreferences({text:false, spacing:false, contrast:false});
      }
      if(event.target.closest('[data-calendar]')) calendarReview();
      if(event.target.closest('[data-markets]')) dialog('Mobile markets', `
        <p>Ask Programs about spare capacity. Planned pallets are already on the calendar.</p>
        ${S.markets.length ? S.markets.map(m => `<p><b>${esc(m.partner)} · ${esc(m.day)}</b><br>Drop time ${esc(m.drop || 'unknown')} · Planned pallets ${esc(m.planned || 'unknown')}</p>`).join('') : '<p>No upcoming mobile markets in this window.</p>'}`);
    });
  }

  function calendarReview() {
    const rows=S.calendar_review;
    const dlg=dialog('Three-day date review',`
      <p>Morning Move’s product mappings applied to the export. Last distribution means the last day on the network calendar, before checking partner capacity. ClaimFresh’s active cutoffs still govern offers.</p>
      ${S.comparison.error ? `<p class="note">${esc(S.comparison.error)}</p>` : `<div class="row">
        <button class="btn small" data-compare="offers">Suggestions · ${S.comparison.offers.length}</button>
        <button class="btn small" data-compare="requests">Order requests · ${S.comparison.requests.length}</button>
        <button class="btn small" data-compare="checks">Date checks · ${S.comparison.checks.length}</button></div>`}
      <div class="row"><label>Find food or pallet <input type="search"></label><label><input type="checkbox"> Only earlier last distributions</label></div>
      <p role="status"></p><div class="box cf-drill-table"><table><thead><tr><th>Food · rack</th><th>Free in export</th><th>Active cutoff</th><th>Reference date</th><th>Last distribution</th></tr></thead>
      <tbody>${rows.map(r=>`<tr><td><b>${esc(r.item)}</b><br>${esc(r.id)} · ${esc(r.location)}
        <details><summary>${esc(r.basis)}</summary>${esc(r.rule.confidence)} · ${esc(r.rule.summary)}</details></td>
        <td>${number(r.cases)}</td><td>${esc(r.active||'Check date')}</td><td>${esc(r.reference)}</td>
        <td><span class="chip ${r.gap?'warn':''}">${esc(r.last||'None')}</span></td></tr>`).join('')}</tbody></table></div>`);
    const filter=()=>{
      const term=dlg.querySelector('[type=search]').value.trim().toLowerCase();
      const only=dlg.querySelector('[type=checkbox]').checked;
      let count=0,cases=0;
      dlg.querySelectorAll('tbody tr').forEach((tr,i)=>{
        tr.hidden=(only&&!rows[i].gap)||!tr.textContent.toLowerCase().includes(term);
        if(!tr.hidden){count++;cases+=rows[i].cases}
      });
      dlg.querySelector('[role=status]').textContent=number(count)+' pallets · '+number(cases)+' cases';
    };
    dlg.oninput=filter;filter();
    dlg.querySelectorAll('[data-compare]').forEach(button => button.onclick = () => {
      const kind = button.dataset.compare;
      const columns = {offers:['Partner','Pallet','Food','Cases','Handoff','Distribution','Reason'],
        requests:['Order','Partner','Comment','Possible pallets and racks'],
        checks:['Pallet','Food','Rack','Committed','Date rule']}[kind];
      const records = S.comparison[kind];
      const panel = dialog('Morning Move · ' + button.textContent,`
        <p class="note warn">Export comparison only. Local holds, replies and changes are excluded.
        Review availability, cutoffs and transport in Today before contacting a partner.</p>
        <label>Search <input type="search" placeholder="Partner, pallet or food"></label>
        <div class="box cf-drill-table"><table><thead><tr>${columns.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead>
        <tbody>${records.map(row=>`<tr>${row.map(cell=>`<td>${esc(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
      panel.querySelector('input').oninput = e => panel.querySelectorAll('tbody tr').forEach(row => {
        row.hidden = !row.textContent.toLowerCase().includes(e.target.value.trim().toLowerCase());
      });
    });
  }

  function addTodayButton() {
    const top = document.getElementById('worktop');
    if (!top || top.querySelector('[data-morning-summary]')) return;
    const button = document.createElement('button');
    button.type = 'button'; button.className = 'btn small quiet'; button.dataset.morningSummary = '';
    button.textContent = 'Morning summary';
    button.addEventListener('click', summary);
    top.append(button);
    const flow = document.getElementById('flow-info');
    if (flow && !flow.querySelector('[data-all-offers]')) {
      const all = document.createElement('button');
      all.type='button'; all.className='btn small cf-all-offers'; all.dataset.allOffers='';
      all.textContent='All offers';
      all.addEventListener('click', () => document.getElementById('worklist')?.scrollIntoView({behavior:'smooth', block:'start'}));
      flow.prepend(all);
    }
  }

  function addOpsSearch() {
    document.querySelectorAll('.ops').forEach(view => {
      if (view.querySelector('.cf-ops-search')) return;
      const target = view.querySelector('tbody') || view.querySelector('.ops-call')?.parentElement;
      if (!target) return;
      const bar = document.createElement('label'); bar.className='cf-ops-search noprint';
      bar.innerHTML='Find a pallet, rack, food or partner<input type="search" autocomplete="off" placeholder="Filter this sheet">';
      const input=bar.querySelector('input');
      input.addEventListener('input', () => {
        const words=input.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
        const records=target.matches('tbody') ? [...target.querySelectorAll('tr')] : [...view.querySelectorAll('.ops-call')];
        records.forEach(record => { record.hidden=!words.every(word=>record.textContent.toLowerCase().includes(word)); });
      });
      view.querySelector('.ops-title')?.append(bar);
    });
  }

  function mount() {
    addTodayButton();
    addOpsSearch();
  }
  window.ClaimFreshDeskTools = {mount, summary, drilldown, backups};
  new MutationObserver(mount).observe(document.body, {childList:true, subtree:true});
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount);
  else mount();
}());
