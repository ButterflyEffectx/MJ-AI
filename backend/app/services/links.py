"""แผนที่เชื่อมบทเรียนข้ามวิชา: จับคู่บทที่ใช้หลักการเดียวกันไว้ล่วงหน้าตอนรับเอกสาร

เชื่อมน้อยแต่แม่น: LLM เสนอคู่ → Decision 1 ตรวจซ้ำ → อาจารย์ซ่อนคู่ที่ผิดได้
"""
import logging

from .. import config, prompts
from . import decide, llm
from .quiz import chapter_label, chapters_of

log = logging.getLogger("mj.links")

SCHEMA = llm.obj({"links": {"type": "array", "items": llm.obj({
    "new_key": {"type": "string"},
    "new_page": {"type": "integer"},
    "other_key": {"type": "string"},
    "other_page": {"type": "integer"},
    "concept": {"type": "string"},
    "common": {"type": "string"},
    "difference": {"type": "string"},
})}})
MAX_CANDIDATES = 8
CHAPTER_CHARS = 6000


def _text(conn, chapter: dict) -> str:
    rows = conn.execute(
        "SELECT page, content FROM chunks WHERE document_id = %s AND page BETWEEN %s AND %s ORDER BY id",
        (chapter["doc_id"], chapter["page_start"], chapter["page_end"])).fetchall()
    return "\n".join(f"[หน้า {r['page']}] {r['content']}" for r in rows)[:CHAPTER_CHARS]


def _closest(conn, mine: list[dict], others: list[dict]) -> list[dict]:
    """คัดบทของวิชาอื่นที่เนื้อหาใกล้ที่สุด เมื่อมีมากเกินจะส่งให้ AI ทั้งหมด"""
    if len(others) <= MAX_CANDIDATES:
        return others
    sql = ("SELECT avg(embedding) AS v FROM chunks WHERE document_id = %s AND page BETWEEN %s AND %s")
    scored = {}
    for a in mine:
        vector = conn.execute(sql, (a["doc_id"], a["page_start"], a["page_end"])).fetchone()["v"]
        for b in others:
            distance = conn.execute(
                f"SELECT ({sql}) <=> %s::vector AS d", (b["doc_id"], b["page_start"], b["page_end"], vector)
            ).fetchone()["d"]
            scored[b["key"]] = min(scored.get(b["key"], 9.0), distance if distance is not None else 9.0)
    return sorted(others, key=lambda b: scored[b["key"]])[:MAX_CANDIDATES]


def _block(conn, chapter: dict) -> str:
    return (f"### key={chapter['key']} วิชา{chapter['course_name']} {chapter_label(chapter)} "
            f"(หน้า {chapter['page_start']}-{chapter['page_end']})\n{_text(conn, chapter)}")


def _checked(candidates: list[dict]) -> list[dict]:
    claims = [f"{prompts.LINK_CHECK}\n\nแนวคิด: {c['concept']}\nเหมือนกัน: {c['common']}\nต่างกัน: {c['difference']}"
              for c in candidates]
    evidence = "\n\n".join(f"คู่ที่ {i + 1}\n{c['evidence']}" for i, c in enumerate(candidates))
    try:
        scores = decide.nouls(evidence, [f"พิจารณาคู่ที่ {i + 1}\n{claim}" for i, claim in enumerate(claims)])
    except decide.DecisionUnavailable as exc:
        log.warning("ตรวจคู่บทไม่ได้ ไม่เก็บคู่ที่ยังไม่ตรวจ: %s", exc)
        return []
    log.info("ตรวจคู่บท: %s", [(c["concept"], round(s, 2)) for c, s in zip(candidates, scores)])
    return [c for c, s in zip(candidates, scores) if s >= config.LINK_THRESHOLD]


def build(conn, document_id: int, against: set[int] | None = None) -> int:
    """สร้างคู่เชื่อมของเอกสารนี้กับวิชาอื่น (against = เทียบเฉพาะเอกสารเหล่านี้) คืนจำนวนคู่ที่เก็บ"""
    courses = {c["id"]: c["name"] for c in conn.execute("SELECT id, name FROM courses")}
    mine, others = [], []
    for course_id, name in courses.items():
        for chapter in chapters_of(conn, course_id)[0]:
            chapter |= {"course_id": course_id, "course_name": name}
            if chapter["doc_id"] == document_id:
                mine.append(chapter)
            elif against is None or chapter["doc_id"] in against:
                others.append(chapter)
    if not mine:
        return 0
    others = [c for c in others if c["course_id"] != mine[0]["course_id"]]
    if not others:
        return 0
    others = _closest(conn, mine, others)
    request = ("<บทของเอกสารใหม่>\n" + "\n\n".join(_block(conn, c) for c in mine)
               + "\n</บทของเอกสารใหม่>\n\n<บทของวิชาอื่น>\n" + "\n\n".join(_block(conn, c) for c in others)
               + "\n</บทของวิชาอื่น>")
    found = llm.ask_json(prompts.LINKS, request, SCHEMA, max_tokens=8000)["links"]
    new, old = {c["key"]: c for c in mine}, {c["key"]: c for c in others}
    candidates, seen = [], set()
    for link in found:
        a, b = new.get(link["new_key"]), old.get(link["other_key"])
        if (not a or not b or (a["key"], b["key"]) in seen
                or not a["page_start"] <= link["new_page"] <= a["page_end"]
                or not b["page_start"] <= link["other_page"] <= b["page_end"]):
            continue
        seen.add((a["key"], b["key"]))
        pages = conn.execute(
            "SELECT document_id, content FROM chunks WHERE (document_id = %s AND page = %s) "
            "OR (document_id = %s AND page = %s) ORDER BY id",
            (a["doc_id"], link["new_page"], b["doc_id"], link["other_page"])).fetchall()
        evidence = "\n".join(f"[{'ก' if p['document_id'] == a['doc_id'] else 'ข'}] {p['content']}" for p in pages)
        candidates.append(link | {"a": a, "b": b, "evidence": evidence[:3000]})
    kept = _checked(candidates) if candidates else []
    with conn.transaction():
        if against is None:
            conn.execute("DELETE FROM lesson_links WHERE doc_a = %s OR doc_b = %s", (document_id, document_id))
        for c in kept:
            conn.execute(
                "INSERT INTO lesson_links (doc_a, key_a, page_a, doc_b, key_b, page_b, concept, common, difference) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (c["a"]["doc_id"], c["a"]["key"], c["new_page"], c["b"]["doc_id"], c["b"]["key"], c["other_page"],
                 c["concept"], c["common"], c["difference"]))
    return len(kept)


def for_courses(conn, course_ids: list[int]) -> list[dict]:
    """คู่ที่ใช้ได้ มองจากทั้งสองด้าน (ด้าน here → ด้าน there)"""
    rows = conn.execute(
        "SELECT l.*, a.course_id AS course_a, b.course_id AS course_b FROM lesson_links l "
        "JOIN documents a ON a.id = l.doc_a JOIN documents b ON b.id = l.doc_b "
        "WHERE NOT l.hidden ORDER BY l.id").fetchall()
    labels = {}
    for course in conn.execute("SELECT id, name FROM courses"):
        for chapter in chapters_of(conn, course["id"])[0]:
            labels[chapter["key"]] = (course["name"], chapter_label(chapter),
                                      (chapter["page_start"], chapter["page_end"]))
    sides = []
    for r in rows:
        for here, there in (("a", "b"), ("b", "a")):
            mine, other = r[f"key_{here}"], r[f"key_{there}"]
            if (r[f"course_{here}"] not in course_ids or r[f"course_{there}"] not in course_ids
                    or mine not in labels or other not in labels):
                continue
            sides.append({
                "id": r["id"], "concept": r["concept"], "common": r["common"], "difference": r["difference"],
                "course_id": r[f"course_{here}"], "doc_id": r[f"doc_{here}"], "page": r[f"page_{here}"],
                "key": mine, "course_name": labels[mine][0], "chapter": labels[mine][1], "pages": labels[mine][2],
                "other_course_id": r[f"course_{there}"], "other_course": labels[other][0],
                "other_doc_id": r[f"doc_{there}"],
                "other_chapter": labels[other][1], "other_key": other, "other_page": r[f"page_{there}"]})
    return sides


def latest_scores(conn, student_id: int) -> dict[str, tuple[int, int]]:
    """คะแนนครั้งล่าสุดของแต่ละบทที่ทำครบแล้ว"""
    scores = {}
    for q in conn.execute("SELECT chapter_key, questions, answers FROM quizzes WHERE student_id = %s ORDER BY id",
                          (student_id,)):
        if len(q["answers"]) == len(q["questions"]):
            right = sum(q["answers"][str(i)] == item["answer_index"] for i, item in enumerate(q["questions"]))
            scores[q["chapter_key"]] = (right, len(q["questions"]))
    return scores


def seen_links(conn, student_id: int) -> set[int]:
    return {r["id"] for r in conn.execute(
        "SELECT (meta->'bridge'->>'id')::int AS id FROM messages WHERE student_id = %s AND meta ? 'bridge'",
        (student_id,))}


WORTH_SCHEMA = llm.obj({"worth": {"type": "boolean"}, "example": {"type": "string"},
                        "difference": {"type": "string"}})


def worthwhile(conn, side: dict, context: str) -> dict | None:
    """ตัดสินตอนจะทักจริง ว่ายกตัวอย่างให้เห็นภาพได้ไหม ถ้าฝืนคืน None"""
    pages = {name: " ".join(r["content"] for r in conn.execute(
        "SELECT content FROM chunks WHERE document_id = %s AND page = %s ORDER BY id", (doc, page)))[:3000]
        for name, doc, page in (("here", side["doc_id"], side["page"]), ("there", side["other_doc_id"], side["other_page"]))}
    request = (f"{context}\n\nแนวคิดที่อาจเชื่อม: {side['concept']}\n\n"
               f"<วิชาที่กำลังเรียน ชื่อ={side['course_name']}>\n{pages['here']}\n</วิชาที่กำลังเรียน>\n\n"
               f"<อีกวิชา ชื่อ={side['other_course']}>\n{pages['there']}\n</อีกวิชา>")
    try:
        verdict = llm.ask_json(prompts.BRIDGE_WORTH, request, WORTH_SCHEMA)
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.warning("ตัดสินการเชื่อมไม่ได้ ไม่ทัก: %s", exc)
        return None
    log.info("bridge worth=%s id=%s", verdict["worth"], side["id"])
    if not verdict["worth"] or not verdict["example"].strip():
        return None
    return {"example": verdict["example"].strip(), "difference": verdict["difference"].strip() or side["difference"]}


def card(side: dict, scores: dict) -> dict:
    """ข้อมูลการ์ดในแชต ถ้าน้องทำบทฝั่งโน้นได้ดี (80% ขึ้นไป) ให้ชี้ว่าใช้ต่อยอดได้"""
    right, total = scores.get(side["other_key"], (0, 0))
    strength = f"{right}/{total}" if total and right / total >= 0.8 else ""
    keep = ("id", "concept", "common", "difference", "other_course", "other_course_id", "other_chapter", "other_page",
            "other_doc_id")
    return {k: side[k] for k in keep} | {"strength": strength}
