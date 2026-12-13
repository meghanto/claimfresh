// claimfresh_decisions_v1. All records remain in this browser until exported.
(()=>{
const $=s=>document.querySelector(s),E=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const D=JSON.parse($('#claimfresh-data').textContent), key='cf-offline:'+D.day+':'+D.plan_id+':'+D.fingerprint;
let page='offers', index=0, changes={}, persisted=true;
function load(){try{changes=JSON.parse(localStorage.getItem(key)||'{}')}catch{persisted=false}}
const undo=[],redo=[];
load();
let saved=JSON.stringify(changes);
function save(edit=true){
 if(edit){undo.push(saved);if(undo.length>60)undo.shift();redo.length=0}
 saved=JSON.stringify(changes);
 try{localStorage.setItem(key,saved)}catch{persisted=false}
 render();
}
function move(back){
 const from=back?undo:redo,to=back?redo:undo;
 if(!from.length)return;
 to.push(saved);changes=JSON.parse(from.pop());save(false);
}
document.addEventListener('keydown',e=>{
 if(!(e.metaKey||e.ctrlKey)||e.altKey||e.target.closest('input,textarea,select,[contenteditable]'))return;
 const k=e.key.toLowerCase();
 if(k==='z'||k==='y'){e.preventDefault();if(!e.repeat)move(k==='z'&&!e.shiftKey)}
});
window.addEventListener('storage',e=>{if(e.key===key){load();saved=JSON.stringify(changes);undo.length=redo.length=0;render()}});
const record=o=>changes[o.id]||{status:o.status,qty:o.lines.map(l=>l.accepted??l.cases)};
const print='<button class="push noprint" data-print>Print</button>';
function offers(){
 const o=D.offers[index];if(!o)return '<p>No offers in this snapshot.</p>';
 const r=record(o), saved=!!changes[o.id], editable=!!o.offline_editable, locked=saved&&r.status!=='sent'||!editable;
 return `<div class="notice">${E(D.notice)} Use one desk for each partner. The snapshot cannot reserve cases on the server.</div>
 <div class="grid"><aside class="list"><input type="search" id="filter" placeholder="Search food, partner or rack" aria-label="Filter offers">
 ${D.offers.map((v,i)=>`<button data-offer="${i}" class="${index===i?'on':''}"><b>${E(v.partner_id)}</b> · ${E(v.town)}<br>${E(record(v).status)}</button>`).join('')}</aside>
 <section class="card"><h2>${E(o.partner_id)} · ${E(r.status)}</h2><p>${E(o.trip)}${o.respond_by?' · Reply by '+E(o.respond_by):''}</p>
 <details><summary>Why this partner?</summary>${o.why.map(E).join('<br>')}</details>
 <form id="reply"><table><thead><tr><th>Food and pallet</th><th>Offered</th><th>Accepted</th></tr></thead><tbody>
 ${o.lines.map((l,i)=>`<tr><td>${E(l.item)}<br>${E(l.pallet_id)} · ${E(l.storage)} · ${E(l.use_by)}${l.can_split===false?' · whole pallet':''}</td><td>${l.cases}</td>
 <td><input aria-label="Cases for ${E(l.pallet_id)}" type="number" style="width:80px" required min="0" max="${l.cases}" step="${l.can_split===false?l.cases:1}" value="${r.qty[i]}" ${locked?'readonly':''}></td></tr>`).join('')}</tbody></table>
 ${editable&&r.status==='draft'?'<p>Send this draft outside ClaimFresh, then record that staff sent it before entering a reply.</p><button type="button" data-sent class="primary">Record manual send</button>':!locked?'<p>Record only a reply received from the partner.</p><button type="button" data-pass>Decline all</button> <button class="primary">Save reply</button>':''}</form>
 ${!editable?'<p>Current shared offer. Record changes on the shared desk.</p>':saved&&r.status!=='sent'?`<p>${r.qty.reduce((a,b)=>a+b,0)} cases accepted</p>
 ${r.status==='confirmed'?'<button data-undo>Undo approval</button>':`<button data-clear>Clear reply</button> ${r.status==='accepted'?'<p><label><input type="checkbox" id="verified"> I verified condition, transport, receiving space and Primarius.</label></p><button data-approve class="primary" disabled>Approve for pull sheet</button>':''}`}`:''}
 <details><summary>Review draft</summary><p class="draft">${E(o.message||'See the original message on the shared desk.')}</p></details></section></div>`;
}
function sheet(){
 const rows=[];
 for(const o of D.offers){
   const r=record(o);if(r.status!=='confirmed')continue;
   o.lines.forEach((l,i)=>{if(r.qty[i])rows.push([l.rack,l.pallet_id,l.item,r.qty[i],o.partner_id,o.trip])});
 }
 rows.sort((a,b)=>a[0].localeCompare(b[0]));
 return table('Warehouse pull sheet',['Rack','Pallet','Food','Cases','Partner','Handoff'],rows);
}
function table(title,columns,rows){
 return `<div class="card"><div class="row"><h2>${title} · ${E(D.title_day)}</h2>${print}</div><table><thead><tr>${columns.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(v=>'<td>'+E(v)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
}
function csv(){
 const head='record_type,plan_id,plan_day,transfer_id,partner_id,status,pallet_id,offered_cases,accepted_cases,transport_confirmed,receiving_confirmed,sent_channel,respond_by,note,read_by';
 const rows=[['meta',D.plan_id,D.day,...Array(10).fill('')]];
 D.offers.forEach(o=>{
   const r=changes[o.id];if(!r||!o.offline_editable)return;
   const checked=Number(r.status==='confirmed');
   const sent=r.status==='draft'?'': 'other';
   const deadline=r.status==='draft'?'':o.respond_by;
   o.lines.forEach((l,i)=>rows.push(['line',D.plan_id,D.day,o.id,o.partner_id,r.status,l.pallet_id,l.cases,r.status==='sent'?'':r.qty[i],checked,checked,sent,deadline,'','Offline desk']));
 });
 return head+'\n'+rows.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\n')+'\n';
}
function render(){
 $('#nav').innerHTML=Object.entries({offers:'Offers',checks:'Loading checks',pull:'Pull sheet',calls:'Call list',drafts:'Drafts',transfer:'Transfer'}).map(([id,label])=>`<button class="${page===id?'on':''}" data-page="${id}">${label}</button>`).join('');
 if(undo.length)$('#nav').insertAdjacentHTML('beforeend','<button data-history="undo">↶ Undo</button>');
 if(redo.length)$('#nav').insertAdjacentHTML('beforeend','<button data-history="redo">↷ Redo</button>');
 $('#app').innerHTML=(persisted?'':'<p class="notice">Browser storage unavailable. Download decisions before closing.</p>')+({
 offers,
 checks:()=>table('Loading checks',['Pallet','Rack','Food','Committed','Check','Initials'],[...D.checks].sort((a,b)=>b.promised-a.promised).map(p=>[p.id,p.location,p.item,p.promised,p.date_assessment.text,'______'])),
 calls:()=>table('Call list',['Partner','Food','Deadline','Notes'],D.offers.filter(o=>['draft','sent'].includes(record(o).status)).map(o=>[o.partner_id,o.lines.map(l=>l.cases+' × '+l.item).join(', '),o.respond_by,'____________'])),
 pull:sheet,drafts:()=>'<div class="card">'+D.offers.filter(o=>o.message).map(o=>`<details><summary>${E(o.partner_id)}</summary><p class="draft">${E(o.message)}</p></details>`).join('')+'</div>',
 transfer:()=>`<div class="card"><h2>Transfer decisions</h2><p>${Object.keys(changes).length} replies recorded here. On the shared desk, choose Tools → Load decisions to review them before importing.</p><button data-download class="primary" ${Object.keys(changes).length?'':'disabled'}>Download decisions CSV</button></div>`
 })[page]();
 if($('#filter'))$('#filter').oninput=e=>document.querySelectorAll('[data-offer]').forEach(b=>{
   const o=D.offers[b.dataset.offer];b.style.display=JSON.stringify([o.partner_id,o.town,o.lines]).toLowerCase().includes(e.target.value.toLowerCase())?'':'none';
 });
 if($('#verified'))$('#verified').onchange=e=>$('[data-approve]').disabled=!e.target.checked;
 if($('#reply'))$('#reply').onsubmit=e=>{
   e.preventDefault();const o=D.offers[index];if(!o.offline_editable||changes[o.id]?.status!=='sent')return;
   const qty=[...e.target.querySelectorAll('input')].map(i=>i.valueAsNumber);
   changes[o.id]={qty,status:qty.some(Boolean)?'accepted':'declined'};save();
 };
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;
 const o=D.offers[index];
 if(b.dataset.page){page=b.dataset.page;render()}
 else if(b.dataset.history)move(b.dataset.history==='undo');
 else if(b.hasAttribute('data-offer')){index=Number(b.dataset.offer);render()}
 else if(b.hasAttribute('data-print'))window.print();
 else if(b.hasAttribute('data-sent')&&o.offline_editable&&o.status==='draft'&&!changes[o.id]){changes[o.id]={qty:o.lines.map(l=>l.accepted??l.cases),status:'sent'};save()}
 else if(b.hasAttribute('data-pass'))document.querySelectorAll('#reply input').forEach(i=>i.value=0);
 else if(b.hasAttribute('data-approve')&&$('#verified').checked){changes[o.id].status='confirmed';save()}
 else if(b.hasAttribute('data-undo')){changes[o.id].status='accepted';save()}
 else if(b.hasAttribute('data-clear')){delete changes[o.id];save()}
 else if(b.hasAttribute('data-download')){
   const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv()],{type:'text/csv'}));a.download='decisions.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 }
});
render();
})();
