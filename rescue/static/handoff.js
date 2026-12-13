(() => {
  const actions=$('#file-actions');
  for(const [file,name] of [['morning-summary.html','Printable summary'],['move-list.csv','Move list CSV'],['offer-drafts.txt','Draft messages (.txt)'],['decisions.csv','Download decisions']]){
    const a=document.createElement('a');
    a.href='/api/handoff/'+file;a.textContent=name;a.className='btn small';
    if(file.endsWith('.html')){a.target='_blank';a.rel='noopener'}else a.download=file;
    $('#report-files').append(a);
  }
  const open=document.createElement('button');
  open.type='button';open.className='btn small';open.textContent='Load decisions';
  actions.append(open);
  open.onclick=()=>{
    $('#staff-tools').close();
    const d=document.createElement('dialog');d.className='breakdown';
    d.innerHTML=`<form method="dialog" class="row"><h2>Load decisions</h2><span class="grow"></span><button class="btn small">Close</button></form>
      <p>Choose a ClaimFresh CSV from the same planning day. Review the quantities and checks before importing. Existing offers are protected.</p>
      <input type="file" accept=".csv,text/csv" aria-label="Decision CSV"><div role="status"></div><button class="btn primary" hidden>Apply reviewed decisions</button>`;
    document.body.append(d);d.onclose=()=>d.remove();d.showModal();
    const input=d.querySelector('input'), result=d.querySelector('[role=status]'), apply=d.querySelector('.primary');
    let payload;
    input.onchange=async()=>{
      const file=input.files[0];apply.hidden=true;
      if(!file || file.size>2*1024**2){result.textContent='Choose a CSV under 2 MB.';return}
      input.disabled=true;
      try{
        payload={text:await file.text(),version:S.version};
        const r=await api('/api/handoff/preview',payload);
        if(r.error){result.textContent=r.error;return}
        payload.token=r.token;
        result.innerHTML=`<p>${esc(r.summary)}</p><ul>${r.eligible.map(row=>`<li>${esc(row.partner_id)} · ${esc(row.status)} · ${row.cases} offered · ${row.accepted} accepted<br><small>${esc(row.detail)}</small></li>`).join('')}
          ${r.skipped.map(s=>`<li>${esc(s.offer)} · ${esc(s.reason)}</li>`).join('')}</ul>`;
        apply.hidden=!r.eligible.length;
      }catch{result.textContent='Could not read decisions. Check the file and connection.'}
      finally{input.disabled=false}
    };
    apply.onclick=async()=>{
      apply.disabled=true;input.disabled=true;
      try{
        const r=await api('/api/handoff/apply',payload);
        result.textContent=r.error||`Imported ${r.imported} offers. ${r.skipped} skipped.`;
        if(r.ok)await refresh(true);
      }catch{result.textContent='Refresh and verify the current plan before retrying.'}
      finally{apply.hidden=true;apply.disabled=false;input.disabled=false;input.value=''}
    };
  };
})();
