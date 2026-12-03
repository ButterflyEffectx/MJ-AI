"""ล้างข้อมูลแล้วสร้างใหม่จาก seed_data_v1.json พร้อม ingest PDF (รันซ้ำได้)"""
import json
import os
import sys
from pathlib import Path

from app import config, db
from build_links import build_all
from app.auth import hash_password
from app.services.embed import EmbedUnavailable, embed
from app.services.ingest import extract_chunks, thumbnail
from app.services import library
from app.services.outline import read_outline
from psycopg.types.json import Jsonb


def main() -> None:
    data_dir = Path(config.DATA_DIR)
    # ใช้ไฟล์เลขเวอร์ชันสูงสุด ตามกติกาทีม (SEED_FILE ใช้กับชุดทดสอบที่ต้องการข้อมูลชุดเฉพาะ)
    newest = (data_dir / os.environ["SEED_FILE"] if os.environ.get("SEED_FILE") else
              max(data_dir.glob("seed_data_v*.json"), key=lambda f: int(f.stem.rsplit("v", 1)[1])))
    print(f"อ่าน {newest.name}")
    data = json.loads(newest.read_text(encoding="utf-8"))

    # อ่านและทำ embedding ให้ครบก่อนล้างฐานข้อมูล ถ้าพังตรงนี้ข้อมูลเดิมยังอยู่
    prepared = [(doc, extract_chunks(str(data_dir / doc["file"]))) for doc in data["documents"]]
    for doc, chunks in prepared:
        if not chunks:
            raise SystemExit(f"อ่านข้อความจาก {doc['file']} ไม่ได้")
    texts = [text for _, chunks in prepared for _, text in chunks]
    vectors = iter(embed(texts, "document"))
    outlines = {doc["file"]: read_outline(chunks, doc["title"]) for doc, chunks in prepared}

    with db.connect() as conn, conn.transaction():
        db.reset_schema(conn)
        users, courses = {}, {}
        for u in data["users"]:
            users[u["username"]] = conn.execute(
                "INSERT INTO users (name, role, username, password_hash, student_code, major) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                (u["name"], u["role"], u["username"], hash_password(data["password_for_all"]),
                 u.get("student_code"), u.get("major")),
            ).fetchone()["id"]
        for c in data["courses"]:
            courses[c["code"]] = conn.execute(
                "INSERT INTO courses (code, name, description, teacher_id) VALUES (%s,%s,%s,%s) RETURNING id",
                (c["code"], c["name"], c["description"], users[c["teacher"]]),
            ).fetchone()["id"]
        for e in data["enrollments"]:
            conn.execute("INSERT INTO enrollments VALUES (%s,%s)",
                         (users[e["student"]], courses[e["course"]]))
        for doc, chunks in prepared:
            course_id = courses[doc["course"]]
            doc_id = conn.execute(
                "INSERT INTO documents (course_id, title, filename, source, status, outline, thumbnail) "
                "VALUES (%s,%s,%s,%s,'ready',%s,%s) RETURNING id",
                (course_id, doc["title"], doc["file"], doc.get("source"), Jsonb(outlines[doc["file"]]),
                 thumbnail(str(data_dir / doc["file"]))),
            ).fetchone()["id"]
            library.save(conn, doc_id, str(data_dir / doc["file"]))
            for page, text in chunks:
                conn.execute(
                    "INSERT INTO chunks (document_id, course_id, page, content, embedding) "
                    "VALUES (%s,%s,%s,%s,%s::vector)",
                    (doc_id, course_id, page, text, db.vec(next(vectors))),
                )
            outline = outlines[doc["file"]]
            print(f"  {doc['course']} {doc['title']}: {len(chunks)} chunks → ready, {len(outline['chapters'])} บท, "
                  f"ขอบเขตสอบ {[(e['exam'], e['chapters']) for e in outline['exams']]}")
    print("เชื่อมบทข้ามวิชา:")
    with db.connect() as conn:
        build_all(conn)
    print(f"seed สำเร็จ: {len(users)} บัญชี, {len(courses)} วิชา, {len(texts)} chunks")


if __name__ == "__main__":
    try:
        main()
    except EmbedUnavailable as exc:
        sys.exit(f"seed ไม่สำเร็จ: {exc}")
