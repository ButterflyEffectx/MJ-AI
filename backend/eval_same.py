"""เทียบ Flash กับ Decision 1 ในการตัดสินคำถามซ้ำ (เรียก API จริง ไม่แตะฐานข้อมูล)"""
import time

from app import config
from app.services import decide, pipeline

# (คำถามใหม่, คำถามเดิม, เป็นเรื่องเดียวกันไหม)
PAIRS = [
    ("midterm สมองกลออกถึงบทไหน", "สอบกลางภาควิชาสมองกลฝังตัวออกบทไหนบ้าง", True),
    ("กลางภาคสมองกลต้องอ่านบทอะไร", "สอบกลางภาควิชาสมองกลฝังตัวออกบทไหนบ้าง", True),
    ("ส่งงานช้าได้มั้ยคับ", "นักศึกษาส่งงานหลังกำหนดได้หรือไม่", True),
    ("ไฟนอลสอบวันไหน", "สอบปลายภาคจัดวันที่เท่าไร", True),
    ("ใช้เครื่องคิดเลขในห้องสอบได้ปะ", "อนุญาตให้นำเครื่องคิดเลขเข้าห้องสอบหรือไม่", True),
    ("สอบกลางภาคสมองกลวันไหน", "สอบกลางภาควิชาสมองกลฝังตัวออกบทไหนบ้าง", False),
    ("ไฟนอลสมองกลออกบทไหน", "สอบกลางภาควิชาสมองกลฝังตัวออกบทไหนบ้าง", False),
    ("สอบกลางภาคสมองกลกี่คะแนน", "สอบกลางภาควิชาสมองกลฝังตัวออกบทไหนบ้าง", False),
    ("ส่งงานช้าโดนหักกี่คะแนน", "กำหนดส่งงาน GPIO คือวันไหน", False),
    ("มาสายกี่นาทีถึงนับว่าสาย", "ขาดเรียนได้กี่ครั้ง", False),
    ("สอบกลางภาคห้องไหน", "สอบกลางภาคจัดวันที่เท่าไร", False),
    ("ใช้โน้ตเข้าห้องสอบได้ไหม", "อนุญาตให้นำเครื่องคิดเลขเข้าห้องสอบหรือไม่", False),
]


def run(name, judge):
    correct, wrong, started = 0, [], time.time()
    for new, old, expected in PAIRS:
        got = judge(new, old)
        if got == expected:
            correct += 1
        else:
            wrong.append(f"    พลาด: '{new}' ~ '{old}' ควรเป็น {expected}")
    seconds = (time.time() - started) / len(PAIRS)
    print(f"{name}: ถูก {correct}/{len(PAIRS)}, เฉลี่ย {seconds:.2f} วินาที/ข้อ")
    print("\n".join(wrong))


run("Flash", lambda new, old: pipeline.same_question(new, [(1, old)], "flash") == 1)
try:
    # เรียก decide ตรงๆ เพื่อไม่ให้ถอยไปใช้ Flash เงียบๆ ตอนวัดผล
    run("Decision 1", lambda new, old: decide.same_probabilities(new, [old])[0] >= config.DECISION_THRESHOLD)
except decide.DecisionUnavailable as exc:
    print(f"Decision 1 ใช้ไม่ได้: {exc}")
