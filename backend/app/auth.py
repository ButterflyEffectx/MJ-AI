import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException

from . import config, db


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return hmac.compare_digest(check.hex(), digest)


def create_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=12)
    return jwt.encode({"sub": str(user_id), "exp": expires}, config.JWT_SECRET, algorithm="HS256")


def current_user(authorization: str = Header(default="")) -> dict:
    """อ่านบทบาทจากฐานข้อมูลทุกครั้ง ไม่เชื่อค่าจากฝั่งหน้าเว็บ"""
    try:
        payload = jwt.decode(authorization.removeprefix("Bearer "), config.JWT_SECRET, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "กรุณาเข้าสู่ระบบใหม่")
    with db.connect() as conn:
        user = conn.execute(
            "SELECT id, name, role, username, major FROM users WHERE id = %s", (user_id,)).fetchone()
    if not user:
        raise HTTPException(401, "กรุณาเข้าสู่ระบบใหม่")
    return user


def require(*roles: str):
    def check(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "บัญชีนี้ไม่มีสิทธิ์")
        return user
    return check
