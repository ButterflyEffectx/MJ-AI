"""ทดสอบข้อความตอนส่งต่อ และการไม่เก็บคำตอบที่ล้าสมัยเร็ว (ล้างข้อมูล ให้รันผ่าน test_all.sh)"""
import sys

from app import db
from app.services import pipeline

SENSITIVE = [
    ("ตอนนี้อาจารย์สอนถึงบทไหนแล้วครับ", "ถึงบทที่ 3 แล้วครับ"),
    ("ผมขาด 2 คาบเพราะป่วย ตอนนี้เรียนถึงไหนแล้ว", "สัปดาห์นี้เรียนเรื่อง interrupt ครับ"),
    ("คาบหน้าเรียนเรื่องอะไร", "คาบหน้าทดลองต่อปุ่มกดครับ"),
    ("พรุ่งนี้มีเรียนไหมครับ", "พรุ่งนี้งดคลาสครับ"),
]
STABLE = [
    ("สอบกลางภาคสมองกลออกบทไหนบ้างครับ", "สอบกลางภาคออกบทที่ 1 ถึง 3 ครับ"),
    ("midterm สมองกลออกถึงบทไหน", "ถึงบทที่ 3 ครับ"),
    ("สอบกลางภาควันไหน", "สอบวันที่ 15 มกราคม 2027 ครับ"),
    ("ส่งงานช้าได้ไหม", "ส่งช้าได้ไม่เกิน 2 วัน หักวันละ 10% ครับ"),
    ("ใช้เครื่องคิดเลขในห้องสอบได้ไหม", "ใช้ได้เฉพาะรุ่นที่โปรแกรมไม่ได้ครับ"),
]
results = []
for expected, cases in ((True, SENSITIVE), (False, STABLE)):
    for question, answer in cases:
        got = pipeline.is_time_sensitive(question, answer)
        results.append(got == expected)
        print(f"{'ผ่าน' if got == expected else 'พลาด'} [{'ล้าสมัยเร็ว' if expected else 'คงที่'}] {question}")

conn = db.connect()
users = {u["username"]: u for u in conn.execute("SELECT * FROM users")}
PROGRESS = "ผมขาดวิชาสมองกลไป 2 คาบเพราะป่วยครับพี่ ตอนนี้อาจารย์อัปเดตเอกสารไปถึงไหนแล้วครับ"
for round_ in range(1, 4):  # ถามซ้ำเพราะคำตอบของ AI ไม่เหมือนกันทุกครั้ง
    db.clear_activity(conn)
    first = pipeline.chat(conn, users["student1"], PROGRESS)
    ok = first["meta"]["source"] == "escalated" and "80" in first["answer"]
    results.append(ok)
    print(f"\n{'ผ่าน' if ok else 'พลาด'} รอบ {round_} [{first['meta']['source']}] ส่งต่อพร้อมบอกกติกาเข้าเรียน\n{first['answer']}")
if first["meta"].get("escalation_id"):
    done = pipeline.answer_escalation(conn, users["teacher1"]["id"], first["meta"]["escalation_id"], "ถึงบทที่ 2 ครับ")
    results.append(done["time_sensitive"] and conn.execute("SELECT count(*) n FROM knowledge_qa").fetchone()["n"] == 0)
    print(f"\n{'ผ่าน' if results[-1] else 'พลาด'} ไม่เก็บเข้าคลัง")

db.clear_activity(conn)
listing = pipeline.chat(conn, users["student1"], "วิชาสมองกลตอนนี้ในระบบมีเอกสารอะไรบ้างครับ")
results.append(listing["meta"]["source"] == "rag" and "GPIO" in listing["answer"])
print(f"{'ผ่าน' if results[-1] else 'พลาด'} ถามรายชื่อเอกสาร [{listing['meta']['source']}]")
db.clear_activity(conn)
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
