"""นักศึกษาแนบรูปหรือไฟล์มาถาม เช่น โจทย์ วิธีทำ แผนภาพ สไลด์ หรือภาพหน้าจอ

ไฟล์ไม่ถูกเก็บ เก็บเฉพาะภาพย่อไว้แสดงในแชตของเจ้าของ
"""
import base64
import logging

from .. import persona, prompts
from . import chats, heavy, ingest, llm, pipeline, plain_math, privacy

log = logging.getLogger("mj.work")

MAX_PAGES = 4
MAX_MB = 15
HISTORY = 6
# สองค่าแรกใช้เมื่อน้องมีคำตอบของตัวเองให้ตรวจ หน้าเว็บแสดงป้ายเฉพาะสองค่านี้
VERDICTS = ["ถูกต้อง", "มีจุดต้องแก้", "ยังไม่ได้ทำ", "ถามเรื่องอื่น", "อ่านไม่ได้", "ไม่เกี่ยวกับการเรียน"]
SCHEMA = llm.obj({"verdict": {"type": "string", "enum": VERDICTS}, "answer": {"type": "string"}})
DEFAULT_QUESTION = "ช่วยดูไฟล์นี้ให้หน่อยครับ"


def read(path: str) -> dict:
    """ภาพที่ส่งให้โมเดล ข้อความในไฟล์ และภาพย่อสำหรับแสดงในแชต"""
    images, text, total = heavy.run("work", ingest.work_pages, path, MAX_PAGES)
    if not images and not text.strip():
        raise ValueError("ไม่พบเนื้อหาในไฟล์")
    small = ingest.thumbnail(path)
    return {"images": images, "text": text, "total": total,
            "thumb": "data:image/jpeg;base64," + base64.b64encode(small).decode() if small else ""}


def check(conn, student: dict, file: dict, name: str, question: str, course_id: int | None,
          conversation_id: int | None) -> dict:
    courses = pipeline.enrolled_courses(conn, student["id"])
    course = next((c for c in courses if c["id"] == course_id), None)
    conversation_id = conversation_id or chats.current(conn, student["id"])
    question = question.strip() or DEFAULT_QUESTION
    recent = conn.execute(
        "SELECT role, content FROM messages WHERE student_id = %s AND conversation_id = %s ORDER BY id DESC LIMIT %s",
        (student["id"], conversation_id, HISTORY)).fetchall()
    history = "\n\n".join(
        f"{m['role']}: {privacy.redact(m['content'], student['name'])[:2000]}" for m in reversed(recent)) or "-"
    conn.execute("UPDATE conversations SET title = %s WHERE id = %s AND NOT EXISTS "
                 "(SELECT 1 FROM messages WHERE conversation_id = %s)",
                 (chats.title_of(question), conversation_id, conversation_id))
    pipeline._save(conn, student["id"], "user", question, course["id"] if course else None,
                   {"source": "attachment", "name": name, "thumb": file["thumb"]}, conversation_id)
    prompt = (f"วิชาที่เลือก: {course['name'] if course else '-'}\n\n<บทสนทนาล่าสุด>\n{history}\n</บทสนทนาล่าสุด>\n\n"
              + (f"<ข้อความในไฟล์>\n{privacy.redact(file['text'], student['name'])[:8000]}\n</ข้อความในไฟล์>\n\n" if file["text"].strip() else "")
              + f"สิ่งที่น้องขอ: {privacy.redact(question, student['name'])}")
    try:
        result = llm.ask_json(prompts.CHECK_WORK, prompt, SCHEMA, max_tokens=12_000,
                              images=file["images"] or None, timeout=150, thinking="medium")
        answer, meta = plain_math.clean(result["answer"]), {"source": "check", "verdict": result["verdict"]}
        if file["total"] > MAX_PAGES:
            answer += f"\n\n> พี่ดูให้ {MAX_PAGES} หน้าแรกจากทั้งหมด {file['total']} หน้านะครับ"
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.error("ดูไฟล์แนบไม่สำเร็จ: %s", exc)
        answer, meta = persona.UNAVAILABLE, {"source": "error"}
    reply_id = pipeline._save(conn, student["id"], "assistant", answer, course["id"] if course else None,
                              meta, conversation_id)
    log.info("route => %s", meta["source"])
    return {"message_id": reply_id, "answer": answer, "meta": meta, "conversation_id": conversation_id}
