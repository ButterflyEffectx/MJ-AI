'use strict';
(() => {
  const { api, esc, markdown } = window.MJ;
  // คำถามตัวอย่างใช้ได้กับทุกวิชา เพราะเอกสารของแต่ละวิชาอาจารย์เป็นคนเพิ่ม
  const suggestions = ['วิชานี้คะแนนเก็บแบ่งอย่างไรครับ', 'สอบปลายภาควันไหนครับ', 'ช่วยสรุปเนื้อหาในเอกสารให้หน่อยครับ', 'พี่เอ็มเจครับ ติวกลางภาคให้หน่อย'];
  const LETTERS = ['ก', 'ข', 'ค', 'ง'];
  // ห้องผู้ช่วยสอนของอาจารย์ใช้กล่องแชตชุดเดียวกัน
  const STAFF_SUGGESTIONS = ['รีวิวสไลด์ของวิชานี้ให้หน่อย', 'ออกข้อสอบปรนัย 10 ข้อจากเอกสารวิชานี้', 'ช่วยวางแผนการสอนคาบหน้า 3 ชั่วโมง', 'สัปดาห์นี้นักศึกษาติดเรื่องอะไรบ้าง', 'ตรวจร่างข้อสอบที่แนบให้หน่อย'];

  // ไฟล์ .md สำหรับส่งให้ agent แก้สไลด์: มีเฉพาะข้อที่อาจารย์ติ๊ก และไม่มีข้อมูลของนักศึกษา
  function slideMarkdown(meta, issues) {
    const quote = text => text.split('\n').map(l => '> ' + l).join('\n');
    const head = ['# รายการแก้ไขสไลด์: ' + meta.title, '',
      '## คำสั่งสำหรับผู้แก้ไข (AI agent)',
      '- แก้เฉพาะรายการในไฟล์นี้ ซึ่งอาจารย์อนุมัติแล้ว ' + issues.length + ' ข้อ ห้ามแก้ส่วนอื่น',
      '- คงรูปแบบ ธีม ฟอนต์ ลำดับสไลด์ และภาษาเดิม',
      '- ถ้ามี "ข้อความเดิม" ให้ค้นในสไลด์หน้านั้นแล้วแทนด้วย "แก้เป็น" ถ้าหาไม่เจอให้ข้ามและรายงาน ห้ามเดา',
      '- เลขหน้าอ้างตามไฟล์ต้นฉบับก่อนแก้ ถ้าเพิ่มหรือแยกสไลด์ ให้ทำจากหน้าท้ายย้อนขึ้นมา',
      '- เมื่อเสร็จให้สรุปว่าแก้ข้อไหนแล้ว และข้อไหนทำไม่ได้', ''];
    const pages = [...new Set(issues.map(x => x.page))];
    const body = pages.flatMap(page => ['## สไลด์หน้า ' + page, ''].concat(issues.filter(x => x.page === page).flatMap(x => [
      '### ข้อ ' + x.id + ' · ' + x.severity + ' · ' + x.category, '',
      ...(x.original ? [x.exact ? 'ข้อความเดิม:' : 'ตำแหน่งที่หมายถึง (ข้อความอาจไม่ตรงตัวอักษร):', '', quote(x.original), ''] : []),
      x.exact ? 'แก้เป็น:' : 'สิ่งที่ต้องทำ:', '', quote(x.replacement), '',
      'เหตุผล: ' + x.reason, ''])));
    return head.concat(body).join('\n');
  }

  function saveFile(name, text, type) {
    const url = URL.createObjectURL(new Blob([text], { type })), a = document.createElement('a');
    a.href = url; a.download = name; document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }

  // ไฟล์ Word จาก HTML: ฉบับข้อสอบไม่มีเฉลย และฉบับเฉลย
  function downloadExam(meta, withKey) {
    const rows = meta.questions.map((q, i) => '<p><b>' + (i + 1) + '. ' + esc(q.question) + '</b></p>' +
      q.choices.map((c, n) => '<p style="margin-left:24pt">' + (withKey && n === q.answer_index ? '<b><u>' + LETTERS[n] + '. ' + esc(c) + '</u></b>' : LETTERS[n] + '. ' + esc(c)) + '</p>').join('') +
      (withKey ? '<p style="margin-left:24pt;color:#555">' + esc(q.explanation) + ' (' + esc(q.chapter) + ' หน้า ' + Number(q.page) + ')</p>' : '')).join('');
    const title = (withKey ? 'เฉลยข้อสอบ ' : 'ข้อสอบ ') + meta.course_name;
    const html = '<html><head><meta charset="utf-8"><title>' + esc(title) + '</title></head><body style="font-family:TH Sarabun New,sans-serif;font-size:16pt"><h2>' + esc(title) + '</h2>' +
      (withKey ? '' : '<p>ชื่อ–สกุล ........................................ รหัสนักศึกษา ........................</p>') + rows + '</body></html>';
    const url = URL.createObjectURL(new Blob(['\ufeff', html], { type: 'application/msword' })), a = document.createElement('a');
    a.href = url; a.download = title + '.doc'; document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  // ไอคอนเส้นชุดเดียวกันทั้งหน้า
  const PATHS = {
    send: 'M5 12h14M13 6l6 6-6 6', down: 'M12 5v14M6 13l6 6 6-6', check: 'M5 12.5l4.5 4.5L19 7.5', cross: 'M7 7l10 10M17 7L7 17',
    doc: 'M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5', link: 'M10 14l4-4M8.5 11.5l-2 2a3.5 3.5 0 005 5l2-2M15.500 12.500l2-2a3.5 3.5 0 00-5-5l-2 2',
    cap: 'M3 9l9-4 9 4-9 4zM7 11v5c3 2 7 2 10 0v-5M21 9v6', clock: 'M12 7v5l3 2M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
    spark: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16v4M17 18h4', quiz: 'M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01',
    clip: 'M20 11l-8.5 8.5a5 5 0 01-7-7L13 4a3.3 3.3 0 014.7 4.7l-8.2 8.2a1.7 1.7 0 01-2.4-2.4L14.5 7',
    alert: 'M12 4l9 16H3zM12 10v4M12 17h.01', chat: 'M4 5h16v11H9l-5 4z',
  };
  const icon = name => '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="' + PATHS[name] + '"/></svg>';
  const pose = (name, cls = 'pose') => '<img class="' + cls + '" src="assets/' + name + '.webp" alt="">';
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  function tagFor(m) {
    const who = m.meta?.course_id ? 'อาจารย์' : 'เจ้าหน้าที่';
    const [name, text] = {
      rag: ['doc', 'จากเอกสารประกอบการสอน'], kb: ['cap', 'จากคำตอบ' + who], escalated: ['clock', 'ส่งถาม' + who + 'แล้ว'],
      general: ['spark', 'ความรู้ทั่วไป'], out_of_scope: ['alert', 'นอกรายวิชาที่ลงทะเบียน'], clarify: ['chat', 'พี่ MJ ขอถามกลับ'],
      smalltalk: ['chat', 'พี่ MJ'], error: ['alert', 'ระบบขัดข้อง'], quiz_setup: ['quiz', 'ข้อฝึกจากเอกสาร'], quiz_result: ['spark', 'ผลการฝึก'],
      ta_slides: ['doc', 'รีวิวสไลด์'], ta_pick: ['doc', 'ผู้ช่วยสอน'], ta_exam: ['quiz', 'ร่างข้อสอบ'], ta_review: ['check', 'ผลตรวจร่าง'], ta_overview: ['spark', 'ภาพรวมห้องเรียน'], ta_answer: ['chat', 'ผู้ช่วยสอน'], ta_file: ['doc', 'ไฟล์ส่วนตัว'], ta_note: ['chat', 'ผู้ช่วยสอน'],
      check: ['check', ['ถูกต้อง', 'มีจุดต้องแก้'].includes(m.meta?.verdict) ? 'ตรวจคำตอบ · ' + m.meta.verdict : 'ดูจากไฟล์ที่แนบ'],
    }[m.meta?.source] || ['chat', 'พี่ MJ'];
    return '<small class="tag">' + icon(name) + '<span>' + esc(text) + '</span></small>';
  }

  function extras(meta) {
    // กดแล้วเปิดเอกสารเป็นแท็บในหน้าเว็บ ที่หน้านั้น
    let chips = (meta.citations || []).map(c =>
      '<button type="button" class="cite-open" data-doc="' + Number(c.doc_id) + '" data-page-no="' + Number(c.page) + '" title="เปิดเอกสาร">' + icon('doc') + '<span>' + esc(c.title) + ' · หน้า ' + Number(c.page) + '</span></button>').join('');
    if (meta.used_description) chips += '<details class="cite"><summary>' + icon('doc') + '<span>คำอธิบายรายวิชา</span></summary><p>' + esc(meta.description || '') + '</p></details>';
    chips += (meta.cross_links || []).map(l =>
      '<details class="cross"><summary>' + icon('link') + '<span>เชื่อมกับวิชา' + esc(l.course_name) + '</span></summary><div class="crossbody">' + pose('crosslink') + '<p>' + esc(l.reason) + '</p></div></details>').join('');
    return chips ? '<div class="sources">' + chips + '</div>' : '';
  }

  // หนึ่งบทสนทนา = หนึ่งกล่องแชต สถานะแยกกันหมด สลับแท็บแล้วงานที่ค้างยังเดินต่อ
  function createChat(me, work, session, hooks) {
    let course = me.courses.find(c => c.id === session.courseId) || me.courses[0];
    const fromHistory = !session.courseId;  // แชตที่เปิดกลับมา ใช้วิชาที่คุยไว้ล่าสุด
    let lastId = 0, pending = false, alive = true, loading = false, firstLoad = true, lastQuestion = '', active = false;
    const answered = new Set(), timers = new Set();
    const staff = me.role === 'teacher', idle = staff ? 'พร้อมช่วยงานสอน' : 'พร้อมช่วยติว';

    const chatbox = document.createElement('section');
    chatbox.className = 'chatbox away';
    chatbox.innerHTML =
      '<header class="chat-head"><span class="chat-avatar">' + pose('avatar', '') + '<i></i></span><div class="who"><h1>' + (staff ? 'เอ็มเจ ผู้ช่วยสอน' : 'พี่ MJ') + '</h1><p class="status" role="status">' + idle + '</p></div>' +
      '<label class="subpick"><span class="sr">วิชาที่กำลังคุย</span><select class="field topic">' + me.courses.map(c => '<option value="' + c.id + '">' + esc(c.name) + '</option>').join('') + '</select></label>' +
      '<span class="course-badge"></span><button type="button" class="head-tool" aria-label="เอกสารของวิชา">' + icon('doc') + '<span>เอกสารวิชา</span></button></header>' +
      '<div class="log" role="log" aria-label="บทสนทนากับพี่ MJ"><div class="welcome">' + pose('hero', 'welcome-pose') + '<h2>' + esc(staff ? me.assistant_greeting : me.greeting) + '</h2><p>' + (staff ? 'เลือกวิชาทางซ้าย แล้วเลือกงานด้านล่าง หรือพิมพ์สิ่งที่ต้องการ' : 'เลือกคำถามด้านล่าง หรือพิมพ์คำถามของคุณเอง') + '</p></div></div>' +
      '<button type="button" class="jump" hidden aria-label="เลื่อนลงข้อความล่าสุด">' + icon('down') + '</button>' +
      '<footer class="chat-foot"><div class="suggestions"></div>' + (staff ? '' : '<div class="picked-file" hidden></div>') + '<form class="composer">' +
      (staff ? '<label class="attach" title="แนบร่างข้อสอบให้ตรวจ (นักศึกษาไม่เห็น)">' + icon('clip') + '<input type="file" aria-label="แนบร่างข้อสอบให้ตรวจ" accept=".pdf,.pptx,.jpg,.jpeg,.png"></label>'
        : '<label class="attach" title="แนบรูปหรือไฟล์ให้พี่ MJ ดู">' + icon('clip') + '<input type="file" aria-label="แนบรูปหรือไฟล์ให้พี่ MJ ดู" accept="image/jpeg,image/png,.jpg,.jpeg,.png,.pdf,.pptx"></label>') +
      '<textarea aria-label="คำถามของคุณ" required rows="1" maxlength="1500" placeholder="' + (staff ? 'สั่งงานผู้ช่วยสอน…' : 'ถามพี่ MJ…') + '"></textarea>' +
      '<button class="send" aria-label="ส่งข้อความ">' + icon('send') + '</button></form><p class="hint">' + (staff ? 'AI อาจผิดได้ อาจารย์ตรวจก่อนใช้จริง · ร่างข้อสอบและไฟล์แนบในห้องนี้ นักศึกษาไม่เห็น' : 'พี่ MJ เป็น AI อาจตอบผิดได้ ตรวจสอบจากแหล่งอ้างอิง · Enter เพื่อส่ง, Shift+Enter ขึ้นบรรทัดใหม่') + '</p></footer>';
    work.append(chatbox);
    if (session.id) chatbox.querySelector('.log').innerHTML = window.MJ.loader('กำลังเปิดบทสนทนา');

    const $ = s => chatbox.querySelector(s);
    const log = $('.log'), form = $('form'), input = form.querySelector('textarea'), sendButton = form.querySelector('.send');
    const chips = $('.chat-foot .suggestions'), jump = $('.jump'), status = $('.status');

    const nearBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < 160;
    const bottom = (smooth = true) => log.scrollTo({ top: log.scrollHeight, behavior: smooth && !reduced() ? 'smooth' : 'auto' });
    const showTop = el => log.scrollTo({ top: el.closest('.row').offsetTop - log.offsetTop - 12, behavior: reduced() ? 'auto' : 'smooth' });
    $('.head-tool').onclick = () => { if (course) window.MJDocs.library(course.id, course.name); };
    log.addEventListener('click', e => {
      const link = e.target.closest('[data-doc]');
      if (link) window.MJDocs.open(Number(link.dataset.doc), Number(link.dataset.pageNo) || 1);
    });
    log.onscroll = () => { jump.hidden = nearBottom(); };
    jump.onclick = () => bottom();

    function bubble(cls, html) {
      const row = document.createElement('div');
      const mine = cls.split(' ').includes('me');
      row.className = 'row' + (mine ? ' mine' : '') + (firstLoad ? '' : ' enter') + (cls.includes('temp') ? ' temp' : '');
      if (!mine) row.innerHTML = '<img class="row-avatar" src="assets/avatar.webp" alt="">';
      const el = document.createElement('div');
      el.className = 'bubble ' + cls;
      el.innerHTML = html;
      row.append(el);
      log.append(row);
      return el;
    }
    const removeBubble = el => (el.closest('.row') || el).remove();

    const button = (text, onclick, cls = 'btn') => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = cls; b.textContent = text; b.onclick = onclick;
      return b;
    };

    const attached = (src, name) => '<figure class="attached">' + (src && src.startsWith('data:image/') ? '<img src="' + esc(src) + '" alt="ภาพที่แนบ">' : '') + '<figcaption>' + icon('clip') + esc(name || '') + '</figcaption></figure>';

    // ไฟล์ที่รอส่ง (เฉพาะนักศึกษา)
    let draft = null;
    function pickFile(file) {
      if (staff || !file) return;
      if (!/\.(jpe?g|png|pdf|pptx)$/i.test(file.name) && !/^image\/(jpeg|png)$/.test(file.type)) { note('รองรับรูป JPG, PNG และไฟล์ PDF, PPTX'); return; }
      if (file.size > 15 * 1048576) { note('ไฟล์ใหญ่เกิน 15 MB'); return; }
      dropFile();
      draft = { file, url: /^image\//.test(file.type) ? URL.createObjectURL(file) : '' };
      const box = $('.picked-file');
      box.hidden = false;
      box.innerHTML = (draft.url ? '<img src="' + draft.url + '" alt="">' : '<span class="kind">' + icon('doc') + '</span>') +
        '<div><b>' + esc(file.name) + '</b><small>พิมพ์บอกได้ว่าอยากให้ช่วยอะไร · อย่าถ่ายติดชื่อหรือรหัสนักศึกษา</small></div><button type="button" aria-label="เอาไฟล์ออก">×</button>';
      box.querySelector('button').onclick = () => { dropFile(); grow(); };
      input.placeholder = 'อยากให้พี่ช่วยอะไรกับไฟล์นี้ (ไม่พิมพ์ก็ได้)';
      grow(); input.focus({ preventScroll: true });
    }
    function dropFile() {
      if (!draft) return;
      draft = null;
      const box = $('.picked-file');
      box.hidden = true; box.innerHTML = '';
      input.placeholder = 'ถามพี่ MJ…';
    }
    function note(text) {
      $('.welcome')?.remove();
      bubble('bot temp', '<small class="tag">' + icon('alert') + '<span>แนบไม่ได้</span></small><p class="plain">' + esc(text) + '</p>');
      bottom();
    }

    function add(m) {
      $('.welcome')?.remove();
      const meta = m.meta || {};
      if (m.role === 'user') {
        lastQuestion = m.content;
        bubble('me', (meta.source === 'attachment' ? attached(meta.thumb, meta.name) : '') + '<p class="plain">' + esc(m.content) + '</p>');
        return;
      }
      if (m.role === 'teacher') {
        answered.add(meta.escalation_id);
        const subject = me.courses.find(c => c.id === m.course_id)?.name;
        log.querySelectorAll('[data-wait="' + Number(meta.escalation_id) + '"]').forEach(e => e.remove());
        bubble('bot teacher', pose('happy') + '<small class="tag">' + icon('cap') + '<span>' + (m.course_id === null ? 'เจ้าหน้าที่ตอบแล้ว' : 'อาจารย์ตอบแล้ว' + (subject ? ' · วิชา' + esc(subject) : '')) + '</span></small><p class="plain">' + esc(m.content) + '</p>');
        return;
      }
      let html = tagFor(m) + '<div class="md">' + markdown(m.content) + '</div>' + extras(meta);
      if (meta.source === 'escalated') html = pose('ask') + html;
      // ส่งถามอาจารย์ไว้กี่เรื่องก็รอทีละเรื่อง
      (meta.escalation_ids || (meta.source === 'escalated' ? [meta.escalation_id] : [])).forEach(id => {
        if (!answered.has(id)) html += '<div class="waiting" data-wait="' + Number(id) + '"><span class="typing"><i></i><i></i><i></i></span>รอคำตอบ</div>';
      });
      const el = bubble('bot ' + (meta.source || ''), html);
      if (meta.source?.startsWith('ta_')) el.classList.add('wide');
      if (meta.source === 'ta_slides' && meta.issues?.length) slideReview(el, meta);
      if (meta.source === 'ta_pick') {
        const row = document.createElement('div');
        row.className = 'suggestions';
        meta.options.forEach(o => row.append(button(o.title, () => send('รีวิวสไลด์ ' + o.title, o.document_id), 'chip')));
        el.append(row);
      }
      if (meta.source === 'ta_exam') {
        const row = document.createElement('div');
        row.className = 'quiz-actions ta-actions';
        row.append(button('ดาวน์โหลดข้อสอบ (Word)', () => downloadExam(meta, false)), button('ดาวน์โหลดเฉลย', () => downloadExam(meta, true), 'btn secondary'));
        el.append(row);
      }
      if (meta.source === 'quiz_setup' && meta.chapters?.length) quizSetup(el, meta);
      if (meta.source === 'quiz_result') quizResult(el, meta, !firstLoad);
      if (meta.bridge) bridgeCard(el, meta);
      if (meta.source === 'clarify') {
        const row = document.createElement('div');
        row.className = 'suggestions';
        (meta.options || []).forEach(option => row.append(button(option.name, () => { pick(option.course_id); send(lastQuestion); }, 'chip')));
        el.append(row);
      }
    }

    // รายการข้อเสนอแก้สไลด์: อาจารย์ติ๊กเลือกเองก่อนส่งออก
    function slideReview(el, meta) {
      const level = { 'ต้องแก้': 'must', 'ควรแก้': 'should', 'ข้อเสนอ': 'idea' };
      const box = document.createElement('div');
      box.className = 'slide-review';
      const pages = [...new Set(meta.issues.map(x => x.page))];
      box.innerHTML = '<div class="sr-bar"><button type="button" data-pick="all">เลือกทั้งหมด</button><button type="button" data-pick="must">เฉพาะต้องแก้</button><button type="button" data-pick="none">ไม่เลือก</button><span class="sr-count"></span></div>' +
        pages.map(page => '<section><header><b>สไลด์หน้า ' + page + '</b>' + (meta.document_id ? '<button type="button" class="ref" data-doc="' + Number(meta.document_id) + '" data-page-no="' + page + '">' + icon('doc') + 'เปิดหน้านี้</button>' : '') + '</header>' +
          meta.issues.filter(x => x.page === page).map(x => '<label class="sr-item"><input type="checkbox" value="' + x.id + '"><div><span class="sr-tag ' + level[x.severity] + '">' + esc(x.severity) + '</span><span class="sr-cat">' + esc(x.category) + '</span>' +
            (x.original ? '<p class="sr-old">' + esc(x.original) + '</p>' : '') + '<p class="sr-new">' + esc(x.replacement) + '</p><small>' + esc(x.reason) + '</small>' +
            (x.class_note ? '<small class="sr-class">' + icon('spark') + esc(x.class_note) + '</small>' : '') + '</div></label>').join('') + '</section>').join('') +
        '<div class="sr-foot"></div>';
      const chosen = () => new Set([...box.querySelectorAll('input:checked')].map(i => Number(i.value)));
      const download = button('ดาวน์โหลดรายการแก้ไข', () => {
        const ids = chosen();
        saveFile('แก้สไลด์ ' + meta.title.replace(/\.(pdf|pptx|png|jpe?g)$/i, '') + '.md', slideMarkdown(meta, meta.issues.filter(x => ids.has(x.id))), 'text/markdown');
      });
      const count = () => { const n = chosen().size; box.querySelector('.sr-count').textContent = 'เลือก ' + n + ' จาก ' + meta.issues.length; download.disabled = !n; download.textContent = n ? 'ดาวน์โหลดรายการแก้ไข (' + n + ' ข้อ)' : 'ติ๊กข้อที่ต้องการก่อน'; };
      box.onchange = count;
      box.querySelector('.sr-bar').onclick = e => {
        const how = e.target.dataset.pick;
        if (!how) return;
        box.querySelectorAll('input').forEach(i => { i.checked = how === 'all' || (how === 'must' && meta.issues[Number(i.value) - 1].severity === 'ต้องแก้'); });
        count();
      };
      box.querySelector('.sr-foot').append(download);
      el.append(box);
      count();
    }

    // การ์ดชี้จุดเชื่อมกับวิชาอื่นที่น้องเรียนอยู่
    function bridgeCard(el, meta) {
      const b = meta.bridge;
      el.classList.add('wide');
      const card = document.createElement('div');
      card.className = 'bridge';
      card.innerHTML = '<div class="bridge-head">' + pose('crosslink', 'bridge-pose') + '<div><small>' + icon('link') + 'เชื่อมกับวิชา' + esc(b.other_course) + '</small><b>' + esc(b.concept) + '</b></div></div>' +
        '<p>' + esc(b.example || b.common) + '</p><p class="diff"><span>ต่างกันตรงที่</span> ' + esc(b.difference) + '</p>' +
        (b.strength ? '<p class="strength">' + icon('check') + '<span>น้องทำข้อฝึก' + esc(b.other_chapter) + ' ได้ ' + esc(b.strength) + ' ใช้พื้นตรงนั้นต่อยอดได้เลย</span></p>' : '') +
        '<div class="bridge-foot">' + (b.other_doc_id ? '<button type="button" class="ref" data-doc="' + Number(b.other_doc_id) + '" data-page-no="' + Number(b.other_page) + '">' : '<span class="ref">') + icon('doc') + esc(b.other_chapter) + ' · หน้า ' + Number(b.other_page) + (b.other_doc_id ? '</button>' : '</span>') + '</div>';
      card.querySelector('.bridge-foot').append(button('ให้พี่อธิบายเทียบกัน', () => {
        pick(meta.course_id);
        send('ช่วยอธิบายเรื่อง ' + b.concept + ' โดยเทียบกับที่เรียนในวิชา' + b.other_course + ' หน่อยครับ');
      }, 'btn secondary'));
      el.append(card);
    }

    function quizSetup(el, meta) {
      el.classList.add('wide');
      const box = document.createElement('div');
      box.className = 'quiz-setup';
      box.innerHTML = '<fieldset><legend>เลือกบทที่จะฝึก</legend><div class="chapters">' + meta.chapters.map(c =>
        '<label class="chapter"><input type="checkbox" value="' + esc(c.key) + '"' + (meta.selected?.includes(c.key) ? ' checked' : '') + '><span class="box">' + icon('check') + '</span><span>' + esc(c.label) + '</span></label>').join('') +
        '</div></fieldset><div class="quiz-count"><span>จำนวนข้อต่อบท</span><select class="field"><option value="5">5 ข้อ</option><option value="10">10 ข้อ</option><option value="15">15 ข้อ</option><option value="20">20 ข้อ</option></select><span class="picked"></span></div><div class="quiz-actions"></div><p class="quiz-note" role="status"></p>';
      const count = () => { box.querySelector('.picked').textContent = 'เลือกแล้ว ' + box.querySelectorAll('input:checked').length + ' บท'; };
      box.onchange = count; count();
      const actions = box.querySelector('.quiz-actions');
      actions.append(button(meta.mode === 'diagnostic' ? 'ทำข้อวัดพื้นฐาน' : 'เริ่มทำข้อฝึก', () => {
        const picked = [...box.querySelectorAll('input:checked')].map(i => i.value);
        const note = box.querySelector('.quiz-note');
        if (!picked.length) { note.textContent = 'ติ๊กเลือกอย่างน้อย 1 บทก่อนนะครับ'; return; }
        note.textContent = '';
        runQuiz(meta.course_id, picked, Number(box.querySelector('select').value));
      }));
      if (meta.ask_teacher) actions.append(button('ให้พี่ถามอาจารย์ว่าออกบทไหน', () => send(meta.ask_teacher), 'btn secondary'));
      el.append(box);
    }

    async function runQuiz(courseId, keys, count) {
      const [key, ...rest] = keys;
      const card = bubble('bot quiz wide', '<div class="making" role="status">' + pose('think', 'making-pose') + '<div class="making-text"><b>พี่กำลังออกข้อฝึกและตรวจเฉลย</b><span class="elapsed">รอสักครู่นะครับ</span><div class="bar"><i></i></div></div></div><div class="skeleton"><i></i><i></i><i></i><i></i></div>');
      const started = Date.now();
      const clock = setInterval(() => { const e = card.querySelector('.elapsed'); if (e) e.textContent = 'ผ่านไป ' + Math.round((Date.now() - started) / 1000) + ' วินาที'; }, 1000);
      timers.add(clock);
      showTop(card);
      let quiz;
      try { quiz = await api('/quiz', { method: 'POST', body: { course_id: courseId, chapter_key: key, count, conversation_id: session.id } }); }
      catch (error) {
        card.innerHTML = '<small class="tag">' + icon('alert') + '<span>ข้อฝึกจากเอกสาร</span></small><p class="plain">' + esc(error.message) + '</p>';
        card.append(button('ลองใหม่', () => { removeBubble(card); runQuiz(courseId, keys, count); }));
        return;
      } finally { clearInterval(clock); timers.delete(clock); }
      if (!alive) return;
      const total = quiz.questions.length;
      let index = 0, score = 0;
      function question() {
        const q = quiz.questions[index];
        card.innerHTML = '<small class="tag">' + icon('quiz') + '<span>ข้อฝึกจากเอกสาร · ไม่ใช่ข้อสอบจริง</span></small><p class="quiz-chapter">' + esc(quiz.chapter) + '</p>' +
          '<div class="quiz-progress"><progress max="' + total + '" value="' + (index + 1) + '"></progress><span>ข้อ ' + (index + 1) + '/' + total + '</span></div>' +
          '<div class="slide"><p class="quiz-q">' + esc(q.question) + '</p><div class="quiz-choices"></div><div class="quiz-feedback" role="status"></div></div>';
        const list = card.querySelector('.quiz-choices'), feedback = card.querySelector('.quiz-feedback');
        q.choices.forEach((text, choice) => {
          const item = button('', async () => {
            list.querySelectorAll('button').forEach(b => { b.disabled = true; });
            item.classList.add('checking');
            let reply;
            try { reply = await api('/quiz/' + quiz.quiz_id + '/answer', { method: 'POST', body: { index, choice } }); }
            catch (error) { item.classList.remove('checking'); feedback.textContent = error.message; list.querySelectorAll('button').forEach(b => { b.disabled = false; }); return; }
            item.classList.remove('checking');
            score += reply.correct ? 1 : 0;
            const right = list.children[reply.answer_index];
            right.classList.add('right'); right.querySelector('.mark').innerHTML = icon('check');
            if (!reply.correct) { item.classList.add('wrong'); item.querySelector('.mark').innerHTML = icon('cross'); }
            feedback.innerHTML = '<div class="verdict ' + (reply.correct ? 'ok' : 'no') + '"><strong>' + (reply.correct ? 'ถูกต้อง เก่งมาก' : 'ยังไม่ถูก ไม่เป็นไรนะ') + '</strong><p>' + esc(reply.explanation) + '</p><button type="button" class="ref" data-doc="' + Number(key.split(':')[0]) + '" data-page-no="' + Number(reply.page) + '">' + icon('doc') + 'เปิดเอกสารหน้า ' + Number(reply.page) + '</button></div>';
            index++;
            card.querySelector('progress').value = index;
            if (!reply.done) {
              const next = button('ข้อต่อไป', () => { question(); showTop(card); });
              feedback.append(next);
              next.focus({ preventScroll: true });
              next.scrollIntoView({ block: 'nearest', behavior: reduced() ? 'auto' : 'smooth' });
              return;
            }
            feedback.append(Object.assign(document.createElement('p'), { className: 'done-line', textContent: 'ครบแล้ว ได้ ' + score + '/' + total + ' ดูผลประเมินด้านล่าง' }));
            loading = false;
            await load();
            if (rest.length) {
              const next = bubble('bot nextup', '<span>ยังเหลืออีก ' + rest.length + ' บท</span>');
              next.append(button('ทำบทถัดไป', () => { removeBubble(next); runQuiz(courseId, rest, count); }));
            }
          }, 'quiz-choice');
          item.innerHTML = '<span class="letter">' + LETTERS[choice] + '</span><span class="text">' + esc(text) + '</span><span class="mark"></span>';
          item.style.setProperty('--i', choice);
          list.append(item);
        });
      }
      question();
      showTop(card);
    }

    function quizResult(el, meta, animate) {
      el.classList.add('wide');
      const list = (items, name) => items.length ? '<ul>' + items.map(t => '<li>' + icon(name) + '<span>' + esc(t) + '</span></li>').join('') + '</ul>' : '<p class="none">ยังไม่มี</p>';
      const score = Number(meta.score), total = Number(meta.total), percent = total ? Math.round(score / total * 100) : 0;
      const box = document.createElement('div');
      box.className = 'quiz-result';
      box.innerHTML = '<div class="result-head"><div class="ring" style="--p:' + percent + '"><div><b class="num">' + score + '</b><small>จาก ' + total + '</small></div></div><div class="result-title"><p class="quiz-chapter">' + esc(meta.chapter) + '</p><p>ถูก ' + percent + '%</p></div>' + pose('happy', 'result-pose') + '</div>' +
        '<div class="quiz-columns"><div class="strong"><b>จุดแข็ง</b>' + list(meta.strong || [], 'check') + '</div><div class="weak"><b>ควรเน้น</b>' + list(meta.weak || [], 'spark') + '</div></div>' +
        '<div class="quiz-skills">' + Object.entries(meta.skills || {}).map(([name, value]) => {
          const [right, all] = String(value).split('/').map(Number);
          return '<div class="skill"><span>' + esc(name) + '</span><span class="meter"><i style="width:' + (all ? right / all * 100 : 0) + '%"></i></span><span>' + esc(value) + '</span></div>';
        }).join('') + '</div><div class="quiz-actions"></div>';
      const actions = box.querySelector('.quiz-actions');
      if (meta.weak?.length) actions.append(button('ติวเรื่องที่ยังผิด', () => send('ช่วยติวเรื่อง ' + meta.weak.join(' และ ') + ' ใน' + meta.chapter + ' หน่อยครับ')));
      actions.append(button('ฝึกบทนี้อีกชุด', () => runQuiz(meta.course_id, [meta.chapter_key], 5), 'btn secondary'));
      el.append(box);
      if (animate && !reduced()) {
        box.classList.add('animate');
        const ring = box.querySelector('.ring'), number = box.querySelector('.num'), begin = performance.now();
        const tick = now => {
          const t = Math.min(1, (now - begin) / 900), eased = 1 - (1 - t) ** 3;
          ring.style.setProperty('--p', percent * eased);
          number.textContent = Math.round(score * eased);
          if (t < 1 && alive) requestAnimationFrame(tick);
        };
        ring.style.setProperty('--p', 0); number.textContent = 0;
        requestAnimationFrame(tick);
      }
    }

    async function load() {
      if (loading || !alive) return;
      loading = true;
      try {
        if (!session.id) { firstLoad = false; return; }
        const rows = await api('/chat/messages?conversation_id=' + session.id + '&after=' + lastId);
        if (!alive) return;
        log.querySelector('.mj-loader')?.remove();
        if (rows.length) {
          const stick = firstLoad || nearBottom();
          log.querySelectorAll('.row.temp').forEach(e => e.remove());
          rows.forEach(m => { if (m.id > lastId) { add(m); lastId = m.id; } });
          const talked = firstLoad && fromHistory && [...rows].reverse().find(m => me.courses.some(c => c.id === m.course_id));
          if (talked) pick(talked.course_id);
          if (stick) bottom(!firstLoad); else jump.hidden = false;
        }
        firstLoad = false;
      } catch { /* รอบถัดไปจะลองใหม่ */ } finally { loading = false; }
    }

    function busy(value) {
      pending = value;
      chatbox.classList.toggle('busy', value);
      status.textContent = value ? (staff ? 'กำลังทำงาน…' : 'กำลังคิดคำตอบ…') : idle;
      sendButton.disabled = value;
      chips.querySelectorAll('button').forEach(b => { b.disabled = value; });
    }

    async function send(text, documentId, withFile) {
      const attachment = withFile ? draft : null;
      const question = text.trim() || (attachment ? 'ช่วยดูไฟล์นี้ให้หน่อยครับ' : '');
      if (!question || pending) return;
      busy(true);
      firstLoad = false;
      input.value = ''; grow();
      $('.welcome')?.remove();
      bubble('me temp', (attachment ? attached('', attachment.file.name) : '') + '<p class="plain">' + esc(question) + '</p>');
      if (attachment) { $('.picked-file').hidden = true; if (attachment.url) log.lastElementChild.querySelector('figure').insertAdjacentHTML('afterbegin', '<img src="' + attachment.url + '" alt="ภาพที่แนบ">'); }
      const thinking = bubble('bot temp thinking', pose('think', 'think-pose') + '<div><p role="status">' + (staff ? 'ผมกำลังทำให้ครับ รีวิวสไลด์หรือข้อสอบชุดใหญ่ใช้เวลาหนึ่งถึงสองนาที' : attachment ? 'พี่กำลังดูไฟล์ที่แนบ ขอเวลาแป๊บนึงนะ' : 'พี่ MJ กำลังคิดคำตอบ') + '</p><span class="typing"><i></i><i></i><i></i></span></div>');
      bottom();
      try {
        const conversation = await hooks.conversation();
        if (attachment) {
          const body = new FormData();
          body.append('file', attachment.file);
          body.append('question', question);
          if (course) body.append('course_id', course.id);
          body.append('conversation_id', conversation);
          await api('/chat/files', { method: 'POST', body });
          dropFile();
        } else await api(staff ? '/ta/chat' : '/chat', { method: 'POST', body: { question, course_id: course?.id ?? null, conversation_id: conversation, document_id: documentId ?? null } });
        hooks.changed();
        loading = false;
        await load();
      } catch (error) {
        thinking.innerHTML = '<div><small class="tag">' + icon('alert') + '<span>ส่งไม่สำเร็จ</span></small><p class="plain">' + esc(error.message) + '</p></div>';
        thinking.closest('.row').classList.remove('temp');
        if (attachment) $('.picked-file').hidden = false;
        input.value = text.trim(); grow();
      } finally {
        if (alive) { busy(false); input.focus({ preventScroll: true }); }
      }
    }

    function pick(id) {
      course = me.courses.find(c => c.id === Number(id)) || course;
      session.courseId = course?.id;
      $('.topic').value = course?.id;
      $('.course-badge').textContent = course?.name || '';
      if (active) hooks.picked(course?.id);
      chips.innerHTML = '';
      (staff ? STAFF_SUGGESTIONS : suggestions).forEach((text, i) => {
        const chip = button(text, () => send(text), 'chip');
        chip.disabled = pending;
        chip.style.setProperty('--i', i);
        chips.append(chip);
      });
    }

    const grow = () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 140) + 'px'; sendButton.classList.toggle('ready', !!input.value.trim() || !!draft); input.required = !draft; };
    $('.topic').onchange = e => pick(e.target.value);
    input.oninput = grow;
    form.onsubmit = e => { e.preventDefault(); send(input.value, undefined, true); };
    if (!staff) {
      const chooser = $('.attach input');
      chooser.onchange = () => { pickFile(chooser.files[0]); chooser.value = ''; };
      // วางภาพจากคลิปบอร์ด หรือลากไฟล์มาวางในแชตได้
      input.onpaste = e => { const file = [...(e.clipboardData?.files || [])][0]; if (file) { e.preventDefault(); pickFile(file); } };
      chatbox.ondragover = e => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); };
      chatbox.ondrop = e => { const file = e.dataTransfer?.files?.[0]; if (file) { e.preventDefault(); pickFile(file); } };
    }
    input.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } };
    if (staff) {
      const picker = $('.attach input');
      picker.onchange = async () => {
        const file = picker.files[0];
        picker.value = '';
        if (!file || pending) return;
        busy(true);
        status.textContent = 'กำลังอ่านไฟล์…';
        try {
          await window.MJ.upload('/ta/conversations/' + await hooks.conversation() + '/files', file, () => {});
          firstLoad = false; loading = false;
          await load();
          hooks.changed();
        } catch (error) {
          $('.welcome')?.remove();
          bubble('bot temp', '<small class="tag">' + icon('alert') + '<span>แนบไม่สำเร็จ</span></small><p class="plain">' + esc(error.message) + '</p>');
        } finally { if (alive) busy(false); }
      };
    }
    pick(course?.id);
    // ระหว่างรอคำตอบของตัวเองไม่ต้อง poll ข้อความชั่วคราวจะได้ไม่ถูกลบก่อนเวลา
    const poll = setInterval(() => { if (active && !pending) load(); }, 3000);
    return {
      pick,
      send,
      loaded: () => !firstLoad,
      reload: () => { if (!pending) return load(); },
      show(value) {
        active = value;
        chatbox.classList.toggle('away', !value);
        if (value) { hooks.picked(course?.id); if (!pending) load(); }
      },
      destroy() { alive = false; clearInterval(poll); timers.forEach(clearInterval); chatbox.remove(); },
    };
  }

  // แท็บแชตที่เปิดอยู่ จำไว้ข้ามการเปลี่ยนหน้า
  const state = { tabs: [], active: null, seq: 0, owner: null, wanted: null, task: null };
  let page = null;  // หน้าแชตที่แสดงอยู่
  window.MJChats = {
    reset() { state.tabs = []; state.active = null; state.owner = null; state.wanted = null; state.task = null; },
    // งานที่สั่งมาจากหน้าอื่น (เช่น ปุ่มรีวิวในรายการเอกสาร) ทำในแท็บใหม่
    run(task) { state.task = task; },
    // เปิดบทสนทนาจากการแจ้งเตือน
    open(conversationId) { state.wanted = conversationId; page?.openWanted(); },
  };
  const remember = {
    key: () => 'mj-active-' + state.owner,
    get() { try { return Number(localStorage.getItem(this.key())) || null; } catch { return null; } },
    set(id) { try { localStorage.setItem(this.key(), id || ''); } catch {} },
  };

  window.studentPage = (me, root, courseId) => {
    // เปิดครั้งแรกของบัญชีนี้: ล้างแท็บของคนก่อน แต่เก็บงานที่เพิ่งสั่งมาจากหน้าอื่นไว้
    if (state.owner !== me.id) { const task = state.task; window.MJChats.reset(); state.task = task; state.owner = me.id; }
    root.innerHTML =
      '<div class="chat-page">' +
      '<aside class="courses-panel" aria-label="รายวิชา"><h2>' + (me.role === 'teacher' ? 'วิชาที่สอน' : 'วิชาของฉัน') + '</h2><div class="course-list">' +
      me.courses.map(c => '<button type="button" class="course-item" data-id="' + c.id + '"><span class="dot c' + (c.id % 4) + '"></span><span><b>' + esc(c.name) + '</b><small>' + esc(c.code) + '</small></span></button>').join('') +
      '</div><div class="panel-tip">' + pose('teach', 'tip-pose') + '<p>' + (me.role === 'teacher' ? 'ลองพิมพ์ “ออกข้อสอบ 20 ข้อ บท 1-3” หรือแนบร่างข้อสอบให้ตรวจ' : 'ถามเรื่องเรียน พิมพ์ “ติวกลางภาค” เพื่อทำข้อฝึก หรือแนบรูปและไฟล์มาถามได้') + '</p></div></aside>' +
      '<div class="work"></div></div>';

    const work = root.querySelector('.work'), views = new Map();
    let alive = true, listing = [];
    const tabOf = key => state.tabs.find(t => t.key === key);
    const newTab = (id, title, course) => {
      const tab = { key: ++state.seq, id, title, courseId: course };
      state.tabs.push(tab);
      return tab;
    };
    const picked = id => root.querySelectorAll('.course-item').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.id) === id)));

    function paintTabs() {
      window.MJDocs.chats(state.tabs.map(t => ({ key: t.key, title: t.title, dot: !!listing.find(c => c.id === t.id)?.unread })), state.active);
    }
    const change = (id, body) => api('/conversations/' + id, { method: 'PATCH', body }).catch(() => {});

    // ถือว่าอ่านแล้วเมื่อเห็นแชตนั้นจริง: แท็บเปิดอยู่ ไม่ได้เปิดเอกสารทับ และหน้าต่างไม่ถูกซ่อน
    async function markRead() {
      const tab = tabOf(state.active), row = listing.find(c => c.id === tab?.id);
      if (!row?.unread || work.classList.contains('reading') || document.visibilityState !== 'visible') return;
      const last = row.last_id;
      await views.get(tab.key)?.reload();
      row.unread = 0;
      await change(row.id, { seen: last });
      paintTabs();
      window.dispatchEvent(new Event('mj-read'));
    }

    function view(tab) {
      if (!views.has(tab.key)) {
        views.set(tab.key, createChat(me, work, tab, {
          picked,
          // ส่งข้อความแรกของแท็บใหม่ค่อยสร้างบทสนทนาจริง ไม่ทิ้งแชตเปล่าไว้ในประวัติ
          async conversation() { if (!tab.id) tab.id = (await api('/conversations', { method: 'POST' })).id; return tab.id; },
          changed: () => refresh(),
        }));
      }
      return views.get(tab.key);
    }

    function activate(key) {
      const tab = tabOf(key);
      if (!tab) return;
      if (state.active !== key) views.get(state.active)?.show(false);
      state.active = key;
      view(tab).show(true);
      remember.set(tab.id);
      paintTabs();
      markRead();
    }

    const currentCourse = () => tabOf(state.active)?.courseId ?? courseId ?? me.courses[0]?.id;

    function add() {
      const empty = state.tabs.find(t => !t.id);  // มีแชตเปล่าอยู่แล้วก็ใช้อันนั้น
      activate((empty || newTab(null, 'แชตใหม่', currentCourse())).key);
    }

    function closeTab(key) {
      const index = state.tabs.findIndex(t => t.key === key);
      if (index < 0) return;
      const [gone] = state.tabs.splice(index, 1);
      if (gone.id) change(gone.id, { closed: true });
      views.get(key)?.destroy();
      views.delete(key);
      if (state.active !== key) return paintTabs();
      state.active = null;
      if (state.tabs.length) activate(state.tabs[Math.min(index, state.tabs.length - 1)].key);
      else add();
    }

    function history() {
      const dialog = document.querySelector('#modal'), body = document.querySelector('#modalbody');
      const when = at => new Date(at).toLocaleDateString('th-TH', { day: 'numeric', month: 'short' }) + ' ' + new Date(at).toLocaleTimeString('th-TH', { hour: '2-digit', minute: '2-digit' });
      const rows = listing.filter(c => c.last_id);
      body.innerHTML = '<h2>ประวัติแชต</h2><p class="muted">ปิดแท็บแล้วบทสนทนายังอยู่ เปิดกลับมาได้ที่นี่</p>' + (rows.length ? '<ul class="lib-list">' + rows.map(c =>
        '<li><button type="button" data-id="' + c.id + '">' + icon('chat') + '<span><b>' + esc(c.title) + '</b><small>' + esc(when(c.at)) + (state.tabs.some(t => t.id === c.id) ? ' · เปิดอยู่' : '') + '</small></span></button></li>').join('') + '</ul>' : '<p class="muted">ยังไม่มีบทสนทนา</p>');
      body.querySelectorAll('[data-id]').forEach(b => {
        b.onclick = () => {
          const row = listing.find(c => c.id === Number(b.dataset.id));
          dialog.close();
          openRow(row);
        };
      });
      dialog.showModal();
    }

    function openRow(row) {
      if (row.closed) { row.closed = false; change(row.id, { closed: false }); }
      activate((state.tabs.find(t => t.id === row.id) || newTab(row.id, row.title, null)).key);
    }

    async function openWanted() {
      const id = state.wanted;
      if (!id) return;
      try { listing = await api('/conversations'); } catch { return; }
      state.wanted = null;
      const row = listing.find(c => c.id === id);
      if (!row || !alive) return;
      window.MJDocs.showChat();  // ถ้ากำลังอ่านเอกสารอยู่ ให้กลับมาที่แชต
      openRow(row);
    }

    // ชื่อแท็บ จุดแจ้งเตือนคำตอบอาจารย์ และตัดแท็บที่ข้อมูลถูกลบไปแล้ว
    async function refresh() {
      let rows;
      try { rows = await api('/conversations'); } catch { return; }
      if (!alive) return;
      listing = rows;
      [...state.tabs].forEach(tab => {
        if (!tab.id) return;
        const row = rows.find(c => c.id === tab.id);
        if (!row) return closeTab(tab.key);
        if (row.last_id) tab.title = row.title;
        if (tab.key === state.active) remember.set(tab.id);
      });
      paintTabs();
      markRead();
    }

    window.MJDocs.mount(work, { select: activate, close: closeTab, add, history });
    root.querySelectorAll('.course-item').forEach(b => { b.onclick = () => views.get(state.active)?.pick(b.dataset.id); });

    work.insertAdjacentHTML('beforeend', window.MJ.loader('กำลังเปิดห้องแชต'));
    (async () => {
      try { listing = await api('/conversations'); } catch { listing = []; }
      work.querySelector(':scope > .mj-loader')?.remove();
      if (!alive) return;
      // เปิดแท็บที่ค้างไว้กลับมาทั้งหมด แม้ออกจากระบบหรือเปิดจากเครื่องอื่น
      if (!state.tabs.length) {
        listing.filter(c => c.last_id && !c.closed).sort((a, b) => a.id - b.id).forEach(c => newTab(c.id, c.title, courseId ?? null));
        const last = state.tabs.find(t => t.id === remember.get()) || state.tabs[state.tabs.length - 1];
        state.active = last?.key ?? null;
        if (!state.tabs.length) newTab(null, 'แชตใหม่', courseId ?? me.courses[0]?.id);
      } else if (courseId && tabOf(state.active)) tabOf(state.active).courseId = courseId;
      const key = tabOf(state.active) ? state.active : state.tabs[0].key;
      state.active = null;
      activate(key);
      await openWanted();
      if (state.task) {
        const task = state.task;
        state.task = null;
        add();
        views.get(state.active)?.pick(task.courseId);
        views.get(state.active)?.send(task.text, task.documentId);
      }
      refresh();
    })();
    page = { openWanted };
    document.addEventListener('visibilitychange', markRead);
    const watch = setInterval(refresh, 5000);
    return () => { alive = false; page = null; clearInterval(watch); document.removeEventListener('visibilitychange', markRead); views.forEach(v => v.destroy()); };
  };
})();
