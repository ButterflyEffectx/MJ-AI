"""pipeline 5 ขั้นของ MJ: จัดเส้นทาง → คลังถาม-ตอบ → ค้นเอกสาร → ตอบ → ส่งต่อ/เรียนรู้"""
import logging
import re

from psycopg.types.json import Jsonb

from .. import config, persona, prompts
from ..db import vec
from . import chats, decide, links, llm, plain_math, privacy, quiz
from .embed import EmbedUnavailable, embed

log = logging.getLogger("mj.pipeline")

GENERAL_LABEL = "> ℹ️ ความรู้ทั่วไป ไม่ใช่เอกสารของอาจารย์"


def _nullable(kind: str) -> dict:
    return {"anyOf": [{"type": kind}, {"type": "null"}]}


ROUTER_SCHEMA = llm.obj({
    "course_id": _nullable("integer"),
    "intent": {"type": "string", "enum": ["smalltalk", "tutor", "course_admin", "general", "quiz"]},
    "search_query": {"type": "string"},
    "out_of_scope": {"type": "boolean"},
    "exam": {"type": "string", "enum": ["midterm", "final", "none"]},
    "topic": {"type": "string"},
    "chapters": {"type": "array", "items": {"type": "integer"}},
    "names_course": {"type": "boolean"},
})
ANSWER_SCHEMA = llm.obj({
    "answerable": {"type": "boolean"},
    "answer": {"type": "string"},
    "citations": {"type": "array", "items": llm.obj(
        {"doc_id": {"type": "integer"}, "page": {"type": "integer"}})},
    "cross_links": {"type": "array", "items": llm.obj(
        {"course_id": {"type": "integer"}, "reason": {"type": "string"}})},
    "used_description": {"type": "boolean"},
    "general_only": {"type": "boolean"},
    "escalation_note": {"type": "string"},
})
PER_COURSE_SCHEMA = llm.obj({"courses": {"type": "array", "items": llm.obj({
    "course_id": {"type": "integer"}, "found": {"type": "boolean"}, "answer": {"type": "string"},
    "citations": ANSWER_SCHEMA["properties"]["citations"]})}})
BRIEF_SCHEMA = llm.obj({"answer": {"type": "string"}})
SAME_SCHEMA = llm.obj({"match_id": _nullable("integer")})
GENERALIZE_SCHEMA = llm.obj({"question": {"type": "string"}, "answer": {"type": "string"}})


def enrolled_courses(conn, student_id: int) -> list[dict]:
    return conn.execute(
        "SELECT c.id, c.code, c.name, c.description, c.teacher_id, u.name AS teacher_name FROM courses c "
        "JOIN enrollments e ON e.course_id = c.id LEFT JOIN users u ON u.id = c.teacher_id "
        "WHERE e.student_id = %s ORDER BY c.code",
        (student_id,),
    ).fetchall()


def _save(conn, student_id, role, content, course_id=None, meta=None, conversation_id=None) -> int:
    return conn.execute(
        "INSERT INTO messages (student_id, role, content, course_id, meta, conversation_id) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (student_id, role, content, course_id, Jsonb(meta) if meta else None, conversation_id),
    ).fetchone()["id"]


def _route(conn, student_id, question, courses, name="", conversation_id=None) -> dict:
    # ประวัติเฉพาะบทสนทนานี้ แชตใหม่จึงไม่ถูกเรื่องเก่าพาไป
    recent = conn.execute(
        "SELECT role, content FROM messages WHERE student_id = %s AND conversation_id = %s ORDER BY id DESC LIMIT 4",
        (student_id, conversation_id),
    ).fetchall()
    listing = "\n".join(
        f"- id={c['id']} {c['code']} {c['name']}: {(c['description'] or '')[:300]}"
        for c in courses
    )
    history = "\n".join(
        f"{m['role']}: {privacy.redact(m['content'], name)[:300]}" for m in reversed(recent)) or "-"
    return llm.ask_json(
        prompts.ROUTER,
        f"รายวิชาที่ลงทะเบียน:\n{listing}\n\n"
        + f"บทสนทนาล่าสุด:\n{history}\n\nคำถามใหม่: {question}",
        ROUTER_SCHEMA,
        fast=True,
    )


def _find_same(conn, table: str, course_id, query: str, qvec: str, extra: str = "") -> dict | None:
    """หาแถวที่ถามเรื่องเดียวกัน: คัดด้วยคะแนนความคล้ายก่อน แล้วให้ LLM ยืนยัน"""
    rows = conn.execute(
        f"SELECT *, 1 - (embedding <=> %s::vector) AS score FROM {table} "
        f"WHERE course_id IS NOT DISTINCT FROM %s {extra} "
        "ORDER BY embedding <=> %s::vector LIMIT 3",
        (qvec, course_id, qvec),
    ).fetchall()
    log.info("%s scores: %s", table, [(r["id"], round(r["score"], 3)) for r in rows])
    rows = [r for r in rows if r["score"] >= config.KB_CANDIDATE_THRESHOLD]
    if not rows:
        return None
    match_id = same_question(query, [(r["id"], r["question"]) for r in rows])
    log.info("%s same-question check: match_id=%s", table, match_id)
    return next((r for r in rows if r["id"] == match_id), None)


def same_question(query: str, candidates: list[tuple[int, str]], judge: str | None = None) -> int | None:
    """คืน id ของคำถามเดิมที่เป็นเรื่องเดียวกัน หรือ None"""
    judge = judge or config.SAME_QUESTION_JUDGE
    if judge == "decision":
        try:
            scores = decide.same_probabilities(query, [text for _, text in candidates])
            log.info("decision: %s", [(i, round(p, 3)) for (i, _), p in zip(candidates, scores)])
            best = max(range(len(scores)), key=scores.__getitem__)
            return candidates[best][0] if scores[best] >= config.DECISION_THRESHOLD else None
        except decide.DecisionUnavailable as exc:
            log.warning("decision ใช้ไม่ได้ ใช้ Flash แทน: %s", exc)
    listing = "\n".join(f"- id={i}: {text}" for i, text in candidates)
    return llm.ask_json(
        prompts.SAME_QUESTION,
        f"คำถามใหม่: {query}\n\nคำถามเดิม:\n{listing}",
        SAME_SCHEMA,
        fast=True,
    )["match_id"]


def _retrieve(conn, course_ids: list[int], qvec: str, limit: int) -> list[dict]:
    return conn.execute(
        "SELECT ch.document_id, ch.page, ch.content, ch.course_id, d.title, c.name AS course_name, "
        "1 - (ch.embedding <=> %s::vector) AS score FROM chunks ch "
        "JOIN documents d ON d.id = ch.document_id JOIN courses c ON c.id = ch.course_id "
        "WHERE ch.course_id = ANY(%s) AND d.status = 'ready' "
        "ORDER BY ch.embedding <=> %s::vector LIMIT %s",
        (qvec, course_ids, qvec, limit),
    ).fetchall()


def _format(chunks: list[dict]) -> str:
    return "\n\n".join(
        f"[{c['document_id']}:{c['page']}] (course_id={c['course_id']} วิชา{c['course_name']})\n{c['content']}"
        for c in chunks
    ) or "-"


def _escalate(conn, student, course, question, query, qvec, message_id) -> int:
    course_id = course["id"] if course else None
    same = _find_same(conn, "escalations", course_id, query, qvec, "AND status = 'pending'")
    if same:
        escalation_id = same["id"]
        log.info("escalate: รวมเข้าเรื่องเดิม id=%s", escalation_id)
    else:
        target = course["teacher_id"] if course else conn.execute(
            "SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1").fetchone()["id"]
        escalation_id = conn.execute(
            "INSERT INTO escalations (course_id, target_user_id, question, embedding) "
            "VALUES (%s,%s,%s,%s::vector) RETURNING id",
            (course_id, target, question, qvec),
        ).fetchone()["id"]
        log.info("escalate: สร้างเรื่องใหม่ id=%s ถึง user=%s", escalation_id, target)
    conn.execute(
        "INSERT INTO escalation_askers (escalation_id, student_id, message_id) "
        "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
        (escalation_id, student["id"], message_id),
    )
    return escalation_id


def is_teacher_matter(question: str) -> bool:
    """ด่านที่สองก่อนใช้ความรู้ทั่วไป ถ้าตรวจไม่ได้ให้ถือว่าใช่ (เข้มงวดไว้ก่อน)"""
    try:
        score = decide.teacher_matter_probability(question)
    except decide.DecisionUnavailable as exc:
        log.warning("guard ใช้ไม่ได้ ใช้โหมดเข้มงวด: %s", exc)
        return True
    log.info("guard teacher_matter=%.3f", score)
    return score >= config.TEACHER_MATTER_THRESHOLD


def _out_of_scope(question: str, names: str) -> tuple[str, dict]:
    text, meta = persona.OUT_OF_SCOPE.format(courses=names), {"source": "out_of_scope"}
    if is_teacher_matter(question):
        return text, meta
    try:
        brief = llm.ask_json(prompts.OUT_OF_SCOPE_BRIEF, question, BRIEF_SCHEMA)["answer"].strip()
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.warning("อธิบายนอกวิชาไม่ได้: %s", exc)
        return text, meta
    if not brief:
        return text, meta
    return f"{text}\n\n{GENERAL_LABEL}\n\n{brief}", meta | {"general_knowledge": True}


# คำถามข้อเท็จจริงเรื่องสอบ ต่างจากคำขอข้อฝึก ตัดสินด้วยโค้ดกันโมเดลจัดผิด (ฉากส่งอาจารย์และคลังพึ่งข้อนี้)
ASKS_FACT = re.compile(r"(ออก|สอบ|อ่าน)[^?]{0,25}(บทไหน|บทอะไร|ถึงบท|บทที่เท่าไ)|บทไหนบ้าง|วันไหน|กี่คะแนน|กี่โมง|ห้องไหน")
ASKS_PRACTICE = re.compile(r"ควิซ|ควิช(?!า)|quiz|โจทย์|แบบฝึก|ข้อฝึก|แนวข้อสอบ|ติว|ฝึกทำ|เตรียมสอบ", re.I)


SAYS_NUMBER = re.compile(r"[0-9๐-๙]|หนึ่ง|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า|สิบ|บทแรก|บทสุดท้าย")


def _bridge(conn, student, courses, course_id, query, chunks) -> tuple[dict | None, int | None]:
    """ตัดสินก่อนเขียนคำตอบว่าจะชวนเชื่อมวิชาอื่นไหม คืน (การ์ด, id วิชาที่พิจารณาแล้ว)

    ทักครั้งละเรื่อง เรื่องเดิมทักครั้งเดียว และถ้าตัดสินว่าไม่ควร คำตอบก็จะไม่เอาวิชานั้นมาเชื่อมเอง
    """
    seen = links.seen_links(conn, student["id"])
    sides = [s for s in links.for_courses(conn, [c["id"] for c in courses])
             if s["course_id"] == course_id and s["id"] not in seen
             and any(c["document_id"] == s["doc_id"] and s["pages"][0] <= c["page"] <= s["pages"][1] for c in chunks)]
    if not sides:
        return None, None
    try:
        scores = decide.nouls(f"คำถามของนักศึกษา: {query}",
                              [f"{prompts.BRIDGE_CHECK}\n\nแนวคิด: {s['concept']}\n{s['common']}" for s in sides])
    except decide.DecisionUnavailable as exc:
        log.warning("ตรวจจุดเชื่อมไม่ได้ ไม่ทัก: %s", exc)
        return None, None
    log.info("bridge: %s", [(s["id"], round(p, 3)) for s, p in zip(sides, scores)])
    best = max(range(len(sides)), key=scores.__getitem__)
    if scores[best] < config.BRIDGE_THRESHOLD:
        return None, None
    side = sides[best]
    told = links.worthwhile(conn, side, f"คำถามของน้อง: {query}")
    card = links.card(side, links.latest_scores(conn, student["id"])) | told if told else None
    return card, side["other_course_id"]


def courses_of_named_teacher(question: str, courses: list[dict]) -> list[dict]:
    """วิชาของอาจารย์ที่ถูกเอ่ยชื่อในคำถาม (พิมพ์ชื่อไม่ครบตัวท้ายก็ได้ เช่น สมพง)"""
    text = question.replace(" ", "")
    if not re.search(r"อาจารย์|จารย์|อ\.|ครู", text):
        return []
    found = []
    for course in courses:
        name = re.sub(r"\(.*?\)|^(อ\.|อาจารย์|ผศ\.|รศ\.|ศ\.|ดร\.)+", "", (course["teacher_name"] or "").strip()).split()
        if name and len(name[0]) >= 3 and name[0][:4] in text:
            found.append(course)
    return found


def _citations(chunks: list[dict], cited: list[dict]) -> list[dict]:
    """เก็บเฉพาะแหล่งอ้างอิงที่ส่งให้ AI จริง"""
    titles, excerpts = {}, {}
    for c in chunks:
        titles[(c["document_id"], c["page"])] = c["title"]
        excerpts.setdefault((c["document_id"], c["page"]), c["content"][:700])
    keys = dict.fromkeys((c["doc_id"], c["page"]) for c in cited)
    return [{"doc_id": d, "page": p, "title": titles[(d, p)], "excerpt": excerpts[(d, p)]}
            for d, p in keys if (d, p) in titles]


def _across(conn, student, courses, question, query, qvec, message_id) -> tuple[str, int | None, dict] | None:
    """อาจารย์คนเดียวสอนน้องมากกว่าหนึ่งวิชาและไม่ได้บอกวิชา: ตอบแยกรายวิชา วิชาที่ไม่มีข้อมูลส่งถามอาจารย์

    คืน None ถ้าไม่มีข้อมูลเลยสักวิชา
    """
    teacher = courses[0]["teacher_name"]
    chunks = [c for course in courses for c in _retrieve(conn, [course["id"]], qvec, 5)]
    blocks = "\n\n".join(
        f"<วิชา course_id={c['id']} ชื่อ={c['name']}>\nคำอธิบายรายวิชา: {c['description'] or '-'}\n"
        f"เอกสาร:\n{_format([x for x in chunks if x['course_id'] == c['id']])}\n</วิชา>" for c in courses)
    try:
        found = llm.ask_json(prompts.PER_COURSE, f"ผู้สอนของทุกวิชาด้านล่าง (จากระบบลงทะเบียน): {teacher}\n\n{blocks}\n\nคำถาม: {question}",
                             PER_COURSE_SCHEMA, max_tokens=8000)["courses"]
    except llm.LLMBadOutput as exc:
        log.warning("ตอบแยกรายวิชาไม่ได้: %s", exc)
        return None
    by_id = {item["course_id"]: item for item in found if item["found"] and item["answer"].strip()}
    known = [c for c in courses if c["id"] in by_id]
    if not known:
        return None
    parts = [f"**วิชา{c['name']}**\n\n{by_id[c['id']]['answer'].strip()}" for c in known]
    citations = _citations(chunks, [x for c in known for x in by_id[c["id"]]["citations"]])
    missing, tickets = [c for c in courses if c["id"] not in by_id], []
    for course in missing:
        text = f"{query} (วิชา{course['name']})"
        tickets.append(_escalate(conn, student, course, text, text, vec(embed([text], "query")[0]), message_id))
    meta = {"intent": "course_admin", "course_id": known[0]["id"], "source": "rag", "citations": citations,
            "cross_links": [], "used_description": False}
    if missing:
        parts.append(persona.MISSING_COURSES.format(courses=" และ ".join(f"วิชา{c['name']}" for c in missing)))
        meta |= {"escalation_id": tickets[0], "escalation_ids": tickets}
    return "\n\n".join(parts), known[0]["id"], meta


def _decide(conn, student, question, courses, message_id, course_hint=None,
            conversation_id=None) -> tuple[str, int | None, dict]:
    names = ", ".join(c["name"] for c in courses)
    selected = next((c for c in courses if c["id"] == course_hint), None)
    route = _route(conn, student["id"], question, courses, student["name"], conversation_id)
    # ไม่บันทึกข้อความของนักศึกษาลง log
    log.info("router: %s", {k: v for k, v in route.items() if k not in ("search_query", "topic")})
    course = next((c for c in courses if c["id"] == route["course_id"]), None)
    intent, query = route["intent"], route["search_query"] or question
    if intent == "quiz" and ASKS_FACT.search(question) and not ASKS_PRACTICE.search(question):
        intent = "course_admin"
    # เรื่องสอบ งาน และข้อฝึกที่ไม่ได้บอกวิชา ใช้วิชาที่เลือกบนหน้าจอ ไม่ให้ประวัติแชตพาไปวิชาอื่น
    # (คำถามเนื้อหาให้หัวข้อเป็นตัวบอกวิชา)
    if selected and intent in ("course_admin", "quiz") and not route["names_course"]:
        course = selected

    # "วิชาของอาจารย์ X" โดยไม่บอกชื่อวิชา: ใช้วิชาของอาจารย์คนนั้น ไม่ใช่วิชาที่เลือกบนจอ
    taught = courses_of_named_teacher(question, courses) if not route["names_course"] else []
    if len(taught) == 1:
        course = taught[0]
    elif len(taught) > 1 and intent == "course_admin":
        answered = _across(conn, student, taught, question, query, vec(embed([query], "query")[0]), message_id)
        if answered:
            return answered
    if intent == "smalltalk":
        return persona.SMALLTALK.format(name=student["name"]), None, {"source": "smalltalk"}
    if route["out_of_scope"]:
        text, meta = _out_of_scope(question, names)
        return text, None, meta
    if intent == "general":
        course = None
    elif (course := course or selected) is None:
        return persona.CLARIFY.format(courses=names), None, {
            "source": "clarify", "options": [{"course_id": c["id"], "name": c["name"]} for c in courses]}
    course_id = course["id"] if course else None
    if intent == "quiz" and course:
        # โมเดลบางครั้งเติมเลขบทเองจากเนื้อหาที่เล่า เชื่อเฉพาะเมื่อน้องบอกเลขจริง
        numbers = route["chapters"] if SAYS_NUMBER.search(question) else []
        text, meta = quiz.setup(conn, course, route["exam"], route["topic"].strip(), numbers, question)
        return text, course_id, meta
    if intent == "tutor" and is_teacher_matter(question):
        log.info("guard: เปลี่ยนเป็น course_admin")
        intent = "course_admin"
    qvec = vec(embed([query], "query")[0])
    meta = {"intent": intent, "course_id": course_id}

    # ขั้น 2: คลังถาม-ตอบ
    known = _find_same(conn, "knowledge_qa", course_id, query, qvec)
    if known:
        conn.execute("UPDATE knowledge_qa SET times_used = times_used + 1 WHERE id = %s", (known["id"],))
        wrapper = persona.FROM_TEACHER if course else persona.FROM_ADMIN
        return wrapper.format(answer=known["answer"]), course_id, meta | {"source": "kb", "knowledge_id": known["id"]}

    # ขั้น 3-4: ค้นเอกสารแล้วตอบ (คำถามทั่วไปข้ามไปส่งต่อแอดมิน)
    note, note_meta = "", {}
    if course:
        own = _retrieve(conn, [course_id], qvec, 6)
        others = _retrieve(conn, [c["id"] for c in courses if c["id"] != course_id], qvec, 3)
        log.info("rag own: %s", [(c["document_id"], c["page"], round(c["score"], 3)) for c in own])
        log.info("rag cross: %s", [(c["course_name"], c["page"], round(c["score"], 3)) for c in others])
        bridge, weighed = _bridge(conn, student, courses, course_id, query, own[:4]) if intent == "tutor" else (None, None)
        if weighed:  # ตัดสินแล้ว: ถ้าเชื่อมให้การ์ดเป็นคนเชื่อมที่เดียว ถ้าไม่เชื่อมก็ไม่ต้องเอามาพูด
            others = [c for c in others if c["course_id"] != weighed]
        materials = "\n".join(
            f"- {d['title']} (อัปโหลด {d['uploaded_at']:%Y-%m-%d})" for d in conn.execute(
                "SELECT title, uploaded_at FROM documents WHERE course_id = %s AND status = 'ready' ORDER BY id",
                (course_id,))) or "- ยังไม่มีเอกสาร"
        user_prompt = (
            f"สาขาของนักศึกษา: {student['major']}\n"
            f"วิชาที่ถาม: {course['name']}\nประเภทคำถาม: {intent}\n\n"
            f"<course_description>\n{course['description']}\n</course_description>\n\n"
            f"<course_materials>\n{materials}\n</course_materials>\n\n"
            f"<course_documents>\n{_format(own)}\n</course_documents>\n\n"
            f"<other_courses>\n{_format(others)}\n</other_courses>\n\n"
            f"คำถาม: {question}"
            + ("\n\n(ห้ามเปรียบเทียบหรือพูดถึงวิชาอื่นในคำตอบนี้)" if weighed else "")
        )
        try:
            result = llm.ask_json(prompts.ANSWER, user_prompt, ANSWER_SCHEMA, max_tokens=8000)
        except llm.LLMBadOutput as exc:
            log.warning("answer ใช้ไม่ได้ (%s) ส่งต่อแทน", exc)
            result = {"answerable": False}
        general_only = result.get("general_only", False)
        # เรื่องของอาจารย์ห้ามตอบด้วยความรู้ทั่วไป แม้โมเดลจะตอบมา
        if result["answerable"] and not (general_only and intent != "tutor"):
            if general_only:
                return f"{GENERAL_LABEL}\n\n{result['answer']}", course_id, meta | {
                    "source": "general", "citations": [], "cross_links": [], "used_description": False}
            citations = _citations(own + others, result["citations"])
            other_names = {c["id"]: c["name"] for c in courses if c["id"] != course_id}
            cross = [link | {"course_name": other_names[link["course_id"]]}
                     for link in result["cross_links"] if link["course_id"] in other_names]
            if bridge:
                meta = meta | {"bridge": bridge}
            if weighed:
                cross = [c for c in cross if c["course_id"] != weighed]
            return result["answer"], course_id, meta | {
                "source": "rag", "citations": citations, "cross_links": cross,
                "used_description": result["used_description"],
                "description": course["description"] if result["used_description"] else ""}

        if not result["answerable"]:
            note = result.get("escalation_note", "").strip()
            if note and result.get("used_description"):
                note_meta = {"used_description": True, "description": course["description"]}

    # ขั้น 5: ส่งต่อ
    if not course and not conn.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone():
        # ยังไม่มีบัญชีเจ้าหน้าที่รับเรื่องทั่วไป ห้ามบอกน้องว่าส่งแล้ว
        return persona.NO_STAFF, None, meta | {"source": "no_staff"}
    escalation_id = _escalate(conn, student, course, question, query, qvec, message_id)
    if note:
        text = f"{note}\n\n{persona.ESCALATED_SENT}"
    else:
        text = persona.ESCALATED_COURSE if course else persona.ESCALATED_ADMIN
    return text, course_id, meta | note_meta | {"source": "escalated", "escalation_id": escalation_id}


def chat(conn, student: dict, question: str, course_hint: int | None = None,
         conversation_id: int | None = None) -> dict:
    courses = enrolled_courses(conn, student["id"])
    conversation_id = conversation_id or chats.current(conn, student["id"])
    # ชื่อแท็บตั้งจากคำถามแรก
    conn.execute("UPDATE conversations SET title = %s WHERE id = %s AND NOT EXISTS "
                 "(SELECT 1 FROM messages WHERE conversation_id = %s)",
                 (chats.title_of(question), conversation_id, conversation_id))
    message_id = None
    try:
        # บันทึกคำถามหลัง router อ่านประวัติ เพื่อไม่ให้คำถามใหม่ซ้ำในประวัติ
        message_id = _save(conn, student["id"], "user", question, conversation_id=conversation_id)
        # แชตของเจ้าของเก็บข้อความเดิม ส่วนที่ส่งให้ AI และอาจารย์ตัดข้อมูลระบุตัวออกแล้ว
        safe = privacy.redact(question, student["name"])
        answer, course_id, meta = _decide(conn, student, safe, courses, message_id, course_hint, conversation_id)
        answer = plain_math.clean(answer)
    except (llm.LLMUnavailable, llm.LLMBadOutput, EmbedUnavailable) as exc:
        log.error("pipeline ล้มเหลว: %s", exc)
        answer, course_id, meta = persona.UNAVAILABLE, None, {"source": "error", "detail": str(exc)}
    saved = {k: v for k, v in meta.items() if k != "detail"}
    reply_id = _save(conn, student["id"], "assistant", answer, course_id, saved, conversation_id)
    log.info("route => %s", meta["source"])
    return {"message_id": reply_id, "answer": answer, "meta": meta, "conversation_id": conversation_id}


def pending_escalations(conn, user_id: int) -> list[dict]:
    return conn.execute(
        "SELECT e.id, e.question, c.name AS course_name, count(a.student_id) AS askers "
        "FROM escalations e LEFT JOIN courses c ON c.id = e.course_id "
        "JOIN escalation_askers a ON a.escalation_id = e.id "
        "WHERE e.status = 'pending' AND e.target_user_id = %s "
        "GROUP BY e.id, c.name ORDER BY e.id",
        (user_id,),
    ).fetchall()


def is_time_sensitive(question: str, answer: str) -> bool:
    try:
        score = decide.time_sensitive_probability(question, answer)
    except decide.DecisionUnavailable as exc:
        log.warning("ตรวจความล้าสมัยไม่ได้ เก็บเข้าคลังตามปกติ: %s", exc)
        return False
    log.info("time_sensitive=%.3f", score)
    return score >= config.TIME_SENSITIVE_THRESHOLD


def answer_escalation(conn, user_id: int, escalation_id: int, answer: str) -> dict:
    item = conn.execute(
        "SELECT * FROM escalations WHERE id = %s AND target_user_id = %s AND status = 'pending'",
        (escalation_id, user_id),
    ).fetchone()
    if not item:
        raise ValueError("ไม่พบคำถามนี้ในกล่องของคุณ หรือถูกตอบไปแล้ว")
    # เรียบเรียงเข้าคลังให้เสร็จก่อน แล้วบันทึกพร้อมการส่งคำตอบในธุรกรรมเดียว
    # คนที่ถามต่อทันทีหลังเห็นคำตอบจะได้จากคลังแน่นอน
    time_sensitive = is_time_sensitive(item["question"], answer)
    general = None
    try:
        if not time_sensitive:
            general = llm.ask_json(
                prompts.GENERALIZE,
                f"คำถามเดิม: {item['question']}\nคำตอบของอาจารย์: {privacy.redact(answer)}",
                GENERALIZE_SCHEMA,
                fast=True,
            )
            qvec = vec(embed([general["question"]], "query")[0])
    except (llm.LLMUnavailable, llm.LLMBadOutput, EmbedUnavailable) as exc:
        # คำตอบอาจารย์ต้องถึงนักศึกษาเสมอ แม้เก็บเข้าคลังไม่ได้
        log.error("เก็บเข้าคลังไม่ได้: %s", exc)
        general = None

    with conn.transaction():
        claimed = conn.execute(
            "UPDATE escalations SET status = 'answered', answer = %s, answered_at = now() "
            "WHERE id = %s AND status = 'pending' RETURNING id",
            (answer, escalation_id),
        ).fetchone()
        if not claimed:
            raise ValueError("คำถามนี้ถูกตอบไปแล้ว")
        askers = conn.execute(
            "SELECT a.student_id, m.conversation_id FROM escalation_askers a "
            "LEFT JOIN messages m ON m.id = a.message_id WHERE a.escalation_id = %s", (escalation_id,)
        ).fetchall()
        for asker in askers:
            _save(conn, asker["student_id"], "teacher", answer, item["course_id"],
                  {"source": "teacher_answer", "escalation_id": escalation_id},
                  asker["conversation_id"])  # กลับไปที่แท็บเดิมที่ถาม
        if general:
            conn.execute(
                "INSERT INTO knowledge_qa (course_id, question, answer, answered_by, embedding) "
                "VALUES (%s,%s,%s,%s,%s::vector)",
                (item["course_id"], general["question"], general["answer"], user_id, qvec),
            )
    return {"delivered_to": len(askers), "knowledge": general, "time_sensitive": time_sensitive}
