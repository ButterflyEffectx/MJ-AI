"""ทดสอบ API: สิทธิ์ + เดโม 3 ฉาก (ล้างแชตและคลังถาม-ตอบก่อนและหลังรัน ต้องเปิด backend ไว้)
docker compose exec backend python test_api.py"""
import sys
import time

import httpx

from app import db

BASE = "http://127.0.0.1:8000/api"
results = []


def check(name, ok, extra=""):
    results.append(ok)
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=120)


with db.connect() as conn:
    db.clear_activity(conn)
s1, s2, t1, t2, admin = map(login, ["student1", "student2", "teacher1", "teacher2", "admin"])
courses = {c["code"]: c["id"] for c in httpx.get(f"{BASE}/public/courses").json()}
c301 = courses["DEMO-301"]

check("รหัสผ่านผิดเข้าไม่ได้",
      httpx.post(f"{BASE}/auth/login", json={"username": "student1", "password": "x"}).status_code == 401)
check("ไม่มี token เข้าไม่ได้", httpx.get(f"{BASE}/me").status_code == 401)
check("token ปลอมเข้าไม่ได้", httpx.get(f"{BASE}/me", headers={"Authorization": "Bearer abc"}).status_code == 401)
check("นักศึกษาดูกล่องคำถามไม่ได้", s1.get("/escalations").status_code == 403)
check("อาจารย์ใช้แชตนักศึกษาไม่ได้", t1.post("/chat", json={"question": "x"}).status_code == 403)
check("อาจารย์อ่านข้อความแชตของนักศึกษาไม่ได้", t1.get("/chat/messages").json() == [])
check("อาจารย์ดูคลังวิชาคนอื่นไม่ได้", t2.get(f"/courses/{c301}/knowledge").status_code == 404)
check("อาจารย์ดูสถิติวิชาคนอื่นไม่ได้", t2.get(f"/stats/course/{c301}").status_code == 404)
check("อัปโหลดไฟล์ชนิดที่ไม่รองรับไม่ได้ (แม้ตั้งชื่อเป็น .pdf)",
      t1.post(f"/courses/{c301}/documents", files={"file": ("a.pdf", b"hello")}).status_code == 415)


def ask(client, question, course_id=None):
    started = time.time()
    data = client.post("/chat", json={"question": question, "course_id": course_id}).json()
    return data["meta"], f"[{data['meta']['source']}] {time.time() - started:.1f}s"


# ฉาก 1: ติว
meta, info = ask(s1, "ช่วยติวเรื่อง interrupt หน่อย", c301)
check("ฉากติว: ตอบจากเอกสารพร้อมที่อ้างอิง", meta["source"] == "rag" and bool(meta["citations"])
      and bool(meta["citations"][0]["excerpt"]), info)
check("ฉากติว: เชื่อมข้ามวิชา", bool(meta.get("bridge") or meta.get("cross_links")))
# ฉาก 2: ไม่รู้ → ส่งต่อ → อาจารย์ตอบ
first, info = ask(s1, "สอบกลางภาคออกบทไหนบ้างครับ", c301)
check("วิชาที่เลือกบนหน้าจอถูกใช้เมื่อคำถามไม่ระบุวิชา", first["source"] == "escalated" and first["course_id"] == c301, info)
meta, info = ask(s2, "midterm สมองกลออกถึงบทไหน")
check("คำถามซ้ำรวมเป็นเรื่องเดียว", meta.get("escalation_id") == first.get("escalation_id"), info)
inbox = t1.get("/escalations?status=pending").json()
check("อาจารย์เห็น 'ถาม 2 คน'", len(inbox) == 1 and inbox[0]["askers"] == 2)
check("อาจารย์คนอื่นไม่เห็นคำถามนี้", t2.get("/escalations").json() == [])
eid = inbox[0]["id"]
check("อาจารย์คนอื่นตอบแทนไม่ได้", t2.post(f"/escalations/{eid}/answer", json={"answer": "x"}).status_code == 409)
last = max(m["id"] for m in s1.get("/chat/messages").json())
check("ส่งคำตอบได้", t1.post(f"/escalations/{eid}/answer",
                          json={"answer": "สอบกลางภาคออกบทที่ 1 ถึง 3 ครับ"}).status_code == 200)
new = s1.get(f"/chat/messages?after={last}").json()
check("คำตอบอาจารย์เข้าแชตนักศึกษา", len(new) == 1 and new[0]["role"] == "teacher")
check("ตอบซ้ำไม่ได้", t1.post(f"/escalations/{eid}/answer", json={"answer": "y"}).status_code == 409)
# ฉาก 3: จำได้
meta, info = ask(s2, "กลางภาควิชาสมองกลต้องอ่านบทอะไร")
check("ฉากจำได้: ตอบจากคลัง", meta["source"] == "kb", info)
# คลัง สถิติ ความเป็นส่วนตัว
kb = t1.get(f"/courses/{c301}/knowledge").json()
check("แก้คำตอบในคลังได้", t1.put(f"/knowledge/{kb[0]['id']}", json={"answer": "บทที่ 1-3"}).status_code == 200)
check("อาจารย์คนอื่นแก้คลังไม่ได้", t2.put(f"/knowledge/{kb[0]['id']}", json={"answer": "z"}).status_code == 404)
stats = t1.get(f"/stats/course/{c301}").json()
check("สถิติ", stats == {"total": 4, "ai": 1, "kb": 1, "escalated": 2}, str(stats))
mine = " ".join(m["content"] for m in s2.get("/chat/messages").json())
check("student2 ไม่เห็นแชตของ student1", "ช่วยติวเรื่อง interrupt หน่อย" not in mine)
# แอดมิน: เรื่องทั่วไป
meta, info = ask(s1, "ทำบัตรนักศึกษาหายต้องติดต่อที่ไหน")
general = admin.get("/escalations?status=pending").json()
check("เรื่องทั่วไปส่งถึงเจ้าหน้าที่", meta["source"] == "escalated" and len(general) == 1, info)

with db.connect() as conn:
    db.clear_activity(conn)
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
