"""การป้องกันสำหรับเปิดให้คนภายนอกเข้า (deploy): รหัสเข้าเว็บ จำกัดการใช้ AI และพื้นที่เก็บไฟล์

ทุกอย่างปิดอยู่ถ้าไม่ได้ตั้งค่าใน environment เครื่องพัฒนาจึงทำงานเหมือนเดิม
"""
import hmac
import time
from datetime import date

from fastapi import HTTPException

from . import config, db

_failed: dict[str, list[float]] = {}
_recent: dict[int, list[float]] = {}
CODE_TRIES, CODE_WINDOW = 10, 300


def check_access(code: str, client: str) -> None:
    """ผ่านเมื่อไม่ได้ตั้งรหัสเข้าเว็บ หรือส่งรหัสถูก"""
    if not config.ACCESS_CODE:
        return
    now = time.time()
    tries = [t for t in _failed.get(client, []) if now - t < CODE_WINDOW]
    if len(tries) >= CODE_TRIES:
        raise HTTPException(429, "ลองรหัสผิดหลายครั้งเกินไป รอ 5 นาทีแล้วลองใหม่")
    if not hmac.compare_digest(code.encode(), config.ACCESS_CODE.encode()):
        if code:
            _failed[client] = tries + [now]
        raise HTTPException(403, "access_code")


def spend(user_id: int, weight: int = 1) -> None:
    """นับการเรียก AI: ต่อคนต่อนาที และรวมทั้งระบบต่อวัน (0 = ไม่จำกัด)"""
    if config.AI_PER_MINUTE:
        now = time.time()
        recent = [t for t in _recent.get(user_id, []) if now - t < 60]
        if len(recent) + weight > config.AI_PER_MINUTE:
            raise HTTPException(429, "ใช้งานถี่เกินไป รอสักครู่แล้วลองใหม่นะครับ")
        _recent[user_id] = recent + [now] * weight
    if config.AI_PER_DAY:
        # เก็บในฐานข้อมูล เพราะเซิร์ฟเวอร์ฟรีหลับและเริ่มใหม่ได้ระหว่างวัน
        key = f"usage:{date.today().isoformat()}"
        with db.connect() as conn:
            used = conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (%s, %s) ON CONFLICT (key) "
                "DO UPDATE SET value = (app_settings.value::int + %s)::text RETURNING value::int AS n",
                (key, str(weight), weight)).fetchone()["n"]
        if used > config.AI_PER_DAY:
            raise HTTPException(429, "วันนี้ระบบสาธิตใช้โควตา AI ครบแล้ว กรุณาลองใหม่พรุ่งนี้")


def check_storage(conn, incoming: int) -> None:
    """กันฐานข้อมูลเต็ม (แพ็กเกจฟรีมีพื้นที่จำกัด)"""
    if not config.STORAGE_LIMIT_MB:
        return
    used = conn.execute("SELECT (SELECT coalesce(sum(length(data)),0) FROM document_files) + "
                        "(SELECT coalesce(sum(length(data)),0) FROM ta_files) AS n").fetchone()["n"]
    if used + incoming > config.STORAGE_LIMIT_MB * 1024 * 1024:
        raise HTTPException(413, "พื้นที่เก็บไฟล์ของระบบสาธิตเต็มแล้ว")
