"""client ของ Gemini ตัวเดียว ใช้ร่วมกันทั้ง LLM, embedding และ decision"""
import threading

from google import genai
from google.genai import types

from .. import config

_client = None
_lock = threading.Lock()


class MissingKey(Exception):
    pass


def client() -> genai.Client:
    global _client
    # ล็อกไว้: ถ้าหลายเธรดสร้างพร้อมกัน ตัวที่ถูกทับจะถูกเก็บกวาดแล้วปิดการเชื่อมต่อทั้งที่ยังมีงานใช้อยู่
    with _lock:
        if _client is None:
            if not config.GEMINI_API_KEY:
                raise MissingKey("ยังไม่ได้ใส่ GEMINI_API_KEY ใน .env")
            _client = genai.Client(
                api_key=config.GEMINI_API_KEY,
                # timeout เป็นมิลลิวินาที, attempts=3 คือลองซ้ำ 2 ครั้ง
                http_options=types.HttpOptions(
                    api_version="v1beta", timeout=45_000, retry_options=types.HttpRetryOptions(attempts=3)),
            )
        return _client
