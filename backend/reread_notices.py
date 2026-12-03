"""อ่านใหม่เฉพาะเอกสารที่ยังไม่รู้ว่าเป็นบทเรียนหรือประกาศ และไม่มีโครงบท แล้วจับขอบเขตสอบ
ไม่แตะแชต ผลข้อฝึก หรือขอบเขตสอบที่อาจารย์แก้ไว้
docker compose exec backend python reread_notices.py
"""
import logging

from psycopg.types.json import Jsonb

from app import db
from app.services import scope
from app.services.outline import read_outline

logging.basicConfig(level=logging.WARNING, format="%(name)s %(message)s")
logging.getLogger("mj.scope").setLevel(logging.INFO)

with db.connect() as conn:
    docs = conn.execute("SELECT id, course_id, title, outline FROM documents WHERE status = 'ready' ORDER BY id").fetchall()
    courses = set()
    for doc in docs:
        outline = doc["outline"] or {}
        if "kind" in outline or outline.get("chapters"):
            continue
        rows = conn.execute("SELECT page, content FROM chunks WHERE document_id = %s ORDER BY page, id", (doc["id"],))
        new = read_outline([(r["page"], r["content"]) for r in rows], doc["title"])
        conn.execute("UPDATE documents SET outline = %s WHERE id = %s", (Jsonb(new), doc["id"]))
        print(f"{doc['title']}: {new['kind']}")
        courses.add(doc["course_id"])
    for course_id in courses:
        scope.resolve(conn, course_id)
