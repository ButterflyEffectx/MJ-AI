"""ทดสอบควิซ: เลือกขอบเขต สร้างข้อ ตรวจเฉลย ประเมินผล (ล้างข้อมูล ให้รันผ่าน test_all.sh)"""
import sys
import time

from app import db
from app.services import pipeline, quiz

results = []


def check(name, ok, extra=""):
    results.append(ok)
    print(f"{'ผ่าน' if ok else 'พลาด'} {name} {extra}")


conn = db.connect()
db.clear_activity(conn)
users = {u["username"]: u for u in conn.execute("SELECT * FROM users")}
courses = {c["code"]: c["id"] for c in conn.execute("SELECT * FROM courses")}
me = users["student1"]
chapters, exams = quiz.chapters_of(conn, courses["DEMO-303"])
keys = {c["number"]: c["key"] for c in chapters}
check("อ่านได้ 6 บท", len(chapters) == 6, str([c["number"] for c in chapters]))
check("อ่านขอบเขตสอบถูก", {e["exam"]: e["chapters"] for e in exams} == {"midterm": [1, 2, 3], "final": [4, 5, 6]})
check("วิชาสมองกลเดิมไม่มีขอบเขตสอบ", quiz.chapters_of(conn, courses["DEMO-301"])[1] == [])


def ask(question, code):
    result = pipeline.chat(conn, me, question, courses[code])
    return result["meta"], result["answer"]


meta, text = ask("พี่เอ็มเจครับ พรุ่งนี้ผมจะสอบกลางภาควิชานี้แล้ว ช่วยสร้างควิซให้ฝึกหน่อยครับ", "DEMO-303")
check("กรณี 1: ติ๊กบท 1-3 ตามเอกสาร", meta["source"] == "quiz_setup"
      and meta["selected"] == [keys[1], keys[2], keys[3]], text.splitlines()[0])
meta, text = ask("ติวไฟนอลวิชา IoT ให้หน่อยครับ", "DEMO-303")
check("ปลายภาคติ๊กบท 4-6", meta.get("selected") == [keys[4], keys[5], keys[6]], f"{meta.get('source')} {meta.get('selected')} {text[:150]}")
meta, text = ask("อาทิตย์ก่อนผมเรียนเรื่องที่มีบอร์ด mcu มีการอธิบายเซนเซอร์และโปรโตคอลการรับส่งข้อมูล อยากติวแต่จำไม่ได้ว่าบทไหน", "DEMO-303")
check("กรณี 2: หาบทจากคำเล่า", meta["source"] == "quiz_setup" and {keys[4], keys[5]} <= set(meta["selected"])
      and meta["mode"] == "diagnostic", str(meta.get("selected")))
meta, text = ask("ติวกลางภาควิชาสมองกลฝังตัวให้หน่อยครับ", "DEMO-301")
check("เอกสารไม่บอกขอบเขต: ไม่เดา เสนอถามอาจารย์", meta["source"] == "quiz_setup" and meta["selected"] == []
      and "ask_teacher" in meta)
meta, _ = ask("สอบกลางภาควิชา IoT ออกบทไหนบ้างครับ", "DEMO-303")
check("ถามขอบเขตเฉยๆ ตอบจากเอกสาร ไม่ใช่ควิซ", meta["source"] == "rag", meta["source"])
meta, _ = ask("ช่วยติวเรื่อง interrupt หน่อย ไม่เข้าใจ", "DEMO-301")
check("ขอให้อธิบายเรื่องหนึ่งยังเป็นการติวปกติ", meta["source"] == "rag", meta["source"])

# เพิ่งคุยเรื่องวิชาสมองกล แล้วสลับวิชาบนหน้าจอ ต้องใช้วิชาที่เลือก
for round_ in range(5):
    db.clear_activity(conn)
    ask("สอบกลางภาคสมองกลออกบทไหนบ้างครับ", "DEMO-301")
    meta, _ = ask("พี่เอ็มเจครับ ติวกลางภาคให้หน่อย", "DEMO-303")
    check(f"สลับวิชาแล้วใช้วิชาที่เลือก รอบ {round_ + 1}", meta.get("course_id") == courses["DEMO-303"], str(meta.get("course_id")))
    meta, _ = ask("addEventListener ใช้ยังไงครับ", "DEMO-303")
    check(f"หัวข้อชี้ชัดว่าวิชาอื่น รอบ {round_ + 1}", meta.get("course_id") == courses["DEMO-302"], str(meta.get("course_id")))

for number in (2, 3, 5):
    started = time.time()
    made = quiz.create(conn, me, courses["DEMO-303"], keys[number], 5)
    seconds = time.time() - started
    stored = conn.execute("SELECT questions FROM quizzes WHERE id = %s", (made["quiz_id"],)).fetchone()["questions"]
    check(f"สร้างควิซบท {number}", len(stored) >= 3 and all("answer_index" not in q for q in made["questions"]),
          f"{len(stored)} ข้อ {seconds:.1f}s")
    for q in stored:
        print(f"      [หน้า {q['page']} {q['skill']}/{q['topic']}] {q['question']}\n         เฉลย: {q['choices'][q['answer_index']]}")

# ตอบให้ผิดสองข้อแรก ถูกที่เหลือ
try:
    quiz.answer(conn, users["student2"], made["quiz_id"], 0, 0)
    check("คนอื่นตอบควิซของเราไม่ได้", False)
except quiz.QuizError:
    check("คนอื่นตอบควิซของเราไม่ได้", True)
for i, q in enumerate(stored):
    choice = (q["answer_index"] + 1) % 4 if i < 2 else q["answer_index"]
    reply = quiz.answer(conn, me, made["quiz_id"], i, choice)
try:
    quiz.answer(conn, me, made["quiz_id"], 0, 0)
    check("ตอบซ้ำไม่ได้", False)
except quiz.QuizError:
    check("ตอบซ้ำไม่ได้", True)
last = conn.execute("SELECT content, meta FROM messages WHERE meta->>'source' = 'quiz_result'").fetchone()
check("ประเมินผล", reply["done"] and last and last["meta"]["score"] == len(stored) - 2 and bool(last["meta"]["weak"]),
      f"{last['meta']['score']}/{last['meta']['total']}")
print(f"      สรุป: {last['content']}\n      จุดแข็ง {last['meta']['strong']} ควรเน้น {last['meta']['weak']} {last['meta']['skills']}")

db.clear_activity(conn)
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
