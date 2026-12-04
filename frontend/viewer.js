'use strict';
// แท็บเอกสารภายในหน้าเว็บ: เปิดได้หลายแท็บ ปิดได้ แชร์และดาวน์โหลดได้
(() => {
  const { api, blob, esc } = window.MJ;
  const svg = d => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>';
  const ICON = {
    close: 'M7 7l10 10M17 7L7 17', share: 'M12 15V3M8 7l4-4 4 4M6 11H4v10h16V11h-2', download: 'M12 3v12M7 11l5 5 5-5M4 20h16',
    history: 'M4 12a8 8 0 1 0 3-6.2M4 4v4h4M12 8v5l3 2', plus: 'M12 5v14M5 12h14', minus: 'M5 12h14', chat: 'M4 5h16v11H9l-5 4z', doc: 'M7 3h7l4 4v14H7zM14 3v4h4',
  };
  let tabs = [], active = null, host = null;
  let chats = [], chatKey = null, handlers = null;  // แท็บบทสนทนา หน้าแชตเป็นผู้ดูแล
  const bar = document.createElement('div');
  bar.className = 'doctabs';
  bar.setAttribute('role', 'tablist');
  bar.setAttribute('aria-label', 'แท็บแชตและเอกสาร');

  const tabHtml = (selected, attrs, icon, title, closeAttr, dot) =>
    '<span class="doctab' + (selected ? ' on' : '') + '"><button type="button" role="tab" aria-selected="' + selected + '" ' + attrs + ' title="' + esc(title) + '">' + svg(icon) + '<span>' + esc(title) + '</span>' +
    (dot ? '<i class="tab-dot" aria-label="อาจารย์ตอบแล้ว"></i>' : '') + '</button>' +
    (closeAttr ? '<button type="button" class="doctab-close" ' + closeAttr + ' aria-label="ปิดแท็บ ' + esc(title) + '">' + svg(ICON.close) + '</button>' : '') + '</span>';

  function paint() {
    bar.innerHTML = chats.map(c => tabHtml(active === null && c.key === chatKey, 'data-chat="' + c.key + '"', ICON.chat, c.title, chats.length > 1 ? 'data-chatclose="' + c.key + '"' : '', c.dot)).join('') +
      '<button type="button" class="tab-add" data-add aria-label="เปิดแชตใหม่" title="เปิดแชตใหม่">' + svg(ICON.plus) + '</button>' +
      tabs.map(t => tabHtml(t.id === active, 'data-tab="' + t.id + '"', ICON.doc, t.title, 'data-close="' + t.id + '"')).join('') +
      '<button type="button" class="tab-add history" data-history aria-label="ประวัติแชต" title="ประวัติแชต">' + svg(ICON.history) + '</button>';
    host?.classList.toggle('reading', active !== null);
    tabs.forEach(t => { t.el.hidden = t.id !== active; });
  }

  const reveal = () => bar.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });

  bar.onclick = e => {
    const b = e.target.closest('button');
    if (!b) return;
    if ('add' in b.dataset) { active = null; handlers.add(); return reveal(); }
    if ('history' in b.dataset) return handlers.history();
    if (b.dataset.chatclose) return handlers.close(Number(b.dataset.chatclose));
    if (b.dataset.chat) { active = null; paint(); return handlers.select(Number(b.dataset.chat)); }
    if (b.dataset.close) return close(Number(b.dataset.close));
    active = Number(b.dataset.tab);
    paint();
  };

  function close(id) {
    const index = tabs.findIndex(t => t.id === id);
    if (index < 0) return;
    const [tab] = tabs.splice(index, 1);
    tab.watch?.disconnect();
    tab.urls.forEach(URL.revokeObjectURL);
    tab.el.remove();
    if (active === id) active = tabs[Math.min(index, tabs.length - 1)]?.id ?? null;
    paint();
  }

  const toPage = (tab, page) => {
    const target = tab.el.querySelector('[data-page="' + page + '"]');
    if (target) tab.body.scrollTo({ top: target.offsetTop - 10 });
  };

  function open(id, page = 1) {
    if (!host) return;
    let tab = tabs.find(t => t.id === id);
    if (tab) { active = id; paint(); toPage(tab, page); return; }
    tab = { id, title: 'กำลังเปิด…', urls: [], el: document.createElement('section') };
    tab.el.className = 'docview';
    tab.el.setAttribute('role', 'tabpanel');
    tab.el.innerHTML = window.MJ.loader('กำลังเปิดเอกสาร');
    tabs.push(tab);
    host.append(tab.el);
    active = id;
    paint();
    load(tab, page);
  }

  async function load(tab, page) {
    let info;
    try { info = await api('/documents/' + tab.id + '/view'); }
    catch (error) { tab.title = 'เปิดไม่ได้'; tab.el.innerHTML = '<p class="doc-loading">' + esc(error.message) + '</p>'; paint(); return; }
    if (!tabs.includes(tab)) return;
    tab.title = info.title;
    const paged = info.kind === 'pdf' || info.kind === 'image';
    tab.el.innerHTML = '<header class="doc-tools"><div class="doc-title"><b>' + esc(info.title) + '</b><small>' + esc(info.course_name) + '<span class="where"></span></small></div>' +
      (paged ? '<span class="zoom"><button type="button" data-zoom="-1" aria-label="ย่อ">' + svg(ICON.minus) + '</button><button type="button" data-zoom="1" aria-label="ขยาย">' + svg(ICON.plus) + '</button></span>' : '') +
      (info.has_file ? '<button type="button" class="tool share">' + svg(ICON.share) + '<span>แชร์</span></button><button type="button" class="tool save">' + svg(ICON.download) + '<span>ดาวน์โหลด</span></button>' : '') +
      '</header><p class="doc-note" role="status"></p><div class="doc-body"><div class="doc-pages"></div></div>';
    tab.body = tab.el.querySelector('.doc-body');
    const pages = tab.el.querySelector('.doc-pages'), note = tab.el.querySelector('.doc-note'), where = tab.el.querySelector('.where');
    if (info.filename === 'note.txt') note.textContent = 'โน้ตจากอาจารย์';
    else if (!info.has_file) note.textContent = 'เอกสารนี้อัปโหลดก่อนระบบเก็บไฟล์ต้นฉบับ จึงแสดงได้เฉพาะข้อความ และยังแชร์หรือดาวน์โหลดไม่ได้';
    else if (info.kind === 'pptx') note.textContent = 'สไลด์แสดงเป็นข้อความ กดดาวน์โหลดหรือแชร์เพื่อเปิดไฟล์จริง';

    if (paged) {
      for (let n = 1; n <= info.pages; n++) pages.insertAdjacentHTML('beforeend', '<figure class="doc-page waiting" data-page="' + n + '"><figcaption>หน้า ' + n + '</figcaption></figure>');
      tab.watch = new IntersectionObserver(entries => entries.forEach(async entry => {
        const figure = entry.target;
        if (!entry.isIntersecting || figure.dataset.loaded) return;
        figure.dataset.loaded = '1';
        try {
          const url = URL.createObjectURL(await blob('/documents/' + tab.id + '/pages/' + figure.dataset.page));
          tab.urls.push(url);
          const img = new Image();
          img.alt = info.title + ' หน้า ' + figure.dataset.page;
          img.onload = () => {
            // หน้าเหนือจุดที่ดูอยู่สูงขึ้นเมื่อโหลด ต้องเลื่อนชดเชยไม่ให้ตำแหน่งกระโดด
            const before = figure.offsetHeight, above = figure.offsetTop < tab.body.scrollTop;
            figure.classList.remove('waiting');
            if (above) tab.body.scrollTop += figure.offsetHeight - before;
          };
          img.src = url;
          figure.prepend(img);
        } catch { delete figure.dataset.loaded; }
      }), { root: tab.body, rootMargin: '900px 0px' });
      pages.querySelectorAll('.doc-page').forEach(f => tab.watch.observe(f));
      const indicate = () => {
        const middle = tab.body.scrollTop + tab.body.clientHeight / 3;
        const current = [...pages.children].filter(f => f.offsetTop <= middle).pop() || pages.firstElementChild;
        where.textContent = ' · หน้า ' + current.dataset.page + ' จาก ' + info.pages;
      };
      tab.body.onscroll = indicate;
      let zoom = 1;
      tab.el.querySelectorAll('[data-zoom]').forEach(b => {
        b.onclick = () => { zoom = Math.min(2.5, Math.max(0.5, zoom + 0.25 * Number(b.dataset.zoom))); pages.style.width = (zoom * 100) + '%'; pages.style.maxWidth = (900 * zoom) + 'px'; };
      });
      toPage(tab, page);
      indicate();
    } else {
      pages.innerHTML = (info.text || []).map(p => '<article class="doc-text" data-page="' + p.page + '"><small>' + (info.kind === 'pptx' ? 'สไลด์ ' : 'หน้า ') + p.page + '</small><p>' + esc(p.text) + '</p></article>').join('') || '<p class="doc-loading">ไม่มีข้อความ</p>';
      toPage(tab, page);
    }

    if (info.has_file) {
      // โหลดไฟล์รอไว้ เพราะ iPad และ iPhone ให้เปิดหน้าแชร์ได้เฉพาะทันทีหลังแตะ
      let file = null, failed = '';
      const name = info.filename.split('/').pop();
      const ready = blob('/documents/' + tab.id + '/file').then(data => { file = new File([data], name, { type: data.type }); }).catch(e => { failed = e.message; });
      const save = () => {
        const url = URL.createObjectURL(file), a = document.createElement('a');
        a.href = url; a.download = name; document.body.append(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
      };
      const withFile = async action => {
        if (!file) { note.textContent = 'กำลังเตรียมไฟล์…'; await ready; if (!file) { note.textContent = failed; return; } note.textContent = ''; }
        action();
      };
      tab.el.querySelector('.save').onclick = () => withFile(save);
      tab.el.querySelector('.share').onclick = () => withFile(async () => {
        if (!navigator.canShare?.({ files: [file] })) {
          note.textContent = 'เบราว์เซอร์นี้ส่งไฟล์ผ่านหน้าแชร์ไม่ได้ (ต้องเปิดผ่าน https หรือ localhost) ใช้ปุ่มดาวน์โหลดแทนได้';
          return;
        }
        try { await navigator.share({ files: [file], title: info.title }); note.textContent = ''; }
        catch (error) { if (error.name !== 'AbortError') note.textContent = 'ไฟล์พร้อมแล้ว แตะ “แชร์” อีกครั้ง'; }
      });
    }
    paint();
  }

  // รายการเอกสารของวิชา เปิดจากปุ่มบนหัวแชต
  async function library(courseId, courseName) {
    const dialog = document.querySelector('#modal'), body = document.querySelector('#modalbody');
    body.innerHTML = '<h2>เอกสารของวิชา' + esc(courseName) + '</h2>' + window.MJ.loader('กำลังหาเอกสาร');
    dialog.showModal();
    try {
      const docs = await api('/courses/' + courseId + '/library');
      body.lastElementChild.outerHTML = docs.length ? '<ul class="lib-list">' + docs.map(d => '<li><button type="button" data-id="' + d.id + '">' + svg(ICON.doc) + '<span><b>' + esc(d.title) + '</b><small>' + (d.pages || 1) + ' หน้า</small></span></button></li>').join('') + '</ul>' : '<p class="muted">วิชานี้ยังไม่มีเอกสาร</p>';
      body.querySelectorAll('[data-id]').forEach(b => { b.onclick = () => { dialog.close(); open(Number(b.dataset.id)); }; });
    } catch (error) { body.lastElementChild.textContent = error.message; }
  }

  window.MJDocs = {
    open, library,
    showChat() { active = null; paint(); },
    // หน้าแชตวาดใหม่ทุกครั้งที่กลับมา จึงย้ายแท็บที่เปิดค้างไว้เข้าไปใหม่
    mount(container, chatHandlers) {
      host = container; handlers = chatHandlers;
      host.prepend(bar);
      tabs.forEach(t => host.append(t.el));
      paint();
    },
    chats(list, key) {
      const moved = key !== chatKey;
      chats = list; chatKey = key;
      paint();
      if (moved) reveal();
    },
    reset() { [...tabs].forEach(t => close(t.id)); active = null; chats = []; window.MJChats?.reset(); },
  };
})();
