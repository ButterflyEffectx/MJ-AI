'use strict';
(() => {
  const { api, esc, upload: sendFile } = window.MJ;
  const ACCEPT = /\.(pdf|pptx|jpe?g|png)$/i;
  const line = d => '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>';
  const UPLOAD = 'M12 16V4M7 9l5-5 5 5M4 16v4h16v-4', TRASH = 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13', CHEVRON = 'M6 9l6 6 6-6', PLUS = 'M12 5v14M5 12h14';
  const fileKind = name => { const ext = (name.split('.').pop() || '').toLowerCase(); return ext === 'pdf' ? ['pdf', 'PDF'] : ext === 'pptx' ? ['pptx', 'PPT'] : ext === 'txt' ? ['note', 'โน้ต'] : ['image', 'IMG']; };
  const PENCIL = 'M4 20h4L19 9l-4-4L4 16v4zM13.500 6.500l4 4', BOOK = 'M4 5a2 2 0 012-2h13v15H6a2 2 0 00-2 2V5zM4 20a2 2 0 002 1h13';
  const NOTE_TEMPLATES = {
    'สอบกลางภาค': 'สอบกลางภาค\nออกบท: \nวันที่สอบ: \nเวลา: \nห้องสอบ: ',
    'สอบปลายภาค': 'สอบปลายภาค\nออกบท: \nวันที่สอบ: \nเวลา: \nห้องสอบ: ',
    'ส่งงาน': 'งาน: \nกำหนดส่ง: \nส่งที่: \nส่งช้าได้หรือไม่: ',
    'ประกาศทั่วไป': '',
  };
  // กล่องโต้ตอบอยู่นอกหน้า การวาดหน้าใหม่ทุก 3 วินาทีจะได้ไม่ลบสิ่งที่กำลังพิมพ์
  function dialog(title, subtitle, symbol, body, action, submit) {
    document.querySelector('.mj-dialog')?.remove();
    const box = document.createElement('dialog');
    box.className = 'mj-dialog';
    box.setAttribute('aria-label', title);
    box.innerHTML = '<form><header><span class="mark">' + line(symbol) + '</span><div><h2>' + title + '</h2><p>' + subtitle + '</p></div><button type="button" class="x" aria-label="ปิด">×</button></header>' +
      '<div class="body">' + body + '<p class="problem" role="alert"></p></div><footer><button type="button" class="btn secondary" data-close>ยกเลิก</button><button class="btn">' + action + '</button></footer></form>';
    document.body.append(box);
    const form = box.querySelector('form'), problem = box.querySelector('.problem'), button = form.querySelector('footer .btn:not(.secondary)');
    box.querySelector('.x').onclick = box.querySelector('[data-close]').onclick = () => box.close();
    box.addEventListener('close', () => box.remove());
    form.onsubmit = async e => {
      e.preventDefault();
      button.disabled = true; problem.textContent = '';
      try { await submit(new FormData(form)); box.close(); }
      catch (error) { problem.textContent = error.message; button.disabled = false; }
    };
    box.showModal();
    return box;
  }
  const badge = name => { const [kind, label] = fileKind(name); return '<span class="file-badge ' + kind + '">' + label + '</span>'; };
  const size = bytes => bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(bytes / 1024)) + ' KB';
  // คิวอัปโหลดอยู่นอกหน้า เปลี่ยนเมนูแล้วกลับมายังเห็นความคืบหน้า
  const queue = [];
  const thumbs = new Map();  // ภาพหน้าแรกที่โหลดแล้ว
  let queueSeq = 0, uploading = false, repaint = () => {};

  async function drain() {
    if (uploading) return;
    uploading = true;
    let item;
    while ((item = queue.find(q => q.state === 'waiting'))) {
      item.state = 'sending'; repaint();
      try {
        await sendFile('/courses/' + item.course + '/documents', item.file, percent => {
          item.percent = percent;
          const row = document.querySelector('[data-q="' + item.id + '"]');
          if (row) { row.querySelector('.bar i').style.width = percent + '%'; row.querySelector('.q-state').textContent = percent < 100 ? 'กำลังส่ง ' + percent + '%' : 'กำลังบันทึก'; }
        });
        queue.splice(queue.indexOf(item), 1);
      } catch (error) { item.state = 'error'; item.error = error.message; }
      repaint(true);
    }
    uploading = false;
  }
  const icon = name => '<img class="staff-icon" src="assets/icons/' + name + '.svg" alt="">';
  const heading = (title, sub) => '<div class="heading"><div><h1>' + title + '</h1><p>' + sub + '</p></div></div>';
  const empty = (title, body) => '<div class="staff-empty"><strong>' + title + '</strong><p>' + body + '</p></div>';
  const date = at => at ? new Date(at).toLocaleDateString('th-TH', { day: 'numeric', month: 'short' }) + ' ' + new Date(at).toLocaleTimeString('th-TH', { hour: '2-digit', minute: '2-digit' }) : '';
  const statLabels = [['total', 'คำถามทั้งหมด'], ['ai', 'AI ตอบเอง'], ['kb', 'ตอบจากคลัง'], ['escalated', 'ส่งต่ออาจารย์']];
  const docStatus = { processing: 'กำลังอ่าน', ready: 'พร้อมใช้', failed: 'อ่านไม่สำเร็จ' };

  window.staffPage = (me, view, root, courseId, reloadMe) => {
    const admin = me.role === 'admin';
    if (admin) view = 'inbox';
    let courses = me.courses, course = courses.find(c => c.id === courseId)?.id ?? courses[0]?.id;
    let notify = '', docTab = 'docs', status = 'pending', filter = '', selected = null, note = '', search = '';
    const opened = new Set();
    let tickets = [], docs = [], kb = [], lessons = [], stats = [], alive = true, last = '';
    const drafts = {};

    async function fetchData() {
      if (view === 'inbox') { tickets = await api('/escalations?status=all'); notify = await window.MJApp.status('staff'); }
      else if (view === 'stats') stats = await Promise.all(courses.map(c => api('/stats/course/' + c.id).then(s => ({ ...c, ...s }))));
      else if (course) {
        if (docTab === 'docs') [docs, lessons] = await Promise.all([api('/courses/' + course + '/documents'), api('/courses/' + course + '/chapters')]);
        else kb = await api('/courses/' + course + '/knowledge');
        // แถบตัวเลขด้านบน (หัวข้อ 9)
      }
      if (view === 'inbox' && !admin) stats = await Promise.all(courses.map(c => api('/stats/course/' + c.id)));
    }

    async function refresh(force) {
      if (!alive) return;
      try { await fetchData(); } catch (error) { note = error.message; force = true; }
      if (!alive) return;
      const snapshot = JSON.stringify([tickets, docs, kb, lessons, stats, notify]);
      // วาดใหม่เฉพาะเมื่อข้อมูลเปลี่ยน และไม่ขัดจังหวะคนที่กำลังพิมพ์
      if (force || (snapshot !== last && !root.querySelector('textarea:focus,input:focus') && !document.querySelector('.dd-menu'))) { last = snapshot; render(); }
    }

    const metrics = totals => '<div class="staff-metrics">' + statLabels.map(([k, label]) =>
      '<div class="panel"><span>' + label + '</span><strong>' + totals.reduce((a, s) => a + (s[k] || 0), 0) + '</strong></div>').join('') + '</div>';

    function courseView() {
      let html = heading('วิชาของฉัน', 'จัดการเอกสารประกอบการสอนและคำตอบที่บันทึกไว้') +
        '<div class="course-pills" role="group" aria-label="เลือกรายวิชา">' +
        courses.map(c => '<button type="button" class="course-pill" data-pick="' + c.id + '" aria-pressed="' + (c.id === course) + '"><b>' + esc(c.name) + '</b><small>' + esc(c.code) + '</small></button>').join('') +
        '<button type="button" class="course-pill add" data-act="add">' + line(PLUS) + '<b>สร้างวิชา</b></button></div>';
      if (!course) return html;
      html += '<div class="staff-tabs"><button data-tab="docs" aria-pressed="' + (docTab === 'docs') + '">เอกสารประกอบการสอน</button><button data-tab="kb" aria-pressed="' + (docTab === 'kb') + '">คลังถาม–ตอบ</button></div>';
      if (docTab === 'kb') return html + '<section class="panel staff-section"><h2>คำตอบในคลัง (' + kb.length + ')</h2>' + (kb.length ? kb.map(k =>
        '<details class="staff-kb" data-kb="' + k.id + '"><summary>' + esc(k.question) + '</summary><small class="muted">ถูกใช้ตอบ ' + k.times_used + ' ครั้ง</small>' +
        '<form class="staff-form" data-form="kb" data-id="' + k.id + '"><textarea name="answer" rows="4" class="field" maxlength="3000" required aria-label="คำตอบ">' + esc(k.answer) + '</textarea><div class="staff-controls"><button class="btn">บันทึกการแก้ไข</button><button type="button" class="btn danger" data-forget="' + k.id + '">ลบคำตอบนี้</button></div></form></details>').join('')
        : empty('ยังไม่มีคำตอบในคลัง', 'เมื่อคุณตอบคำถามของวิชานี้ คำตอบจะปรากฏที่นี่')) + '</section>';
      return html + docsView();
    }

    function queueView() {
      const mine = queue.filter(q => q.course === course);
      return mine.length ? '<ul class="upload-queue">' + mine.map(q => '<li data-q="' + q.id + '" class="' + q.state + '">' + badge(q.file.name) +
        '<div><b>' + esc(q.file.name) + '</b><small><span class="q-state">' + (q.state === 'error' ? esc(q.error) : q.state === 'waiting' ? 'รอคิว' : 'กำลังส่ง ' + q.percent + '%') + '</span> · ' + size(q.file.size) + '</small>' +
        (q.state === 'error' ? '' : '<span class="bar"><i style="width:' + q.percent + '%"></i></span>') + '</div>' +
        (q.state === 'error' || q.state === 'waiting' ? '<button type="button" class="icon-btn" data-dismiss="' + q.id + '" aria-label="เอาออกจากคิว">×</button>' : '') + '</li>').join('') + '</ul>' : '';
    }

    // แผ่นเอกสารพร้อมป้ายชนิดไฟล์ ถ้าไม่มีภาพหน้าแรกใช้ข้อความต้นเอกสารแทน
    function paper(d) {
      const [kind, label] = fileKind(d.filename), src = thumbs.get(d.id);
      const inside = d.has_thumbnail ? '<img alt="" data-thumb="' + d.id + '"' + (src ? ' src="' + src + '"' : '') + '>'
        : '<span class="paper-text">' + (d.snippet ? esc(d.snippet) : '<i></i><i></i><i></i><i></i>') + '</span>';
      return '<button type="button" class="paper ' + kind + (d.has_thumbnail ? ' real' : '') + '"' + (d.has_thumbnail ? ' data-preview="' + d.id + '" aria-label="ดูหน้าแรกของ ' + esc(d.title) + '"' : ' tabindex="-1" aria-hidden="true"') +
        '><span class="sheet">' + inside + '</span><span class="file-tag">' + label + '</span></button>';
    }

    async function loadThumbs() {
      for (const d of docs.filter(d => d.has_thumbnail && !thumbs.has(d.id))) {
        thumbs.set(d.id, '');
        try { thumbs.set(d.id, (await api('/documents/' + d.id + '/thumbnail')).src); }
        catch { thumbs.delete(d.id); continue; }
        const img = root.querySelector('[data-thumb="' + d.id + '"]');
        if (img) img.src = thumbs.get(d.id);
      }
    }

    function preview(id) {
      const doc = docs.find(d => d.id === id), src = thumbs.get(id);
      if (!doc || !src) return;
      document.querySelector('#modalbody').innerHTML = '<h2 class="preview-title">' + esc(doc.title) + '</h2><img class="preview-page" src="' + src + '" alt="หน้าแรกของเอกสาร">';
      document.querySelector('#modal').showModal();
    }

    function noticeSummary(o) {
      if (o?.kind !== 'notice' || !o.cross?.length) return '';
      return o.cross.map(e => (e.exam === 'midterm' ? 'กลางภาค ' : 'ปลายภาค ') + e.keys.length + ' บท').join(', ');
    }

    // ประกาศสอบ: บทที่ออกสอบอยู่ในเอกสารอื่น ให้ติ๊กแก้ได้
    function noticeView(d) {
      const chosen = exam => d.outline.cross?.find(e => e.exam === exam)?.keys || [];
      const group = (exam, title) => '<fieldset><legend>' + title + '</legend>' + lessons.map(c => '<label class="scope-check"><input type="checkbox" name="' + exam + '" value="' + esc(c.key) + '"' + (chosen(exam).includes(c.key) ? ' checked' : '') + '><span>' + esc(c.label) + '</span></label>').join('') + '</fieldset>';
      return '<form class="staff-form notice-scope" data-form="notice" data-id="' + d.id + '"><p class="muted">' + (d.outline.edited ? 'คุณแก้ขอบเขตนี้แล้ว' : 'AI จับคู่บทจากข้อความในประกาศ ตรวจและแก้ได้') + '</p>' +
        (lessons.length ? '<div class="scope-columns">' + group('midterm', 'ออกกลางภาค') + group('final', 'ออกปลายภาค') + '</div><button class="btn">บันทึกขอบเขตสอบ</button>' : '<p>ยังไม่มีเอกสารบทเรียนในวิชานี้</p>') + '</form>';
    }

    function docCard(d) {
      const o = d.outline, chapters = o?.chapters?.length || 0, notice = o?.kind === 'notice';
      const facts = d.status === 'processing' ? esc(d.progress || 'กำลังอ่าน') : d.status === 'failed' ? esc(d.error || 'ลบแล้วอัปโหลดใหม่')
        : [d.source === 'note' ? '' : d.pages ? d.pages + (fileKind(d.filename)[0] === 'pptx' ? ' สไลด์' : ' หน้า') : '', d.source === 'note' ? 'โน้ตของอาจารย์' : notice ? 'ประกาศ ไม่นับเป็นบท' : chapters ? chapters + ' บท' : '', noticeSummary(o), date(d.uploaded_at)].filter(Boolean).join(' · ');
      const open = opened.has(d.id);
      return '<li class="doc ' + esc(d.status) + (open ? ' open' : '') + '" data-title="' + esc((d.title + ' ' + d.filename).toLowerCase()) + '"><div class="doc-row">' + paper(d) +
        '<div class="doc-name"><b title="' + esc(d.filename) + '">' + esc(d.title) + '</b><small>' + facts + '</small></div>' +
        '<span class="doc-status">' + (d.status === 'processing' ? '<i class="spin"></i>' : '') + esc(docStatus[d.status] || d.status) + '</span>' +
        (chapters || notice ? '<button type="button" class="doc-toggle" data-open="' + d.id + '" aria-expanded="' + open + '">' + (notice ? 'ขอบเขตสอบ' : 'โครงบท') + line(CHEVRON) + '</button>' : '<span></span>') +
        (d.status === 'ready' && d.source !== 'note' ? '<button type="button" class="doc-review" data-review="' + d.id + '" data-name="' + esc(d.title) + '">รีวิวสไลด์</button>' : '<span></span>') +
        '<button type="button" class="icon-btn" data-remove="' + d.id + '" data-name="' + esc(d.title) + '" aria-label="ลบ ' + esc(d.title) + '">' + line(TRASH) + '</button></div>' +
        (open && notice ? noticeView(d) : open && chapters ? outlineView(d) : '') + '</li>';
    }

    function courseDialog() {
      const box = dialog('สร้างรายวิชา', 'พี่ MJ จะช่วยติวนักศึกษาจากเอกสารของวิชานี้', BOOK,
        '<div class="preview-course" aria-hidden="true"><span data-code>รหัสวิชา</span><b data-name>ชื่อวิชา</b><small>' + esc(me.name) + '</small></div>' +
        '<label>ชื่อวิชา<input class="field" name="name" required maxlength="100" placeholder="เช่น ฟิสิกส์ทั่วไป" autocomplete="off"></label>' +
        '<label>รหัสวิชา<input class="field" name="code" required maxlength="24" placeholder="เช่น PH-101" autocomplete="off"><small>ตัวอักษรอังกฤษ ตัวเลข หรือขีดกลาง 2–24 ตัว</small></label>',
        'สร้างรายวิชา', async data => {
          const created = await api('/courses', { method: 'POST', body: { code: data.get('code'), name: data.get('name') } });
          courses = (await reloadMe()).courses;
          course = created.id; docTab = 'docs'; docs = []; note = 'สร้างรายวิชา ' + created.name + ' แล้ว';
          await refresh(true);
        });
      const show = () => {
        box.querySelector('[data-name]').textContent = box.querySelector('[name=name]').value.trim() || 'ชื่อวิชา';
        box.querySelector('[data-code]').textContent = box.querySelector('[name=code]').value.trim().toUpperCase() || 'รหัสวิชา';
      };
      box.addEventListener('input', show);
      box.querySelector('[name=name]').focus();
    }

    function noteDialog() {
      const target = course, name = courses.find(c => c.id === course)?.name || '';
      const box = dialog('เพิ่มโน้ตสั้น', 'พี่ MJ ใช้ตอบนักศึกษาวิชา' + esc(name) + ' ได้ทันที', PENCIL,
        '<div class="templates" role="group" aria-label="แม่แบบ">' + Object.keys(NOTE_TEMPLATES).map(t => '<button type="button" data-template="' + t + '">' + t + '</button>').join('') + '</div>' +
        '<label>หัวข้อ<input class="field" name="title" required maxlength="80" placeholder="เช่น สอบกลางภาค"></label>' +
        '<label>ข้อความ<textarea class="field" name="text" required minlength="3" maxlength="3000" rows="7" placeholder="เช่น กลางภาคออกบทที่ 1–3\nวันที่ 20 ธ.ค. เวลา 09.00–11.00 น.\nห้อง CS 204"></textarea><small>นักศึกษาในวิชาเปิดอ่านโน้ตนี้ได้ ถ้ามีการเปลี่ยนแปลง ให้ลบโน้ตเดิมก่อนเพิ่มใหม่</small></label>',
        'บันทึกโน้ต', async data => {
          await api('/courses/' + target + '/notes', { method: 'POST', body: { title: data.get('title'), text: data.get('text') } });
          note = 'บันทึกโน้ตแล้ว นักศึกษาถามได้เลย';
          await refresh(true);
        });
      box.querySelectorAll('[data-template]').forEach(b => { b.onclick = () => {
        const text = box.querySelector('[name=text]'), title = box.querySelector('[name=title]'), kind = b.dataset.template;
        // ไม่ทับข้อความที่อาจารย์พิมพ์เองแล้ว
        if (!text.value.trim() || Object.values(NOTE_TEMPLATES).includes(text.value)) text.value = NOTE_TEMPLATES[kind];
        title.value = kind;
        box.querySelectorAll('[data-template]').forEach(x => x.setAttribute('aria-pressed', x === b));
        text.focus();
      }; });
      box.querySelector('[name=title]').focus();
    }

    function docsView() {
      const name = courses.find(c => c.id === course)?.name || '';
      return '<div class="add-row"><label class="dropzone"><input type="file" data-upload multiple accept=".pdf,.pptx,.jpg,.jpeg,.png">' + '<span class="drop-icon">' + line(UPLOAD) + '</span>' +
        '<span class="drop-text"><b>ลากไฟล์มาวางตรงไหนของหน้านี้ก็ได้</b><small>PDF · PPTX · JPG · PNG ' + (me.max_upload_mb ? 'ไฟล์ละไม่เกิน ' + Number(me.max_upload_mb) + ' MB' : 'ไม่จำกัดขนาด') + ' · นักศึกษาในวิชาเปิดอ่านและดาวน์โหลดไฟล์ได้</small></span><span class="btn">เลือกไฟล์</span></label>' +
        '<button type="button" class="note-add" data-act="note"><span class="drop-icon">' + line(PENCIL) + '</span><span><b>เพิ่มโน้ตสั้น</b><small>สอบวันไหน ห้องไหน ออกบทไหน</small></span></button></div>' +
        '<div data-queue>' + queueView() + '</div>' +
        '<section class="panel doc-panel"><header><h2>เอกสารของรายวิชา <span>' + docs.length + '</span></h2>' +
        (docs.length > 5 ? '<input class="field" type="search" data-search placeholder="ค้นหาชื่อเอกสาร" aria-label="ค้นหาชื่อเอกสาร" value="' + esc(search) + '">' : '') + '</header>' +
        (docs.length ? '<ul class="doc-list">' + [...docs].reverse().map(docCard).join('') + '</ul>' : empty('ยังไม่มีเอกสาร', 'อัปโหลดเอกสารเพื่อให้พี่ MJ ใช้ติว')) + '</section>' +
        '<div class="drop-overlay" hidden><div>' + line(UPLOAD) + '<b>ปล่อยไฟล์ได้เลย</b><span>อัปโหลดเข้าวิชา' + esc(name) + '</span></div></div>';
    }

    function outlineView(d) {
      const o = d.outline;
      const scope = exam => (o.exams.find(e => e.exam === exam)?.chapters || []).join(', ');
      return '<div class="doc-outline"><div><h3>โครงบทที่ AI อ่านได้</h3><ol>' + o.chapters.map(c => '<li value="' + Number(c.number) + '">' + esc(c.title) + ' <small>หน้า ' + Number(c.page_start) + '–' + Number(c.page_end) + '</small></li>').join('') + '</ol></div>' +
        '<form class="staff-form" data-form="scope" data-id="' + d.id + '"><h3>ขอบเขตสอบ</h3><label>บทที่ออกกลางภาค<input class="field" name="midterm" value="' + esc(scope('midterm')) + '" placeholder="เช่น 1, 2, 3"></label><label>บทที่ออกปลายภาค<input class="field" name="final" value="' + esc(scope('final')) + '" placeholder="เว้นว่าง = ไม่ระบุ"></label><button class="btn">บันทึกขอบเขตสอบ</button></form></div>';
    }

    // กรองในหน้าโดยไม่วาดใหม่ ช่องค้นหาจะได้ไม่หลุดโฟกัส
    function applySearch() {
      root.querySelectorAll('.doc').forEach(li => { li.hidden = !li.dataset.title.includes(search.trim().toLowerCase()); });
    }

    function notifyCard() {
      const [title, detail, button] = {
        on: ['เปิดการแจ้งเตือนบนอุปกรณ์นี้แล้ว', 'เมื่อมีคำถามใหม่จะเด้งเตือน แม้ไม่ได้เปิดหน้านี้ ข้อความเตือนไม่มีเนื้อหาคำถาม', ['off', 'ปิดการแจ้งเตือน', 'btn secondary']],
        off: ['รับการแจ้งเตือนเมื่อมีคำถามใหม่', 'เด้งเตือนบนคอมพิวเตอร์หรือมือถือเครื่องนี้', ['on', 'เปิดการแจ้งเตือน', 'btn']],
        blocked: ['การแจ้งเตือนถูกบล็อกอยู่', 'อนุญาตการแจ้งเตือนของเว็บนี้ในการตั้งค่าเบราว์เซอร์หรืออุปกรณ์ แล้วเปิดหน้านี้ใหม่'],
        insecure: ['การแจ้งเตือนต้องเปิดผ่าน https', 'ที่อยู่ปัจจุบันเป็น http จากเครื่องอื่น ใช้ลิงก์ https ของระบบ หรือเปิดที่เครื่องเซิร์ฟเวอร์ผ่าน localhost'],
        'ios-install': ['iPhone และ iPad ต้องติดตั้งเป็นแอปก่อน', 'ใน Safari กดปุ่มแชร์ เลือก “เพิ่มไปยังหน้าจอโฮม” แล้วเปิดจากไอคอนนั้น'],
        unsupported: ['เบราว์เซอร์นี้ไม่รองรับการแจ้งเตือน', 'จุดแดงบนเมนูยังบอกจำนวนคำถามที่รออยู่ตามปกติ'],
      }[notify] || ['', ''];
      return title ? '<div class="notify-card ' + (notify === 'on' ? 'on' : '') + '"><div><b>' + title + '</b><small>' + detail + '</small></div>' +
        (button ? '<button type="button" class="' + button[2] + '" data-notify="' + button[0] + '">' + button[1] + '</button>' : '') + '</div>' : '';
    }

    function inboxView() {
      const open = t => t.status === 'pending';
      const scoped = tickets.filter(t => !filter || String(t.course_id) === filter);
      const list = scoped.filter(t => status === 'all' || (status === 'pending') === open(t));
      const t = scoped.find(x => x.id === selected);
      const counts = { pending: scoped.filter(open).length, answered: scoped.filter(x => !open(x)).length, all: scoped.length };
      const tabs = [['pending', 'รอตอบ'], ['answered', 'ตอบแล้ว'], ['all', 'ทั้งหมด']].map(([k, label]) => '<button data-status="' + k + '" aria-pressed="' + (status === k) + '">' + label + ' · ' + counts[k] + '</button>').join('');
      const select = admin ? '' : '<label>รายวิชา<select class="field" data-change="filter"><option value="">ทุกวิชาที่ดูแล</option>' + courses.map(c => '<option value="' + c.id + '"' + (String(c.id) === filter ? ' selected' : '') + '>' + esc(c.name) + '</option>').join('') + '</select></label>';
      return heading(admin ? 'กล่องคำถามทั่วไป' : 'กล่องคำถาม', admin ? 'ติดตามคำถามที่ส่งถึงเจ้าหน้าที่คณะ' : 'ตอบครั้งเดียว ถึงนักศึกษาทุกคนที่ถาม และใช้ตอบคนต่อไป') +
        notifyCard() + (admin ? '' : metrics(stats)) +
        '<div class="staff-controls staff-filters"><div class="staff-tabs">' + tabs + '</div>' + select + '</div><div class="staff-inbox"><section class="panel staff-section"><h2>รายการคำถาม</h2>' +
        (list.length ? list.map(x => '<button class="staff-ticket' + (x.id === selected ? ' selected' : '') + '" data-ticket="' + x.id + '"><small>' + esc(x.code || 'เรื่องทั่วไป') + ' · <span class="askers">ถาม ' + x.askers + ' คน</span></small><b>' + esc(x.question) + '</b><small>' + esc(date(x.created_at)) + ' · ' + (open(x) ? 'รอตอบ' : 'ตอบแล้ว') + '</small></button>').join('')
          : empty('ไม่มีคำถามในรายการนี้', status === 'pending' ? 'คำถามที่นักศึกษาส่งต่อจะปรากฏที่นี่' : 'ลองเปลี่ยนสถานะหรือเลือกวิชาอื่น')) + '</section>' +
        (t ? '<section class="panel staff-section" id="staff-detail"><small class="staff-tag">' + esc(t.course_name || 'เรื่องทั่วไป') + '</small><h2>' + esc(t.question) + '</h2><p class="muted">นักศึกษาที่รอคำตอบ ' + t.askers + ' คน</p>' +
          (open(t) ? '<form class="staff-form" data-form="reply"><label>คำตอบของคุณ<textarea name="answer" rows="5" class="field" maxlength="3000" required placeholder="พิมพ์คำตอบที่นักศึกษานำไปใช้ได้">' + esc(drafts[t.id] || '') + '</textarea></label><button class="btn">' + icon('send') + 'ส่งคำตอบและบันทึกเข้าคลัง</button></form>'
            : '<h3>คำตอบที่ส่งแล้ว</h3><p class="staff-answer">' + esc(t.answer) + '</p>') + '</section>' : '') + '</div>';
    }

    function statsView() {
      return heading('สถิติรายวิชา', 'จำนวนคำถามจากการใช้งานในรายวิชาที่คุณดูแล') + metrics(stats) +
        '<section class="panel staff-section"><h2>แยกตามรายวิชา</h2><div class="staff-tablewrap"><table><thead><tr><th>รายวิชา</th>' + statLabels.map(x => '<th>' + x[1] + '</th>').join('') + '</tr></thead><tbody>' +
        stats.map(c => '<tr><th>' + esc(c.name) + '<small>' + esc(c.code) + '</small></th>' + statLabels.map(([k]) => '<td>' + c[k] + '</td>').join('') + '</tr>').join('') + '</tbody></table></div></section>';
    }

    function render() {
      const openKb = [...root.querySelectorAll('details[data-kb][open]')].map(d => d.dataset.kb);
      root.innerHTML = '<div class="staff">' + (view === 'courses' ? courseView() : view === 'stats' ? statsView() : inboxView()) + '<p class="staff-note" role="status">' + esc(note) + '</p></div>';
      openKb.forEach(id => root.querySelector('details[data-kb="' + Number(id) + '"]')?.setAttribute('open', ''));
      if (search) applySearch();
      loadThumbs();
    }

    function click(e) {
      const b = e.target.closest('button');
      if (!b || !root.contains(b)) return;
      const d = b.dataset;
      if (d.act === 'add') courseDialog();
      if (d.act === 'note') noteDialog();
      if (d.tab) { docTab = d.tab; note = ''; refresh(true); }
      if (d.pick) { course = Number(d.pick); docs = []; kb = []; search = ''; note = ''; opened.clear(); render(); refresh(true); }
      if (d.open) { const id = Number(d.open); opened.has(id) ? opened.delete(id) : opened.add(id); render(); if (!e.detail) root.querySelector('[data-open="' + id + '"]')?.focus({ preventScroll: true }); }
      if (d.forget) {
        if (!window.confirm('ลบคำตอบนี้ออกจากคลัง? คนถัดไปที่ถามเรื่องเดียวกันจะถูกส่งมาถามคุณใหม่')) return;
        b.disabled = true;
        api('/knowledge/' + Number(d.forget), { method: 'DELETE' }).then(() => { note = 'ลบคำตอบออกจากคลังแล้ว'; refresh(true); })
          .catch(error => { note = error.message; refresh(true); });
      }
      if (d.review) {
        window.MJChats.run({ courseId: course, documentId: Number(d.review), text: 'รีวิวสไลด์ ' + d.name });
        location.hash = 'assistant';
      }
      if (d.preview) preview(Number(d.preview));
      if (d.notify) {
        b.disabled = true;
        (d.notify === 'on' ? window.MJApp.enable('staff') : window.MJApp.disable('staff'))
          .catch(error => { note = 'ตั้งค่าการแจ้งเตือนไม่สำเร็จ: ' + error.message; }).then(() => refresh(true));
      }
      if (d.dismiss) { const i = queue.findIndex(q => q.id === Number(d.dismiss)); if (i >= 0) queue.splice(i, 1); paintQueue(); }
      if (d.remove) {
        if (!window.confirm('ลบเอกสาร "' + d.name + '"? พี่ MJ จะไม่ใช้ตอบอีก และกู้คืนไม่ได้')) return;
        b.disabled = true;
        api('/documents/' + Number(d.remove), { method: 'DELETE' }).then(() => { note = 'ลบเอกสารแล้ว'; refresh(true); })
          .catch(error => { note = error.message; refresh(true); });
      }
      if (d.status) { status = d.status; selected = null; note = ''; render(); }
      if (d.ticket) { selected = Number(d.ticket); note = ''; render(); root.querySelector('textarea')?.focus(); }
    }

    function paintQueue() {
      const box = root.querySelector('[data-queue]');
      if (box) box.innerHTML = queueView();
    }
    // ส่งเสร็จหนึ่งไฟล์ให้ดึงรายการเอกสารใหม่
    repaint = reload => { if (!alive) return; paintQueue(); if (reload) refresh(true); };

    function addFiles(list) {
      if (view !== 'courses' || !course) return;
      const rejected = [];
      for (const file of list) {
        if (ACCEPT.test(file.name)) queue.push({ id: ++queueSeq, course, file, percent: 0, state: 'waiting' });
        else rejected.push(file.name);
      }
      note = rejected.length ? 'ไม่รองรับ: ' + rejected.join(', ') + ' (ใช้ PDF, PPTX, JPG หรือ PNG)' : '';
      if (docTab !== 'docs') { docTab = 'docs'; refresh(true); } else render();
      drain();
    }

    function change(e) {
      const el = e.target;
      if (el.matches('[data-upload]')) { addFiles([...el.files]); el.value = ''; }
      else if (el.dataset.change === 'filter') { filter = el.value; selected = null; render(); }
    }

    function input(e) {
      if (e.target.closest('[data-form="reply"]')) drafts[selected] = e.target.value;
      if (e.target.matches('[data-search]')) { search = e.target.value; applySearch(); }
    }

    async function submit(e) {
      const form = e.target;
      if (!form.dataset.form) return;
      e.preventDefault();
      const data = new FormData(form), button = form.querySelector('button');
      button.disabled = true;
      try {
        if (form.dataset.form === 'reply') {
          const done = await api('/escalations/' + selected + '/answer', { method: 'POST', body: { answer: data.get('answer') } });
          delete drafts[selected]; status = 'answered'; note = done.message;
        } else if (form.dataset.form === 'scope') {
          const numbers = name => String(data.get(name)).split(/[,\s]+/).filter(Boolean).map(Number);
          await api('/documents/' + Number(form.dataset.id) + '/exam-scope', { method: 'PUT', body: { midterm: numbers('midterm'), final: numbers('final') } });
          note = 'บันทึกขอบเขตสอบแล้ว';
          button.disabled = false;
        } else if (form.dataset.form === 'notice') {
          await api('/documents/' + Number(form.dataset.id) + '/notice-scope', { method: 'PUT', body: { midterm: data.getAll('midterm'), final: data.getAll('final') } });
          note = 'บันทึกขอบเขตสอบแล้ว';
          button.disabled = false;
        } else if (form.dataset.form === 'kb') {
          await api('/knowledge/' + Number(form.dataset.id), { method: 'PUT', body: { answer: data.get('answer') } });
          note = 'บันทึกคำตอบแล้ว';
        }
        document.activeElement?.blur();
        await refresh(true);
      } catch (error) {
        note = error.message;
        button.disabled = false;
        root.querySelector('.staff-note').textContent = note;
      }
    }

    // ลากไฟล์มาวางตรงไหนของหน้าต่างก็ได้ (กันเบราว์เซอร์เปิดไฟล์แทนด้วย)
    function drag(e) {
      if (view !== 'courses' || !course || !e.dataTransfer?.types.includes('Files')) return;
      e.preventDefault();
      const overlay = root.querySelector('.drop-overlay');
      if (e.type === 'drop') { if (overlay) overlay.hidden = true; addFiles([...e.dataTransfer.files]); }
      else if (e.type === 'dragleave') { if (!e.relatedTarget && overlay) overlay.hidden = true; }
      else if (overlay) overlay.hidden = false;
      else if (docTab !== 'docs') { docTab = 'docs'; refresh(true); }
    }
    const dragEvents = ['dragenter', 'dragover', 'dragleave', 'drop'];
    dragEvents.forEach(name => window.addEventListener(name, drag));

    const events = [['click', click], ['change', change], ['submit', submit], ['input', input]];
    events.forEach(([name, fn]) => root.addEventListener(name, fn));
    root.innerHTML = window.MJ.loader('กำลังเปิดข้อมูลรายวิชา');
    refresh(true);
    const timer = setInterval(() => refresh(false), 3000);
    const changed = () => refresh(false);
    window.addEventListener('mj-inbox', changed);
    return () => { alive = false; document.querySelector('.mj-dialog')?.remove(); clearInterval(timer); window.removeEventListener('mj-inbox', changed); events.forEach(([name, fn]) => root.removeEventListener(name, fn)); dragEvents.forEach(name => window.removeEventListener(name, drag)); };
  };
})();
