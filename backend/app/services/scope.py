"""จับขอบเขตสอบจาก "ประกาศ" ของอาจารย์ เข้ากับบทเรียนที่อยู่ในเอกสารอื่นของวิชาเดียวกัน

เก็บผลไว้ใน outline["cross"] ของเอกสารประกาศ อาจารย์แก้ได้ (edited = ไม่ให้ระบบเขียนทับ)
"""
import logging

from psycopg.types.json import Jsonb

from .. import prompts
from . import llm
from .outline import EXAMS
from .quiz import chapter_label, chapters_of

log = logging.getLogger("mj.scope")

SCHEMA = llm.obj({"exams": {"type": "array", "items": llm.obj({
    "exam": {"type": "string", "enum": list(EXAMS)},
    "keys": {"type": "array", "items": {"type": "string"}},
    "page": {"type": "integer"}})}})


def resolve(conn, course_id: int) -> None:
    """คำนวณใหม่ทุกประกาศของวิชา เรียกเมื่อมีเอกสารเข้าใหม่ (บทเรียนอาจมาทีหลังประกาศ)"""
    notices = [d for d in conn.execute(
        "SELECT id, title, outline FROM documents WHERE course_id = %s AND status = 'ready' ORDER BY id",
        (course_id,)).fetchall()
        if (d["outline"] or {}).get("kind") == "notice" and not d["outline"].get("edited")]
    chapters = chapters_of(conn, course_id)[0]
    if not notices or not chapters:
        return
    listing = "\n".join(f"- key={c['key']} {chapter_label(c)} (จากเอกสาร {c['doc_title']})" for c in chapters)
    known = {c["key"] for c in chapters}
    for doc in notices:
        rows = conn.execute("SELECT page, content FROM chunks WHERE document_id = %s ORDER BY page, id", (doc["id"],))
        body = "\n".join(f"[หน้า {r['page']}] {r['content']}" for r in rows)[:30_000]
        try:
            found = llm.ask_json(prompts.SCOPE, f"บทเรียนในระบบ:\n{listing}\n\n<ประกาศ ชื่อ={doc['title']}>\n{body}\n</ประกาศ>",
                                 SCHEMA)["exams"]
        except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
            log.warning("อ่านขอบเขตสอบจาก %s ไม่ได้: %s", doc["title"], exc)
            continue
        cross = [e | {"keys": [k for k in dict.fromkeys(e["keys"]) if k in known]} for e in found]
        conn.execute("UPDATE documents SET outline = %s WHERE id = %s",
                     (Jsonb(doc["outline"] | {"cross": [e for e in cross if e["keys"]]}), doc["id"]))
        log.info("ขอบเขตสอบจาก %s: %s", doc["title"], [(e["exam"], e["keys"]) for e in cross])
