// Native text undo takes precedence.
(() => {
  const bar = document.createElement('div');
  bar.id = 'edit-history';
  bar.className = 'noprint';
  bar.hidden = true;
  bar.setAttribute('data-verbatim','');
  bar.innerHTML = '<span role="status"></span><button type="button" data-move="undo">↶</button><button type="button" data-move="redo">↷</button>';
  document.body.append(bar);
  const label = bar.firstChild;
  const spanish = () => document.documentElement.lang === 'es';
  const names = {'clock change':'hora del plan','export change':'cambio de archivos','decision import':'importación',
    'warehouse record':'registro de almacén','reset':'reinicio','partner reply':'respuesta del socio',
    'release':'liberación','send record':'registro de envío','deadline extension':'prórroga',
    'withdrawal':'retiro','approval removal':'retiro de aprobación','reply removal':'eliminación de respuesta',
    'truck arrival':'llegada del camión','placement':'asignación','draft':'borrador','draft removal':'eliminación del borrador','quantity edit':'cantidad',
    'transport checks':'verificación de transporte','phone reply':'respuesta telefónica','pull approval':'aprobación',
    'partner limit':'límite','planning limits':'límites','new order':'pedido','arrival':'entrada',
    'order removal':'eliminación del pedido','arrival removal':'eliminación de entrada','order review':'revisión',
    'message edit':'mensaje','date edit':'fecha','pallet rule':'regla de tarima'};
  let info = {}, timer, saving = false;
  function paint(message = '') {
    clearTimeout(timer);
    label.textContent = message;
    bar.hidden = !(message || info.undo || info.redo);
    for (const button of bar.querySelectorAll('button')) {
      const action = button.dataset.move, undo = action === 'undo', item = info[action];
      button.hidden = !item;
      button.disabled = saving;
      const verb = spanish() ? (undo?'Deshacer':'Rehacer') : (undo?'Undo':'Redo');
      button.textContent = (undo?'↶':'↷') + (message?' '+verb:'');
      button.title = verb + ' · ' + (spanish()?names[item]:item) + (undo?' (⌘/Ctrl Z)':' (⌘/Ctrl Shift Z)');
      button.setAttribute('aria-label',button.title);
    }
    if (message) timer = setTimeout(()=>paint(), 5000);
  }
  const settings = document.querySelector('#preferences');
  new MutationObserver(() => {
    if (settings.open) settings.querySelector('.row').append(bar);
    else document.body.append(bar);
  }).observe(settings,{attributes:true,attributeFilter:['open']});
  async function move(direction) {
    if (saving || !info[direction] || document.querySelector('dialog:modal:not(#preferences)')) return;
    if (info[direction] === 'pull approval' && !confirm(spanish()
      ? '¿Ya consultó al almacén? Reemplace las hojas impresas después del cambio.'
      : 'Checked with the warehouse? Replace printed pull sheets after this change.')) return;
    if (['send record','partner reply','warehouse record','withdrawal','release','deadline extension','reset','decision import'].includes(info[direction])
        && !confirm(spanish()?'Esto cambia el plan y puede cambiar el enlace del socio. Confirme los cambios con el socio y el almacén.':
        'Change the planning record? This can change the partner link. Check any messages already sent or food already moved.')) return;
    saving = true;
    paint();
    try {
      const result = await api('/api/history',{direction,version:info.version});
      info = result.error ? {} : result;
      await refresh(true);
      paint(result.error ? (spanish()?'El plan cambió. Revíselo.':result.error) :
        (direction === 'undo' ? (spanish()?'Deshecho':'Undone') : (spanish()?'Rehecho':'Redone')));
    } catch {
      info = {};
      paint(spanish()?'Actualice para comprobar el cambio.':'Refresh to check the change.');
    } finally {
      saving = false;
      bar.querySelectorAll('button').forEach(b=>b.disabled=false);
    }
  }
  bar.onclick = event => { if(event.target.dataset.move) move(event.target.dataset.move); };
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.altKey || !(event.ctrlKey || event.metaKey) || event.isComposing ||
        event.target.closest('input,textarea,select,[contenteditable]') || document.querySelector('dialog:modal:not(#preferences)')) return;
    const key = event.key.toLowerCase();
    if (key !== 'z' && key !== 'y') return;
    const direction = key === 'y' || event.shiftKey ? 'redo' : 'undo';
    if (info[direction]) { event.preventDefault(); if(!event.repeat) move(direction); }
  });
  new MutationObserver(()=>paint()).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
  window.cfHistory = {
    sync(next) {
      if (!next || next.version === info.version) return;
      const changed = info.version != null;
      const announce = changed && next.undo && !saving && next.undo !== info.undo;
      info = next;
      paint(announce ? (spanish()?names[info.undo]:info.undo) : '');
    }
  };
})();
