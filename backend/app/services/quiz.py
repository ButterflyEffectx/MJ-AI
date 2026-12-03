"""ควิซจากเอกสารของอาจารย์: เลือกขอบเขต สร้างข้อ ตรวจเฉลย และประเมินผล

คะแนน จุดแข็ง และจุดอ่อน คำนวณด้วยโค้ด AI แค่เรียบเรียงคำแนะนำจากตัวเลขนั้น
"""
import logging
import random
import re

from psycopg.types.json import Jsonb

from .. import config, persona, prompts
from . import chats, decide, llm
from .outline import EXAMS

log = logging.getLogger("mj.quiz")
SKILLS = ["ความจำ", "ความเข้าใจ", "การคำนวณ", "การประยุกต์"]
COUNTS = (5, 10, 15, 20)
CHECK_BATCH = 10  # ตรวจเฉลยครั้งละกี่ข้อ

QUIZ_SCHEMA = llm.obj({"questions": {"type": "array", "items": llm.obj({
    "question": {"type": "string"},
    "choices": {"type": "array", "items": {"type": "string"}},
    "answer_index": {"type": "integer"},
    "explanation": {"type": "string"},
    "page": {"type": "integer"},
    "topic": {"type": "string"},
    "skill": {"type": "string", "enum": SKILLS},
})}})
PICK_SCHEMA = llm.obj({"keys": {"type": "array", "items": {"type": "string"}}})
SUMMARY_SCHEMA = llm.obj({"summary": {"type": "string"}})


class QuizError(Exception):
    """ข้อความของ error นี้แสดงให้นักศึกษาเห็นได้"""


def chapters_of(conn, course_id: int) -> tuple[list[dict], list[dict]]:
    """บทและขอบเขตสอบของวิชา key = 'document_id:เลขบท'"""
    chapters, exams = [], []
    for doc in conn.execute(
            "SELECT id, title, outline FROM documents WHERE course_id = %s AND status = 'ready' ORDER BY id",
            (course_id,)):
        outline = doc["outline"] or {}
        if outline.get("kind") == "notice":  # ประกาศไม่นับเป็นบท แต่ให้ขอบเขตสอบได้
            for e in outline.get("cross") or []:
                exams.append(e | {"doc_id": doc["id"], "doc_title": doc["title"]})
            continue
        found = outline.get("chapters") or []
        if not found:  # อ่านโครงบทไม่ได้ ใช้ทั้งเอกสารเป็นหนึ่งหน่วย
            found = [{"number": 1, "title": doc["title"], "page_start": 1, "page_end": 10_000}]
        for c in found:
            chapters.append(c | {"key": f"{doc['id']}:{c['number']}", "doc_id": doc["id"], "doc_title": doc["title"]})
        for e in outline.get("exams") or []:
            exams.append(e | {"doc_id": doc["id"], "doc_title": doc["title"],
                              "keys": [f"{doc['id']}:{n}" for n in e["chapters"]]})
    return chapters, exams


def chapter_label(chapter: dict) -> str:
    title = chapter["title"]
    return title if title.startswith("บท") else f"บทที่ {chapter['number']} {title}"


# น้องระบุภาคปฏิบัติหรือทฤษฎี ให้ใช้เฉพาะประกาศของภาคนั้น (สะกดได้หลายแบบ)
PARTS = (re.compile(r"ป[ฏฎ]ิบัติ|แล็บ|แลบ|\blab\b|practical", re.I), re.compile(r"ทฤษ[ฎฏ]ี|บรรยาย|lecture|theory", re.I))


def _scopes(exams: list[dict], chapters: list[dict], exam: str, question: str) -> list[dict]:
    """ประกาศทุกฉบับของการสอบนั้น (ตัดบทที่ถูกลบไปแล้วออก)"""
    known = {c["key"] for c in chapters}
    found = [e | {"keys": [k for k in e["keys"] if k in known]} for e in exams if e["exam"] == exam]
    found = [e for e in found if e["keys"]]
    for part in PARTS:
        if part.search(question):
            return [e for e in found if part.search(e["doc_title"])] or found
    return found


def _chapter_text(conn, chapter: dict) -> str:
    rows = conn.execute(
        "SELECT page, content FROM chunks WHERE document_id = %s AND page BETWEEN %s AND %s ORDER BY id",
        (chapter["doc_id"], chapter["page_start"], chapter["page_end"])).fetchall()
    return "\n\n".join(f"[หน้า {r['page']}]\n{r['content']}" for r in rows)


def setup(conn, course: dict, exam: str, topic: str, numbers: list[int], question: str = "") -> tuple[str, dict]:
    """ข้อความและตัวเลือกสำหรับการ์ดเริ่มควิซในแชต"""
    chapters, exams = chapters_of(conn, course["id"])
    if not chapters:
        return persona.QUIZ_NO_MATERIAL.format(course=course["name"]), {"source": "quiz_setup", "chapters": []}
    selected, mode, extra = [], "practice", {}

    scopes = _scopes(exams, chapters, exam, question)
    if numbers:
        selected = [c["key"] for c in chapters if c["number"] in numbers]
        text = persona.QUIZ_PICKED if selected else persona.QUIZ_CHOOSE
    elif scopes:  # ถามถึงการสอบและเอกสารบอกขอบเขตไว้ ใช้ตามเอกสารก่อนเสมอ
        def names(keys):
            return "\n".join(f"- {chapter_label(c)}" for c in chapters if c["key"] in keys)

        selected = [c["key"] for c in chapters if any(c["key"] in s["keys"] for s in scopes)]
        if len(scopes) == 1:
            text = persona.QUIZ_SCOPE.format(exam=EXAMS[exam], doc=scopes[0]["doc_title"], page=scopes[0]["page"],
                                             chapters=names(selected))
        else:
            parts = "\n\n".join(f"**ตาม \"{s['doc_title']}\" หน้า {s['page']}**\n\n{names(s['keys'])}" for s in scopes)
            text = persona.QUIZ_SCOPES.format(exam=EXAMS[exam], parts=parts)
    elif exam in EXAMS:  # เอกสารไม่ได้บอกขอบเขต ห้ามเดา
        text = persona.QUIZ_NO_SCOPE.format(exam=EXAMS[exam])
        extra = {"ask_teacher": f"{EXAMS[exam]}วิชา{course['name']}ออกบทไหนบ้างครับ"}
    elif topic:  # น้องเล่าเนื้อหาแต่จำชื่อบทไม่ได้
        listing = "\n".join(
            f"- key={c['key']} {chapter_label(c)}\n  ตัวอย่างเนื้อหา: {_chapter_text(conn, c)[:350]!r}"
            for c in chapters)
        keys = llm.ask_json(prompts.PICK_CHAPTER, f"สิ่งที่น้องเล่า: {topic}\n\nรายชื่อบท:\n{listing}",
                            PICK_SCHEMA, fast=True)["keys"]
        selected = [c["key"] for c in chapters if c["key"] in keys]
        mode = "diagnostic"
        names = " และ ".join(chapter_label(c) for c in chapters if c["key"] in selected)
        text = persona.QUIZ_FOUND.format(chapters=names) if selected else persona.QUIZ_NOT_FOUND
    else:
        text = persona.QUIZ_CHOOSE

    options = [{"key": c["key"], "label": chapter_label(c)} for c in chapters]
    return text, {"source": "quiz_setup", "course_id": course["id"], "chapters": options,
                  "selected": selected, "mode": mode} | extra


def _verified(questions: list[dict], text: str) -> list[dict]:
    """ให้ Decision 1 ตรวจว่าเฉลยแต่ละข้อถูกตามเนื้อหา ข้อที่ไม่ผ่านถูกตัดทิ้ง"""
    claims = [
        f"{prompts.QUIZ_CHECK}\n\nคำถาม: {q['question']}\nตัวเลือก: "
        + " | ".join(q["choices"]) + f"\nเฉลย: {q['choices'][q['answer_index']]}"
        for q in questions]
    try:
        scores = [score for start in range(0, len(claims), CHECK_BATCH)
                  for score in decide.nouls(f"เนื้อหาจากเอกสาร:\n{text}", claims[start:start + CHECK_BATCH])]
    except decide.DecisionUnavailable as exc:
        raise QuizError(persona.QUIZ_FAILED) from exc  # ไม่ได้ตรวจเฉลย ไม่แจกควิซ
    log.info("ตรวจเฉลย: %s", [round(s, 2) for s in scores])
    return [q for q, s in zip(questions, scores) if s >= config.QUIZ_CHECK_THRESHOLD]


def create(conn, student: dict, course_id: int, key: str, count: int, conversation_id: int | None = None) -> dict:
    chapters, _ = chapters_of(conn, course_id)
    chapter = next((c for c in chapters if c["key"] == key), None)
    if not chapter or count not in COUNTS:
        raise QuizError("ไม่พบบทที่เลือก")
    text = _chapter_text(conn, chapter)[:24_000]
    if not text:
        raise QuizError(persona.QUIZ_FAILED)
    asked = [q["question"] for row in conn.execute(
        "SELECT questions FROM quizzes WHERE student_id = %s AND chapter_key = %s ORDER BY id DESC LIMIT 4",
        (student["id"], key)) for q in row["questions"]]
    wanted = count + max(2, count // 5)  # เผื่อข้อที่ตรวจเฉลยไม่ผ่าน
    prompt = (f"จำนวนข้อ: {wanted}\nบท: {chapter_label(chapter)}\n\n<เนื้อหา>\n{text}\n</เนื้อหา>"
              + ("\n\nคำถามที่เคยถามแล้ว ห้ามถามซ้ำ:\n- " + "\n- ".join(asked) if asked else ""))
    try:
        raw = llm.ask_json(prompts.QUIZ, prompt, QUIZ_SCHEMA, max_tokens=max(12_000, wanted * 900),
                           timeout=150 if count > 10 else None)["questions"]
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.error("สร้างควิซไม่ได้: %s", exc)
        raise QuizError(persona.QUIZ_FAILED) from exc
    usable = [q for q in raw
              if len(q["choices"]) == 4 and len(set(q["choices"])) == 4 and 0 <= q["answer_index"] < 4
              and chapter["page_start"] <= q["page"] <= chapter["page_end"]]
    usable = _verified(usable, text)[:count] if usable else []
    if len(usable) < 3:
        raise QuizError(persona.QUIZ_TOO_SHORT)
    for q in usable:  # สลับตัวเลือก กันเฉลยกระจุกตำแหน่งเดิม
        correct = q["choices"][q["answer_index"]]
        random.shuffle(q["choices"])
        q["answer_index"] = q["choices"].index(correct)
    quiz_id = conn.execute(
        "INSERT INTO quizzes (student_id, course_id, chapter_key, chapter_title, questions, conversation_id) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (student["id"], course_id, key, chapter_label(chapter), Jsonb(usable),
         conversation_id or chats.current(conn, student["id"]))).fetchone()["id"]
    # ไม่ส่งเฉลยไปหน้าเว็บ
    return {"quiz_id": quiz_id, "chapter": chapter_label(chapter),
            "questions": [{"question": q["question"], "choices": q["choices"]} for q in usable]}


def evaluate(questions: list[dict], answers: dict) -> dict:
    def tally(field):
        out: dict[str, list[int]] = {}
        for i, q in enumerate(questions):
            right = int(answers[str(i)] == q["answer_index"])
            got = out.setdefault(q[field], [0, 0])
            got[0] += right
            got[1] += 1
        return out

    topics, skills = tally("topic"), tally("skill")
    return {
        "score": sum(answers[str(i)] == q["answer_index"] for i, q in enumerate(questions)),
        "total": len(questions),
        "strong": [t for t, (right, n) in topics.items() if right == n],
        "weak": [t for t, (right, n) in topics.items() if right < n],
        "skills": {s: f"{right}/{n}" for s, (right, n) in skills.items()},
    }


def answer(conn, student: dict, quiz_id: int, index: int, choice: int) -> dict:
    with conn.transaction():
        quiz = conn.execute(
            "SELECT * FROM quizzes WHERE id = %s AND student_id = %s FOR UPDATE",
            (quiz_id, student["id"])).fetchone()
        if not quiz or not 0 <= index < len(quiz["questions"]) or not 0 <= choice < 4:
            raise QuizError("ไม่พบข้อนี้")
        if str(index) in quiz["answers"]:
            raise QuizError("ตอบข้อนี้ไปแล้ว")
        answers = quiz["answers"] | {str(index): choice}
        conn.execute("UPDATE quizzes SET answers = %s WHERE id = %s", (Jsonb(answers), quiz_id))
    q = quiz["questions"][index]
    reply = {"correct": choice == q["answer_index"], "answer_index": q["answer_index"],
             "explanation": q["explanation"], "page": q["page"], "done": len(answers) == len(quiz["questions"])}
    if reply["done"]:
        _finish(conn, student, quiz, answers)
    return reply


def _bridge(conn, student: dict, quiz: dict, answers: dict) -> dict | None:
    """ข้อที่ตอบผิดเป็นเรื่องที่เชื่อมกับวิชาอื่นหรือไม่ ถ้าไม่เกี่ยวไม่ทัก"""
    from . import links  # links ใช้ chapters_of ของไฟล์นี้

    enrolled = [r["course_id"] for r in conn.execute(
        "SELECT course_id FROM enrollments WHERE student_id = %s", (student["id"],))]
    sides = [s for s in links.for_courses(conn, enrolled) if s["key"] == quiz["chapter_key"]]
    if not sides:
        return None
    missed = "\n".join(f"- หัวข้อ {q['topic']}: {q['question']}"
                       for i, q in enumerate(quiz["questions"]) if answers[str(i)] != q["answer_index"])
    try:
        related = decide.nouls(f"ข้อที่นักศึกษาตอบผิด:\n{missed}", [
            f"{prompts.MISSED_CHECK}\n\nแนวคิด: {s['concept']}\n{s['common']}" for s in sides])
    except decide.DecisionUnavailable as exc:
        log.warning("ตรวจจุดเชื่อมของข้อที่ผิดไม่ได้ ไม่ทัก: %s", exc)
        return None
    log.info("bridge จากข้อที่ผิด: %s", [round(p, 3) for p in related])
    scores = links.latest_scores(conn, student["id"])
    cards = [(s, links.card(s, scores), p) for s, p in zip(sides, related) if p >= config.MISSED_THRESHOLD]
    if not cards:
        return None
    # ที่น้องถนัดอีกฝั่งมาก่อน แล้วให้ AI ยืนยันว่ายกตัวอย่างช่วยข้อที่ผิดได้จริง
    side, card, _ = max(cards, key=lambda c: (bool(c[1]["strength"]), c[2]))
    told = links.worthwhile(conn, side, f"ข้อที่น้องตอบผิด:\n{missed}")
    return card | told if told else None


def _finish(conn, student: dict, quiz: dict, answers: dict) -> None:
    questions = quiz["questions"]
    result = evaluate(questions, answers)
    missed = [f"- หน้า {q['page']} หัวข้อ {q['topic']} ({q['skill']}): {q['question']}\n  คำอธิบาย: {q['explanation']}"
              for i, q in enumerate(questions) if answers[str(i)] != q["answer_index"]]
    facts = (f"บท: {quiz['chapter_title']}\nคะแนน: {result['score']}/{result['total']}\n"
             f"หัวข้อที่ตอบถูกหมด: {', '.join(result['strong']) or '-'}\n"
             f"หัวข้อที่ยังผิด: {', '.join(result['weak']) or '-'}\n"
             f"แยกตามแนวข้อ: {result['skills']}\n\nข้อที่ผิด:\n" + ("\n".join(missed) or "-"))
    try:
        summary = llm.ask_json(prompts.QUIZ_SUMMARY, facts, SUMMARY_SCHEMA, fast=True)["summary"]
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.warning("สรุปผลไม่ได้: %s", exc)
        summary = persona.QUIZ_SUMMARY_FALLBACK
    meta = result | {"source": "quiz_result", "course_id": quiz["course_id"], "chapter": quiz["chapter_title"],
                     "chapter_key": quiz["chapter_key"]}
    bridge = _bridge(conn, student, quiz, answers) if result["weak"] else None
    if bridge:
        meta["bridge"] = bridge
    conn.execute(
        "INSERT INTO messages (student_id, role, content, course_id, meta, conversation_id) "
        "VALUES (%s,'assistant',%s,%s,%s,%s)",
        (student["id"], summary, quiz["course_id"], Jsonb(meta), quiz["conversation_id"] or chats.current(conn, student["id"])))
