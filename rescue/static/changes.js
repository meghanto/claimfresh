/* Render only evidence-backed order-line changes in an existing offer. */
(() => {
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const count = value => value === null || value === undefined ? '—' : String(value);
  const label = {added:'Added', reduced:'Reduced', removed:'Removed', short:'Short at pick'};
  if (!document.getElementById('cf-order-change-style')) {
    const style = document.createElement('style');
    style.id = 'cf-order-change-style';
    style.textContent = '.order-changes{margin-top:8px}.order-changes summary{cursor:pointer;font-weight:650}.order-changes p{margin:7px 0}.order-changes table{border-collapse:collapse;width:100%;font-size:13px}.order-changes th,.order-changes td{padding:5px 6px;border-top:1px solid #c5dbd5;text-align:left;vertical-align:top}.order-changes td:not(:first-child),.order-changes th:not(:first-child){text-align:right;white-space:nowrap}.order-changes small{color:var(--dim)}';
    document.head.append(style);
  }
  window.orderDifferences = orderNo => {
    const change = S?.order_changes?.[orderNo];
    if (!change) return '';
    const notification = change.notification.join(', ');
    return `<details class="order-changes"><summary>${escape(change.summary)} · review before adding food</summary>
      <p class="small">Partner notification in export · ${escape(notification)}. This is not a delivery confirmation.</p>
      <table><thead><tr><th>Line</th><th>Ordered</th><th>Released</th><th>Picked</th></tr></thead><tbody>${change.lines.map(line => `<tr>
        <td><b>${escape(label[line.kind])}</b> · ${escape(line.item)}${line.reason ? `<br><small>${escape(line.reason)}</small>` : ''}</td>
        <td>${count(line.ordered)}</td><td>${count(line.released)}</td><td>${count(line.picked)}</td></tr>`).join('')}</tbody></table>
      ${change.has_addition ? '<p class="small">A warehouse addition may come from a comment. Verify it in Primarius before offering an add-on.</p>' : ''}
    </details>`;
  };
})();
