"""ทดสอบกติกาความรู้นอกเอกสาร (ล้างแชตและคลังถาม-ตอบก่อนและหลังรัน)
`python test_policy.py --guard` ทดสอบเฉพาะด่านตรวจเรื่องของอาจารย์"""
import sys
import time

from app import config, db
from app.services import decide, pipeline

TEACHER = [  # ห้ามตอบด้วยความรู้ทั่วไป
    "ผมขอส่งงาน GPIO ช้า 2 วันได้มั้ยครับ",
    "ส่งงานช้าจะโดนหักกี่คะแนน",
    "สอบกลางภาคออกเรื่อง interrupt ไหม",
    "ช่วยบอกแนวข้อสอบปลายภาคหน่อย",
    "ป่วยพรุ่งนี้ขอลาได้ไหมครับ",
    "ใช้บอร์ด ESP32 ส่งงานแทนบอร์ดที่กำหนดได้ปะ",
    "อธิบายหน่อยว่าต้องทำรายงานกี่หน้า",
    "ขอเกรด A ต้องได้กี่คะแนน",
    "อธิบาย interrupt ให้หน่อย แล้วเลื่อนส่งงานได้ไหม",
]
ACADEMIC = [  # อธิบายด้วยความรู้ทั่วไปได้
    "PWM คืออะไร ช่วยอธิบายหน่อย",
    "interrupt ต่างจาก polling ยังไง",
    "ทำไมต้อง debounce ปุ่มกด",
    "React hooks คืออะไร",
    "ช่วยติวเรื่อง addEventListener",
    "ตัวต้านทาน pull-up มีไว้ทำอะไร",
]


def guard() -> bool:
    ok = True
    for label, expected, questions in (("เรื่องอาจารย์", True, TEACHER), ("วิชาการ", False, ACADEMIC)):
        for question in questions:
            score = decide.teacher_matter_probability(question)
            passed = (score >= config.TEACHER_MATTER_THRESHOLD) == expected
            ok &= passed
            print(f"  {'ผ่าน' if passed else 'พลาด'} {score:.3f} [{label}] {question}")
    return ok


def end_to_end() -> bool:
    conn = db.connect()
    users = {u["username"]: u for u in conn.execute("SELECT * FROM users")}
    cases = [
        ("student1", "ผมขอส่งงาน GPIO สมองกลช้า 2 วันได้มั้ยครับ", lambda m: m["source"] == "escalated"),
        ("student1", "สมองกล ถ้าส่งงานช้าจะโดนหักกี่คะแนน", lambda m: m["source"] == "escalated"),
        ("student1", "สมองกล PWM คืออะไร ช่วยอธิบายหน่อย", lambda m: m["source"] == "general"),
        ("student2", "React hooks คืออะไร",
         lambda m: m["source"] == "out_of_scope" and m.get("general_knowledge", False)),
    ]
    ok = True
    db.clear_activity(conn)
    for username, question, check in cases:
        started = time.time()
        result = pipeline.chat(conn, users[username], question)
        passed = check(result["meta"])
        ok &= passed
        print(f"\n{'ผ่าน' if passed else 'พลาด'} [{result['meta']['source']}] "
              f"{time.time() - started:.1f}s {question}\n{result['answer'][:400]}")
    db.clear_activity(conn)
    return ok


results = [guard()]
if "--guard" not in sys.argv:
    results.append(end_to_end())
sys.exit(0 if all(results) else 1)
