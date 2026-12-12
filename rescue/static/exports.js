/* Export refresh dialog. It stages a preview and waits for staff confirmation. */
(function () {
  'use strict';
  let dialog, chosen = [], preview = null, requestBody = null;

  function make(tag, attributes, text) {
    const node = document.createElement(tag);
    Object.entries(attributes || {}).forEach(([key, value]) => node.setAttribute(key, value));
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function clear(node) { node.replaceChildren(); return node; }

  function message(text, kind) {
    const target = dialog.querySelector('[data-export-message]');
    target.className = 'note' + (kind ? ' ' + kind : '');
    target.textContent = text;
    target.hidden = !text;
  }

  function filesLabel() {
    const target = dialog.querySelector('[data-export-files]');
    target.textContent = chosen.length
      ? `${chosen.length} CSV file${chosen.length === 1 ? '' : 's'} selected · files are identified from their columns`
      : 'Choose the six current export files. Filenames do not matter.';
  }

  function resetPreview() {
    preview = null;
    requestBody = null;
    clear(dialog.querySelector('[data-export-preview]')).hidden = true;
    dialog.querySelector('[data-export-apply]').hidden = true;
  }

  async function bodyForPreview() {
    return {
      files: await Promise.all(chosen.map(async file => ({name: file.name, text: await file.text()}))),
      version: S && S.version,
      day: dialog.querySelector('[data-export-day]').value || ''
    };
  }

  function previewSummary(result) {
    const area = clear(dialog.querySelector('[data-export-preview]'));
    area.hidden = false;
    const intro = make('p', {class: 'small'}, `Preview for ${result.day} · ${Number(result.pallets || 0).toLocaleString()} pallets · ${Number(result.cases || 0).toLocaleString()} cases uncommitted in the export, including stock outside the planning window.`);
    area.append(intro);
    const list = make('ul', {class: 'small'});
    (result.exports || []).forEach(item => list.append(make('li', {}, `${item.kind} · ${Number(item.rows || 0).toLocaleString()} rows`)));
    area.append(list);
    if (result.changes && result.changes.length) {
      const changes = make('p', {class: 'small'}, 'What will change');
      const changeList = make('ul', {class: 'small'});
      result.changes.forEach(item => changeList.append(make('li', {}, item)));
      area.append(changes, changeList);
    }
    if (result.blockers && result.blockers.length) {
      const blockers = make('p', {class: 'small'}, 'Review before applying');
      const blockerList = make('ul', {class: 'small'});
      result.blockers.forEach(item => blockerList.append(make('li', {}, item)));
      area.append(blockers, blockerList);
    }
  }

  async function previewExports() {
    if (chosen.length!==6) return message('Choose all six export files together.', 'warn');
    if (chosen.some(f=>f.size>20*1024**2) || chosen.reduce((sum,f)=>sum+f.size,0)>32*1024**2) return message('Choose CSVs under 20 MB each and 32 MB combined.', 'warn');
    const button = dialog.querySelector('[data-export-preview-button]');
    const inputs = dialog.querySelectorAll('input');
    inputs.forEach(input=>input.disabled=true);
    button.disabled = true;
    message('Checking the exports. The active plan stays unchanged.', '');
    resetPreview();
    try {
      const draft = await bodyForPreview();
      requestBody = draft;
      const result = await api('/api/exports/preview', requestBody);
      if (requestBody !== draft) return;
      if (result.error) throw new Error(result.error);
      preview = result;
      previewSummary(result);
      dialog.querySelector('[data-export-apply]').hidden = !!result.blockers?.length;
      message(result.blockers?.length ? 'Resolve the conflicts below. The plan is unchanged.' : 'Preview ready. Review the totals before applying.', '');
    } catch (error) {
      message(error.message || 'Could not check these exports.', 'warn');
    } finally {
      dialog.querySelectorAll('input').forEach(input=>input.disabled=false);
      button.disabled = false;
    }
  }

  async function applyExports() {
    if (!preview || !requestBody) return;
    const button = dialog.querySelector('[data-export-apply]');
    button.disabled = true;
    message('Applying approved exports. The page will reload when ready.', '');
    try {
      const result = await api('/api/exports/apply', {...requestBody, token: preview.token});
      if (result.error || !result.ok) throw new Error(result.error || 'The export refresh was not applied.');
      location.reload();
    } catch (error) {
      message(error.message || 'Could not apply these exports.', 'warn');
      dialog.querySelectorAll('input').forEach(input=>input.disabled=false);
      button.disabled = false;
    }
  }

  function createDialog() {
    if (dialog) return dialog;
    dialog = make('dialog', {'aria-label': 'Update plan from CSV exports', 'data-export-dialog': ''});
    dialog.style.cssText = 'max-width:620px;width:calc(100% - 28px);padding:18px';
    const top = make('div', {class: 'row'});
    top.append(make('h2', {}, 'Update plan from exports'), make('span', {class: 'grow'}));
    const close = make('button', {type: 'button', class: 'btn small'}, 'Close');
    close.addEventListener('click', () => dialog.close());
    top.append(close);
    const explanation = make('p', {class: 'small dim'}, 'Synthetic data only. Approved files are saved on this server. Upload the current inventory, partners, distribution calendar, orders, delivery sheets and store-pickup exports. ClaimFresh identifies them from their columns. This creates a preview first. It does not write to Primarius, send messages or replace the active plan until staff apply it.');
    const input = make('input', {type: 'file', accept: '.csv,text/csv', multiple: ''});
    input.style.cssText = 'width:100%;margin:8px 0';
    input.addEventListener('change', () => {
      chosen = Array.from(input.files || []);
      filesLabel(); resetPreview(); message('', '');
    });
    const files = make('p', {'data-export-files': '', class: 'small dim'});
    const dayLabel = make('label', {class: 'small'}, 'Planning date from these exports, if known');
    const day = make('input', {type: 'date', 'data-export-day': ''});
    day.addEventListener('change', resetPreview);
    day.style.marginLeft = '8px'; dayLabel.append(day);
    const note = make('p', {'data-export-message': '', class: 'note', hidden: ''});
    const results = make('section', {'data-export-preview': '', class: 'box', hidden: ''});
    const actions = make('div', {class: 'row', style: 'margin-top:14px'});
    const check = make('button', {type: 'button', class: 'btn secondary', 'data-export-preview-button': ''}, 'Check exports');
    check.addEventListener('click', previewExports);
    const apply = make('button', {type: 'button', class: 'btn primary', 'data-export-apply': '', hidden: ''}, 'Apply approved exports');
    apply.addEventListener('click', applyExports);
    actions.append(check, apply);
    dialog.append(top, explanation, input, files, dayLabel, note, results, actions);
    document.body.append(dialog);
    filesLabel();
    return dialog;
  }

  window.openExports = function openExports() {
    const box = createDialog();
    resetPreview(); message('', '');
    box.showModal();
  };

  function installSettingsButton() {
    const preferences = document.getElementById('preferences');
    if (!preferences || preferences.querySelector('[data-export-open]')) return;
    const row = preferences.querySelector('.row:last-of-type') || preferences;
    const button = make('button', {type: 'button', class: 'btn small', 'data-export-open': ''}, 'Update exports');
    button.addEventListener('click', window.openExports);
    row.append(button);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', installSettingsButton);
  else installSettingsButton();
}());
