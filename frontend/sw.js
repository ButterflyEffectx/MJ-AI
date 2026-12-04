'use strict';
// service worker: เปิดเป็นแอปได้ เก็บเฉพาะไฟล์หน้าเว็บ ไม่เก็บข้อมูลจาก /api เด็ดขาด
const CACHE = 'mj-shell-v2';
// ลงทะเบียนแยกตามผู้รับ (?for=student หรือ staff) แต่ละอันมีปลายทาง push ของตัวเอง
const STUDENT = new URL(self.location.href).searchParams.get('for') === 'student';

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys()
    .then(names => Promise.all(names.filter(n => n !== CACHE).map(n => caches.delete(n))))
    .then(() => self.clients.claim()));
});

// ขอของใหม่ก่อนเสมอ ใช้สำเนาเฉพาะตอนต่อเครือข่ายไม่ได้
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')
      || url.pathname.endsWith('.mp4') || event.request.headers.has('range')) return;  // วิดีโอปล่อยให้เบราว์เซอร์จัดการเอง
  event.respondWith(fetch(event.request).then(response => {
    if (response.ok) { const copy = response.clone(); event.waitUntil(caches.open(CACHE).then(c => c.put(event.request, copy))); }
    return response;
  }).catch(async () => (await caches.match(event.request)) || (event.request.mode === 'navigate' && await caches.match('/')) || Response.error()));
});

// push ไม่มีเนื้อหา ข้อความจึงเป็นกลางๆ ไม่มีคำถามหรือชื่อใคร
self.addEventListener('push', event => {
  event.waitUntil(self.registration.showNotification('MJ AI', {
    body: STUDENT ? 'พี่เอ็มเจตอบแล้วครับ เปิดดูได้เลย' : 'มีคำถามจากนักศึกษารอคำตอบครับ',
    icon: '/icons/icon-192.png', badge: '/icons/badge-96.png', tag: STUDENT ? 'mj-answer' : 'mj-inbox', renotify: true,
    data: { url: STUDENT ? '/#chat' : '/#inbox', goto: STUDENT ? 'chat' : 'inbox' },
  }));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(windows => {
    const open = windows[0];
    if (open) return open.focus().then(w => w.postMessage({ goto: event.notification.data.goto }));
    return self.clients.openWindow(event.notification.data.url);
  }));
});
