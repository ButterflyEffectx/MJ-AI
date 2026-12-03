'use strict';
// กติกาแรงก์ เหรียญรายบท และถ้วยความสำเร็จ คำนวณจากผลข้อฝึกที่ทำครบเท่านั้น
(() => {
  const XP = { right: 10, set: 20, better: 50 };
  const TIERS = [
    { key: 'bronze', name: 'BRONZE', th: 'ทองแดง', min: 0, colors: ['#f3c29a', '#b8703d', '#6e3a1c'] },
    { key: 'silver', name: 'SILVER', th: 'เงิน', min: 250, colors: ['#ffffff', '#aebdc8', '#5d6e7c'] },
    { key: 'gold', name: 'GOLD', th: 'ทอง', min: 700, colors: ['#fff1b0', '#eab52f', '#96650a'] },
    { key: 'platinum', name: 'PLATINUM', th: 'แพลทินัม', min: 1500, colors: ['#e4fffb', '#4fd0c0', '#13736c'] },
    { key: 'diamond', name: 'DIAMOND', th: 'เพชร', min: 3000, colors: ['#eef2ff', '#7ea2ff', '#4a3bb5'] },
  ];
  // เหรียญของบท ดูจากคะแนนดีที่สุด จึงไม่ถูกลดเมื่อพลาดในรอบใหม่
  const MEDALS = [
    { tier: 0, min: 0 }, { tier: 1, min: 60 }, { tier: 2, min: 80 }, { tier: 4, min: 100 },
  ];

  const percent = a => Math.round(a.score / a.total * 100);
  const best = attempts => attempts.reduce((m, a) => Math.max(m, percent(a)), 0);
  const day = at => { const d = new Date(at); return Math.round(new Date(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5); };

  function medal(attempts) {
    if (!attempts.length) return null;
    const score = best(attempts);
    const at = MEDALS.filter(m => score >= m.min).length - 1;
    const next = MEDALS[at + 1];
    return { tier: TIERS[MEDALS[at].tier], score, next: next ? { tier: TIERS[next.tier], min: next.min } : null };
  }

  // วันที่ฝึกต่อเนื่อง นับถึงวันนี้หรือเมื่อวาน
  function streak(days, today) {
    const set = new Set(days);
    let at = set.has(today) ? today : today - 1, count = 0;
    while (set.has(at - count)) count++;
    return { count, today: set.has(today) };
  }

  function summary(courses, now = Date.now()) {
    const chapters = courses.flatMap(c => c.chapters), done = chapters.filter(c => c.attempts.length);
    let xp = 0, right = 0, total = 0, gain = 0, comebacks = 0;
    for (const chapter of done) {
      let top = null;
      for (const a of chapter.attempts) {
        right += a.score; total += a.total;
        xp += a.score * XP.right + XP.set;
        if (top !== null && percent(a) > top) xp += XP.better;
        top = Math.max(top ?? 0, percent(a));
      }
      const rise = best(chapter.attempts) - percent(chapter.attempts[0]);
      gain = Math.max(gain, rise);
      if (rise >= 20) comebacks++;
    }
    const level = TIERS.filter(t => xp >= t.min).length - 1;
    const tier = TIERS[level], next = TIERS[level + 1] || null;
    const attempts = done.flatMap(c => c.attempts);
    const medals = done.map(c => medal(c.attempts));
    const gold = medals.filter(m => m.score >= 80).length;
    const run = streak(attempts.map(a => day(a.at)), day(now));
    const practicedCourses = courses.filter(c => c.chapters.some(x => x.attempts.length)).length;
    const badge = (icon, name, how, have, need) => ({ icon, name, how, have: Math.min(have, need), need, got: have >= need });
    return {
      xp, level, tier, next, started: attempts.length > 0,
      toNext: next ? next.min - xp : 0,
      span: next ? Math.round((xp - tier.min) / (next.min - tier.min) * 100) : 100,
      sets: attempts.length, accuracy: total ? Math.round(right / total * 100) : null, gain,
      streak: run, done: done.length, chapters: chapters.length, gold,
      badges: [
        badge('flag', 'ก้าวแรก', 'ทำข้อฝึกครบ 1 ชุด', attempts.length, 1),
        badge('star', 'เต็มร้อย', 'ได้คะแนนเต็ม 1 ชุด', attempts.some(a => a.score === a.total) ? 1 : 0, 1),
        badge('up', 'คัมแบ็ก', 'ทำบทเดิมดีขึ้น 20 คะแนน', comebacks, 1),
        badge('fire', 'ไฟติด', 'ฝึกต่อเนื่อง 3 วัน', run.count, 3),
        badge('crown', 'สะสมทอง', 'เหรียญทองขึ้นไป 3 บท', gold, 3),
        badge('map', 'นักสำรวจ', 'ฝึกครบ 2 วิชา', practicedCourses, 2),
      ],
    };
  }

  // บทที่น่าทำต่อ: บทที่ใกล้ได้เหรียญสูงขึ้นที่สุด ถ้าไม่มีให้เริ่มบทใหม่
  function mission(courses) {
    const rows = courses.flatMap(course => course.chapters.map(chapter => ({ course, chapter, medal: medal(chapter.attempts) })));
    const climbing = rows.filter(r => r.medal?.next).sort((a, b) => (a.medal.next.min - a.medal.score) - (b.medal.next.min - b.medal.score) || a.medal.score - b.medal.score);
    return climbing[0] || rows.find(r => !r.medal) || null;
  }

  let serial = 0;
  const STAR = 'M32 18l4.100 8.600 9.400 1.200-6.900 6.500 1.800 9.300L32 39l-8.400 4.600 1.800-9.300-6.900-6.500 9.400-1.200z';
  // ตราแรงก์วาดด้วย SVG ยิ่งระดับสูงยิ่งมีปีกและมงกุฎ
  function emblem(tier, { locked = false, plain = false } = {}) {
    const level = TIERS.indexOf(tier), id = 'rk' + (++serial);
    const [light, mid, dark] = locked ? ['#e6ebe8', '#aab5af', '#707d76'] : tier.colors;
    const wings = !plain && level >= 2 ? '<path fill="url(#' + id + ')" d="M13 20L1 15l5 10-4 1 7 8-3 2 10 7z M51 20l12-5-5 10 4 1-7 8 3 2-10 7z"/>' : '';
    const crown = !plain && level >= 3 ? '<path fill="url(#' + id + ')" stroke="' + dark + '" stroke-width="1" d="M22 8l1-8 5 4.500L32 0l4 4.500L41 0l1 8z"/>' : '';
    const core = level === 4
      ? '<path fill="#fff" d="M22 27l5-7h10l5 7-10 16z"/><path fill="none" stroke="' + mid + '" stroke-width="1" d="M22 27h20M27 20l-1 7 6 16 6-16-1-7M26 27l6-7 6 7"/>'
      : '<path fill="#fff" d="' + STAR + '"/>';
    const pips = plain ? '' : Array.from({ length: level + 1 }, (_, i) => '<circle cx="' + (32 + (i - level / 2) * 6) + '" cy="49" r="1.900" fill="#fff"/>').join('');
    return '<svg class="emblem" viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="' + id + '" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" stop-color="' + light + '"/><stop offset=".5" stop-color="' + mid + '"/><stop offset="1" stop-color="' + dark + '"/></linearGradient></defs>' +
      wings + '<path fill="url(#' + id + ')" d="M32 5l23 9v18c0 14-10 23-23 29C19 55 9 46 9 32V14z"/>' +
      '<path fill="' + dark + '" opacity=".55" d="M32 11l17 7v14c0 10.500-7 17.500-17 22.500C22 49.500 15 42.500 15 32V18z"/>' +
      '<path fill="#fff" opacity=".18" d="M32 11l17 7v8L15 40c0-2 0-22 0-22z"/>' + core + pips + crown + '</svg>';
  }

  window.MJRank = { TIERS, XP, MEDALS, emblem, medal, mission, percent, summary };
})();
