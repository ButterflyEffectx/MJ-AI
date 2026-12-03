'use strict';
// ติดตั้งเป็นแอป และเปิด/ปิดการแจ้งเตือนของอุปกรณ์นี้
(() => {
  const { api } = window.MJ;
  const supported = 'serviceWorker' in navigator && window.isSecureContext;
  const registration = supported ? navigator.serviceWorker.register('/sw.js').catch(() => null) : Promise.resolve(null);
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  let installEvent = null;

  window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); installEvent = e; window.dispatchEvent(new Event('mj-install')); });
  window.addEventListener('appinstalled', () => { installEvent = null; window.dispatchEvent(new Event('mj-install')); });

  const bytes = base64 => Uint8Array.from(atob(base64.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
  const scope = who => '/push/' + who + '/';

  // service worker สำหรับรับแจ้งเตือนของผู้รับแบบนั้น (แยกจากตัวที่ดูแลหน้าเว็บ)
  async function worker(who, create) {
    if (!supported) return null;
    const found = await navigator.serviceWorker.getRegistration(scope(who));
    if (found?.scope.endsWith(scope(who))) return found;
    return create ? navigator.serviceWorker.register('/sw.js?for=' + who, { scope: scope(who) }) : null;
  }

  async function subscription(who) {
    const reg = await worker(who);
    return reg?.pushManager ? reg.pushManager.getSubscription() : null;
  }

  const activated = reg => new Promise((resolve, reject) => {
    const started = Date.now();
    (function wait() {
      if (reg.active) return resolve(reg);
      if (Date.now() - started > 15000) return reject(new Error('เตรียมการแจ้งเตือนไม่สำเร็จ ลองใหม่อีกครั้ง'));
      setTimeout(wait, 200);
    })();
  });

  // who = 'student' หรือ 'staff' คืน 'on' 'off' 'blocked' 'insecure' 'ios-install' 'unsupported'
  async function status(who) {
    if (!window.isSecureContext) return 'insecure';
    if (ios && !standalone()) return 'ios-install';
    if (!supported || !('PushManager' in window) || !('Notification' in window)) return 'unsupported';
    if (Notification.permission === 'denied') return 'blocked';
    return Notification.permission === 'granted' && await subscription(who) ? 'on' : 'off';
  }

  async function enable(who) {
    // ต้องขอสิทธิ์ทันทีหลังกดปุ่ม ไม่งั้นบางเบราว์เซอร์ไม่ถาม
    if (await Notification.requestPermission() !== 'granted') return;
    const reg = await activated(await worker(who, true)), { key } = await api('/push/key');
    const sub = await reg.pushManager.getSubscription() || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(key) });
    await api('/push/subscribe', { method: 'POST', body: { endpoint: sub.endpoint } });
  }

  async function disable(who) {
    const sub = await subscription(who);
    if (!sub) return;
    try { await api('/push/subscribe', { method: 'DELETE', body: { endpoint: sub.endpoint } }); } catch { /* ออกจากบัญชีแล้ว */ }
    await sub.unsubscribe();
  }

  window.MJApp = {
    status, enable, disable, ios, standalone,
    canInstall: () => !!installEvent,
    async install() { if (!installEvent) return; await installEvent.prompt(); installEvent = null; window.dispatchEvent(new Event('mj-install')); },
  };
  navigator.serviceWorker?.addEventListener('message', e => { if (e.data?.goto) location.hash = e.data.goto; });
})();
