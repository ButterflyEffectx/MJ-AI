import os
import secrets


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name) or default


GEMINI_API_KEY = _get("GEMINI_API_KEY")
LLM_MODEL = _get("LLM_MODEL", "gemini-3.8-flash")
LLM_FAST_MODEL = _get("LLM_FAST_MODEL", "gemini-3.5-flash-lite")  # จัดประเภทคำถาม
LLM_THINKING = _get("LLM_THINKING", "low")
EMBED_MODEL = _get("EMBED_MODEL", "gemini-embedding-2")
EMBED_DIM = int(_get("EMBED_DIM", "768"))
KB_CANDIDATE_THRESHOLD = float(_get("KB_CANDIDATE_THRESHOLD", "0.55"))
DECISION_MODEL = _get("DECISION_MODEL", "gemini-decision-1")
SAME_QUESTION_JUDGE = _get("SAME_QUESTION_JUDGE", "decision")  # decision | flash
DECISION_THRESHOLD = float(_get("DECISION_THRESHOLD", "0.7"))
# ตั้งต่ำไว้โดยตั้งใจ: ไม่แน่ใจให้ถือเป็นเรื่องของอาจารย์
TEACHER_MATTER_THRESHOLD = float(_get("TEACHER_MATTER_THRESHOLD", "0.3"))
# ว่าง = สุ่มใหม่ทุกครั้งที่เริ่มระบบ (ผู้ใช้ต้อง login ใหม่หลังรีสตาร์ต)
JWT_SECRET = _get("JWT_SECRET") or secrets.token_hex(32)
FRONTEND_DIR = _get("FRONTEND_DIR", "/frontend")
# 0 = ไม่จำกัดขนาด (ควรตั้งค่าเมื่อเปิดให้คนภายนอกเข้าใช้)
MAX_UPLOAD_MB = int(_get("MAX_UPLOAD_MB", "0"))
# คะแนนตั้งแต่ค่านี้ถือว่าคำตอบล้าสมัยเร็ว จึงไม่เก็บเข้าคลัง
TIME_SENSITIVE_THRESHOLD = float(_get("TIME_SENSITIVE_THRESHOLD", "0.5"))
# ข้อฝึกที่ Decision 1 ให้คะแนน "เฉลยถูก" ต่ำกว่านี้จะถูกตัดทิ้ง
QUIZ_CHECK_THRESHOLD = float(_get("QUIZ_CHECK_THRESHOLD", "0.6"))
# คู่บทข้ามวิชาที่ Decision 1 ให้คะแนนต่ำกว่านี้จะไม่เก็บ
LINK_THRESHOLD = float(_get("LINK_THRESHOLD", "0.6"))
# คะแนนว่าคำถามอยู่ในแนวคิดที่เชื่อม ต่ำกว่านี้ไม่ทัก
BRIDGE_THRESHOLD = float(_get("BRIDGE_THRESHOLD", "0.5"))
# เช่นเดียวกันสำหรับข้อที่ตอบผิด วัดแล้วข้อที่ไม่เกี่ยวได้ไม่เกิน 0.1 ข้อที่เกี่ยวได้ 0.48 ขึ้นไป
MISSED_THRESHOLD = float(_get("MISSED_THRESHOLD", "0.35"))
# ผู้ติดต่อที่แนบไปกับ push (ตอน deploy ตั้งเป็นอีเมลหรือเว็บของทีม)
VAPID_SUBJECT = _get("VAPID_SUBJECT", "mailto:mj-tutor@example.com")
# ภาพรวมห้องแสดงหัวข้อและผลข้อฝึกเมื่อมีนักศึกษาอย่างน้อยเท่านี้ (ใช้จริงควรตั้ง 5 ขึ้นไป)
OVERVIEW_MIN_STUDENTS = int(_get("OVERVIEW_MIN_STUDENTS", "2"))
# รีวิวสไลด์ต่อครั้งไม่เกินจำนวนหน้านี้
SLIDE_REVIEW_MAX_PAGES = int(_get("SLIDE_REVIEW_MAX_PAGES", "80"))
# --- สำหรับเปิดให้คนภายนอกเข้า (ว่างหรือ 0 = ปิด เครื่องพัฒนาไม่ต้องตั้ง) ---
ACCESS_CODE = _get("ACCESS_CODE")                  # รหัสเข้าเว็บที่แจกกรรมการ
ADMIN_CODE = _get("ADMIN_CODE")                    # รหัสของทีม ใช้บันทึกจุดเริ่มต้นเดโม
AI_PER_MINUTE = int(_get("AI_PER_MINUTE", "0"))    # ต่อผู้ใช้ (งานหนักนับหลายหน่วย)
AI_PER_DAY = int(_get("AI_PER_DAY", "0"))          # รวมทั้งระบบ
STORAGE_LIMIT_MB = int(_get("STORAGE_LIMIT_MB", "0"))
SEED_ON_EMPTY = _get("SEED_ON_EMPTY") == "1"       # ฐานข้อมูลว่างให้สร้างบัญชีและวิชาตั้งต้นเอง
DATABASE_URL = _get("DATABASE_URL", "postgresql://mj:mj@db:5432/mj")
DATA_DIR = _get("DATA_DIR", "/data")
