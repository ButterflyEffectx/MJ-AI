"""ทดสอบแท็บบทสนทนา: แยกกัน เป็นของเจ้าของ และคำตอบอาจารย์กลับถูกแท็บ (ให้รันผ่าน test_all.sh)"""
import sys

import httpx

from app import db
from app.services import chats, pipeline

BASE = "http://127.0.0.1:8000/api"
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=120)


conn = db.connect()
db.clear_activity(conn)
s1, s2, t1 = map(login, ["student1", "student2", "teacher1"])
c301 = conn.execute("SELECT id FROM courses WHERE code = 'DEMO-301'").fetchone()["id"]
first, second = s1.post("/conversations").json()["id"], s1.post("/conversations").json()["id"]


def ask(client, question, conversation):
    return client.post("/chat", json={"question": question, "course_id": c301, "conversation_id": conversation}).json()


def texts(conversation):
    return [m["content"] for m in s1.get(f"/chat/messages?conversation_id={conversation}").json()]


ask(s1, "สอบกลางภาคสมองกลออกบทไหนบ้างครับ", first)
ask(s1, "GPIO คืออะไรครับ", second)
check("ข้อความแยกตามแท็บ", len(texts(first)) == 2 and len(texts(second)) == 2 and not set(texts(first)) & set(texts(second)))
rows = {r["id"]: r for r in s1.get("/conversations").json()}
check("ชื่อแท็บมาจากคำถามแรก", rows[second]["title"] == "GPIO คืออะไรครับ", rows[second]["title"])
check("คนอื่นอ่านแท็บของเราไม่ได้", s2.get(f"/chat/messages?conversation_id={first}").json() == [])
check("คนอื่นถามเข้าแท็บของเราไม่ได้", s2.post("/chat", json={"question": "x", "conversation_id": first}).status_code == 404)
check("คนอื่นไม่เห็นรายการแท็บของเรา", s2.get("/conversations").json() == [])

seen = []
real = pipeline.llm.ask_json
pipeline.llm.ask_json = lambda system, user, *a, **k: (seen.append(user), real(system, user, *a, **k))[1]
third = chats.create(conn, conn.execute("SELECT id FROM users WHERE username = 'student1'").fetchone()["id"])
me = conn.execute("SELECT * FROM users WHERE username = 'student1'").fetchone()
pipeline.chat(conn, me, "อธิบายเพิ่มหน่อยครับ", c301, third)
pipeline.llm.ask_json = real
check("แชตใหม่ไม่เอาเรื่องของแท็บอื่นไปให้ AI", seen and "สอบกลางภาค" not in seen[0].split("บทสนทนาล่าสุด:")[-1]
      and "GPIO คืออะไร" not in seen[0])

ticket = t1.get("/escalations?status=pending").json()
target = next(t for t in ticket if "กลางภาค" in t["question"])
t1.post(f"/escalations/{target['id']}/answer", json={"answer": "ออกบทที่ 1 ถึง 3 ครับ"})
check("คำตอบอาจารย์กลับไปแท็บที่ถาม", "ออกบทที่ 1 ถึง 3 ครับ" in texts(first)
      and "ออกบทที่ 1 ถึง 3 ครับ" not in texts(second))
rows = {r["id"]: r for r in s1.get("/conversations").json()}
check("รายการบอกว่าแท็บไหนอาจารย์ตอบ", rows[first]["unread"] == 1 and rows[second]["unread"] == 0)
bell = s1.get("/notifications").json()
check("กระดิ่งมีรายการคำตอบใหม่", len(bell) == 1 and bell[0]["conversation_id"] == first and bell[0]["course_name"], str(bell))
check("คนอื่นไม่เห็นการแจ้งเตือนของเรา", s2.get("/notifications").json() == [])
check("คนอื่นแก้สถานะแท็บเราไม่ได้", s2.patch(f"/conversations/{first}", json={"seen": 10**6}).status_code == 404)
s1.patch(f"/conversations/{first}", json={"seen": rows[first]["last_id"]})
check("อ่านแล้วการแจ้งเตือนหาย", s1.get("/notifications").json() == []
      and next(r for r in s1.get("/conversations").json() if r["id"] == first)["unread"] == 0)
s1.patch(f"/conversations/{second}", json={"closed": True})
again = login("student1").get("/conversations").json()
check("ปิดแท็บถูกจำไว้ แม้ล็อกอินใหม่", {r["id"]: r["closed"] for r in again}[second] is True
      and {r["id"]: r["closed"] for r in again}[first] is False)
knowledge = t1.get(f"/courses/{c301}/knowledge").json()
t2 = login("teacher2")
check("อาจารย์อื่นลบคลังไม่ได้", knowledge and t2.delete(f"/knowledge/{knowledge[0]['id']}").status_code == 404)
check("อาจารย์ลบคำตอบในคลังได้", t1.delete(f"/knowledge/{knowledge[0]['id']}").status_code == 200
      and len(t1.get(f"/courses/{c301}/knowledge").json()) == len(knowledge) - 1)

student = me["id"]
conn.execute("INSERT INTO messages (student_id, role, content) VALUES (%s,'user','ข้อความเก่า')", (student,))
chats.adopt_old_messages(conn)
check("ข้อความก่อนมีแท็บถูกรวมเป็นบทสนทนา", conn.execute(
    "SELECT count(*) AS n FROM messages WHERE conversation_id IS NULL").fetchone()["n"] == 0)
s1.delete("/me/data")
check("ลบข้อมูลแล้วบทสนทนาหายหมด", s1.get("/conversations").json() == [] and s1.get("/chat/messages").json() == [])

db.clear_activity(conn)
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
