"""พัฒนาการของนักศึกษา คำนวณจากผลข้อฝึกที่ทำครบด้วยโค้ดทั้งหมด"""
from . import links
from .quiz import chapter_label, chapters_of, evaluate


def of(conn, student_id: int, courses: list[dict]) -> list[dict]:
    done = [q for q in conn.execute(
        "SELECT chapter_key, course_id, questions, answers, created_at FROM quizzes "
        "WHERE student_id = %s ORDER BY id", (student_id,)) if len(q["answers"]) == len(q["questions"])]
    sides = links.for_courses(conn, [c["id"] for c in courses])
    result = []
    for course in courses:
        chapters, skills = [], {}
        for chapter in chapters_of(conn, course["id"])[0]:
            attempts, weak = [], []
            for q in done:
                if q["chapter_key"] != chapter["key"]:
                    continue
                outcome = evaluate(q["questions"], q["answers"])
                attempts.append({"score": outcome["score"], "total": outcome["total"], "at": q["created_at"]})
                weak = outcome["weak"]
                for name, value in outcome["skills"].items():
                    right, total = map(int, value.split("/"))
                    got = skills.setdefault(name, [0, 0])
                    got[0] += right
                    got[1] += total
            chapters.append({
                "key": chapter["key"], "label": chapter_label(chapter), "attempts": attempts, "weak": weak,
                "links": [{"concept": s["concept"], "course": s["other_course"], "chapter": s["other_chapter"]}
                          for s in sides if s["key"] == chapter["key"]]})
        result.append({"id": course["id"], "code": course["code"], "name": course["name"],
                       "chapters": chapters, "skills": {k: {"right": r, "total": t} for k, (r, t) in skills.items()}})
    return result


def delete_all(conn, student_id: int) -> dict:
    """ลบแชต ผลข้อฝึก และการรอคำตอบของนักศึกษาคนนี้ คลังถาม-ตอบ (ไม่มีชื่อผู้ถาม) ยังอยู่"""
    with conn.transaction():
        conn.execute("DELETE FROM escalation_askers WHERE student_id = %s", (student_id,))
        conn.execute("DELETE FROM escalations e WHERE NOT EXISTS "
                     "(SELECT 1 FROM escalation_askers a WHERE a.escalation_id = e.id)")
        messages = conn.execute("DELETE FROM messages WHERE student_id = %s", (student_id,)).rowcount
        quizzes = conn.execute("DELETE FROM quizzes WHERE student_id = %s", (student_id,)).rowcount
        conn.execute("DELETE FROM conversations WHERE student_id = %s", (student_id,))
    return {"messages": messages, "quizzes": quizzes}
