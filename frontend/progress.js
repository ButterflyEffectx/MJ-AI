'use strict';
// หน้า "พัฒนาการของฉัน": ตัวเลขทั้งหมดมาจากผลข้อฝึกของเจ้าของบัญชี
(() => {
  const { api, esc } = window.MJ;
  const percent = a => Math.round(a.score / a.total * 100);
  const when = at => new Date(at).toLocaleDateString('th-TH', { day: 'numeric', month: 'short' }) + ' ' + new Date(at).toLocaleTimeString('th-TH', { hour: '2-digit', minute: '2-digit' });
  const tile = (label, value, note) => '<div class="panel stat"><span>' + label + '</span><strong>' + value + '</strong><small>' + note + '</small></div>';

  function chapterRow(c) {
    const links = c.links.map(l => '<span class="linked">เชื่อมกับวิชา' + esc(l.course) + ': ' + esc(l.concept) + '</span>').join('');
    if (!c.attempts.length) return '<li class="chapter-row idle"><div class="info"><b>' + esc(c.label) + '</b><small>ยังไม่ได้ฝึก</small>' + links + '</div></li>';
    const shown = c.attempts.slice(-8), last = shown[shown.length - 1], first = c.attempts[0];
    const change = c.attempts.length > 1 ? 'ครั้งแรก ' + percent(first) + '% → ล่าสุด ' + percent(last) + '%' : 'ฝึกแล้ว 1 ครั้ง';
    const columns = shown.map((a, i) => {
      const n = c.attempts.length - shown.length + i + 1;
      const label = 'ครั้งที่ ' + n + ': ' + a.score + '/' + a.total + ' (' + percent(a) + '%) · ' + when(a.at);
      return '<span class="column" tabindex="0" role="img" aria-label="' + esc(label) + '" data-tip="' + esc(label) + '"><i style="height:' + Math.max(percent(a), 4) + '%"></i></span>';
    }).join('');
    return '<li class="chapter-row"><div class="info"><b>' + esc(c.label) + '</b><small>' + change + '</small>' +
      (c.weak.length ? '<small class="weak-topics">ควรเน้น: ' + esc(c.weak.join(', ')) + '</small>' : '<small class="all-right">ครั้งล่าสุดถูกทุกข้อ</small>') + links + '</div>' +
      '<div class="trend">' + columns + '</div><strong class="latest">' + percent(last) + '%</strong></li>';
  }

  function courseCard(course) {
    const practiced = course.chapters.filter(c => c.attempts.length);
    const skills = Object.entries(course.skills).map(([name, s]) =>
      '<div class="skill-row"><span>' + esc(name) + '</span><span class="meter"><i style="width:' + Math.round(s.right / s.total * 100) + '%"></i></span><span>' + s.right + '/' + s.total + '</span></div>').join('');
    const rows = practiced.flatMap(c => c.attempts.map((a, i) => '<tr><td>' + esc(c.label) + '</td><td>' + (i + 1) + '</td><td>' + a.score + '/' + a.total + '</td><td>' + esc(when(a.at)) + '</td></tr>')).join('');
    return '<section class="panel course-progress"><header><div><h2>' + esc(course.name) + '</h2><small class="muted">' + esc(course.code) + ' · ฝึกแล้ว ' + practiced.length + ' จาก ' + course.chapters.length + ' บท</small></div>' +
      '<button type="button" class="btn secondary" data-practice="' + course.id + '">' + (practiced.length ? 'ฝึกต่อ' : 'เริ่มฝึก') + '</button></header>' +
      '<ul class="chapter-list">' + course.chapters.map(chapterRow).join('') + '</ul>' +
      (skills ? '<h3>ตอบถูกแยกตามแนวข้อ</h3><div class="skill-rows">' + skills + '</div>' : '') +
      (rows ? '<details class="table-view"><summary>ดูเป็นตาราง</summary><div class="tablewrap"><table><tr><th>บท</th><th>ครั้งที่</th><th>คะแนน</th><th>เมื่อ</th></tr>' + rows + '</table></div></details>' : '') + '</section>';
  }

  window.progressPage = (root, practice) => {
    let alive = true;
    root.innerHTML = '<p class="muted">กำลังโหลด…</p>';
    async function load(note = '') {
      let courses;
      try { courses = await api('/progress'); }
      catch (error) { if (alive) root.innerHTML = '<p class="muted">' + esc(error.message) + '</p>'; return; }
      if (!alive) return;
      const chapters = courses.flatMap(c => c.chapters), done = chapters.filter(c => c.attempts.length);
      const sets = done.reduce((n, c) => n + c.attempts.length, 0);
      const average = done.length ? Math.round(done.reduce((n, c) => n + percent(c.attempts[c.attempts.length - 1]), 0) / done.length) + '%' : '–';
      // วิชาที่เคยฝึกขึ้นก่อน
      courses.sort((a, b) => b.chapters.filter(c => c.attempts.length).length - a.chapters.filter(c => c.attempts.length).length);
      root.innerHTML = '<div class="progress-page"><div class="heading"><div><h1>พัฒนาการของฉัน</h1><p>สรุปจากข้อฝึกที่ทำครบ ผลรายคนเห็นได้เฉพาะบัญชีนี้ อาจารย์เห็นแค่ภาพรวมของห้องแบบไม่ระบุตัว</p></div></div>' +
        '<div class="stats">' + tile('ข้อฝึกที่ทำครบ', sets, 'ชุด') + tile('บทที่ฝึกแล้ว', done.length + '/' + chapters.length, 'บท') + tile('คะแนนล่าสุดเฉลี่ย', average, 'เฉลี่ยจากบทที่ฝึก') + '</div>' +
        courses.map(courseCard).join('') +
        '<p class="muted caution">ข้อแต่ละชุดไม่ซ้ำกันและความยากอาจต่างกัน ใช้ดูแนวโน้ม ไม่ใช่คะแนนของรายวิชา</p>' +
        '<section class="panel data-control"><div><h2>ข้อมูลของคุณ</h2><p class="muted">ลบแชตและผลข้อฝึกของบัญชีนี้ได้ทุกเมื่อ คำตอบของอาจารย์ที่อยู่ในคลังแบบไม่มีชื่อผู้ถามจะยังอยู่</p></div>' +
        '<button type="button" class="btn danger" data-delete>ลบข้อมูลของฉัน</button></section><p class="muted" role="status">' + esc(note) + '</p></div>';
      root.querySelectorAll('[data-practice]').forEach(b => { b.onclick = () => practice(Number(b.dataset.practice)); });
      root.querySelector('[data-delete]').onclick = async e => {
        if (!window.confirm('ลบแชตและผลข้อฝึกทั้งหมดของบัญชีนี้? ลบแล้วกู้คืนไม่ได้')) return;
        e.target.disabled = true;
        try {
          const gone = await api('/me/data', { method: 'DELETE' });
          load('ลบแล้ว: ข้อความ ' + gone.messages + ' รายการ ข้อฝึก ' + gone.quizzes + ' ชุด');
        } catch (error) { load(error.message); }
      };
    }
    load();
    return () => { alive = false; };
  };
})();
