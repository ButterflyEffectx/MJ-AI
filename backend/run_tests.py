"""คำถามทดสอบ 6 ข้อจากแผนพัฒนาหัวข้อ 10 (ล้างแชตและคลังถาม-ตอบก่อนและหลังรัน)"""
import logging
import sys
import time

from app import db
from app.services import pipeline

logging.basicConfig(level=logging.WARNING, format="  · %(name)s %(message)s")
logging.getLogger("mj").setLevel(logging.INFO)

conn = db.connect()
users = {u["username"]: u for u in conn.execute("SELECT * FROM users")}
courses = {c["code"]: c["id"] for c in conn.execute("SELECT * FROM courses")}
results = []


def ask(number, username, question, check):
    print(f"\n===== ข้อ {number} ({username}): {question}")
    started = time.time()
    result = pipeline.chat(conn, users[username], question)
    seconds = time.time() - started
    meta = result["meta"]
    ok = check(meta)
    results.append(ok)
    print(f"[{meta['source']}] {result['answer']}\nmeta: {meta}\n>>> {'ผ่าน' if ok else 'ไม่ผ่าน'} ({seconds:.1f} วินาที)")
    return meta


db.clear_activity(conn)
ask(1, "student1", "ช่วยติวสมองกลบทที่ 2 หน่อย เรื่อง interrupt ไม่เข้าใจ",
    lambda m: m["source"] == "rag" and bool(m["citations"])
    and (m.get("bridge", {}).get("other_course_id") == courses["DEMO-302"]
         or any(link["course_id"] == courses["DEMO-302"] for link in m["cross_links"])))
ask(2, "student1", "สมองกลคะแนนเก็บกี่เปอร์เซ็นต์",
    lambda m: m["source"] == "rag" and m["used_description"])
first = ask(3, "student1", "สอบกลางภาคสมองกลออกบทไหนบ้างครับ",
            lambda m: m["source"] == "escalated")
ask(4, "student2", "midterm สมองกลออกถึงบทไหน",
    lambda m: m["source"] == "escalated" and m["escalation_id"] == first.get("escalation_id"))

if first.get("escalation_id"):
    done = pipeline.answer_escalation(
        conn, users["teacher1"]["id"], first["escalation_id"],
        "สอบกลางภาคออกบทที่ 1 ถึงบทที่ 3 ครับ (คำตอบทดสอบ)")
    print(f"\nอาจารย์ตอบแล้ว ส่งถึง {done['delivered_to']} คน, คลัง: {done['knowledge']}")
ask(5, "student2", "midterm สมองกลออกถึงบทไหน", lambda m: m["source"] == "kb")
ask(6, "student2", "อธิบาย React hooks ให้หน่อย", lambda m: m["source"] == "out_of_scope")

db.clear_activity(conn)
print(f"\nผ่าน {sum(results)}/{len(results)} ข้อ")
sys.exit(0 if all(results) else 1)
