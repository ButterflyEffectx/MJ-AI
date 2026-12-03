"""ทดสอบแกนระบบผ่าน CLI"""
import logging
import readline  # noqa: F401  แก้ไขบรรทัดภาษาไทยได้ถูกต้อง
import sys

from app import db, persona
from app.services import pipeline

HELP = """คำสั่ง
  /login <username>      สลับบัญชี (student1, student2, teacher1, teacher2, admin)
  (พิมพ์คำถาม)            ถาม AI ในฐานะนักศึกษา
  /history               แชตของนักศึกษาคนนี้ (เห็นคำตอบอาจารย์ที่เข้ามา)
  /inbox                 คำถามรอตอบ (อาจารย์/แอดมิน)
  /answer <id> <คำตอบ>   ตอบคำถาม
  /knowledge             ดูคลังถาม-ตอบ (อาจารย์/แอดมิน)
  /reset                 ล้างแชต คำถามส่งต่อ และคลังถาม-ตอบ
  /log                   เปิด/ปิด log การตัดสินใจ
  /quit"""


def show(result: dict) -> None:
    meta = result["meta"]
    print(f"\n[{meta['source']}] {result['answer']}")
    for c in meta.get("citations", []):
        print(f"  อ้างอิง: {c['title']} หน้า {c['page']}")
    if meta.get("used_description"):
        print("  อ้างอิง: คำอธิบายรายวิชา")
    if meta.get("bridge"):
        b = meta["bridge"]
        print(f"  เชื่อมกับวิชา{b['other_course']}: {b['concept']} — {b['common']}")
    for link in meta.get("cross_links", []):
        print(f"  เชื่อมกับวิชา{link['course_name']}: {link['reason']}")
    if meta.get("detail"):
        print(f"  (สาเหตุ: {meta['detail']})")


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="  · %(name)s %(message)s")
    logger = logging.getLogger("mj")
    logger.setLevel(logging.INFO)
    conn = db.connect()

    def find(username):
        return conn.execute("SELECT * FROM users WHERE username = %s", (username,)).fetchone()

    def greet(account):
        if account["role"] == "student":
            print(persona.STUDENT_GREETING.format(name=account["name"]))
        else:
            count = len(pipeline.pending_escalations(conn, account["id"]))
            print(persona.STAFF_GREETING.format(name=account["name"], count=count))

    user = find("student1")
    if not user:
        sys.exit("ยังไม่มีข้อมูล ให้รัน seed.py ก่อน")
    print(HELP)
    greet(user)
    while True:
        try:
            line = input(f"\n{user['username']}> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        command, _, rest = line.partition(" ")
        if not line:
            continue
        elif command == "/quit":
            break
        elif command == "/login":
            found = find(rest.strip())
            if not found:
                print("ไม่พบบัญชี")
                continue
            user = found
            greet(user)
        elif command == "/reset":
            db.clear_activity(conn)
            print("ล้างแล้ว")
        elif command == "/log":
            logger.setLevel(logging.WARNING if logger.level == logging.INFO else logging.INFO)
        elif command == "/history" and user["role"] == "student":
            for m in conn.execute("SELECT role, content FROM messages WHERE student_id = %s ORDER BY id",
                                  (user["id"],)):
                print(f"  {m['role']}: {m['content']}")
        elif command == "/inbox" and user["role"] != "student":
            items = pipeline.pending_escalations(conn, user["id"])
            for e in items:
                print(f"  #{e['id']} [{e['course_name'] or 'ทั่วไป'}] {e['question']} (ถาม {e['askers']} คน)")
            print(persona.STAFF_EMPTY if not items else "")
        elif command == "/answer" and user["role"] != "student":
            number, _, text = rest.partition(" ")
            if not number.isdigit() or not text.strip():
                print("ใช้: /answer <id> <คำตอบ>")
                continue
            try:
                done = pipeline.answer_escalation(conn, user["id"], int(number), text.strip())
            except ValueError as exc:
                print(exc)
                continue
            print(persona.delivery_note(done))
        elif command == "/knowledge" and user["role"] != "student":
            for k in conn.execute(
                "SELECT k.* FROM knowledge_qa k LEFT JOIN courses c ON c.id = k.course_id "
                "WHERE c.teacher_id = %s OR (k.course_id IS NULL AND %s = 'admin')",
                (user["id"], user["role"]),
            ):
                print(f"  ถาม: {k['question']}\n  ตอบ: {k['answer']} (ใช้ {k['times_used']} ครั้ง)")
        elif line.startswith("/") or user["role"] != "student":
            print(HELP)
        else:
            show(pipeline.chat(conn, user, line))


if __name__ == "__main__":
    main()
