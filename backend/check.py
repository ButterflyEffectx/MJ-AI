"""เช็กความพร้อม: อ่าน PDF, ฐานข้อมูล, Gemini, embedding
ใช้ `python check.py --show-pdf` เพื่อดูข้อความที่ดึงจาก PDF"""
import json
import sys
from pathlib import Path

from app import config, db
from app.services import llm
from app.services.embed import embed
from app.services.ingest import extract_chunks


def step(name, fn) -> bool:
    try:
        print(f"[ผ่าน] {name}: {fn()}")
        return True
    except Exception as exc:  # สคริปต์วินิจฉัย: ต้องรายงานครบทุกข้อ
        print(f"[ไม่ผ่าน] {name}: {exc}")
        return False


def pdfs():
    data_dir = Path(config.DATA_DIR)
    data = json.loads((data_dir / "seed_data_v1.json").read_text(encoding="utf-8"))
    out = []
    for doc in data["documents"]:
        chunks = extract_chunks(str(data_dir / doc["file"]))
        if "--show-pdf" in sys.argv:
            for page, text in chunks:
                print(f"\n----- {doc['file']} หน้า {page} -----\n{text}")
        out.append(f"{doc['course']}={len(chunks)} chunks")
    return ", ".join(out)


def database():
    with db.connect() as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        return conn.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()


def gemini():
    return llm.ask_json(
        "ตอบเป็นภาษาไทยสั้นๆ",
        "interrupt ต่างจาก polling อย่างไร ตอบ 1 ประโยค",
        llm.obj({"answer": {"type": "string"}}),
    )["answer"]


def embedding():
    return f"{len(embed(['ทดสอบภาษาไทย'], 'query')[0])} มิติ ({config.EMBED_MODEL})"


if __name__ == "__main__":  # โปรเซสอ่าน PDF โหลดไฟล์นี้ซ้ำ จึงต้องไม่รันตอนถูกโหลด
    results = [step("PDF", pdfs), step("Postgres + pgvector", database),
               step(f"LLM ({config.LLM_MODEL})", gemini), step("Embedding", embedding)]
    sys.exit(0 if all(results) else 1)
