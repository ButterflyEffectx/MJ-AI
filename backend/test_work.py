"""ทดสอบโน้ตสั้นของอาจารย์ และการแนบวิธีทำให้ตรวจ (ให้รันผ่าน test_all.sh)"""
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
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=300)


def sheet(*lines) -> bytes:
    """ภาพ PNG ของกระดาษวิธีทำ"""
    doc = pymupdf.open()
    page = doc.new_page(width=800, height=520)
    page.insert_text((50, 80), "\n".join(lines), fontsize=34)
    return page.get_pixmap(dpi=100).tobytes("png")


teacher, other, student = login("teacher1"), login("teacher2"), login("student1")
conn = db.connect()
course = conn.execute("SELECT id FROM courses WHERE code = 'DEMO-301'").fetchone()["id"]

note = {"title": "สอบกลางภาค", "text": "สอบกลางภาควิชาสมองกลฝังตัว วันที่ 20 ธันวาคม เวลา 09.00-11.00 น. ห้อง CS-204 ออกบทที่ 2"}
res = teacher.post(f"/courses/{course}/notes", json=note)
check("อาจารย์เพิ่มโน้ตได้", res.status_code == 201, str(res.status_code))
doc_id = res.json()["id"]
check("อาจารย์วิชาอื่นเพิ่มไม่ได้", other.post(f"/courses/{course}/notes", json=note).status_code in (403, 404))
check("นักศึกษาเพิ่มโน้ตไม่ได้", student.post(f"/courses/{course}/notes", json=note).status_code == 403)
doc = next(d for d in teacher.get(f"/courses/{course}/documents").json() if d["id"] == doc_id)
check("โน้ตพร้อมใช้ทันที เป็นประกาศ ไม่นับเป็นบท",
      doc["status"] == "ready" and doc["source"] == "note" and doc["outline"]["kind"] == "notice")
view = student.get(f"/documents/{doc_id}/view").json()
check("นักศึกษาในวิชาเปิดอ่านโน้ตได้", "CS-204" in str(view.get("text")), view.get("kind"))

tab = student.post("/conversations").json()["id"]
reply = student.post("/chat", json={"question": "สอบกลางภาคสมองกลสอบห้องไหน กี่โมงครับ", "course_id": course,
                                    "conversation_id": tab}).json()
check("ตอบห้องและเวลาจากโน้ต", reply["meta"]["source"] == "rag" and "204" in reply["answer"] and "09" in reply["answer"],
      f"{reply['meta']['source']} {reply['answer'][:90]!r}")
for _ in range(30):
    cross = next(d for d in teacher.get(f"/courses/{course}/documents").json() if d["id"] == doc_id)["outline"].get("cross")
    if cross:
        break
    time.sleep(1)
check("อ่านบทที่ออกสอบจากโน้ต", cross and cross[0]["exam"] == "midterm", str(cross))

tab = student.post("/conversations").json()["id"]
form = {"question": "ตรวจให้หน่อยครับ", "course_id": str(course), "conversation_id": str(tab)}
wrong = sheet("Problem: A car starts from rest, a = 2 m/s^2, t = 5 s.", "Find the distance s.", "",
              "My work:  s = u t + a t^2", "s = 0 + 2 x 25", "s = 50 m")
res = student.post("/chat/files", data=form, files={"file": ("work.png", wrong, "image/png")})
body = res.json()
check("ตรวจวิธีทำจากรูปได้", res.status_code == 200 and body["meta"]["source"] == "check", f"{res.status_code} {str(body)[:200]}")
if res.status_code == 200:
    print("   ", body["meta"].get("verdict"), body["answer"][:300].replace("\n", " "))
    check("พบสูตรผิดและบอกคำตอบ 25 เมตร", body["meta"]["verdict"] == "มีจุดต้องแก้" and "25" in body["answer"])
    check("ไม่มี LaTeX", "$" not in body["answer"] and "\\frac" not in body["answer"])
rows = student.get(f"/chat/messages?conversation_id={tab}").json()
check("แชตเก็บภาพย่อ ไม่เก็บไฟล์", rows[0]["meta"]["source"] == "attachment"
      and rows[0]["meta"]["thumb"].startswith("data:image/jpeg") and len(rows[0]["meta"]["thumb"]) < 200_000)

right = sheet("Problem: A car starts from rest, a = 2 m/s^2, t = 5 s.", "Find the distance s.", "",
              "s = u t + (1/2) a t^2", "s = 0 + 0.5 x 2 x 25", "s = 25 m")
body = student.post("/chat/files", data=form | {"question": ""}, files={"file": ("work2.png", right, "image/png")}).json()
check("ข้อที่ทำถูก บอกว่าถูก", body["meta"].get("verdict") == "ถูกต้อง", str(body["meta"].get("verdict")))
diagram = sheet("Block diagram", "[Sensor] -> [ADC] -> [Microcontroller] -> [LED]")
body = student.post("/chat/files", data=form | {"question": "ในภาพนี้ ADC ทำหน้าที่อะไรครับ"},
                    files={"file": ("diagram.png", diagram, "image/png")}).json()
check("รูปอื่นที่ไม่ใช่วิธีทำ อธิบายได้", body["meta"].get("verdict") == "ถามเรื่องอื่น" and "ดิจิทัล" in body["answer"],
      f"{body['meta'].get('verdict')} {body['answer'][:90]!r}")
check("ไฟล์ชนิดอื่นถูกปฏิเสธ",
      student.post("/chat/files", data=form, files={"file": ("a.png", b"not an image", "image/png")}).status_code == 415)
check("อาจารย์ใช้ช่องตรวจงานของนักศึกษาไม่ได้",
      teacher.post("/chat/files", files={"file": ("w.png", right, "image/png")}).status_code == 403)
check("แนบเข้าบทสนทนาของคนอื่นไม่ได้",
      login("student2").post("/chat/files", data=form, files={"file": ("w.png", right, "image/png")}).status_code in (403, 404))

teacher.delete(f"/documents/{doc_id}")
print(f"ผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
