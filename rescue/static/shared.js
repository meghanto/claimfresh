function decisionControls(o){
  const btn=(action,label)=>`<button type="button" class="btn small" data-decision="${action}" data-offer="${esc(o.id)}">${label}</button>`;
  const action=o.status==='sent'&&!o.overdue?btn('reply','Record phone reply'):!S.live && o.status==='confirmed' && !(S.fulfillment_started||[]).includes(o.id)?btn('undo','Undo approval'):
    !S.live && ['accepted','declined'].includes(o.status)?btn('clear','Clear reply'):'';
  const record=S.live&&o.sent_at?`<details class="noprint"><summary>Corrections · ${o.corrections?.length||0}</summary>
    ${(o.corrections||[]).map(c=>`<p data-verbatim>${esc(c.at)} · ${esc(c.by)} · ${esc(c.note)}</p>`).join('')}
    <p>Check with the partner and warehouse first. This adds a note without changing quantities or sending a message.</p>
    <form data-correction="${esc(o.id)}"><label>Initials <input name="who" required maxlength="6" pattern="[A-Za-z0-9]{1,6}" value="${esc($('#staff-initials').value)}"></label>
    <label>What changed? Use IDs only.<textarea name="note" required maxlength="400"></textarea></label>
    <button class="btn small">Save correction</button></form></details>`:'';
  return `<div class="row noprint">${action}${o.updated_by?`<small>Updated by ${esc(o.updated_by)}</small>`:''}</div>${record}`;
}

document.addEventListener('submit',async e=>{
  const form=e.target;
  if(!form.dataset.correction)return;
  e.preventDefault();
  const offer=S.offers.find(o=>o.id===form.dataset.correction);
  const result=await cfDecision(offer,'correction',{initials:form.elements.who.value,note:form.elements.note.value});
  if(result?.error)alert(result.error);
});

function showProductRules(partner){
  const dlg=document.createElement('dialog');
  dlg.className='breakdown';
  const ids=partner?new Set(S.proposed.find(o=>o.partner_id===partner)?.lines.map(l=>l.pallet_id)):null;
  const rows=S.pallets.filter(p=>!ids||ids.has(p.id));
  dlg.innerHTML=`<form method="dialog" class="row"><h2>${partner?'Pallet details · '+esc(partner):'Product rules'}</h2><span class="grow"></span><button class="btn small">Close</button></form>
    <label>Search by food, rack or pallet <input type="search"></label>
    ${rows.map(p=>`<article><h3>${esc(p.item)} · ${esc(p.id)} · ${esc(p.location)}</h3>
      <b>Active cutoff · ${esc(p.use_by)}</b><p>${esc(p.guideline.text)} ${esc(p.date_assessment.text)}</p>
      <p>Last eligible distribution · ${esc(p.last_distribution)}<br>${p.can_split?'Case splits allowed':'Whole pallet only'}</p></article>`).join('')}`;
  dlg.querySelector('input').oninput=e=>dlg.querySelectorAll('article').forEach(a=>a.hidden=!a.textContent.toLowerCase().includes(e.target.value.toLowerCase()));
  document.body.append(dlg);dlg.onclose=()=>dlg.remove();dlg.showModal();
}
document.getElementById('open-tools').onclick=()=>$('#staff-tools').showModal();
if(staffHeaders()['X-ClaimFresh-CSRF']){
  const logout=document.createElement('button');
  logout.className='btn small';logout.textContent='Sign out';
  logout.onclick=async()=>{
    if(document.body.classList.contains('saving-decisions'))return alert('Wait for the current decision to save.');
    const r=await fetch('/logout',{method:'POST',headers:staffHeaders()});
    if(r.ok)location.replace('/login');
  };
  $('#preferences').append(logout);
}
document.addEventListener('click',e=>{
  const t=e.target.closest('[data-tool],[data-product],[data-draft-partner]');
  if(!t)return;
  if(t.dataset.product)return showProductRules(t.dataset.product);
  if(t.dataset.draftPartner)return ClaimFreshCommunications.showDraft(t.dataset.draftPartner);
  $('#staff-tools').close();
  const tools={summary:ClaimFreshDeskTools.summary,unplaced:()=>ClaimFreshDeskTools.drilldown('unplaced'),
    rules:()=>showProductRules(),drafts:ClaimFreshCommunications.showAll,comments:ClaimFreshCommunications.showComments,
    calls:()=>{tab='calls';history.replaceState(null,'','#calls');render()},exports:openExports};
  tools[t.dataset.tool]?.();
});
// Keep a separate retry queue per tab. Offer revisions prevent stale tabs from
// overwriting a partner reply. The queue contains no partner link or API key.
(() => {
  const key='cf-staff-decisions-v1';
  const status=document.querySelector('#save-status');
  const initials=document.querySelector('#staff-initials');
  let queue=[], sending=false, retry, notice='';
  try {
    queue=JSON.parse(sessionStorage.getItem(key)||'[]');
    initials.value=localStorage.getItem('cf-initials')||'';
  } catch { queue=[]; }
  initials.oninput=()=>{
    initials.value=initials.value.replace(/[^a-z0-9]/gi,'').toUpperCase();
    try { localStorage.setItem('cf-initials',initials.value); } catch {}
  };
  function paint(message){
    status.textContent=message;
    status.hidden=!message;
    document.body.classList.toggle('saving-decisions',!!queue.length);
    document.querySelectorAll('.ops-title button').forEach(b=>b.disabled=!!queue.length);
    try {sessionStorage.setItem(key,JSON.stringify(queue));} catch {}
  }
  function showError(message){
    notice=message;
    paint(message);
    status.classList.add('attention');
  }
  status.onclick=()=>{
    if(queue.length) return flush();
    notice='';status.classList.remove('attention');paint('');
  };
  async function flush(){
    if(sending || !queue.length || !S)return;
    sending=true;clearTimeout(retry);retry=null;
    let result;
    try{
      while(queue.length){
        const pending=queue[0];
        paint('Saving '+pending.partner+'…');
        const response=await fetch('/api/decisions',{method:'POST',headers:staffHeaders(),
          body:JSON.stringify(pending),signal:AbortSignal.timeout(12000)});
        if(response.status===401){location.reload();return;}
        if(response.status>=500)throw Error();
        result=await response.json();

        queue.shift();
        if(result.error && !result.trip_blocked) notice=pending.partner+' · '+result.error;
        paint(notice||(result.trip_blocked?'':'Saved'));
        if(notice)status.classList.add('attention');
      }
      await refresh(true);
      if(!notice)setTimeout(()=>{if(!queue.length&&!notice)paint('');},3500);
      return result;
    }catch{
      if(queue.length){
        showError('Not saved · retrying '+queue[0].partner+' · Retry now');
        notice='';
        retry=setTimeout(flush,4500);
      }else showError('Saved · refresh to see the latest plan');
      return {pending:true};
    }finally{
      sending=false;
      // Rendering the acknowledged checks can enable Confirm while refresh is still pending.
      if(queue.length && !retry) retry=setTimeout(flush,0);
    }
  }
  window.addEventListener('online',flush);
  window.addEventListener('cf-ready',flush,{once:true});
  window.cfDecision=async (offer,action,extra={})=>{
    if(!offer)return {error:'Review the latest offer first.'};
    if(queue.some(item=>item.offer===offer.id))return {pending:true};
    const {lines,note,transport,receiving,deadline,channel}=extra;
    const nonce=Array.from(crypto.getRandomValues(new Uint32Array(4)),i=>i.toString(16).padStart(8,'0')).join('');
    queue.push({offer:offer.id,partner:offer.partner_id,revision:extra.revision || offer.revision,action,
      nonce,initials:extra.initials||initials.value,lines,note,transport,receiving,deadline,channel});
    notice='';status.classList.remove('attention');paint('Saving '+offer.partner_id+'…');
    return (await flush())||{pending:true};
  };
  window.cfReply = offer=>{
    const dialog=document.createElement('dialog');
    dialog.className='breakdown';
    dialog.innerHTML=`<form><h2>Record ${esc(offer.partner_id)}’s reply</h2>
      <p>Enter the cases the partner agreed to take. Use zero for a declined item.</p>
      ${offer.lines.map((l,i)=>`<label class="qty-row"><span><b>${esc(l.item)}</b><br>${esc(l.pallet_id)} · ${l.cases} offered${l.can_split===false?' · Whole pallet':''}</span>
        <input name="line${i}" type="number" required min="0" max="${l.cases}" step="${l.can_split===false?l.cases:1}" value="${l.cases}"></label>`).join('')}
      <div class="row"><button type="button" class="btn small" data-zero>Decline all</button><span class="grow"></span>
      <button class="btn small" type="button" data-close>Cancel</button><button class="btn primary">Save reply</button></div></form>`;
    dialog.querySelector('[data-close]').onclick=()=>dialog.close();
    dialog.querySelector('[data-zero]').onclick=()=>dialog.querySelectorAll('input').forEach(i=>i.value=0);
    dialog.querySelector('form').onsubmit=async e=>{
      e.preventDefault();
      const lines=offer.lines.map((l,i)=>({pallet_id:l.pallet_id,cases:e.target.elements['line'+i].valueAsNumber}));
      dialog.close();await cfDecision(offer,'reply',{lines});
    };
    dialog.onclose=()=>dialog.remove();
    document.body.append(dialog);dialog.showModal();
  };
  document.addEventListener('click',async e=>{
    const button=e.target.closest('[data-decision]');
    if(!button)return;
    const o=S.offers.find(o=>o.id===button.dataset.offer);
    const action=button.dataset.decision;
    if(!o)return;
    if(action==='reply')return cfReply(o);
    if(action==='undo' && (S.fulfillment_started||[]).includes(o.id)) {
      alert('Warehouse work has started. Record an exception on the pull sheet before changing this placement.'); return;
    }
    const warning=action==='undo'?'Remove this placement from the pull sheet? Check with the warehouse first and replace any printed copies.':'Clear this reply and restore the original reservation?';
    if(confirm(warning))await cfDecision(o,action);
  });
})();
