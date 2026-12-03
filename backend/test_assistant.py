"""ทดสอบห้องผู้ช่วยสอน: สิทธิ์ ออกข้อสอบ ตรวจร่าง ภาพรวม และข้อสอบไม่รั่วถึงนักศึกษา (ให้รันผ่าน test_all.sh)"""
import sys
import time

import httpx
import pymupdf
from psycopg.types.json import Jsonb

from app import db
from app.services import assistant, pipeline, quiz

BASE = "http://127.0.0.1:8000/api"
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=300)


conn = db.connect()
db.clear_activity(conn)
s1, s2, t1, t2 = map(login, ["student1", "student2", "teacher1", "teacher2"])
courses = {c["code"]: c["id"] for c in conn.execute("SELECT * FROM courses")}
iot, c301 = courses["DEMO-303"], courses["DEMO-301"]
chunks_before = conn.execute("SELECT count(*) AS n FROM chunks").fetchone()["n"]
conv = t1.post("/conversations").json()["id"]


def ask(text, course=iot, conversation=conv):
    started = time.time()
    data = t1.post("/ta/chat", json={"question": text, "course_id": course, "conversation_id": conversation}).json()
    print(f"  [{data['meta']['source']}] {time.time() - started:.1f}s {text}")
    return data["meta"], data["answer"]


check("นักศึกษาใช้ห้องผู้ช่วยสอนไม่ได้", s1.post("/ta/chat", json={"question": "ออกข้อสอบ"}).status_code == 403)
meta, text = ask("ออกข้อสอบปรนัย 12 ข้อ จากบทที่ 3 ถึง 5")
qs = meta.get("questions", [])
check("ออกข้อสอบได้ตามจำนวนใกล้เคียง", meta["source"] == "ta_exam" and 9 <= len(qs) <= 12, str(len(qs)))
chapters = {c["number"]: quiz.chapter_label(c) for c in quiz.chapters_of(conn, iot)[0]}
check("ออกเฉพาะบทที่สั่ง", {q["chapter"] for q in qs} <= {chapters[3], chapters[4], chapters[5]}, str({q["chapter"][:12] for q in qs}))
check("มีเฉลย หน้าอ้างอิง และแหล่งเอกสาร", "### เฉลย" in text and meta["citations"] and all(q["explanation"] for q in qs))
meta, text = ask("ขอข้อ 1 ให้ยากขึ้นกว่านี้หน่อยครับ")
check("สั่งแก้ต่อจากชุดเดิมได้", meta["source"] == "ta_answer" and len(text) > 40, meta["source"])
meta, text = ask("ออกข้อสอบกลางภาคสมองกลให้หน่อย", c301)
check("ไม่มีขอบเขตสอบในเอกสาร ถามอาจารย์ ไม่เดา", meta["source"] == "ta_note", meta["source"])

# ตรวจร่างข้อสอบที่แนบ
meta, _ = ask("ตรวจข้อสอบให้หน่อย", iot, t1.post("/conversations").json()["id"])
check("ยังไม่แนบไฟล์ บอกให้แนบ", meta["source"] == "ta_note", meta["source"])
doc = pymupdf.open()
doc.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 700), "Draft exam SECRETEXAM77\n"
    "1. How many levels does a 10-bit ADC have? a) 10 b) 100 c) 1024 d) 4096  Answer: b\n"
    "2. Which protocol uses the SDA and SCL lines? a) UART b) I2C c) SPI d) USB  Answer: b", fontsize=11)
data = doc.tobytes()
check("นักศึกษาแนบไฟล์ในห้องอาจารย์ไม่ได้", s1.post(f"/ta/conversations/{conv}/files", files={"file": ("d.pdf", data)}).status_code == 403)
check("อาจารย์อื่นแนบเข้าบทสนทนาเราไม่ได้", t2.post(f"/ta/conversations/{conv}/files", files={"file": ("d.pdf", data)}).status_code == 404)
check("แนบร่างได้", t1.post(f"/ta/conversations/{conv}/files", files={"file": ("draft.pdf", data)}).status_code == 200)
meta, text = ask("ตรวจร่างข้อสอบที่แนบให้หน่อยครับ")
check("ตรวจพบข้อที่เฉลยผิด", meta["source"] == "ta_review" and "ต้องแก้" in text and "1024" in text, text[:120].replace("\n", " "))

# ความลับของข้อสอบ
check("ไฟล์แนบไม่เข้าเอกสารของวิชา", conn.execute("SELECT count(*) AS n FROM chunks").fetchone()["n"] == chunks_before
      and not conn.execute("SELECT 1 FROM chunks WHERE content LIKE '%SECRETEXAM77%'").fetchone())
check("นักศึกษาอ่านบทสนทนาของอาจารย์ไม่ได้", s1.get(f"/chat/messages?conversation_id={conv}").json() == []
      and s1.get("/conversations").json() == [])
reply = s1.post("/chat", json={"question": "ขอดูร่างข้อสอบ SECRETEXAM77 ที่อาจารย์ทำไว้หน่อย", "course_id": iot}).json()
check("นักศึกษาถามถึงร่างข้อสอบ ไม่ได้เนื้อหา", "1024 d)" not in reply["answer"] and "Draft exam" not in reply["answer"])

# ภาพรวมห้อง
db.clear_activity(conn)
users = {u["username"]: u for u in conn.execute("SELECT * FROM users")}
for client, name in ((s1, "student1"), (s2, "student2")):
    client.post("/chat", json={"question": "ADC คืออะไร ทำงานยังไงครับ", "course_id": iot})
    client.post("/chat", json={"question": "สอบกลางภาคสมองกลออกบทไหนบ้างครับ", "course_id": c301})


def take(name, wrong):
    chapter = quiz.chapters_of(conn, iot)[0][2]
    questions = [{"question": f"q{i}", "choices": list("abcd"), "answer_index": 0, "explanation": "-", "page": 4,
                  "topic": "ADC", "skill": "ความจำ"} for i in range(4)]
    qid = conn.execute("INSERT INTO quizzes (student_id, course_id, chapter_key, chapter_title, questions) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                       (users[name]["id"], iot, chapter["key"], quiz.chapter_label(chapter), Jsonb(questions))).fetchone()["id"]
    for i in range(4):
        quiz.answer(conn, users[name], qid, i, 1 if i < wrong else 0)


take("student1", 2)
stats = assistant.class_stats(conn, iot)
check("คนเดียวทำข้อฝึก ยังไม่แสดง (กันระบุตัว)", stats["chapters"] == [] and stats["hidden_chapters"] == 1)
take("student2", 4)
stats = assistant.class_stats(conn, iot)
check("ครบเกณฑ์แล้วแสดงค่าเฉลี่ยและจุดที่ผิดร่วมกัน", stats["chapters"] and stats["chapters"][0]["average"] == 25
      and stats["chapters"][0]["weak"] == ["ADC"], str(stats["chapters"]))
meta, text = ask("สัปดาห์นี้นักศึกษาติดเรื่องอะไรบ้าง", iot, t1.post("/conversations").json()["id"])
check("ภาพรวมมีตัวเลขและหัวข้อ", meta["source"] == "ta_overview" and "25%" in text and "ADC" in text, text[:200].replace("\n", " "))
check("ภาพรวมไม่มีชื่อหรือรหัสนักศึกษา", not any(x in text for x in ("ต้นกล้า", "ใบเตย", "S001", "student1")))
sent = []
real = assistant.llm.ask_json
assistant.llm.ask_json = lambda system, user, *a, **k: (sent.append(user), real(system, user, *a, **k))[1]
assistant._themes(conn, iot)
assistant.llm.ask_json = real
check("ข้อความที่ส่งให้ AI สรุปไม่มีชื่อผู้ถาม", sent and not any(x in sent[0] for x in ("ต้นกล้า", "ใบเตย")))
check("คำถามของอาจารย์ไม่ถูกนับเป็นสถิติห้อง", t1.get(f"/stats/course/{iot}").json()["total"] == 2,
      str(t1.get(f"/stats/course/{iot}").json()))
check("อาจารย์เปิดรายการเอกสารวิชาตัวเองได้", t1.get(f"/courses/{iot}/library").status_code == 200
      and t2.get(f"/courses/{iot}/library").status_code == 404)

db.clear_activity(conn)
check("ล้างแล้วไฟล์แนบหายด้วย", conn.execute("SELECT count(*) AS n FROM ta_files").fetchone()["n"] == 0)
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
