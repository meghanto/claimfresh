/* Staff-interface language layer. Source exports, partner messages, IDs and input data stay verbatim. */
(() => {
  'use strict';
  const KEY = 'claimfresh-staff-language-v1';
  const originals = new WeakMap();
  let language = (() => { try { return localStorage.getItem(KEY) === 'es' ? 'es' : 'en'; } catch (_) { return 'en'; } })();
  let scheduled = false;
  let translating = false;

  const T = {
    'Today':'Hoy', 'Inventory':'Inventario', 'Plan and offers':'Plan y ofertas', 'Trucks and orders':'Camiones y pedidos',
    'Warehouse sheet':'Hoja de almacén', 'History':'Historial', 'Tools':'Herramientas', 'Settings':'Configuración',
    'Close':'Cerrar', 'Print':'Imprimir', 'Clear':'Limpiar', 'Back':'Volver', 'Cancel':'Cancelar', 'Save':'Guardar',
    'Search today’s desk':'Buscar en el escritorio de hoy', 'Order, food, rack or partner':'Pedido, alimento, estante o socio',
    'Search by food, rack or pallet':'Buscar por alimento, estante o pallet', 'Search':'Buscar', 'Loading checks':'Verificaciones de carga',
    'Morning summary':'Resumen de la mañana', 'Distribution gaps':'Brechas de distribución', 'Mobile markets':'Mercados móviles',
    'Unplaced food':'Alimentos sin destino', 'Product rules':'Reglas de productos', 'Partner drafts':'Borradores para socios',
    'Order comments':'Comentarios de pedidos', 'Call list':'Lista de llamadas', 'Update exports':'Actualizar exportaciones',
    'Offline desk':'Escritorio sin conexión', 'Day settings':'Configuración del día', 'Time now':'Hora actual',
    'follow the clock':'seguir el reloj', 'Staff initials for shared decisions':'Iniciales del personal para decisiones compartidas',
    'Optional':'Opcional', 'Partner limits':'Límites de socios', 'Reset day':'Reiniciar día', 'Ask Claude':'Preguntar a Claude',
    'Close assistant':'Cerrar asistente', 'Local mode':'Modo local', 'Claude failed':'Claude falló', 'Decision assistant':'Asistente de decisiones',
    'What needs my attention first?':'¿Qué necesita mi atención primero?', 'What could prevent placement?':'¿Qué podría impedir la colocación?',
    'Available':'Disponible', 'Proposed':'Propuesto', 'Offered':'Ofrecido', 'Accepted':'Aceptado', 'No home yet':'Sin destino aún',
    'Past its cutoff':'Pasó su fecha límite', 'Placed another way':'Ubicado de otra manera', 'Weight breakdown':'Desglose de peso',
    'Today’s placements':'Colocaciones de hoy', 'Review offers':'Revisar ofertas', 'Review match':'Revisar coincidencia',
    'Awaiting reply':'Esperando respuesta', 'Waiting for a reply':'Esperando respuesta', 'Reply overdue':'Respuesta vencida',
    'Check acceptance':'Verificar aceptación', 'Past cutoff':'Fecha límite vencida', 'Ready for staff review':'Listo para revisión del personal',
    'Open email draft':'Abrir borrador de correo', 'Open text draft':'Abrir borrador de texto', 'Copy':'Copiar',
    'Review draft':'Revisar borrador', 'Pallet details':'Detalles del pallet', 'Adjust cases':'Ajustar cajas',
    'Approve and draft offer':'Aprobar y preparar oferta', 'Approve and draft add-on':'Aprobar y preparar agregado',
    'Withdraw':'Retirar', 'No reply: move on':'Sin respuesta: continuar', 'Record checks':'Registrar verificaciones',
    'Confirm and continue':'Confirmar y continuar', 'Open warehouse sheet':'Abrir hoja de almacén',
    'Partner view · live reply':'Vista del socio · respuesta en vivo', 'Before warehouse release':'Antes de liberar al almacén',
    'Transport confirmed':'Transporte confirmado', 'Partner confirmed receiving space and storage':'El socio confirmó espacio y almacenamiento',
    'Warehouse pull sheet':'Hoja de preparación del almacén', 'Partner call list':'Lista de llamadas a socios',
    'Pick check':'Verificación de preparación', 'Picked':'Preparado', 'Staged':'En zona de salida', 'Initial':'Iniciales',
    'Rack':'Estante', 'Pallet':'Pallet', 'Food':'Alimento', 'Cases':'Cajas', 'Partner and handoff':'Socio y entrega',
    'Loading checks · ':'Verificaciones de carga · ', 'Open checks CSV':'Abrir CSV de verificaciones',
    'Warehouse print view':'Vista de impresión del almacén', 'Priority':'Prioridad', 'Resolved':'Resuelto', 'In progress':'En progreso',
    'Review':'Revisar', 'Save follow-up':'Guardar seguimiento', 'Mark resolved':'Marcar resuelto', 'Reopen check':'Reabrir verificación',
    'Owner initials':'Iniciales del responsable', 'Action or outcome':'Acción o resultado',
    'I verified the source and outcome with staff.':'Verifiqué la fuente y el resultado con el personal.',
    'Resolve before adding cases':'Resolver antes de agregar cajas', 'Review order':'Revisar pedido',
    'Frozen food without a recorded label date':'Alimento congelado sin fecha de etiqueta registrada',
    'Estimated or past-cutoff dates':'Fechas estimadas o posteriores a la fecha límite',
    'Partner communication':'Comunicación con socios', 'Morning review':'Revisión de la mañana', 'Files and handoff':'Archivos y entrega',
    'Printable summary':'Resumen imprimible', 'Move list CSV':'CSV de lista de movimiento', 'Drafts':'Borradores',
    'Download decisions':'Descargar decisiones', 'Load decisions':'Cargar decisiones', 'Decision CSV':'CSV de decisiones',
    'Accessibility':'Accesibilidad', 'Reset display choices':'Restablecer opciones de visualización',
    'Larger text':'Texto más grande', 'More spacing':'Más espacio', 'Higher contrast':'Mayor contraste',
    'Open offers':'Ofertas abiertas', 'confirmed':'confirmado', 'accepted':'aceptado', 'sent':'enviado', 'draft':'borrador',
    'Open':'Abierto', 'Assigned':'Asignado', 'Unplaced':'Sin destino', 'Free':'Libre', 'Committed':'Comprometido',
    'Location missing':'Ubicación no registrada', 'Check before release':'Verificar antes de liberar',
    'Order':'Pedido', 'Storage':'Almacenamiento', 'Town':'Ciudad', 'Status':'Estado', 'Partner':'Socio',
    'Days':'Días', 'Offer review':'Revisión de oferta', 'Updated plan':'Plan actualizado',
    'No confirmed placements yet. Confirm transport, receiving space and Primarius from Today before a row appears here.':'Aún no hay colocaciones confirmadas. Confirme transporte, recepción y Primarius desde Hoy antes de que aparezca una fila.',
    'No partner offers are waiting for action.':'No hay ofertas de socios esperando acción.',
    'No current offers match. Check the suggestions above for a pallet, order or hold.':'No hay ofertas actuales que coincidan. Revise las sugerencias para un pallet, pedido o verificación.',
    'Filter current-day records':'Filtrar registros del día actual', 'Current-day partner record':'Registro del socio del día actual',
    'Loading check':'Verificación de carga', 'rack unavailable':'estante no disponible', 'town unavailable':'ciudad no disponible',
    'Review a bilingual draft, then choose a recipient in your own app. ClaimFresh sends nothing.':'Revise un borrador bilingüe y elija un destinatario en su propia aplicación. ClaimFresh no envía nada.',
    'Comments never create an offer. Keep partner quantities in their original units and review the order before acting.':'Los comentarios nunca crean una oferta. Mantenga las cantidades en sus unidades originales y revise el pedido antes de actuar.'
  };

  // Static copy can share a node with quantities or a partner ID. These substitutions leave unknown values intact.
  Object.assign(T, window.cfSpanishSecondary.T, window.cfSpanishShift);
  const keys = Object.keys(T).filter(k=>k.length>=4).sort((a,b)=>b.length-a.length);
  const phrases = new RegExp('(?<![A-Za-z])(?:'+keys.map(k=>k.replace(/[.*+?^${}()|[\]\\]/g,ch=>'\\'+ch)).join('|')+')(?![A-Za-z])','g');
  const fragments = [
    [/Review (\d+) cases for /g,'Revisar $1 cajas para '],
    [/Already collecting order (\S+) at the dock today at /g,'Recoge el pedido $1 en el muelle hoy a las '],
    [/\(order already picked, so this is an add-on\)/g,'(pedido preparado, estas cajas se agregan por separado)'],
    [/Hands out food today at (.*?) to about (\d+) households/g,'Distribuye hoy a las $1 a unos $2 hogares'],
    [/About (\d+) miles from the warehouse, (\d+) minutes/g,'A unas $1 millas del almacén, $2 minutos'],
    [/within (\d+) days/g,'en un máximo de $1 días'],
    [/\(estimate\)/g,'(estimación)'],[/\brefrigerated\b/g,'refrigerado'],
    [/\bFri, Dec (\d+)/g,'vie, $1 dic'],[/\b(\d+) cases\b/g,'$1 cajas'],
    [/\(accepted (\d+) to (\d+) days before the code date\)/g,'(se acepta entre $1 y $2 días antes de la fecha de etiqueta)'],
    ...window.cfSpanishSecondary.fragments,
    [/\b(\d+) cases\b/g, '$1 cajas'], [/\b(\d+) pallets\b/g, '$1 pallets'], [/\b(\d+) offers\b/g, '$1 ofertas'],
    [/\b(\d+) days\b/g, '$1 días'], [/\b(\d+) lb\b/g, '$1 lb'], [/\banswer by\b/gi, 'responder antes de'],
    [/\bwaiting for your approval\b/gi, 'esperando su aprobación'], [/\bwaiting for a partner to answer\b/gi, 'esperando respuesta del socio'],
    [/\bneeds a person\b/gi, 'requiere una persona'], [/\bfree cases\b/gi, 'cajas libres'],
    [/\bcase(?:s)?\b/gi, match => match.toLowerCase() === 'cases' ? 'cajas' : 'caja']
  ];
  const skip = node => node.closest('textarea, input, blockquote, [data-verbatim], #cf-staff-language select, script, style, code, pre, iframe, [data-draft], .msg, #claimfresh-data');
  const convert = text => {
    if (language !== 'es') return text;
    if (Object.prototype.hasOwnProperty.call(T, text)) return T[text];
    const trimmed = text.trim();
    if (trimmed && Object.prototype.hasOwnProperty.call(T, trimmed)) {
      return text.replace(trimmed, T[trimmed]);
    }
    // Translate complete clauses before individual words within a longer label.
    let value = text.replace(phrases, match => match.includes(' ') ? T[match] : match);
    for (const [pattern, replacement] of fragments) value = value.replace(pattern, replacement);
    return value.replace(phrases, match => T[match]);
  };
  function textNodes(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {acceptNode(node) {
      return !node.nodeValue.trim() || skip(node.parentElement) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
    }});
    const nodes=[]; while (walker.nextNode()) nodes.push(walker.currentNode); return nodes;
  }
  function translate(root=document.body) {
    if (!root) return;
    translating = true;
    for (const node of textNodes(root)) {
      const old = originals.get(node);
      const source = old && old.output === node.nodeValue ? old.source : node.nodeValue;
      const output = convert(source);
      if (node.nodeValue !== output) {
        if (node.parentElement.tagName === 'OPTION' && !node.parentElement.hasAttribute('value'))
          node.parentElement.value = node.parentElement.value;
        node.nodeValue = output;
      }
      originals.set(node,{source,output});
    }
    root.querySelectorAll?.('[title],[aria-label],[placeholder]').forEach(el => {
      for (const attr of ['title','aria-label','placeholder']) {
        const current = el.getAttribute(attr); if (current === null) continue;
        const key = 'cfEn' + attr.replace(/(^|-)([a-z])/g, (_all, _dash, letter) => letter.toUpperCase());
        if (!el.dataset[key]) el.dataset[key] = current;
        el.setAttribute(attr, convert(el.dataset[key]));
      }
    });
    document.documentElement.lang = language === 'es' ? 'es' : 'en';
    document.documentElement.dataset.staffLanguage = language;
    translating = false;
  }
  function setLanguage(next) {
    language = next === 'es' ? 'es' : 'en';
    try { localStorage.setItem(KEY, language); } catch (_) {}
    const select = document.querySelector('#cf-staff-language select'); if (select) select.value=language;
    translate();
    window.dispatchEvent(new CustomEvent('cf-language', {detail:{language}}));
  }
  function selector() {
    if (document.querySelector('#cf-staff-language')) return;
    const host = document.querySelector('header'); if (!host) return;
    const label=document.createElement('label'); label.id='cf-staff-language'; label.className='cf-staff-language';
    label.innerHTML='<span class="sr-only">Staff language</span><select aria-label="Staff language"><option value="en">EN</option><option value="es">ES</option></select>';
    label.querySelector('select').value=language;
    label.querySelector('select').addEventListener('change', event => setLanguage(event.target.value));
    const settings=host.querySelector('[data-act=settings]:last-of-type');
    if (settings) host.insertBefore(label, settings); else host.append(label);
  }
  function boot() { selector(); translate(); }
  const observe = new MutationObserver(records => {
    if (translating || scheduled) return;
    if (!records.some(r => [...r.addedNodes].some(n => n.nodeType === Node.ELEMENT_NODE || n.nodeType === Node.TEXT_NODE))) return;
    scheduled=true; requestAnimationFrame(() => { scheduled=false; translate(); });
  });
  document.addEventListener('DOMContentLoaded', () => { boot(); observe.observe(document.body, {childList:true, subtree:true}); });
  window.addEventListener('cf-ready', boot);
  if (document.readyState !== 'loading') boot();
  window.ClaimFreshLanguage={get:()=>language,set:setLanguage,translate};
})();
