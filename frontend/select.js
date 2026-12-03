'use strict';
// แทนหน้าตา <select> ทุกตัวด้วยเมนูของระบบ ตัว select เดิมยังอยู่และส่ง change ตามปกติ
(() => {
  const CHEVRON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  const CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  const native = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
  let open = null, serial = 0;

  function close(focus) {
    if (!open) return;
    const { menu, button } = open;
    open = null;
    menu.remove();
    button.setAttribute('aria-expanded', 'false');
    if (focus && button.isConnected) button.focus({ preventScroll: true });
  }

  function place(menu, button) {
    const box = button.getBoundingClientRect();
    const below = innerHeight - box.bottom - 12, above = box.top - 12;
    const up = below < Math.min(menu.scrollHeight, 220) && above > below;
    menu.style.minWidth = box.width + 'px';
    menu.style.maxHeight = Math.min(320, up ? above : below) + 'px';
    menu.style.left = Math.max(8, Math.min(box.left, innerWidth - menu.offsetWidth - 8)) + 'px';
    menu.style.top = (up ? box.top - menu.offsetHeight - 6 : box.bottom + 6) + 'px';
    menu.classList.toggle('up', up);
  }

  function show(select, button) {
    close();
    const menu = document.createElement('div');
    menu.className = 'dd-menu';
    menu.id = button.getAttribute('aria-controls');
    menu.setAttribute('role', 'listbox');
    [...select.options].forEach((option, index) => {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'dd-option';
      item.setAttribute('role', 'option');
      item.setAttribute('aria-selected', String(index === select.selectedIndex));
      item.tabIndex = -1;
      const text = document.createElement('span');
      text.textContent = option.textContent;
      item.append(text);
      item.insertAdjacentHTML('beforeend', CHECK);
      item.onclick = () => {
        const changed = select.selectedIndex !== index;
        native.set.call(select, option.value);
        sync(select, button);
        close(true);
        if (changed) select.dispatchEvent(new Event('change', { bubbles: true }));
      };
      menu.append(item);
    });
    // ในกล่อง dialog ต้องวางไว้ข้างใน ไม่งั้นถูกบัง
    (button.closest('dialog') || document.body).append(menu);
    open = { menu, button };
    button.setAttribute('aria-expanded', 'true');
    place(menu, button);
    const current = menu.children[Math.max(select.selectedIndex, 0)];
    current?.focus({ preventScroll: true });
    current?.scrollIntoView({ block: 'nearest' });
  }

  const sync = (select, button) => { button.firstChild.textContent = select.options[select.selectedIndex]?.textContent || ''; };

  function enhance(select) {
    if (select.dataset.dd || select.multiple) return;
    select.dataset.dd = '1';
    select.classList.add('dd-native');
    select.tabIndex = -1;
    select.setAttribute('aria-hidden', 'true');
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'dd-button';
    button.setAttribute('aria-haspopup', 'listbox');
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-controls', 'dd-' + (++serial));
    const label = select.getAttribute('aria-label') || [...(select.closest('label')?.childNodes || [])]
      .filter(n => n !== select).map(n => n.textContent).join(' ').trim();
    button.innerHTML = '<span></span>' + CHEVRON;
    select.after(button);
    sync(select, button);
    if (label) button.setAttribute('aria-label', label + ': ' + button.textContent);
    select.addEventListener('change', () => { sync(select, button); if (label) button.setAttribute('aria-label', label + ': ' + button.textContent); });
    // โค้ดที่ตั้งค่า select.value โดยตรง ป้ายบนปุ่มต้องตามด้วย
    Object.defineProperty(select, 'value', { configurable: true, get() { return native.get.call(this); }, set(v) { native.set.call(this, v); sync(this, button); } });
    button.onclick = () => (open?.button === button ? close() : show(select, button));
    button.onkeydown = e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); show(select, button); } };
  }

  document.addEventListener('pointerdown', e => { if (open && !open.menu.contains(e.target) && !open.button.contains(e.target)) close(); }, true);
  document.addEventListener('keydown', e => {
    if (!open) return;
    const items = [...open.menu.children], at = items.indexOf(document.activeElement);
    const go = i => { e.preventDefault(); items[(i + items.length) % items.length].focus(); };
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); }
    else if (e.key === 'ArrowDown') go(at + 1);
    else if (e.key === 'ArrowUp') go(at - 1);
    else if (e.key === 'Home') go(0);
    else if (e.key === 'End') go(-1);
    else if (e.key === 'Tab') close();
  }, true);
  addEventListener('scroll', e => { if (open && !open.menu.contains(e.target)) close(); }, true);
  addEventListener('resize', () => close());
  addEventListener('hashchange', () => close());

  // หน้าเว็บวาดด้วย innerHTML จึงคอยจับ select ที่เกิดใหม่
  new MutationObserver(() => {
    document.querySelectorAll('select:not([data-dd])').forEach(enhance);
    if (open && !open.button.isConnected) close();
  }).observe(document.body, { childList: true, subtree: true });
  document.querySelectorAll('select').forEach(enhance);
})();
