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
    const committed = rows.filter(p => p.committed);
    const frozen = rows.filter(p => !p.committed && p.missingFrozen);
    const other = rows.filter(p => !p.committed && !p.missingFrozen);
    return `<section class="ops"><div class="row ops-title"><div><h1>Loading checks · ${e(S.today)}</h1><p class="dim">Resolve open-order cases first. A date estimate is not a food-safety decision.</p></div><span class="grow"></span>${print()}</div>
      <div class="note"><b>Warehouse action.</b> Inspect the label and food condition, then confirm the quantity in Primarius. Keep these cases out of new offers until a staff member resolves the check.</div>
      ${checkTable(committed, 'Committed to an order', 'These cases are already promised. Verify substitutions or placement in Primarius before loading.')}
      ${checkTable(frozen, 'Frozen food without a recorded label date', 'Do not release from this list until a staff member reads the label and confirms the applicable rule.')}
      ${checkTable(other, 'Estimated or past-cutoff dates', 'Past-cutoff food remains off offers. An estimate can only be shortened after a label check.')}
      ${rows.length ? '' : '<div class="box"><p>No loading checks are currently flagged.</p></div>'}</section>`;
  };

  window.viewWarehouse = function viewWarehouse() {
    const rows = sortRack(Array.isArray(S?.sheet) ? S.sheet : []);
    return `<section class="ops"><div class="row ops-title"><div><h1>Warehouse pull sheet · ${e(S?.today || '')}</h1><p class="dim">Only confirmed, staff-checked placements appear here. Pull by rack, then stage by partner.</p></div><span class="grow"></span>${print()}</div>
      ${rows.length ? `<div class="box ops-table-wrap"><table class="ops-table"><thead><tr><th>Rack</th><th>Pallet</th><th>Food</th><th class="n">Cases</th><th>Partner and handoff</th><th>Pick check</th></tr></thead><tbody>${rows.map(r => `<tr>
        <td><b>${e(r.location)}</b></td><td>${e(r.pallet_id)}</td><td><b>${e(r.item)}</b><div class="small dim">${e(String(r.storage || '').toLowerCase())}</div></td><td class="n"><b>${num(r.cases)}</b></td>
        <td><b>${e(r.partner_id)}</b><div class="small dim">${e(r.label || '')}</div><div class="small">${r.order?.order_no ? `Add-on · ${e(r.order.order_no)}<br>` : ''}${e(r.how || '')}</div>${r.note ? `<b>Partner note</b> ${e(r.note)}` : ''}</td>
        <td><span class="ops-check">□ Picked</span><span class="ops-check">□ Staged</span>${blank}</td>
      </tr>`).join('')}</tbody></table></div>` : '<div class="box"><p class="dim">No confirmed placements yet. Confirm transport, receiving space and Primarius from Today before a row appears here.</p></div>'}
      ${rows.length ? `<p class="small dim ops-print-note">${num(rows.length)} pull lines · ${num(cases(rows))} cases. This sheet is a handoff aid and does not update Primarius.</p>` : ''}</section>`;
  };

  window.viewCalls = function viewCalls() {
    const sent = (S?.offers || []).filter(o => o.status === 'sent' && !o.past_cutoff).sort((a,b) => mins(a.respond_by) - mins(b.respond_by));
    const proposed = S?.proposed || [];
    const cards = (rows, status) => rows.map(o => `<article class="ops-call"><div class="row"><h2>${e(o.partner_id)} <span class="small dim">${e(o.label || '')}</span></h2><span class="grow"></span><span class="chip ${status === 'Waiting for reply' ? 'blue' : ''}">${e(status)}</span></div>
      <p><b>${e(o.trip_text || o.trip?.text || 'Confirm the pickup or delivery plan.')}</b></p>
      <p class="small">Distributes ${e(o.when || 'on file')} · ${(o.respond_by || o.answer_by) ? `reply by <b>${e(o.respond_by || o.answer_by)}</b>` : 'confirm timing'}.</p>
      <ul>${(o.lines || []).map(l => `<li><b>${num(l.cases)} cases</b> · ${e(l.item)} · ${e(l.pallet_id)}</li>`).join('')}</ul>
      <div class="ops-call-notes">Reply or call notes<br><br>____________________________________________________________<br><br>____________________________________________________________</div>
      <p class="small"><b>Outcome</b> □ Accepted &nbsp; □ Partial &nbsp; □ Declined &nbsp; □ No reply &nbsp; ${blank}</p></article>`).join('');
    return `<section class="ops"><div class="row ops-title"><div><h1>Partner call list · ${e(S.today)}</h1><p class="dim">Use only when a same-day offer needs a staff follow-up. Record the outcome in ClaimFresh afterwards.</p></div><span class="grow"></span>${print()}</div>
      ${sent.length ? `<h2 class="ops-group-title">Waiting for a reply</h2>${cards(sent, 'Waiting for reply')}` : ''}
      ${proposed.length ? `<h2 class="ops-group-title">Ready for staff review</h2>${cards(proposed, 'Draft')}` : ''}
      ${sent.length || proposed.length ? '' : '<div class="box"><p class="dim">No partner offers are waiting for action.</p></div>'}</section>`;
  };
}());
