/* Current-day record finder layered onto the existing Today queue. */
(function () {
  'use strict';
  const value = input => String(input ?? '').toLowerCase();
  const escape = input => String(input ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const state = () => typeof S === 'undefined' || !S ? {} : S;
  const fields = ['food','order','pallet','partner','rack','status','storage','town'];
  let active = -1;
  let installed = false;

  function terms(text) {
    const result = [];
    String(text || '').replace(/([\w-]+):(?:"([^"]*)"|(\S+))|"([^"]+)"|(\S+)/g, (_all, field, quotedValue, valueText, quoted, word) => {
      result.push({field: field ? field.toLowerCase() : '', value: value(quotedValue || valueText || quoted || word)});
      return _all;
    });
    return result.filter(term => term.value);
  }
  function offerForJob(id) {
    return [...(state().proposed || []), ...(state().offers || [])].find(offer => (offer.id || offer.partner_id) === id);
  }
  function searchFields(offer) {
    const partner = state().partners?.[offer.partner_id] || {};
    const town = offer.town || state().partner_towns?.[offer.partner_id] || partner.town;
    const pallets = new Map((state().pallets || []).map(pallet => [pallet.id, pallet]));
    const lines = offer.lines || [];
    return {
      partner: [offer.partner_id, offer.label, town],
      town: [town],
      status: [offer.status || 'proposed', offer.past_cutoff ? 'past cutoff' : ''],
      pallet: lines.map(line => line.pallet_id),
      rack: lines.map(line => pallets.get(line.pallet_id)?.location),
      storage: lines.map(line => line.storage || pallets.get(line.pallet_id)?.storage),
      food: lines.flatMap(line => [line.item, pallets.get(line.pallet_id)?.item]),
      order: [offer.order?.order_no, offer.trip?.order?.order_no],
      all: [offer.partner_id, offer.label, town, offer.status, offer.order?.order_no, offer.trip?.order?.order_no, ...lines.flatMap(line => [line.pallet_id, line.item, line.storage, pallets.get(line.pallet_id)?.location, pallets.get(line.pallet_id)?.item])]
    };
  }
  function matches(fields, query) {
    return query.every(term => {
      const names = term.field === 'id' ? ['pallet', 'partner', 'order'] : term.field ? [term.field] : ['all'];
      return names.some(name => (fields[name] || []).some(item => value(item).includes(term.value)));
    });
  }
  function currentRecords(query) {
    const records = [];
    const holds = (state().holds || []).map(hold => ({kind:'hold',id:hold.id,label:hold.title || `Review ${hold.order_no || hold.pallet_id || 'record'}`,detail:hold.detail || hold.partner_id || '',fields:{order:[hold.order_no],partner:[hold.partner_id],pallet:[hold.pallet_id],status:[hold.status,'hold'],all:[hold.id,hold.title,hold.detail,hold.order_no,hold.partner_id,hold.pallet_id,hold.status,'hold']}}));
    const exactHold = hold => query.some(term => [hold.id, ...(hold.fields.order || []), ...(hold.fields.pallet || [])].some(item => value(item) === term.value));
    records.push(...holds.filter(hold => matches(hold.fields, query) && exactHold(hold)));
    const pallets = [...(state().pallets || []), ...(state().past || [])];
    pallets.forEach(pallet => records.push({kind:'pallet', id:pallet.id, label:pallet.item, detail:`${pallet.id} · ${pallet.location || 'rack unavailable'} · ${pallet.storage}`, fields:{pallet:[pallet.id],rack:[pallet.location],storage:[pallet.storage],food:[pallet.item],status:[pallet.unplaced ? 'unplaced' : 'planned'],all:[pallet.id,pallet.item,pallet.location,pallet.storage,pallet.unplaced ? 'unplaced' : 'planned']}}));
    (state().checks || []).forEach(pallet => records.push({kind:'pallet',id:pallet.id,label:`Loading check · ${pallet.item}`,detail:`${pallet.id} · ${pallet.location || 'rack unavailable'}`,fields:{pallet:[pallet.id],rack:[pallet.location],storage:[pallet.storage],food:[pallet.item],status:['check'],all:[pallet.id,pallet.item,pallet.location,pallet.storage,'check']}}));
    Object.entries(state().partner_towns || {}).forEach(([partner, town]) => records.push({kind:'partner',id:partner,label:`${partner} · ${town || 'town unavailable'}`,detail:'Current-day partner record',fields:{partner:[partner],town:[town],all:[partner,town]}}));
    records.push(...holds.filter(hold => matches(hold.fields, query) && !exactHold(hold)));
    (state().today_orders || []).forEach(order => records.push({kind:'order',id:order.order_no,label:`Order ${order.order_no}`,detail:`${order.partner_id} · ${order.delivery_or_pickup || 'Order'} · ${order.status || 'status unavailable'}`,fields:{order:[order.order_no],partner:[order.partner_id],status:[order.status],all:[order.order_no,order.partner_id,order.status,order.delivery_or_pickup,order.time_partner_chose,order.comment_box]}}));
    return records.filter(record => matches(record.fields, query));
  }
  function suggestions(query) {
    const rows = [];
    const jobs = new Map([...document.querySelectorAll('#worklist .job')].map(job => [job.dataset.id, job]));
    [...(state().proposed || []), ...(state().offers || [])].forEach(offer => {
      const id = offer.id || offer.partner_id;
      if (matches(searchFields(offer), query)) {
        const job = jobs.get(id);
        rows.push({kind:'offer', id, label:`${offer.partner_id} · ${offer.town || state().partner_towns?.[offer.partner_id] || 'partner'}`, detail:job ? job.textContent.replace(/\s+/g, ' ').trim() : `${offer.status || 'proposal'} · current-day record`});
      }
    });
    return [...rows, ...currentRecords(query)].slice(0, 9);
  }
  function close(box) { active = -1; box.hidden = true; box.replaceChildren(); }
  function activate(row, field) {
    if (row.kind === 'field') {
      field.value = field.value.replace(/(?:^|\s)[^\s]*$/, match => `${match.startsWith(' ') ? ' ' : ''}${row.id}:`);
      field.dispatchEvent(new Event('input', {bubbles:true})); field.focus(); return;
    }
    if (row.kind === 'offer') {
      const job = document.querySelector(`#worklist .job[data-id="${CSS.escape(row.id)}"]`);
      if (job) job.click(); else window.openTodayRecord?.('offer', row.id);
    }
    else if (row.kind === 'hold') window.openHold?.(row.id);
    else window.openTodayRecord?.(row.kind, row.id);
  }
  function render(box, rows, field) {
    active = -1; box.replaceChildren();
    if (!rows.length) return close(box);
    rows.forEach((row, index) => {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'cf-search-result'; button.dataset.index = String(index);
      button.innerHTML = `<b>${escape(row.label)}</b><span>${escape(row.detail)}</span>`;
      button.addEventListener('mousedown', event => event.preventDefault());
      button.addEventListener('click', () => { activate(row, field); if (row.kind !== 'field') close(box); });
      box.append(button);
    });
    box.hidden = false;
  }
  function emptyMessage(list, visible, query) {
    let empty = list.querySelector('.cf-queue-empty');
    if (!visible && query.trim()) {
      if (!empty) { empty = document.createElement('p'); empty.className = 'cf-queue-empty'; list.append(empty); }
      if (!empty.textContent) empty.textContent = 'No current offers match. Check the suggestions above for a pallet, order or hold.';
    } else if (empty) empty.remove();
  }
  function applyQueueFilter(query) {
    const parsed = terms(query);
    const list = document.getElementById('worklist');
    if (!list) return;
    const jobs = [...list.querySelectorAll('.job')];
    let visible = 0;
    jobs.forEach(job => {
      const offer = offerForJob(job.dataset.id);
      const h = !offer && (state().holds||[]).find(row=>'hold:'+row.id===job.dataset.id);
      const fields = offer ? searchFields(offer) : h && {
        order:[h.order_no],partner:[h.partner_id],storage:[h.storage],rack:[h.location],
        status:[h.status,'hold'],town:[state().partner_towns[h.partner_id]],
        all:[h.title,h.order_no,h.partner_id,h.storage,h.detail,h.status,'hold']
      };
      const hidden = !!parsed.length && (!fields || !matches(fields, parsed));
      job.classList.toggle('cf-hidden-job', hidden);
      if (!hidden) visible++;
    });
    list.querySelectorAll('h3').forEach(heading => {
      let node = heading.nextElementSibling, visible = false;
      while (node && node.tagName !== 'H3') { if (node.matches('.job') && !node.classList.contains('cf-hidden-job')) visible = true; node = node.nextElementSibling; }
      heading.hidden = !visible;
    });
    emptyMessage(list, visible, query);
    return visible;
  }
  window.cfSearchFilter = applyQueueFilter;
  function fieldSuggestions(text) {
    const tail = String(text || '').match(/(?:^|\s)([\w-]*)$/)?.[1]?.toLowerCase() || '';
    if (text.includes(':') && !tail) return [];
    return fields.filter(name => name.startsWith(tail) && name !== tail).slice(0, 5).map(name => ({kind:'field',id:name,label:`${name}:`,detail:'Filter current-day records'}));
  }
  function attach() {
    const field = document.getElementById('cf-queue-search');
    if (!field || field.dataset.currentSearch) return;
    field.dataset.currentSearch = 'true';
    const box = document.createElement('div');
    box.className = 'cf-search-results'; box.hidden = true; box.setAttribute('role', 'listbox');
    field.closest('.cf-queue-tools')?.append(box);
    const update = () => {
      const query = terms(field.value);
      const filters = field.value.trim() ? fieldSuggestions(field.value) : [];
      render(box, [...filters, ...(query.length ? suggestions(query) : [])].slice(0,9), field);
    };
    field.addEventListener('input', update);
    field.addEventListener('keydown', event => {
      const buttons = [...box.querySelectorAll('.cf-search-result')];
      if (!buttons.length) return;
      if (event.key === 'Escape') { close(box); return; }
      if (!['ArrowDown','ArrowUp','Enter'].includes(event.key)) return;
      event.preventDefault();
      if (event.key === 'Enter') { buttons[Math.max(active,0)].click(); return; }
      active = event.key === 'ArrowDown' ? Math.min(active + 1, buttons.length - 1) : Math.max(active - 1, 0);
      buttons.forEach((button, index) => button.setAttribute('aria-selected', String(index === active)));
      buttons[active].scrollIntoView({block:'nearest'});
    });
    field.addEventListener('focus', update);
    field.addEventListener('blur', () => setTimeout(() => close(box), 140));
  }
  function boot() {
    attach();
  }
  document.addEventListener('DOMContentLoaded', boot);
  window.addEventListener('cf-ready', boot);
  new MutationObserver(boot).observe(document.documentElement, {childList:true,subtree:true});
}());
