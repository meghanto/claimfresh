/* Operational views for ClaimFresh. Loaded after index.html's application script.
   These views only read the current state. Staff still verify and approve in Primarius. */
(function () {
  const e = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num = value => Number(value || 0).toLocaleString('en-US');
  const cases = rows => rows.reduce((total, row) => total + Number(row.cases || row.promised || row.free || 0), 0);
  const sortRack = rows => [...rows].sort((a, b) => String(a.location || '').localeCompare(String(b.location || '')) || String(a.pallet_id || a.id).localeCompare(String(b.pallet_id || b.id)));
  const print = () => '<button class="btn quiet small noprint" onclick="window.print()">Print</button>';
  const blank = '<span class="ops-initial">Initial&nbsp;______</span>';

  function checkRows() {
    // The server supplies checks deliberately. Do not infer extra rows in the
    // browser, because the server has the authoritative date assessment.
    return (Array.isArray(S?.checks) ? S.checks : []).map(p => {
      const assessment = p.date_assessment || {};
      const missingFrozen = assessment.status === 'hold';
      const estimate = assessment.status === 'review';
      const overdue = p.days_left !== null && p.days_left !== undefined && Number(p.days_left) < 0;
      const committed = Number(p.promised) > 0;
      const reason = assessment.text || (missingFrozen ? 'Frozen item needs a label check' : overdue ? 'Past the planning cutoff' : estimate ? 'Estimated date needs a label check' : 'Check before release');
      return {...p, missingFrozen, estimate, overdue, committed, reason};
    }).filter(p => p.committed || p.missingFrozen || p.estimate || p.overdue)
      .sort((a,b) => Number(b.committed)-Number(a.committed) || Number(b.missingFrozen)-Number(a.missingFrozen) || Number(b.overdue)-Number(a.overdue) || String(a.location).localeCompare(String(b.location)));
  }

  function checkTable(rows, title, copy) {
    if (!rows.length) return '';
    return `<section class="ops-section"><div class="ops-section-head"><div><h2>${e(title)}</h2><p>${e(copy)}</p></div><span class="chip warn">${num(rows.length)} pallets · ${num(cases(rows))} cases</span></div>
      <div class="box ops-table-wrap"><table class="ops-table"><thead><tr><th>Pallet · rack</th><th>Food and status</th><th>Cases</th><th>Staff check</th></tr></thead><tbody>${rows.map(p => `<tr>
        <td><b>${e(p.id)}</b><div class="small dim">${e(p.location || 'Location missing')}</div></td>
        <td><b>${e(p.item)}</b><div class="small">${e(p.reason)}</div>${p.missingFrozen?'':dateFix(p)}<div class="small dim noprint">${e(p.guideline?.text || p.basis || 'Read the label and storage record.')}</div></td>
        <td class="n">${p.committed ? `<b>${num(p.promised)} committed</b><br>` : ''}${p.free ? `<span class="small">${num(p.free)} free</span>` : ''}</td>
        <td><span class="ops-check">□ Label and condition</span><span class="ops-check">□ Primarius reviewed</span>${blank}</td>
      </tr>`).join('')}</tbody></table></div></section>`;
  }

  window.viewChecks = function viewChecks() {
    const rows = checkRows();
    const frozen = rows.filter(p => !p.committed && p.missingFrozen);
    const other = rows.filter(p => !p.committed && !p.missingFrozen);
    return `<section class="ops"><div class="row ops-title"><div><h1>Loading checks · ${e(S.today)}</h1><p class="dim">Resolve open-order cases first. A date estimate is not a food-safety decision.</p></div><span class="grow"></span>${print()}</div>
      ${holdList()}
      ${checkTable(frozen, 'Frozen food without a recorded label date', 'Do not release from this list until a staff member reads the label and confirms the applicable rule.')}
      ${checkTable(other, 'Estimated or past-cutoff dates', 'Past-cutoff food remains off offers. An estimate can only be shortened after a label check.')}
      ${rows.length ? '' : '<div class="box"><p>No loading checks are currently flagged.</p></div>'}</section>`;
  };

  window.viewWarehouse = function viewWarehouse() {
    const allRows = sortRack(Array.isArray(S?.sheet) ? S.sheet : []);
    // A staged or completed record is audit history, never a new pull task.
    // Leaving it off the printed work list prevents a second pull on reprint.
    const rows = allRows.filter(row => !row.fulfillment?.status);
    const exceptions = allRows.filter(row => row.fulfillment?.status === 'exception');
    const archived = allRows.filter(row => ['staged', 'complete'].includes(row.fulfillment?.status));
    const grouped = lines => {
      const byOffer = new Map();
      lines.forEach(row => {
        const key = row.offer_id || row.partner_id;
        if (!byOffer.has(key)) byOffer.set(key, []);
        byOffer.get(key).push(row);
      });
      return [...byOffer.entries()].map(([id, group]) => groupTable(id, group)).join('');
    };
    const completionLabel = group => {
      const f = group[0].fulfillment || {};
      if (f.status === 'complete') return '<span class="chip good">Collected or delivered</span>';
      if (f.status === 'exception') return '<span class="chip warn">Exception recorded</span>';
      if (f.status === 'staged') return '<span class="chip blue">Staged</span>';
      return '<span class="chip">Pull not recorded</span>';
    };
    const groupTable = (offerId, group) => {
      const f = group[0].fulfillment || {};
      const note = f.note || '';
      return `<section class="ops-fulfillment" data-offer="${e(offerId)}"><div class="ops-section-head"><div><h2>${e(group[0].partner_id)} · ${num(cases(group))} cases</h2><p>${e(group[0].how || 'Confirm handoff with staff.')}</p></div>${completionLabel(group)}</div>
      <div class="box ops-table-wrap"><table class="ops-table"><thead><tr><th>Rack</th><th>Pallet</th><th>Food</th><th class="n">Accepted</th><th>Partner and handoff</th><th>Warehouse record</th></tr></thead><tbody>${group.map(r => {
        const line = r.fulfillment || {};
        return `<tr><td><b>${e(r.location)}</b></td><td>${e(r.pallet_id)}</td><td><b>${e(r.item)}</b><div class="small dim">${e(String(r.storage || '').toLowerCase())}</div></td><td class="n"><b>${num(r.cases)}</b></td>
          <td><b>${e(r.partner_id)}</b><div class="small dim">${e(r.label || '')}</div><div class="small">${r.order?.order_no ? `Add-on · ${e(r.order.order_no)}<br>` : ''}${e(r.how || '')}</div>${r.note ? `<b>Partner note</b> <span data-verbatim>${e(r.note)}</span>` : ''}</td>
          <td>${f.status === "complete" ? `<b>Actual · ${num(line.actual)}</b>` : `<span class="ops-check">□ Picked</span><span class="ops-check">□ Staged</span>${blank}<div class="noprint cf-actual"><label>Actual <input type="number" min="0" max="${r.cases}" value="${line.actual ?? r.cases}" data-actual="${e(r.pallet_id)}"></label><label>Exception <input maxlength="240" value="${e(line.exception || '')}" placeholder="If short or not pulled" data-exception="${e(r.pallet_id)}"></label></div>`}
          ${line.exception ? `<div class="small cf-print-exception">Exception · ${e(line.exception)}</div>` : ''}</td></tr>`;
      }).join('')}</tbody></table></div>
      ${f.status === "complete" ? "" : `<form class="noprint cf-fulfillment-form" data-offer="${e(offerId)}"><label>Initials <input name="initials" maxlength="6" value="${e(f.initials || document.querySelector('#staff-initials')?.value || '')}" required></label><label>Warehouse note <input name="note" maxlength="400" value="${e(note)}" placeholder="Optional handoff or exception note"></label><span class="grow"></span><button class="btn small" value="staged">Save staged</button><button class="btn primary small" value="complete">Collected or delivered</button><button class="btn quiet small" value="exception">Record exception</button><span role="status"></span></form>`}
      ${f.initials ? `<p class="small dim" data-verbatim>${e(f.initials)} at ${e(f.updated || '')} ${e(note)}</p>` : ''}</section>`;
    };
    return `<section class="ops"><div class="row ops-title"><div><h1>Warehouse pull sheet · ${e(S?.today || '')}</h1><p class="dim">Only confirmed, staff-checked placements appear here. Pull by rack, then stage by partner.</p></div><span class="grow"></span>${print()}</div>
      ${rows.length ? grouped(rows) : '<div class="box"><p class="dim">No active pulls. Confirm transport, receiving space and Primarius from Today before a row appears here.</p></div>'}
      ${exceptions.length ? `<div class="noprint">${grouped(exceptions)}</div>` : ''}
      ${archived.length ? `<details class="noprint cf-fulfillment-history"><summary>${num(archived.length)} staged or completed pull lines</summary>${grouped(archived)}</details>` : ''}
      ${allRows.length ? `<p class="small dim ops-print-note">${num(rows.length)} active pull lines · ${num(cases(rows))} cases. Recorded pulls are excluded from print to prevent a duplicate pull. Actual staging and completion stay in ClaimFresh and do not update Primarius.</p>` : ''}</section>`;
  };

  window.viewCalls = function viewCalls() {
    const sent = (S?.offers || []).filter(o => o.status === 'sent' && !o.past_cutoff && !o.overdue).sort((a,b) => mins(a.respond_by) - mins(b.respond_by));
    const overdue = S.offers.filter(o => o.overdue && !o.past_cutoff);
    const drafts = (S?.offers || []).filter(o => o.status === 'draft' && !o.past_cutoff);
    const proposed = (S?.proposed || []).filter(o => !o.held_for_draft);
    const cards = (rows, status, responseClock=true) => rows.map(o => `<article class="ops-call"><div class="row"><h2>${e(o.partner_id)} <span class="small dim">${e(o.label || '')}</span></h2><span class="grow"></span><span class="chip ${status === 'Waiting for reply' ? 'blue' : ''}">${e(status)}</span></div>
      <p><b>${e(o.trip_text || o.trip?.text || 'Confirm the pickup or delivery plan.')}</b></p>
      <p class="small">Distributes ${e(o.when || 'on file')} · ${responseClock && (o.respond_by || o.answer_by) ? `reply by <b>${e(o.respond_by || o.answer_by)}</b>` : responseClock ? 'confirm timing' : 'send after staff review'}.</p>
      <ul>${(o.lines || []).map(l => `<li><b>${num(l.cases)} cases</b> · ${e(l.item)} · ${e(l.pallet_id)}</li>`).join('')}</ul>
      <div class="ops-call-notes">Reply or call notes<br><br>____________________________________________________________<br><br>____________________________________________________________</div>
      <p class="small"><b>Outcome</b> □ Accepted &nbsp; □ Partial &nbsp; □ Declined &nbsp; □ No reply &nbsp; ${blank}</p></article>`).join('');
    return `<section class="ops"><div class="row ops-title"><div><h1>Partner call list · ${e(S.today)}</h1><p class="dim">Use only when a same-day offer needs a staff follow-up. Record the outcome in ClaimFresh afterwards.</p></div><span class="grow"></span>${print()}</div>
      ${overdue.length ? `<h2 class="ops-group-title">Reply overdue</h2>${cards(overdue, 'Review in Today', false)}` : ''}
      ${sent.length ? `<h2 class="ops-group-title">Waiting for a reply</h2>${cards(sent, 'Waiting for reply')}` : ''}
      ${drafts.length ? `<h2 class="ops-group-title">Draft ready to send</h2>${cards(drafts, 'Draft ready', false)}` : ''}
      ${proposed.length ? `<h2 class="ops-group-title">Ready for staff review</h2>${cards(proposed, 'Draft')}` : ''}
      ${overdue.length || sent.length || drafts.length || proposed.length ? '' : '<div class="box"><p class="dim">No partner offers are waiting for action.</p></div>'}</section>`;
  };

  document.addEventListener('click', async event => {
    const button = event.target.closest('.cf-fulfillment-form button');
    if (!button) return;
    event.preventDefault();
    const form = button.closest('form');
    const section = button.closest('.ops-fulfillment');
    const offerId = form.dataset.offer;
    const rows = [...section.querySelectorAll('[data-actual]')].map(input => ({
      pallet_id: input.dataset.actual, actual: Number(input.value),
      exception: section.querySelector(`[data-exception="${CSS.escape(input.dataset.actual)}"]`).value,
    }));
    const status = form.querySelector('[role=status]');
    button.disabled = true; status.textContent = 'Saving…';
    try {
      const result = await api('/api/fulfillment', {offer_id: offerId, version: S.version,
        status: button.value, initials: form.elements.initials.value, note: form.elements.note.value, lines: rows});
      if (result.error) { status.textContent = result.error; return; }
      await refresh(true);
    } catch (_) { status.textContent = 'Could not save. Refresh before retrying.'; }
    finally { button.disabled = false; }
  });
}());
