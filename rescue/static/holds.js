// One record and one resolution path from Today, search and the warehouse.
(() => {
  const due = window.isDueHold = h => h.kind === 'order' || (h.days_left != null && h.days_left <= 0);
  const find = id => S.holds.find(h => h.id === id);
  const orderID = o => (o.trip?.order || o.order)?.order_no;
  const status = h => ({open:'Review',assigned:'In progress',resolved:'Resolved'}[h.status]);
  const link = window.holdButton = (id,label) => {
    const h = find(id);
    return h ? `<button class="btn small quiet" data-hold="${esc(id)}">${esc(label || status(h))}</button>` : esc(label || id);
  };
  function dialog(title, body) {
    const d=document.createElement('dialog');
    d.className='breakdown cf-holds';
    d.innerHTML=`<header><h2>${esc(title)}</h2><button class="btn quiet small" data-dismiss>Close</button></header>${body}`;
    document.body.append(d);
    d.querySelector('[data-dismiss]').onclick=()=>d.close();
    d.onclose=()=>d.remove();
    d.showModal();
    return d;
  }
  window.holdAlert = offer => {
    const h=find('order:'+orderID(offer));
    if(!h || h.status==='resolved') return '';
    return `<div class="note warn">${esc(h.order_no)} · ${esc(h.blocking?'Resolve before adding cases':'Check warehouse progress')} ${link(h.id,'Review order')}</div>`;
  };
  function table(rows) {
    if (!rows.length) return '<p class="small">No open checks here.</p>';
    return `<div class="box"><table class="cf-hold-table ops-table"><thead><tr><th>Record</th><th>Check before loading</th><th>Owner</th></tr></thead><tbody>${rows.map(h=>`<tr>
      <td><b>${esc(h.order_no||h.pallet_id)}</b><small>${esc(h.partner_id||h.location)} · ${h.cases} cases</small></td>
      <td>${h.kind==='order'?'Freezer restriction':esc(h.title)}<small>${esc(h.detail)}</small>
      <small class="cf-paper">${esc(h.action)}<br>Initials ______</small>
      ${h.note?`<small><b>${esc(h.note)}</b></small>`:''}${h.changed?'<small>Source changed · review again</small>':''}</td>
      <td>${esc(h.owner||'—')}<div class="noprint">${link(h.id)}</div><small>${esc(h.status)}</small></td></tr>`).join('')}</tbody></table></div>`;
  }
  window.holdList = (compact=false) => {
    const pending=S.holds.filter(h=>h.status!=='resolved');
    const priority=pending.filter(due), other=pending.filter(h=>!due(h)), done=S.holds.filter(h=>h.status==='resolved');
    return `<section class="cf-hold-list"><p class="small">Today’s orders and committed pallets at or past cutoff come first. Verify order assignments in Primarius.</p>
      ${S.has_order_lines?'':'<p class="note warn">Order lines unavailable. Check picked quantities in Primarius.</p>'}
      <div class="row"><h3>Priority · ${priority.length}</h3><span class="grow"></span>
      <button class="btn small noprint" data-hold-csv>Open checks CSV</button>
      ${compact?'<button class="btn small" data-all-checks>Warehouse print view</button>':''}</div>
      ${table(priority)}
      ${other.length?(compact?`<details><summary>Other committed pallets · ${other.length}</summary>${table(other)}</details>`:`<h3>Other committed pallets · ${other.length}</h3>${table(other)}`):''}
      ${done.length?`<details><summary>Resolved · ${done.length}</summary>${table(done)}</details>`:''}</section>`;
  };
  window.openHold = id => {
    const h=find(id);
    if(!h)return;
    const version=S.version;
    const d=dialog(h.order_no||h.pallet_id,`<p><b>${esc(h.partner_id||h.location)} · ${esc(h.storage)} · ${h.cases} cases</b> · ${status(h)}</p>
      ${h.kind==='order'?`<blockquote>${esc(h.comment)}</blockquote><ul>${h.lines.map(l=>`<li>${esc(l)}</li>`).join('')}</ul>
      <p class="small">Checkout times are preferences. Use the driver sheet for dispatch timing.</p>`:
      `<p>${esc(h.title)} · ${esc(h.detail)}</p><p class="small">The export gives a committed count without identifying the order. Check the assignment in Primarius.</p>`}
      <p class="note">${esc(h.action)}</p>
      ${h.changed?'<p class="note warn">The source changed after the last review. Check it again.</p>':''}
      <form class="cf-form">
      <label>Owner initials <input name="owner" required pattern="[A-Za-z0-9]{1,6}" maxlength="6" value="${esc(h.owner||$('#staff-initials').value)}"></label>
      <label>Action or outcome<textarea name="note" maxlength="400" placeholder="What needs checking, or what did staff verify?">${esc(h.note)}</textarea></label>
      ${h.status==='resolved'?`<p>Recorded at ${esc(h.updated)} · ${esc(h.owner)}</p>`:
      '<label><input type="checkbox" name="verified"> I verified the source and outcome with staff.</label>'}
      <div class="small dim">Saving updates ClaimFresh only. It cannot change a cutoff, release inventory or edit Primarius.</div>
      <div role="alert" class="note warn"></div><div class="row">${h.status==='resolved'?'<button class="btn" value="open">Reopen check</button>':
      '<button class="btn" value="assigned">Save follow-up</button><button class="btn primary" value="resolved">Mark resolved</button>'}</div></form>`);
    const form=d.querySelector('form');
    form.onsubmit=async e=>{
      e.preventDefault();
      const btn=e.submitter;if(!btn)return;
      btn.disabled=true;
      try {
        const result=await api('/api/holds',{id,signature:h.signature,version,status:btn.value,
          owner:form.elements.owner.value,note:form.elements.note.value,verified:!!form.elements.verified?.checked});
        if(result.error){form.querySelector('[role=alert]').textContent=result.error;return;}
        await refresh(true);
        d.close();
        const list=document.querySelector('dialog[open] .cf-hold-list');
        if(list) list.outerHTML=holdList(true);
      } catch {form.querySelector('[role=alert]').textContent='Could not verify the save. Refresh before retrying.';}
      finally{btn.disabled=false;}
    };
  };
  window.openTodayRecord = (kind,id) => {
    if(kind==='hold')return openHold(id);
    const hold=find(kind+':'+id);
    if(hold)return openHold(hold.id);
    const partner=id;
    const order=S.today_orders.find(o=>o.order_no===id);
    const p=[...S.pallets,...S.past,...S.checks].find(p=>p.id===id);
    const offer=S.offers.find(o=>o.id===id);
    if(kind==='order'&&order)return dialog(id,`<p>${esc(order.partner_id)} · ${esc(order.delivery_or_pickup)} · ${esc(order.status)}</p>
      <p>Checkout preference · ${esc(order.time_partner_chose||'Not recorded')}</p><p>${esc(order.comment_box)}</p>${orderDifferences(id)}${partnerLinks(order.partner_id)}`);
    if(kind==='pallet'&&p)return dialog(id,`<p><b>${esc(p.item)}</b> · ${esc(p.location)} · ${esc(p.storage)}</p>
      <p>${p.promised} committed · ${p.free} free in export</p><p>${esc(p.date_assessment?.text||p.basis)}</p>
      ${(p.going||[]).map(g=>`<p>${esc(g.partner_id)} · ${g.cases} ${esc(g.state)}</p>`).join('')}`);
    if(kind==='offer'&&offer)return dialog(id,`<p>${esc(offer.partner_id)} · ${esc(offer.status)}</p>${offer.lines.map(l=>`<p>${esc(l.item)} · ${l.accepted??l.cases} cases</p>`).join('')}`);
    if(kind==='partner')return dialog(id,`<p>${esc(S.partner_towns[partner])}</p>${partnerLinks(partner)}
      ${S.today_orders.filter(o=>o.partner_id===partner).map(o=>`<button class="btn small" data-show-order="${esc(o.order_no)}">${esc(o.order_no)} · ${esc(o.status)}</button>`).join('')}`);
  };
  function partnerLinks(pid) {
    return [...S.proposed,...S.offers].filter(o=>o.partner_id===pid).map(o=>
      `<button class="btn small" data-show-job="${esc(o.id||pid)}">${esc(pid)} · ${esc(o.status||'Review offer')}</button>`).join('');
  }
  function download() {
    const fields=['order_no','partner_id','pallet_id','location','cases','detail','action','status','owner','note'];
    const quote=v=>{const s=String(v??'');return '"'+(/^[\s]*[=+@-]/.test(s)?"'":'')+s.replaceAll('"','""')+'"'};
    const text=[fields.join(','),...S.holds.filter(h=>h.status!=='resolved').map(h=>fields.map(k=>quote(h[k])).join(','))].join('\r\n');
    const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/csv'}));a.download='loading-checks-'+S.export_day+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
  document.addEventListener('click',e=>{
    const t=e.target.closest('button');if(!t)return;
    if(t.hasAttribute('data-open-holds'))dialog('Loading checks · '+S.today,holdList(true));
    if(t.dataset.hold)openHold(t.dataset.hold);
    if(t.hasAttribute('data-hold-csv'))download();
    if(t.hasAttribute('data-all-checks')){t.closest('dialog').close();tab='checks';history.replaceState(null,'','#checks');render();}
    if(t.dataset.showOrder)openTodayRecord('order',t.dataset.showOrder);
    if(t.dataset.showJob){
      const job=document.querySelector('#worklist .job[data-id="'+CSS.escape(t.dataset.showJob)+'"]');
      if(job){document.querySelectorAll('dialog.cf-holds[open]').forEach(d=>d.close());job.click();}
      else openTodayRecord('offer',t.dataset.showJob);
    }
  });
})();
