'use strict';
// การ์ดต้อนรับทุกครั้งที่เปิดเว็บ: วิดีโอแนะนำและลิงก์ของทีม
// ใส่วิดีโอได้ที่ frontend/welcome.json: "youtube" (ลิงก์ YouTube) หรือ "video" (เช่น assets/intro.mp4)
(() => {
  const { esc } = window.MJ;
  const svg = d => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>';
  const GITHUB = 'M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.4-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.6 2.4 1.1 3 .9.1-.7.4-1.1.6-1.4-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .8-.3 2.8 1a9.6 9.6 0 0 1 5 0c1.9-1.3 2.7-1 2.7-1 .6 1.400.2 2.4.1 2.7.6.7 1 1.600 1 2.7 0 3.9-2.300 4.700-4.600 5 .4.3.7.9.7 1.9v2.8c0 .3.2.6.7.5A10 10 0 0 0 12 2z';
  const PLAY = 'M10 8.500v7l6-3.500z M3 7a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3z';

  const youtubeId = link => (String(link || '').match(/(?:youtu\.be\/|v=|embed\/|shorts\/|^)([\w-]{11})(?:[?&#]|$)/) || [])[1] || '';

  async function config() {
    try { return await (await fetch('welcome.json', { cache: 'no-cache' })).json(); }
    catch { return {}; }
  }
  function media(c) {
    const id = youtubeId(c.youtube);
    // เบราว์เซอร์ยอมให้เล่นเองเมื่อปิดเสียงเท่านั้น ผู้ชมกดเปิดเสียงได้ที่ตัวเล่น
    if (id) return '<iframe src="https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1&mute=1&playsinline=1&rel=0" title="วิดีโอแนะนำการใช้งาน MJ AI" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>';
    if (c.video) return '<video src="' + esc(c.video) + '" autoplay muted playsinline controls loop></video>';
    return '<div class="wl-soon"><img src="assets/teach.webp" alt=""><b>วิดีโอแนะนำการใช้งาน</b><span>ทีมกำลังจัดทำ เร็วๆ นี้ครับ</span></div>';
  }

  async function show() {
    const c = await config();
    if (document.querySelector('#welcome')) return;
    const id = youtubeId(c.youtube);
    const dialog = document.createElement('dialog');
    dialog.id = 'welcome';
    dialog.setAttribute('aria-labelledby', 'wl-title');
    dialog.innerHTML = '<button type="button" class="wl-x" aria-label="ปิดการ์ดแนะนำ">×</button>' +
      '<header><img src="assets/avatar.webp" alt=""><div><h2 id="wl-title">ยินดีต้อนรับสู่ MJ AI</h2><p>ดูวิธีใช้งานสั้นๆ ก่อนเริ่ม' + (c.video || id ? ' (กดเปิดเสียงได้ที่ตัวเล่น)' : '') + '</p></div></header>' +
      '<div class="wl-media">' + media(c) + '</div>' +
      '<footer><div class="wl-links">' +
      (c.github ? '<a href="' + esc(c.github) + '" target="_blank" rel="noopener noreferrer">' + svg(GITHUB) + 'GitHub</a>' : '') +
      (id ? '<a href="https://youtu.be/' + id + '" target="_blank" rel="noopener noreferrer">' + svg(PLAY) + 'YouTube</a>' : '<span class="wl-off">' + svg(PLAY) + 'YouTube เร็วๆ นี้</span>') +
      '</div><button type="button" class="btn wl-go">เริ่มใช้งาน</button></footer>';
    document.body.append(dialog);
    const close = () => dialog.close();
    dialog.querySelector('.wl-x').onclick = close;
    dialog.querySelector('.wl-go').onclick = close;
    dialog.addEventListener('close', () => dialog.remove());  // เอาออกทั้งกล่อง วิดีโอจึงหยุดเล่น
    dialog.showModal();
    dialog.querySelector('.wl-go').focus({ preventScroll: true });
  }

  window.MJWelcome = { show };
})();
