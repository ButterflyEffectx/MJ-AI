"""ห้องผู้ช่วยสอนของอาจารย์: ออกข้อสอบ ตรวจร่างข้อสอบ เตรียมสอน และภาพรวมห้องเรียน

ความลับของข้อสอบ: ผลลัพธ์อยู่ในบทสนทนาของอาจารย์ และไฟล์ที่แนบอยู่ในตาราง ta_files
ไม่เข้า chunks หรือคลังถาม-ตอบ การค้นฝั่งนักศึกษาจึงมองไม่เห็น
"""
import logging
import random
import re
from concurrent.futures import ThreadPoolExecutor

from .. import config, persona, prompts
from . import chats, library, llm, privacy, quiz, slides
from .embed import EmbedUnavailable, embed
from .outline import EXAMS

log = logging.getLogger("mj.ta")

BATCH = 10
MAX_QUESTIONS = 60
CHAPTER_CHARS = 14_000

ROUTE_SCHEMA = llm.obj({
    "intent": {"type": "string", "enum": ["exam", "review", "slides", "lesson", "overview", "chat"]},
    "document_id": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
    "attached": {"type": "boolean"},
    "course_id": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
    "chapter_keys": {"type": "array", "items": {"type": "string"}},
    "count": {"type": "integer"},
    "exam": {"type": "string", "enum": ["midterm", "final", "none"]},
    "multiple_choice": {"type": "boolean"},
})
ANSWER_SCHEMA = llm.obj({"answer": {"type": "string"}, "citations": {"type": "array", "items": llm.obj(
    {"doc_id": {"type": "integer"}, "page": {"type": "integer"}})}})
REVIEW_SCHEMA = llm.obj({
    "summary": {"type": "string"},
    "issues": {"type": "array", "items": llm.obj({
        "question": {"type": "string"}, "severity": {"type": "string", "enum": ["ต้องแก้", "ควรแก้", "ข้อเสนอ"]},
        "problem": {"type": "string"}, "suggestion": {"type": "string"}})},
    "coverage": {"type": "string"},
})
THEMES_SCHEMA = llm.obj({"themes": {"type": "array", "items": llm.obj({
    "theme": {"type": "string"}, "questions": {"type": "array", "items": {"type": "integer"}}})},
    "advice": {"type": "string"}})


def _history(conn, conversation_id: int) -> str:
    rows = conn.execute("SELECT role, content FROM messages WHERE conversation_id = %s ORDER BY id DESC LIMIT 6",
                        (conversation_id,)).fetchall()
    out, long_one = [], True
    for r in rows:  # คำตอบล่าสุดเก็บยาว ให้สั่งแก้ต่อได้ เช่น "ข้อ 3 ยากขึ้นอีก"
        limit = 9000 if long_one and r["role"] == "assistant" else 600
        long_one = long_one and r["role"] != "assistant"
        out.append(f"{'อาจารย์' if r['role'] == 'user' else 'ผู้ช่วย'}: {r['content'][:limit]}")
    return "\n".join(reversed(out)) or "-"


def _attached(conn, conversation_id: int) -> str:
    rows = conn.execute("SELECT name, content FROM ta_files WHERE conversation_id = %s ORDER BY id DESC LIMIT 2",
                        (conversation_id,)).fetchall()
    return "\n\n".join(f"=== ไฟล์แนบ {r['name']} ===\n{r['content'][:30_000]}" for r in reversed(rows))


def _material(conn, chapters: list[dict]) -> str:
    return "\n\n".join(
        f"### เอกสาร doc_id={c['doc_id']} {quiz.chapter_label(c)}\n{quiz._chapter_text(conn, c)[:CHAPTER_CHARS]}"
        for c in chapters)[:90_000]


def _citations(conn, course_id: int, cited: list[dict]) -> list[dict]:
    titles = {d["id"]: d["title"] for d in conn.execute("SELECT id, title FROM documents WHERE course_id = %s",
                                                        (course_id,))}
    keys = dict.fromkeys((c["doc_id"], c["page"]) for c in cited)
    return [{"doc_id": d, "page": p, "title": titles[d]} for d, p in keys if d in titles][:8]


def _ask(question: str, course: dict, chapters_text: str, history: str, attached: str, task: str) -> dict:
    return llm.ask_json(
        prompts.TA_CHAT,
        f"วิชา: {course['name']}\nงาน: {task}\n\nบทสนทนาก่อนหน้า:\n{history}\n\n"
        f"<เอกสารของวิชา>\n{chapters_text or '- ยังไม่มีเอกสาร'}\n</เอกสารของวิชา>\n\n"
        f"<ไฟล์แนบส่วนตัว>\n{attached or '-'}\n</ไฟล์แนบส่วนตัว>\n\nคำขอของอาจารย์: {question}",
        ANSWER_SCHEMA, max_tokens=14_000)


# ---------- ออกข้อสอบ ----------
def _batch(course: dict, text: str, count: int, focus: str, request: str) -> list[dict]:
    raw = llm.ask_json(
        prompts.TA_EXAM,
        f"วิชา: {course['name']}\nจำนวนข้อ: {count}\nแนวที่เน้นในชุดนี้: {focus}\nคำขอของอาจารย์: {request}\n\n"
        f"<เนื้อหา>\n{text}\n</เนื้อหา>", quiz.QUIZ_SCHEMA, max_tokens=14_000)["questions"]
    usable = [q for q in raw if len(q["choices"]) == 4 and len(set(q["choices"])) == 4 and 0 <= q["answer_index"] < 4]
    try:
        return quiz._verified(usable, text) if usable else []
    except quiz.QuizError:
        return []


def make_exam(conn, course: dict, chapters: list[dict], count: int, request: str) -> tuple[str, dict]:
    count = max(1, min(count or 10, MAX_QUESTIONS))
    groups = max(1, -(-count // BATCH))
    texts = {c["key"]: quiz._chapter_text(conn, c)[:CHAPTER_CHARS] for c in chapters}  # อ่านฐานข้อมูลก่อนแตกงาน
    focuses = ["ความเข้าใจและการประยุกต์", "ความจำและความเข้าใจ", "การประยุกต์และการคำนวณ", "เปรียบเทียบและวิเคราะห์"]
    jobs = []
    for i in range(groups):  # แบ่งบทให้แต่ละชุด ข้อจะได้กระจายและไม่ซ้ำ
        part = chapters[i % len(chapters)::groups] if len(chapters) >= groups else [chapters[i % len(chapters)]]
        text = "\n\n".join(f"### doc_id={c['doc_id']} {quiz.chapter_label(c)}\n{texts[c['key']]}" for c in part)[:40_000]
        wanted = min(BATCH, count - i * BATCH) + 4  # เผื่อข้อที่ตรวจเฉลยไม่ผ่าน
        jobs.append((text, wanted, focuses[i % len(focuses)], part))
    with ThreadPoolExecutor(max_workers=3) as pool:
        done = list(pool.map(lambda j: (_batch(course, j[0], j[1], j[2], request), j[3]), jobs))
    questions, seen = [], set()
    titles = {c["doc_id"]: c["doc_title"] for c in chapters}
    for batch, part in done:
        for q in batch:
            key = q["question"].strip()
            chapter = next((c for c in part if c["page_start"] <= q["page"] <= c["page_end"]), part[0])
            if key in seen:
                continue
            seen.add(key)
            correct = q["choices"][q["answer_index"]]
            random.shuffle(q["choices"])
            questions.append(q | {"answer_index": q["choices"].index(correct), "doc_id": chapter["doc_id"],
                                  "doc_title": titles[chapter["doc_id"]], "chapter": quiz.chapter_label(chapter)})
    questions = questions[:count]
    if not questions:
        return persona.TA_EXAM_FAILED, {"source": "ta_note"}
    letters = "กขคง"
    body = "\n\n".join(
        f"**{i}. {q['question']}**\n" + "\n".join(f"- {letters[n]}. {c}" for n, c in enumerate(q["choices"]))
        for i, q in enumerate(questions, start=1))
    key = "\n".join(f"- ข้อ {i}: {letters[q['answer_index']]} — {q['explanation']} ({q['chapter']} หน้า {q['page']})"
                    for i, q in enumerate(questions, start=1))
    head = persona.TA_EXAM_DONE.format(count=len(questions), course=course["name"],
                                       chapters=", ".join(quiz.chapter_label(c) for c in chapters))
    if len(questions) < count:
        head += " " + persona.TA_EXAM_SHORT.format(wanted=count)
    text = f"{head}\n\n{body}\n\n---\n\n### เฉลย\n{key}"
    return text, {"source": "ta_exam", "course_id": course["id"], "course_name": course["name"], "questions": questions,
                  "citations": _citations(conn, course["id"],
                                          [{"doc_id": q["doc_id"], "page": q["page"]} for q in questions])}


# ---------- ตรวจร่างข้อสอบ ----------
def review(conn, course: dict, chapters: list[dict], request: str, attached: str, history: str) -> tuple[str, dict]:
    result = llm.ask_json(
        prompts.TA_REVIEW,
        f"วิชา: {course['name']}\nคำขอของอาจารย์: {request}\n\nบทสนทนาก่อนหน้า:\n{history[:3000]}\n\n"
        f"<ร่างข้อสอบ>\n{attached or request}\n</ร่างข้อสอบ>\n\n<เอกสารของวิชา>\n{_material(conn, chapters) or '-'}\n</เอกสารของวิชา>",
        REVIEW_SCHEMA, max_tokens=14_000)
    order = {"ต้องแก้": 0, "ควรแก้": 1, "ข้อเสนอ": 2}
    issues = sorted(result["issues"], key=lambda x: order[x["severity"]])
    lines = [result["summary"]]
    if issues:
        lines.append(f"### จุดที่พบ ({len(issues)})")
        lines += [f"**{x['severity']} · {x['question']}**\n- ปัญหา: {x['problem']}\n- เสนอแก้: {x['suggestion']}" for x in issues]
    else:
        lines.append("ผมไม่พบจุดที่ต้องแก้ครับ")
    lines.append(f"### ความครอบคลุมเนื้อหา\n{result['coverage']}")
    return "\n\n".join(lines), {"source": "ta_review", "course_id": course["id"]}


# ---------- ภาพรวมห้องเรียน ----------
def class_stats(conn, course_id: int) -> dict:
    """ตัวเลขรวมของห้อง คำนวณด้วยโค้ด ไม่มีชื่อหรือรหัสนักศึกษา และซ่อนกลุ่มที่คนน้อยเกินไป"""
    minimum = config.OVERVIEW_MIN_STUDENTS
    counts = {r["source"]: r["n"] for r in conn.execute(
        "SELECT m.meta->>'source' AS source, count(*) AS n FROM messages m JOIN users u ON u.id = m.student_id "
        "WHERE u.role = 'student' AND m.role = 'assistant' AND m.course_id = %s GROUP BY 1", (course_id,))}
    tickets = conn.execute(
        "SELECT e.question, e.status, count(a.student_id) AS askers FROM escalations e "
        "JOIN escalation_askers a ON a.escalation_id = e.id WHERE e.course_id = %s "
        "GROUP BY e.id ORDER BY (e.status = 'pending') DESC, count(a.student_id) DESC, e.id DESC LIMIT 8",
        (course_id,)).fetchall()
    known = conn.execute("SELECT question, times_used FROM knowledge_qa WHERE course_id = %s AND times_used > 0 "
                         "ORDER BY times_used DESC LIMIT 5", (course_id,)).fetchall()
    attempts: dict[str, dict] = {}
    for q in conn.execute("SELECT student_id, chapter_title, questions, answers FROM quizzes WHERE course_id = %s "
                          "ORDER BY id", (course_id,)):
        if len(q["answers"]) == len(q["questions"]):  # เอาครั้งล่าสุดของแต่ละคน
            attempts.setdefault(q["chapter_title"], {})[q["student_id"]] = quiz.evaluate(q["questions"], q["answers"])
    chapters, hidden = [], 0
    for title, by_student in attempts.items():
        if len(by_student) < minimum:
            hidden += 1
            continue
        weak: dict[str, int] = {}
        for result in by_student.values():
            for topic in result["weak"]:
                weak[topic] = weak.get(topic, 0) + 1
        chapters.append({
            "chapter": title, "students": len(by_student),
            "average": round(100 * sum(r["score"] / r["total"] for r in by_student.values()) / len(by_student)),
            "weak": [t for t, n in sorted(weak.items(), key=lambda x: -x[1]) if n >= minimum][:4]})
    return {"enrolled": conn.execute("SELECT count(*) AS n FROM enrollments WHERE course_id = %s",
                                     (course_id,)).fetchone()["n"],
            "documents": conn.execute("SELECT count(*) AS n FROM documents WHERE course_id = %s AND status = 'ready'",
                                      (course_id,)).fetchone()["n"],
            "counts": counts, "tickets": tickets, "known": known,
            "chapters": sorted(chapters, key=lambda c: c["average"]), "hidden_chapters": hidden, "minimum": minimum}


def _themes(conn, course_id: int) -> tuple[list[dict], str]:
    """หัวข้อที่นักศึกษาถามในแชต เก็บเฉพาะที่มีคนถามอย่างน้อย N คน (นับด้วยโค้ด)"""
    rows = conn.execute(
        "SELECT q.student_id, q.content, u.name FROM messages a "
        "JOIN LATERAL (SELECT * FROM messages WHERE conversation_id = a.conversation_id AND role = 'user' "
        "AND id < a.id ORDER BY id DESC LIMIT 1) q ON true JOIN users u ON u.id = a.student_id "
        "WHERE u.role = 'student' AND a.role = 'assistant' AND a.course_id = %s "
        "AND a.meta->>'source' IN ('rag','general','kb','escalated') ORDER BY a.id DESC LIMIT 80", (course_id,)).fetchall()
    if len({r["student_id"] for r in rows}) < config.OVERVIEW_MIN_STUDENTS:
        return [], ""
    listing = "\n".join(f"{i}. {privacy.redact(r['content'], r['name'])[:300]}" for i, r in enumerate(rows, start=1))
    result = llm.ask_json(prompts.TA_THEMES, listing, THEMES_SCHEMA, max_tokens=6000)
    themes = []
    for theme in result["themes"]:
        students = {rows[n - 1]["student_id"] for n in theme["questions"] if 0 < n <= len(rows)}
        if len(students) >= config.OVERVIEW_MIN_STUDENTS:
            themes.append({"theme": theme["theme"], "students": len(students), "times": len(theme["questions"])})
    return sorted(themes, key=lambda t: (-t["students"], -t["times"]))[:6], result["advice"] if themes else ""


def overview(conn, course: dict) -> tuple[str, dict]:
    stats = class_stats(conn, course["id"])
    try:
        themes, advice = _themes(conn, course["id"])
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.warning("สรุปหัวข้อไม่ได้: %s", exc)
        themes, advice = [], ""
    counts = stats["counts"]
    asked = sum(counts.get(k, 0) for k in ("rag", "general", "kb", "escalated"))
    lines = [persona.TA_OVERVIEW.format(course=course["name"], enrolled=stats["enrolled"], documents=stats["documents"])]
    lines.append(f"### การถามในแชต\nคำถามทั้งหมด {asked} ครั้ง · ตอบจากเอกสารหรือความรู้ทั่วไป "
                 f"{counts.get('rag', 0) + counts.get('general', 0)} · จากคลัง {counts.get('kb', 0)} · ส่งถึงอาจารย์ {counts.get('escalated', 0)}")
    if stats["tickets"]:
        lines.append("### เรื่องที่ส่งถึงอาจารย์\n" + "\n".join(
            f"- {'**รอตอบ**' if t['status'] == 'pending' else 'ตอบแล้ว'} · {t['question']} ({t['askers']} คน)" for t in stats["tickets"]))
    if themes:
        lines.append("### เรื่องที่ถูกถามบ่อยในแชต\n" + "\n".join(
            f"- {t['theme']} ({t['students']} คน {t['times']} ครั้ง)" for t in themes))
    if stats["chapters"]:
        lines.append("### ผลข้อฝึก (ครั้งล่าสุดของแต่ละคน เรียงจากบทที่ได้น้อยสุด)\n" + "\n".join(
            f"- {c['chapter']}: เฉลี่ย {c['average']}% จาก {c['students']} คน" + (f" · ผิดร่วมกัน: {', '.join(c['weak'])}" if c["weak"] else "")
            for c in stats["chapters"]))
    if stats["known"]:
        lines.append("### คำตอบในคลังที่ถูกใช้บ่อย\n" + "\n".join(f"- {k['question']} ({k['times_used']} ครั้ง)" for k in stats["known"]))
    if advice:
        lines.append(f"### ข้อเสนอสำหรับคาบหน้า\n{advice}")
    if not (stats["tickets"] or themes or stats["chapters"] or stats["known"]):
        lines.append("ยังไม่มีข้อมูลการใช้งานมากพอจะสรุปครับ")
    lines.append(persona.TA_PRIVACY.format(minimum=stats["minimum"]))
    return "\n\n".join(lines), {"source": "ta_overview", "course_id": course["id"]}


# ---------- รีวิวสไลด์ ----------
def names_deck(question: str, title: str) -> bool:
    """คำขอระบุไฟล์นั้นจริงไหม (เลขบท สัปดาห์ หรือคำในชื่อไฟล์) กันโมเดลเดาไฟล์เอง"""
    text = question.lower()
    words = [w for w in re.split(r"[^0-9a-zก-๙]+", title.lower()) if len(w) >= 3]
    return any(w in text for w in words) or bool(re.search(r"(บท|chapter|lec\w*|week|สัปดาห์)\s*(ที่)?\s*[0-9๐-๙]", text))


def review_deck(conn, course: dict, request: str, conversation_id: int, document_id: int | None,
                attached: bool) -> tuple[str, dict]:
    """เลือกไฟล์: ที่ระบุมา → ไฟล์แนบล่าสุด → ถ้าวิชามีไฟล์เดียวใช้ไฟล์นั้น → ถามอาจารย์"""
    docs = conn.execute("SELECT id, title FROM documents WHERE course_id = %s AND status = 'ready' ORDER BY id",
                        (course["id"],)).fetchall()
    chosen = next((d for d in docs if d["id"] == document_id), None)
    upload = conn.execute("SELECT name, data FROM ta_files WHERE conversation_id = %s AND data IS NOT NULL "
                          "ORDER BY id DESC LIMIT 1", (conversation_id,)).fetchone()
    if upload and (attached or not chosen):
        data, title, chosen = bytes(upload["data"]), upload["name"], None
    else:
        chosen = chosen or (docs[0] if len(docs) == 1 else None)
        if not chosen:
            if not docs:
                return persona.TA_NO_DECK, {"source": "ta_note"}
            return persona.TA_PICK_DECK, {"source": "ta_pick", "course_id": course["id"],
                                          "options": [{"document_id": d["id"], "title": d["title"]} for d in docs]}
        data, title = library.content(conn, chosen["id"]), chosen["title"]
        if data is None:
            return persona.TA_DECK_OLD.format(title=title), {"source": "ta_note"}
    document = chosen["id"] if chosen else None
    context = slides.course_context(conn, course["id"], document, class_stats(conn, course["id"]))
    try:  # เรื่องที่ถูกถามบ่อยในแชต (ภาพรวม ตามเกณฑ์จำนวนคนขั้นต่ำ)
        themes = _themes(conn, course["id"])[0]
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.warning("สรุปหัวข้อไม่ได้ รีวิวโดยไม่ใช้: %s", exc)
        themes = []
    if themes:
        context += "\nเรื่องที่นักศึกษาถามบ่อยในแชต: " + "; ".join(f"{t['theme']} ({t['students']} คน)" for t in themes)
    try:
        result = slides.review(data, title, request, context)
    except ValueError as exc:
        return str(exc), {"source": "ta_note"}
    issues = result["issues"]
    text = persona.TA_REVIEWED.format(title=title, pages=result["pages"], count=len(issues),
                                      must=sum(x["severity"] == "ต้องแก้" for x in issues))
    if result["kind"] == "pptx":
        text += "\n\n" + persona.TA_REVIEWED_PPTX
    if result["failed_pages"]:
        text += f"\n\nหน้าที่ยังรีวิวไม่สำเร็จ: {', '.join(map(str, result['failed_pages']))} สั่งรีวิวใหม่อีกครั้งได้ครับ"
    if result["summary"]:
        text += "\n\n" + result["summary"]
    return text, {"source": "ta_slides", "course_id": course["id"], "document_id": document, "title": title,
                  "pages": result["pages"], "issues": issues}


# ---------- รับคำขอ ----------
def chat(conn, teacher: dict, courses: list[dict], question: str, course_id: int | None, conversation_id: int,
         document_id: int | None = None) -> dict:
    selected = next((c for c in courses if c["id"] == course_id), courses[0])
    history = _history(conn, conversation_id)
    conn.execute("UPDATE conversations SET title = %s WHERE id = %s AND NOT EXISTS "
                 "(SELECT 1 FROM messages WHERE conversation_id = %s AND role = 'user')",
                 (chats.title_of(question), conversation_id, conversation_id))

    def save(role, content, course=None, meta=None):
        from .pipeline import _save
        return _save(conn, teacher["id"], role, content, course, meta, conversation_id)

    save("user", question)
    try:
        catalog = []
        for c in courses:
            for chapter in quiz.chapters_of(conn, c["id"])[0]:
                catalog.append(f"- course_id={c['id']} key={chapter['key']} {quiz.chapter_label(chapter)}")
        attached = _attached(conn, conversation_id)
        if document_id:  # กดเลือกไฟล์มาแล้ว ไม่ต้องให้โมเดลเดา
            row = conn.execute("SELECT course_id FROM documents WHERE id = %s AND course_id = ANY(%s)",
                               (document_id, [c["id"] for c in courses])).fetchone()
            if row:
                course = next(c for c in courses if c["id"] == row["course_id"])
                text, meta = review_deck(conn, course, question, conversation_id, document_id, False)
                return _reply(save, course, text, meta)
        decks = conn.execute("SELECT id, course_id, title FROM documents WHERE course_id = ANY(%s) AND status = 'ready' "
                             "ORDER BY id", ([c["id"] for c in courses],)).fetchall()
        route = llm.ask_json(
            prompts.TA_ROUTER,
            "รายวิชาของอาจารย์:\n" + "\n".join(f"- id={c['id']} {c['code']} {c['name']}" for c in courses)
            + f"\n\nบทเรียน:\n{chr(10).join(catalog) or '-'}\n\nไฟล์ในรายวิชา:\n"
            + ("\n".join(f"- document_id={d['id']} course_id={d['course_id']} {d['title']}" for d in decks) or "-")
            + f"\n\nวิชาที่เลือกบนหน้าจอ: id={selected['id']}\n"
            f"มีไฟล์แนบ: {'มี' if attached else 'ไม่มี'}\nบทสนทนาก่อนหน้า:\n{history[-1500:]}\n\nคำขอใหม่: {question}",
            ROUTE_SCHEMA, fast=True)
        log.info("ta route: %s", route)
        course = next((c for c in courses if c["id"] == route["course_id"]), selected)
        chapters, exams = quiz.chapters_of(conn, course["id"])
        picked = [c for c in chapters if c["key"] in route["chapter_keys"]]
        if not picked and route["exam"] in EXAMS:
            keys = {k for e in exams if e["exam"] == route["exam"] for k in e["keys"]}
            picked = [c for c in chapters if c["key"] in keys]
            if not picked:  # เอกสารไม่บอกขอบเขต ถามก่อน ไม่เดา
                text, meta = persona.TA_NO_SCOPE.format(exam=EXAMS[route["exam"]], course=course["name"]), {"source": "ta_note"}
                return _reply(save, course, text, meta)
        picked = picked or chapters
        intent = route["intent"]
        if intent == "slides":
            wanted = next((d["id"] for d in decks if d["id"] == route["document_id"] and d["course_id"] == course["id"]
                           and names_deck(question, d["title"])), None)
            text, meta = review_deck(conn, course, question, conversation_id, wanted, route["attached"])
        elif intent == "overview":
            text, meta = overview(conn, course)
        elif intent in ("exam", "review") and not chapters and not attached:
            text, meta = persona.TA_NO_MATERIAL.format(course=course["name"]), {"source": "ta_note"}
        elif intent == "exam" and route["multiple_choice"] and chapters:
            text, meta = make_exam(conn, course, picked, route["count"], question)
        elif intent == "review" and attached:
            text, meta = review(conn, course, picked, question, attached, history)
        elif intent == "review" and "?" not in question and len(question) < 200:
            text, meta = persona.TA_NEED_FILE, {"source": "ta_note"}
        else:
            material = _material(conn, picked) if intent != "chat" or not chapters else ""
            if intent == "chat" and chapters:  # คำถามทั่วไป ค้นเฉพาะส่วนที่เกี่ยว
                from .pipeline import _format, _retrieve
                from ..db import vec
                material = _format(_retrieve(conn, [course["id"]], vec(embed([question], "query")[0]), 8))
            task = {"exam": "ออกโจทย์หรือข้อสอบแบบอัตนัยหรือปฏิบัติ พร้อมแนวคำตอบและเกณฑ์สั้นๆ",
                    "lesson": "ช่วยเตรียมการสอน", "review": "ให้ความเห็นต่อโจทย์", "chat": "ตอบคำถามของอาจารย์"}[intent]
            result = _ask(question, course, material, history, attached, task)
            text = result["answer"]
            meta = {"source": "ta_answer", "course_id": course["id"],
                    "citations": _citations(conn, course["id"], result["citations"])}
    except (llm.LLMUnavailable, llm.LLMBadOutput, EmbedUnavailable) as exc:
        log.error("ผู้ช่วยสอนล้มเหลว: %s", exc)
        course, text, meta = selected, persona.TA_UNAVAILABLE, {"source": "error"}
    return _reply(save, course, text, meta)


def _reply(save, course: dict, text: str, meta: dict) -> dict:
    return {"message_id": save("assistant", text, course["id"], meta), "answer": text, "meta": meta}
