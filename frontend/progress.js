'use strict';
// หน้า "พัฒนาการของฉัน": ตัวเลขทั้งหมดมาจากผลข้อฝึกของเจ้าของบัญชี
(() => {
  const { api, esc } = window.MJ;
  const { TIERS, XP, emblem, medal, mission, percent, summary } = window.MJRank;
  const when = at => new Date(at).toLocaleDateString('th-TH', { day: 'numeric', month: 'short' }) + ' ' + new Date(at).toLocaleTimeString('th-TH', { hour: '2-digit', minute: '2-digit' });
  const ICONS = {
    flag: 'M5 21V4m0 1h11l-2 4 2 4H5',
    star: 'M12 3l2.7 5.8 6.3.8-4.6 4.3 1.2 6.2L12 17l-5.600 3.100 1.200-6.200L3 9.600l6.300-.8z',
    up: 'M4 17l6-6 4 4 6-7m-5 0h5v5',
    fire: 'M12 3c1 4 6 5.500 6 11a6 6 0 0 1-12 0c0-2.500 1.500-4 2.500-5 .2 2 1 3 2 3.500C10 9 10.500 6 12 3z',
    crown: 'M4 18h16M4 15L3 6l5 4 4-6 4 6 5-4-1 9z',
    map: 'M9 4L3 6.500v13.500L9 17.500l6 2.500 6-2.500V4l-6 2.500zm0 0v13.500m6-11V20',
    lock: 'M6 11h12v9H6zm2 0V8a4 4 0 0 1 8 0v3',
    bolt: 'M13 3L5 13.500h6L10 21l8-10.500h-6z',
  };
  const icon = name => '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="' + ICONS[name] + '"/></svg>';
  const tone = tier => 'style="--tier:' + tier.colors[1] + ';--tier-light:' + tier.colors[0] + '"';

  function hero(s) {
    const tier = s.started ? s.tier : TIERS[0];
    const goal = !s.chapters ? 'อาจารย์ยังไม่ได้เพิ่มบทเรียน เมื่อมีบทแล้วเริ่มเก็บแรงก์ได้เลย'
      : !s.started ? 'ทำข้อฝึกชุดแรกให้ครบ เพื่อปลดล็อกแรงก์แรกของคุณ'
      : s.next ? 'อีก <b>' + s.toNext + ' XP</b> จะเลื่อนเป็น <b>' + s.next.name + '</b>' : 'คุณอยู่แรงก์สูงสุดแล้ว รักษาฟอร์มไว้!';
    const ladder = TIERS.map((t, i) => {
      const reached = s.started && i <= s.level;
      return '<li class="' + (reached ? 'reached' : '') + (reached && i === s.level ? ' now' : '') + '" ' + tone(t) + '>' + emblem(t, { locked: !reached, plain: true }) +
        '<b>' + t.name + '</b><small>' + t.min.toLocaleString() + ' XP</small></li>';
    }).join('');
    return '<section class="rank-hero ' + (s.started ? '' : 'unranked') + '" ' + tone(tier) + '>' +
      '<div class="rank-top"><div class="rank-badge">' + emblem(tier, { locked: !s.started }) + (s.started ? '' : '<span class="lockmark">' + icon('lock') + '</span>') + '</div>' +
      '<div class="rank-info"><span class="eyebrow">แรงก์ของคุณ</span><h2>' + (s.started ? s.tier.name : 'UNRANKED') + '</h2>' +
      '<p class="rank-th">' + (s.started ? 'ระดับ' + s.tier.th : 'ยังไม่จัดอันดับ') + '</p>' +
      '<div class="xp-line"><strong data-count="' + s.xp + '">0</strong><span>XP</span></div>' +
      '<div class="xp-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + (s.started ? s.span : 0) + '" aria-label="ความคืบหน้าไปแรงก์ถัดไป"><i style="width:' + (s.started ? Math.max(s.span, 3) : 0) + '%"></i></div>' +
      '<p class="goal">' + goal + '</p></div></div>' +
      '<ol class="ladder">' + ladder + '</ol>' +
      '<p class="rules">' + icon('bolt') + 'ตอบถูกข้อละ ' + XP.right + ' XP · ทำครบชุด +' + XP.set + ' · ทำบทเดิมได้ดีกว่าเคย +' + XP.better + '</p></section>';
  }

  function missionCard(courses) {
    const m = mission(courses);
    if (!m) return '';
    const target = m.medal ? m.medal.next : { tier: TIERS[2], min: 80 };
    const title = m.medal ? 'ดันให้ถึง ' + target.min + '% รับเหรียญ' + target.tier.th : 'เปิดบทใหม่ ลุ้นเหรียญ' + target.tier.th;
    const note = m.medal ? 'ตอนนี้ดีที่สุด ' + m.medal.score + '% อีกนิดเดียว' : 'ได้ ' + target.min + '% ขึ้นไปในครั้งแรก รับเหรียญทองเลย';
    return '<section class="mission" ' + tone(target.tier) + '>' + emblem(target.tier, { plain: true }) +
      '<div><span class="eyebrow">ภารกิจถัดไป</span><h3>' + title + '</h3><p>' + esc(m.chapter.label) + ' · ' + esc(m.course.name) + '</p><small>' + note + '</small></div>' +
      '<button type="button" class="mission-go" data-practice="' + m.course.id + '">ลุยเลย →</button></section>';
  }

  function numbers(s) {
    const tile = (name, label, value, note, hot) => '<div class="power ' + name + (hot ? ' hot' : '') + '">' + icon(name) + '<div><strong>' + value + '</strong><span>' + label + '</span><small>' + note + '</small></div></div>';
    return '<div class="powers">' +
      tile('fire', 'วันต่อเนื่อง', s.streak.count, s.streak.today ? 'วันนี้ฝึกแล้ว' : s.streak.count ? 'ฝึกวันนี้เพื่อไม่ให้ไฟดับ' : 'จุดไฟด้วยข้อฝึกชุดแรก', s.streak.count > 0) +
      tile('star', 'ความแม่นรวม', s.accuracy === null ? '–' : s.accuracy + '%', 'ข้อที่ตอบถูกจากทั้งหมด', s.accuracy >= 80) +
      tile('up', 'พัฒนาสูงสุด', s.gain > 0 ? '+' + s.gain : '–', s.gain > 0 ? 'คะแนน เทียบครั้งแรกของบท' : 'ทำบทเดิมซ้ำเพื่อวัด', s.gain > 0) +
      tile('flag', 'บทที่พิชิต', s.done + '/' + s.chapters, 'ทำแล้ว ' + s.sets + ' ชุด', s.done > 0) + '</div>';
  }

  function trophies(s) {
    const got = s.badges.filter(b => b.got).length;
    return '<section class="trophies"><header><h2>ความสำเร็จ</h2><span>ปลดล็อกแล้ว ' + got + '/' + s.badges.length + '</span></header><ul>' +
      s.badges.map(b => '<li class="' + (b.got ? 'got' : '') + '"><span class="hex">' + icon(b.icon) + '</span><b>' + b.name + '</b><small>' + b.how + '</small>' +
        (b.got ? '<em>สำเร็จ ✓</em>' : '<span class="track" aria-label="' + b.have + ' จาก ' + b.need + '"><i style="width:' + Math.round(b.have / b.need * 100) + '%"></i></span><em>' + b.have + '/' + b.need + '</em>') + '</li>').join('') +
      '</ul></section>';
  }

  function chapterCard(c) {
    const m = medal(c.attempts);
    const links = c.links.map(l => '<span class="linked">เชื่อมกับวิชา' + esc(l.course) + ': ' + esc(l.concept) + '</span>').join('');
    if (!m) return '<li class="chapter idle">' + emblem(TIERS[0], { locked: true, plain: true }) + '<div class="info"><b>' + esc(c.label) + '</b><small>ยังไม่ได้ฝึก · เหรียญรออยู่</small>' + links + '</div></li>';
    const shown = c.attempts.slice(-8), last = c.attempts[c.attempts.length - 1], first = c.attempts[0];
    const change = c.attempts.length > 1 ? 'ครั้งแรก ' + percent(first) + '% → ล่าสุด ' + percent(last) + '%' : 'ฝึกแล้ว 1 ครั้ง ได้ ' + percent(last) + '%';
    const columns = shown.map((a, i) => {
      const n = c.attempts.length - shown.length + i + 1;
      const label = 'ครั้งที่ ' + n + ': ' + a.score + '/' + a.total + ' (' + percent(a) + '%) · ' + when(a.at);
      return '<span class="column" tabindex="0" role="img" aria-label="' + esc(label) + '" data-tip="' + esc(label) + '"><i style="height:' + Math.max(percent(a), 6) + '%"></i></span>';
    }).join('');
    return '<li class="chapter" ' + tone(m.tier) + '>' + emblem(m.tier, { plain: true }) +
      '<div class="info"><b>' + esc(c.label) + '</b><span class="tag">เหรียญ' + m.tier.th + '</span><small>' + change + '</small>' +
      (c.weak.length ? '<small class="weak-topics">ควรเน้น: ' + esc(c.weak.join(', ')) + '</small>' : '<small class="all-right">ครั้งล่าสุดถูกทุกข้อ</small>') + links +
      (m.next ? '<small class="upnext">อีก ' + (m.next.min - m.score) + ' คะแนน ได้เหรียญ' + m.next.tier.th + '</small>' : '<small class="upnext max">เหรียญสูงสุดแล้ว</small>') + '</div>' +
      '<div class="trend">' + columns + '</div><strong class="best">' + m.score + '<i>%</i><span>ดีที่สุด</span></strong></li>';
  }

  function courseCard(course) {
    const practiced = course.chapters.filter(c => c.attempts.length);
    const mastery = course.chapters.length ? Math.round(course.chapters.reduce((n, c) => n + (medal(c.attempts)?.score || 0), 0) / course.chapters.length) : 0;
    const skills = Object.entries(course.skills).map(([name, s]) =>
      '<div class="skill-row"><span>' + esc(name) + '</span><span class="meter"><i style="width:' + Math.round(s.right / s.total * 100) + '%"></i></span><span>' + s.right + '/' + s.total + '</span></div>').join('');
    const rows = practiced.flatMap(c => c.attempts.map((a, i) => '<tr><td>' + esc(c.label) + '</td><td>' + (i + 1) + '</td><td>' + a.score + '/' + a.total + '</td><td>' + esc(when(a.at)) + '</td></tr>')).join('');
    const ready = course.chapters.length > 0;
    return '<section class="course-progress"><header><span class="ring" style="--value:' + mastery + '" role="img" aria-label="ความชำนาญ ' + mastery + '%"><b>' + mastery + '<i>%</i></b></span>' +
      '<div><h2>' + esc(course.name) + '</h2><small>' + esc(course.code) + ' · ' + (ready ? 'ฝึกแล้ว ' + practiced.length + ' จาก ' + course.chapters.length + ' บท' : 'รออาจารย์เพิ่มบทเรียน') + '</small></div>' +
      (ready ? '<button type="button" class="btn" data-practice="' + course.id + '">' + (practiced.length ? 'ฝึกต่อ' : 'เริ่มฝึก') + '</button>' : '<span class="soon">' + icon('lock') + 'เร็วๆ นี้</span>') + '</header>' +
      (ready ? '<ul class="chapter-list">' + course.chapters.map(chapterCard).join('') + '</ul>' : '') +
      (skills ? '<h3>ตอบถูกแยกตามแนวข้อ</h3><div class="skill-rows">' + skills + '</div>' : '') +
      (rows ? '<details class="table-view"><summary>ดูเป็นตาราง</summary><div class="tablewrap"><table><tr><th>บท</th><th>ครั้งที่</th><th>คะแนน</th><th>เมื่อ</th></tr>' + rows + '</table></div></details>' : '') + '</section>';
  }

  // ฉลองเมื่อแรงก์สูงกว่าครั้งก่อนที่เปิดหน้านี้ (จำในเบราว์เซอร์ แยกตามบัญชี)
  function levelUp(s, owner) {
    const key = 'mj-rank-' + owner, now = s.started ? s.level : -1;
    let before = null;
    try { before = localStorage.getItem(key); localStorage.setItem(key, String(now)); } catch { return; }
    if (now < 0 || before === null || now <= Number(before)) return;
    const dialog = document.createElement('dialog');
    dialog.id = 'levelup';
    dialog.setAttribute('style', '--tier:' + s.tier.colors[1] + ';--tier-light:' + s.tier.colors[0]);
    const sparks = Array.from({ length: 22 }, (_, i) => '<i style="--a:' + Math.round(i * 360 / 22) + 'deg;--d:' + (i % 4) * 0.08 + 's"></i>').join('');
    dialog.innerHTML = '<div class="burst" aria-hidden="true">' + sparks + '</div>' + emblem(s.tier) + '<span class="eyebrow">เลื่อนแรงก์!</span><h2>' + s.tier.name + '</h2><p>เก่งขึ้นอีกขั้นแล้ว ตอนนี้คุณอยู่ระดับ' + s.tier.th + '</p><button type="button" class="mission-go">เยี่ยมเลย</button>';
    document.body.append(dialog);
    dialog.querySelector('button').onclick = () => dialog.close();
    dialog.addEventListener('close', () => dialog.remove());
    dialog.showModal();
  }

  function countUp(el) {
    if (!el) return;
    const end = Number(el.dataset.count), start = performance.now();
    if (!end || matchMedia('(prefers-reduced-motion: reduce)').matches) { el.textContent = end.toLocaleString(); return; }
    const step = now => {
      const t = Math.min((now - start) / 900, 1);
      el.textContent = Math.round(end * (1 - Math.pow(1 - t, 3))).toLocaleString();
      if (t < 1 && el.isConnected) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  window.progressPage = (root, practice, owner) => {
    let alive = true;
    root.innerHTML = window.MJ.loader('กำลังรวบรวมผลของคุณ');
    async function load(note = '') {
      let courses;
      try { courses = await api('/progress'); }
      catch (error) { if (alive) root.innerHTML = '<p class="muted">' + esc(error.message) + '</p>'; return; }
      if (!alive) return;
      // วิชาที่เคยฝึกขึ้นก่อน ตามด้วยวิชาที่มีบทให้ฝึก
      const score = c => c.chapters.filter(x => x.attempts.length).length * 1000 + c.chapters.length;
      courses.sort((a, b) => score(b) - score(a));
      const s = summary(courses);
      root.innerHTML = '<div class="progress-page"><div class="heading"><div><h1>พัฒนาการของฉัน</h1><p>เก่งขึ้นเท่าไร แรงก์สูงขึ้นเท่านั้น ผลรายคนเห็นได้เฉพาะบัญชีนี้ อาจารย์เห็นแค่ภาพรวมของห้องแบบไม่ระบุตัว</p></div></div>' +
        hero(s) + missionCard(courses) + numbers(s) + trophies(s) +
        '<h2 class="section-title">เหรียญรายวิชา</h2>' + courses.map(courseCard).join('') +
        '<p class="muted caution">เหรียญดูจากคะแนนดีที่สุดของแต่ละบท: ทองแดงเมื่อฝึกครบ เงิน 60% ทอง 80% เพชร 100% · แรงก์และเหรียญใช้สร้างแรงใจในการฝึก ไม่ใช่คะแนนของรายวิชา</p>' +
        '<section class="panel data-control"><div><h2>ข้อมูลของคุณ</h2><p class="muted">ลบแชตและผลข้อฝึกของบัญชีนี้ได้ทุกเมื่อ คำตอบของอาจารย์ที่อยู่ในคลังแบบไม่มีชื่อผู้ถามจะยังอยู่</p></div>' +
        '<button type="button" class="btn danger" data-delete>ลบข้อมูลของฉัน</button></section><p class="muted" role="status">' + esc(note) + '</p></div>';
      countUp(root.querySelector('[data-count]'));
      levelUp(s, owner);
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
    return () => { alive = false; document.querySelector('#levelup')?.close(); };
  };
})();
