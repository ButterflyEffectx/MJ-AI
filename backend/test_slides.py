"""ทดสอบรีวิวสไลด์: จับข้อผิดที่จงใจใส่ อ้างข้อความเดิมถูก เลือกไฟล์ และสิทธิ์ (ให้รันผ่าน test_all.sh)"""
import sys
import time

import httpx
import pymupdf

from app import db

BASE = "http://127.0.0.1:8000/api"
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=400)


def deck() -> bytes:
    """สไลด์ 4 หน้า: สูตรผิด คำผิด หน้าแน่น และหน้าปกติ"""
    doc = pymupdf.open()

    def slide(title, lines, size=22, step=34):
        page = doc.new_page(width=960, height=540)
        page.insert_text((50, 70), title, fontsize=34)
        for i, line in enumerate(lines):
            page.insert_text((60, 130 + i * step), line, fontsize=size)

    slide("Binary numbers", ["An 8-bit register can store 128 different values.", "Each bit is 0 or 1."])
    slide("Memory types", ["RAM is volatile memmory.", "Flash keeps data when powr is off."])
    dense = ("The processor fetches an instruction from memory, decodes it, executes it and writes the result back, "
             "and this cycle repeats continuously while the system has power and a clock signal available to it")
    slide("Instruction cycle", [dense[i:i + 120] for i in range(0, len(dense), 120)] * 9, size=8, step=11)
    slide("Summary", ["Registers are small and fast storage inside the processor."])
    return doc.tobytes()


teacher, other, student = login("teacher1"), login("teacher2"), login("student1")
conn = db.connect()
db.clear_activity(conn)
course = teacher.post("/courses", json={"code": "TEST-SLIDE", "name": "Computer Basics"}).json()["id"]
conv = teacher.post("/conversations").json()["id"]


def ask(text, document_id=None, conversation=None):
    started = time.time()
    data = teacher.post("/ta/chat", json={"question": text, "course_id": course, "document_id": document_id,
                                          "conversation_id": conversation or conv}).json()
    print(f"  [{data['meta']['source']}] {time.time() - started:.1f}s {text}")
    return data["meta"], data["answer"]


meta, _ = ask("รีวิวสไลด์ให้หน่อยครับ")
check("ยังไม่มีไฟล์ บอกให้แนบหรืออัปโหลด", meta["source"] == "ta_note", meta["source"])


def upload(name, data):
    doc_id = teacher.post(f"/courses/{course}/documents", files={"file": (name, data)}).json()["id"]
    for _ in range(200):
        if next(d for d in teacher.get(f"/courses/{course}/documents").json() if d["id"] == doc_id)["status"] != "processing":
            break
        time.sleep(1)
    return doc_id


first = upload("week1 basics.pdf", deck())
meta, text = ask("รีวิวสไลด์ให้หน่อยครับ")
issues = meta.get("issues", [])
check("มีไฟล์เดียว รีวิวได้เลย", meta["source"] == "ta_slides" and meta["document_id"] == first and meta["pages"] == 4)
for x in issues:
    print(f"    หน้า {x['page']} {x['severity']} {x['category']} exact={x['exact']}: {x['original'][:50]!r} -> {x['replacement'][:60]!r}")
wrong = [x for x in issues if x["page"] == 1 and "256" in x["replacement"]]
check("จับสูตรผิด (128 → 256) ระดับต้องแก้", wrong and wrong[0]["severity"] == "ต้องแก้")
check("อ้างข้อความเดิมตรงตัวอักษร", wrong and wrong[0]["exact"] and "128" in wrong[0]["original"])
typos = " ".join(x["replacement"] for x in issues if x["page"] == 2)
check("จับคำผิด", "memory" in typos.lower() and "power" in typos.lower(), typos[:80])
check("เห็นปัญหาจัดหน้าจากภาพ", any(x["page"] == 3 and x["category"] in ("จัดหน้า", "ไม่ชัดเจน") for x in issues))
check("เลขข้อไม่ซ้ำและอยู่ในช่วงหน้า", [x["id"] for x in issues] == list(range(1, len(issues) + 1))
      and all(1 <= x["page"] <= 4 for x in issues))
check("มีสรุปภาพรวม", len(text) > 100)

second = upload("week2 extra.pdf", deck())
meta, _ = ask("รีวิวสไลด์ให้หน่อยครับ")
check("หลายไฟล์และไม่บอกชื่อ ให้เลือก", meta["source"] == "ta_pick" and len(meta["options"]) == 2, meta["source"])
meta, _ = ask("รีวิวสไลด์ week2 extra", second)
check("เลือกไฟล์แล้วรีวิวไฟล์นั้น", meta["source"] == "ta_slides" and meta["document_id"] == second)

attach = teacher.post("/conversations").json()["id"]
teacher.post(f"/ta/conversations/{attach}/files", files={"file": ("draft slides.pdf", deck())})
meta, _ = ask("รีวิวสไลด์ที่แนบให้หน่อยครับ", conversation=attach)
check("รีวิวไฟล์ที่แนบในแชตได้", meta["source"] == "ta_slides" and meta["document_id"] is None
      and meta["title"] == "draft slides.pdf" and meta["issues"], meta["source"])

meta = other.post("/ta/chat", json={"question": "รีวิวสไลด์ week1 basics", "document_id": first,
                                    "course_id": course}).json()
check("อาจารย์อื่นสั่งรีวิวไฟล์ของเราไม่ได้", meta.get("meta", {}).get("document_id") != first, str(meta)[:80])
check("นักศึกษาสั่งรีวิวไม่ได้", student.post("/ta/chat", json={"question": "รีวิวสไลด์", "document_id": first}).status_code == 403)

# เรื่องที่นักศึกษาถามบ่อยถูกส่งให้ตัวรีวิวจริง
from app.services import assistant

seen = []
assistant._themes = lambda c, course_id: ([{"theme": "การเก็บค่าในรีจิสเตอร์", "students": 3, "times": 5}], "")
assistant.slides.review = lambda data, title, request, context: (seen.append(context), {
    "kind": "pdf", "pages": 1, "issues": [], "summary": "", "failed_pages": []})[1]
row = conn.execute("SELECT * FROM courses WHERE id = %s", (course,)).fetchone()
assistant.review_deck(conn, row, "รีวิว", conv, second, False)
check("รีวิวสไลด์รู้เรื่องที่นักศึกษาถามบ่อย", seen and "การเก็บค่าในรีจิสเตอร์ (3 คน)" in seen[0])

for d in teacher.get(f"/courses/{course}/documents").json():
    teacher.delete(f"/documents/{d['id']}")
db.clear_activity(conn)
conn.execute("DELETE FROM courses WHERE id = %s", (course,))
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
