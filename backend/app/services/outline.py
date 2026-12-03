"""อ่านโครงบทและขอบเขตสอบจากเอกสาร (เฉพาะที่เขียนไว้จริง)"""
import logging

from .. import prompts
from . import llm

log = logging.getLogger("mj.outline")
EXAMS = {"midterm": "สอบกลางภาค", "final": "สอบปลายภาค"}

SCHEMA = llm.obj({
    "kind": {"type": "string", "enum": ["lesson", "notice"]},
    "chapters": {"type": "array", "items": llm.obj({
        "number": {"type": "integer"}, "title": {"type": "string"},
        "page_start": {"type": "integer"}, "page_end": {"type": "integer"}})},
    "exams": {"type": "array", "items": llm.obj({
        "exam": {"type": "string", "enum": list(EXAMS)},
        "chapters": {"type": "array", "items": {"type": "integer"}},
        "page": {"type": "integer"}})},
})


def read_outline(chunks: list[tuple[int, str]], title: str) -> dict:
    """คืน {chapters, exams} ถ้าอ่านไม่ได้คืนโครงว่าง (ระบบยังใช้ถาม-ตอบได้ตามปกติ)"""
    pages: dict[int, str] = {}
    for page, text in chunks:
        pages[page] = pages.get(page, "") + text + "\n"
    body = "\n\n".join(f"=== หน้า {p} ===\n{t}" for p, t in sorted(pages.items()))[:200_000]
    try:
        raw = llm.ask_json(prompts.OUTLINE, f"ชื่อเอกสาร: {title}\n\n{body}", SCHEMA, max_tokens=8000)
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.warning("อ่านโครงบทของ %s ไม่ได้: %s", title, exc)
        return {"kind": "lesson", "chapters": [], "exams": []}
    # ประกาศไม่ใช่บทเรียน ขอบเขตสอบในประกาศจับคู่กับบทของวิชาทีหลัง (services/scope.py)
    if raw["kind"] == "notice":
        return {"kind": "notice", "chapters": [], "exams": []}
    chapters, seen = [], set()
    for c in raw["chapters"]:
        if c["number"] not in seen and c["page_start"] in pages and c["page_start"] <= c["page_end"] <= max(pages):
            chapters.append(c)
            seen.add(c["number"])
    exams = [e | {"chapters": sorted(set(e["chapters"]) & seen)} for e in raw["exams"]]
    return {"kind": "lesson", "chapters": sorted(chapters, key=lambda c: c["number"]),
            "exams": [e for e in exams if e["chapters"]]}
