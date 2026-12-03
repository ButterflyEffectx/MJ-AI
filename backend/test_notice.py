"""ทดสอบประกาศสอบ: ไม่นับเป็นบท จับขอบเขตข้ามเอกสาร และอาจารย์แก้ได้ (ให้รันผ่าน test_all.sh)"""
import sys
import time

import httpx
import pymupdf

from app import db
from app.services import pipeline, quiz

BASE = "http://127.0.0.1:8000/api"
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=300)


def pdf(*pages):
    doc = pymupdf.open()
    for text in pages:
        doc.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 780), text, fontsize=12)
    return doc.tobytes()


teacher, other = login("teacher1"), login("teacher2")
conn = db.connect()
db.clear_activity(conn)
course = teacher.post("/courses", json={"code": "TEST-NOTICE", "name": "Test Database"}).json()["id"]


def send(name, data):
    doc_id = teacher.post(f"/courses/{course}/documents", files={"file": (name, data)}).json()["id"]
    for _ in range(200):
        doc = next(d for d in teacher.get(f"/courses/{course}/documents").json() if d["id"] == doc_id)
        if doc["status"] != "processing":
            break
        time.sleep(1)
    # การจับขอบเขตทำต่อหลังเอกสารพร้อม รอจนประกาศทุกฉบับมีผล (บริการ AI ช้าได้บางช่วง)
    for _ in range(90):
        waiting = [d for d in teacher.get(f"/courses/{course}/documents").json()
                   if (d["outline"] or {}).get("kind") == "notice" and "cross" not in d["outline"]]
        if not waiting or not teacher.get(f"/courses/{course}/chapters").json():
            break
        time.sleep(1)
    time.sleep(3)
    return next(d for d in teacher.get(f"/courses/{course}/documents").json() if d["id"] == doc_id)


# ประกาศมาก่อนบทเรียน
practical = send("Final practical exam rules.pdf", pdf(
    "Final PRACTICAL exam announcement. Friday 9.00-12.00.\nExam content:\n- Chapters 2-3\n"
    "- Chapter 4 Compass\nOpen resource. No generative AI."))
check("ประกาศถูกจำแนกเป็นประกาศ", practical["outline"]["kind"] == "notice" and not practical["outline"]["chapters"])
lesson = ("Lecture {n}: {title}\n\n{title} is explained in this lecture. Students learn the commands, "
          "the syntax and several worked examples about {title} with practice exercises.")
for number, title in [(1, "NoSQL concepts"), (2, "Insert and find documents"), (3, "Update and delete"),
                      (4, "Compass"), (4, "PHP driver")]:
    send(f"Lecture{number} {title}.pdf", pdf(lesson.format(n=number, title=title)))
theory = send("Final theory exam rules.pdf", pdf(
    "Final THEORY exam announcement. 60 multiple choice questions.\nExam content:\n- Chapter 4 Compass"))

chapters, exams = quiz.chapters_of(conn, course)
titles = {c["key"]: c["title"] for c in chapters}
check("ประกาศไม่นับเป็นบท", len(chapters) == 5 and not any("exam" in t.lower() for t in titles.values()),
      str(list(titles.values())))
found = {e["doc_title"]: sorted(titles[k] for k in e["keys"]) for e in exams if e["exam"] == "final"}
p = found.get("Final practical exam rules", [])
check("จับขอบเขตข้ามเอกสารได้ (ประกาศมาก่อนบท)", len(p) == 3 and not any("PHP" in t or "NoSQL" in t for t in p), str(p))
t = found.get("Final theory exam rules", [])
check("เลขบทซ้ำ เลือกจากชื่อที่ประกาศระบุ", len(t) == 1 and "Compass" in t[0], str(t))
row = conn.execute("SELECT * FROM courses WHERE id = %s", (course,)).fetchone()
count = lambda question, exam="final": len(quiz.setup(conn, row, exam, "", [], question)[1]["selected"])
check("ติวไฟนอล รวมทุกประกาศ", count("ติวไฟนอลให้หน่อย") == 3)
check("ระบุภาคทฤษฎี ใช้เฉพาะประกาศทฤษฎี", count("ติวไฟนอลภาคทฤษฎี") == 1)
check("กลางภาคไม่มีประกาศ ไม่เดา", count("ติวกลางภาค", "midterm") == 0)


# ถามด้วยชื่ออาจารย์ที่สอนหลายวิชา ขณะเลือกวิชาอื่นอยู่บนจอ
me = conn.execute("SELECT * FROM users WHERE username = 'student1'").fetchone()
other_course = conn.execute("SELECT id FROM courses WHERE code = 'DEMO-301'").fetchone()["id"]
conn.execute("INSERT INTO enrollments VALUES (%s,%s) ON CONFLICT DO NOTHING", (me["id"], course))
send("Lecture exam date.pdf", pdf("Database final exam announcement: the LECTURE final exam is on Friday 14 March, 8.00-11.00, room 142."))
mine = pipeline.enrolled_courses(conn, me["id"])
check("จับชื่ออาจารย์ที่พิมพ์ไม่ครบได้", len(pipeline.courses_of_named_teacher("วิชาอาจารย์สมพงสอบวันไหน", mine)) > 1
      and not pipeline.courses_of_named_teacher("สอบวันไหนครับ", mine))
reply = pipeline.chat(conn, me, "พี่เอ็มเจครับวิชาอาจารย์สมพงต้องสอบวันไหนครับ ปลายภาค", other_course)
check("ตอบจากวิชาที่มีประกาศ ไม่ใช่วิชาบนจอ", reply["meta"]["source"] == "rag" and "14" in reply["answer"]
      and "วิชาTest Database" in reply["answer"], f"[{reply['meta']['source']}] {reply['answer'][:200]}")
tickets = conn.execute("SELECT e.course_id, e.question FROM escalations e ORDER BY id").fetchall()
check("วิชาที่ไม่มีข้อมูล บอกน้องและส่งถามอาจารย์แยกวิชา", "เดี๋ยวพี่ถามอาจารย์" in reply["answer"] and tickets
      and len(tickets) == len(reply["meta"]["escalation_ids"]) and course not in {t["course_id"] for t in tickets},
      str([t["course_id"] for t in tickets]))
check("มีแหล่งอ้างอิงจากเอกสารที่ใช้ตอบ", reply["meta"]["citations"])
conn.execute("DELETE FROM enrollments WHERE course_id = %s", (course,))
db.clear_activity(conn)

keys = [c["key"] for c in chapters]
url = f"/documents/{theory['id']}/notice-scope"
check("อาจารย์อื่นแก้ไม่ได้", other.put(url, json={"midterm": [], "final": []}).status_code == 404)
check("ใส่บทของวิชาอื่นไม่ได้", teacher.put(url, json={"midterm": ["1:2"], "final": []}).status_code == 422)
check("อาจารย์แก้ขอบเขตได้", teacher.put(url, json={"midterm": keys[:1], "final": keys[:2]}).status_code == 200)
send("Lecture5 Indexes.pdf", pdf(lesson.format(n=5, title="Indexes")))
kept = conn.execute("SELECT outline FROM documents WHERE id = %s", (theory["id"],)).fetchone()["outline"]
check("อัปเอกสารใหม่ไม่เขียนทับที่อาจารย์แก้", kept["edited"] and [e["keys"] for e in kept["cross"]] == [keys[:1], keys[:2]])

for d in teacher.get(f"/courses/{course}/documents").json():
    teacher.delete(f"/documents/{d['id']}")
conn.execute("DELETE FROM courses WHERE id = %s", (course,))
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
