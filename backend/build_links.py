"""สร้างแผนที่เชื่อมบทข้ามวิชาใหม่จากเอกสารที่มีอยู่ ไม่ล้างแชตหรือคลังถาม-ตอบ
docker compose exec backend python build_links.py
"""
import logging

from app import db
from app.services import links

logging.basicConfig(level=logging.WARNING, format="%(name)s %(message)s")
logging.getLogger("mj.links").setLevel(logging.INFO)


def build_all(conn) -> None:
    conn.execute(db.LINKS_SCHEMA)
    conn.execute("TRUNCATE lesson_links RESTART IDENTITY")
    ids = [d["id"] for d in conn.execute("SELECT id FROM documents WHERE status = 'ready' ORDER BY id")]
    # แต่ละเอกสารเทียบกับเอกสารที่มาก่อนหน้าเท่านั้น ทุกคู่จึงถูกเทียบครั้งเดียว
    for position, document_id in enumerate(ids):
        links.build(conn, document_id, set(ids[:position]))
    for s in conn.execute(
            "SELECT l.concept, a.title AS a, l.page_a, b.title AS b, l.page_b FROM lesson_links l "
            "JOIN documents a ON a.id = l.doc_a JOIN documents b ON b.id = l.doc_b ORDER BY l.id"):
        print(f"  {s['concept']}: {s['a']} หน้า {s['page_a']} ↔ {s['b']} หน้า {s['page_b']}")


if __name__ == "__main__":
    with db.connect() as conn:
        build_all(conn)
