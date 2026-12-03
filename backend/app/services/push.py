"""Web Push แจ้งอาจารย์ว่ามีคำถามเข้า และแจ้งนักศึกษาว่าได้คำตอบแล้ว

ส่งแบบไม่มีเนื้อหา: บริการ push ของ Apple, Google, Mozilla จึงไม่เห็นคำถามหรือชื่อใคร
ข้อความบนเครื่องเขียนไว้ใน frontend/sw.js
"""
import base64
import logging
import time
from urllib.parse import urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .. import config

log = logging.getLogger("mj.push")

# รับเฉพาะบริการ push จริง กันใครให้เซิร์ฟเวอร์ยิงคำขอไปที่อื่น
PUSH_HOSTS = ("fcm.googleapis.com", ".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")


def allowed(endpoint: str) -> bool:
    parts = urlsplit(endpoint)
    host = parts.hostname or ""
    return parts.scheme == "https" and any(host == h.lstrip(".") or host.endswith(h) for h in PUSH_HOSTS)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def keys(conn) -> tuple[str, str]:
    """(กุญแจลับ PEM, กุญแจสาธารณะ base64url) สร้างครั้งแรกแล้วเก็บไว้ในฐานข้อมูล"""
    fresh = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    conn.execute("INSERT INTO app_settings (key, value) VALUES ('vapid', %s) ON CONFLICT (key) DO NOTHING", (fresh,))
    pem = conn.execute("SELECT value FROM app_settings WHERE key = 'vapid'").fetchone()["value"]
    public = serialization.load_pem_private_key(pem.encode(), None).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return pem, _b64(public)


def notify(conn, user_id: int) -> int:
    """ส่งถึงทุกอุปกรณ์ของผู้ใช้ คืนจำนวนที่ส่งสำเร็จ อุปกรณ์ที่ยกเลิกแล้วถูกลบ"""
    rows = conn.execute("SELECT endpoint FROM push_subscriptions WHERE user_id = %s", (user_id,)).fetchall()
    if not rows:
        return 0
    pem, public = keys(conn)
    sent = 0
    for row in rows:
        endpoint = row["endpoint"]
        parts = urlsplit(endpoint)
        token = jwt.encode({"aud": f"{parts.scheme}://{parts.netloc}", "exp": int(time.time()) + 12 * 3600,
                            "sub": config.VAPID_SUBJECT}, pem, algorithm="ES256")
        try:
            res = httpx.post(endpoint, timeout=10, headers={
                "Authorization": f"vapid t={token}, k={public}", "TTL": "86400", "Urgency": "high",
                "Content-Length": "0"})
        except httpx.HTTPError as exc:
            log.warning("ส่ง push ไม่ได้: %s", type(exc).__name__)
            continue
        if res.status_code in (404, 410):
            conn.execute("DELETE FROM push_subscriptions WHERE endpoint = %s", (endpoint,))
        elif res.status_code < 300:
            sent += 1
        else:
            log.warning("push %s ตอบ %s %s", parts.netloc, res.status_code, res.text[:200])
    return sent
