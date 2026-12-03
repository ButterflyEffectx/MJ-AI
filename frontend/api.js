'use strict';
// เรียก backend และแปลง markdown อย่างปลอดภัย
(() => {
  const TOKEN = 'mj-token'; // แยกต่อแท็บ จึงเปิดนักศึกษากับอาจารย์คู่กันได้
  const store = {
    get() { try { return sessionStorage.getItem(TOKEN) || ''; } catch { return ''; } },
    set(v) { try { v ? sessionStorage.setItem(TOKEN, v) : sessionStorage.removeItem(TOKEN); } catch {} },
  };
  // รหัสเข้าเว็บ (เฉพาะเว็บที่ตั้งรหัสไว้) ส่งมากับลิงก์ ?code=... ได้ แล้วลบออกจากแถบที่อยู่
  const CODE = 'mj-code';
  const access = {
    get() { try { return localStorage.getItem(CODE) || ''; } catch { return ''; } },
    set(v) { try { localStorage.setItem(CODE, v); } catch {} },
  };
  const given = new URLSearchParams(location.search).get('code');
  if (given) { access.set(given); history.replaceState(null, '', location.pathname + location.hash); }
  const authHeaders = () => ({
    ...(store.get() ? { Authorization: 'Bearer ' + store.get() } : {}),
    ...(access.get() ? { 'X-Access-Code': encodeURIComponent(access.get()) } : {}),
  });

  async function api(path, options = {}) {
    const headers = authHeaders();
    let body = options.body;
    if (body && !(body instanceof FormData)) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(body); }
    let res;
    try { res = await fetch('/api' + path, { method: options.method || 'GET', headers, body }); }
    catch { throw new Error('ติดต่อระบบไม่ได้ ตรวจสอบการเชื่อมต่อแล้วลองใหม่'); }
    const data = await res.json().catch(() => null);
    if (res.status === 401 && path !== '/auth/login') window.dispatchEvent(new Event('mj-logout'));
    if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'ทำรายการไม่สำเร็จ (' + res.status + ')');
    return data;
  }
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

  // escape ทุกอย่างก่อน แล้วค่อยสร้างแท็กเอง ข้อความจาก AI จึงแทรก HTML ไม่ได้
  const inline = s => s.split(/(`[^`]+`)/).map((part, i) => i % 2
    ? '<code>' + part.slice(1, -1) + '</code>'
    : part.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>')).join('');
  const cells = line => line.trim().replace(/^\||\|$/g, '').split('|').map(c => inline(c.trim()));
  function markdown(text) {
    const lines = esc(text).split('\n');
    let out = '', list = '', para = [];
    const flush = () => {
      if (para.length) { out += '<p>' + para.map(inline).join('<br>') + '</p>'; para = []; }
      if (list) { out += '</' + list + '>'; list = ''; }
    };
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      let m;
      if (/^\s*```/.test(line)) {
        flush();
        const code = [];
        while (++i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i]);
        out += '<pre><code>' + code.join('\n') + '</code></pre>';
      } else if ((m = line.match(/^(#{1,6})\s+(.*)/))) { flush(); out += '<h4>' + inline(m[2]) + '</h4>'; }
      else if (/^\s*(---|\*\*\*)\s*$/.test(line)) { flush(); out += '<hr>'; }
      else if ((m = line.match(/^&gt;\s?(.*)/))) { flush(); out += '<blockquote>' + inline(m[1]) + '</blockquote>'; }
      else if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] || '')) {
        flush();
        out += '<div class="tablewrap"><table><tr>' + cells(line).map(c => '<th>' + c + '</th>').join('') + '</tr>';
        for (i += 2; i < lines.length && /^\s*\|/.test(lines[i]); i++) out += '<tr>' + cells(lines[i]).map(c => '<td>' + c + '</td>').join('') + '</tr>';
        out += '</table></div>'; i--;
      } else if ((m = line.match(/^(\s*)(?:[-*•]|(\d+)\.)\s+(.*)/))) {
        const tag = m[2] ? 'ol' : 'ul';
        if (m[1].length >= 2 && list) { out += '<li class="sub">' + inline(m[3]) + '</li>'; continue; }
        if (para.length || (list && list !== tag)) flush();
        if (!list) { list = tag; out += m[2] ? '<ol start="' + m[2] + '">' : '<ul>'; }
        out += '<li>' + inline(m[3]) + '</li>';
      } else if (!line.trim()) flush();
      else { if (list) flush(); para.push(line); }
    }
    flush();
    return out;
  }
  // อัปโหลดด้วย XHR เพราะ fetch บอกความคืบหน้าขาส่งไม่ได้
  function upload(path, file, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest(), form = new FormData();
      form.append('file', file);
      xhr.open('POST', '/api' + path);
      Object.entries(authHeaders()).forEach(([name, value]) => xhr.setRequestHeader(name, value));
      xhr.upload.onprogress = e => { if (e.lengthComputable) onProgress(Math.round(e.loaded / e.total * 100)); };
      xhr.onerror = () => reject(new Error('ส่งไฟล์ไม่สำเร็จ ตรวจสอบการเชื่อมต่อแล้วลองใหม่'));
      xhr.onload = () => {
        let data = null;
        try { data = JSON.parse(xhr.responseText); } catch { /* ไม่ใช่ JSON */ }
        if (xhr.status === 401) window.dispatchEvent(new Event('mj-logout'));
        if (xhr.status < 300) resolve(data);
        else reject(new Error(typeof data?.detail === 'string' ? data.detail : 'ส่งไฟล์ไม่สำเร็จ (' + xhr.status + ')'));
      };
      xhr.send(form);
    });
  }
  // ไฟล์และภาพที่ต้องแนบ token
  async function blob(path) {
    let res;
    try { res = await fetch('/api' + path, { headers: authHeaders() }); }
    catch { throw new Error('ติดต่อระบบไม่ได้ ตรวจสอบการเชื่อมต่อแล้วลองใหม่'); }
    if (res.status === 401) window.dispatchEvent(new Event('mj-logout'));
    if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail || 'โหลดไฟล์ไม่สำเร็จ (' + res.status + ')');
    return res.blob();
  }
  // ตัวโหลดแบบเดียวกันทั้งเว็บ (พี่เอ็มเจกับวงแหวนหมุน)
  const loader = (text = 'กำลังโหลด') => '<div class="mj-loader" role="status"><span class="mj-ring"><img src="assets/avatar.webp" alt=""></span><span class="mj-dots" aria-hidden="true"><i></i><i></i><i></i></span><p>' + esc(text) + '</p></div>';
  window.MJ = { access, api, blob, esc, loader, markdown, store, upload };
})();
