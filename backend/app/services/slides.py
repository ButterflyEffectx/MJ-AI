"""รีวิวสไลด์ของอาจารย์ทีละหน้า (PDF ดูทั้งภาพและข้อความ) เพื่อให้อาจารย์เลือกข้อเสนอไปใช้แก้

ข้อเสนอเป็นร่างของ AI อาจารย์ต้องเลือกเองก่อนส่งออก
"""
import logging
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pymupdf

from .. import config, prompts
from . import ingest, library, llm, quiz

log = logging.getLogger("mj.slides")

PAGES_PER_CALL = 5
IMAGE_WIDTH = 1100
CATEGORIES = ["เนื้อหาผิด", "คำผิด", "ไม่ชัดเจน", "ขาดตัวอย่าง", "จัดหน้า", "ไม่สอดคล้องกัน"]
SEVERITIES = ["ต้องแก้", "ควรแก้", "ข้อเสนอ"]

SCHEMA = llm.obj({"issues": {"type": "array", "items": llm.obj({
    "page": {"type": "integer"},
    "severity": {"type": "string", "enum": SEVERITIES},
    "category": {"type": "string", "enum": CATEGORIES},
    "original": {"type": "string"},
    "replacement": {"type": "string"},
    "reason": {"type": "string"},
    "class_note": {"type": "string"},
})}})
SUMMARY_SCHEMA = llm.obj({"summary": {"type": "string"}})


def deck(data: bytes) -> tuple[str, list[dict]]:
    """คืน (ชนิด, [{page, text, image}]) ภาพมีเฉพาะ PDF และไฟล์รูป"""
    kind = ingest.detect(data)
    if kind == "pdf":
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            pages = []
            for number, page in enumerate(pdf, start=1):
                if number > config.SLIDE_REVIEW_MAX_PAGES:
                    break
                zoom = min(2.0, IMAGE_WIDTH / page.rect.width)
                pages.append({"page": number, "text": page.get_text("text").strip(),
                              "image": page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("jpeg", jpg_quality=75)})
                ingest.free_cache()
            return kind, pages
    if kind == "image":
        return kind, [{"page": 1, "text": "", "image": library.render_page(data, "image", 1)}]
    if kind == "pptx":
        with zipfile.ZipFile(BytesIO(data)) as z:
            texts, _ = ingest._pptx_pages(z)
        return kind, [{"page": n, "text": t, "image": None} for n, t in sorted(texts.items())][:config.SLIDE_REVIEW_MAX_PAGES]
    raise ValueError(ingest.UNSUPPORTED)


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _batch(batch: list[dict], context: str) -> list[dict] | None:
    parts = "\n\n".join(f"=== สไลด์หน้า {p['page']} ===\n{p['text'] or '(ไม่มีข้อความที่คัดลอกได้ ดูจากภาพ)'}" for p in batch)
    images = [p["image"] for p in batch if p["image"]]
    request = (f"{context}\n\nรีวิวเฉพาะหน้า {', '.join(str(p['page']) for p in batch)}"
               + (" ภาพที่แนบเรียงตามลำดับหน้าเดียวกัน" if images else " (ไม่มีภาพ ห้ามวิจารณ์การจัดหน้า)")
               + f"\n\n{parts}")
    try:
        return llm.ask_json(prompts.SLIDE_REVIEW, request, SCHEMA, max_tokens=12_000, images=images)["issues"]
    except (llm.LLMUnavailable, llm.LLMBadOutput) as exc:
        log.warning("รีวิวหน้า %s ไม่สำเร็จ: %s", [p["page"] for p in batch], exc)
        return None


def review(data: bytes, title: str, request: str, course_context: str) -> dict:
    """คืน {kind, pages, issues, summary, failed_pages}"""
    kind, pages = deck(data)
    outline = "\n".join(f"หน้า {p['page']}: {' '.join(p['text'].split())[:90]}" for p in pages)
    context = (f"ชื่อชุดสไลด์: {title}\nคำขอของอาจารย์: {request}\n\n<โครงทั้งชุด>\n{outline}\n</โครงทั้งชุด>\n\n"
               f"<ข้อมูลของวิชา>\n{course_context or '-'}\n</ข้อมูลของวิชา>")
    batches = [pages[i:i + PAGES_PER_CALL] for i in range(0, len(pages), PAGES_PER_CALL)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda b: _batch(b, context), batches))
    if all(r is None for r in results):
        raise llm.LLMUnavailable("รีวิวไม่สำเร็จทุกชุด")
    text_of = {p["page"]: _squash(p["text"]) for p in pages}
    issues, failed = [], []
    for batch, result in zip(batches, results):
        if result is None:
            failed += [p["page"] for p in batch]
            continue
        wanted = {p["page"] for p in batch}
        for item in result:
            if item["page"] not in wanted or not item["replacement"].strip():
                continue
            # ข้อความเดิมต้องมีอยู่จริงในหน้านั้น ผู้แก้ (คนหรือ agent) จะได้หาเจอ
            quoted = _squash(item["original"])
            issues.append(item | {"exact": bool(quoted) and quoted in text_of[item["page"]]})
    issues.sort(key=lambda x: (x["page"], SEVERITIES.index(x["severity"])))
    for number, item in enumerate(issues, start=1):
        item["id"] = number
    try:
        listing = "\n".join(f"หน้า {x['page']} {x['severity']} {x['category']}: {x['reason']}" for x in issues)[:12_000]
        summary = llm.ask_json(prompts.SLIDE_SUMMARY, f"{context[:12_000]}\n\nข้อที่พบ:\n{listing or 'ไม่พบ'}",
                               SUMMARY_SCHEMA, fast=True)["summary"]
    except (llm.LLMUnavailable, llm.LLMBadOutput):
        summary = ""
    return {"kind": kind, "pages": len(pages), "issues": issues, "summary": summary, "failed_pages": failed}


def course_context(conn, course_id: int, document_id: int | None, stats: dict) -> str:
    """บทอื่นของวิชา และจุดที่นักศึกษาติด (ภาพรวมเท่านั้น ตามเกณฑ์จำนวนคนขั้นต่ำ)"""
    chapters = [c for c in quiz.chapters_of(conn, course_id)[0] if c["doc_id"] != document_id]
    lines = []
    if chapters:
        lines.append("บทอื่นในวิชา: " + "; ".join(quiz.chapter_label(c) for c in chapters)[:2000])
    for c in stats["chapters"]:
        lines.append(f"ผลข้อฝึกของห้อง {c['chapter']}: เฉลี่ย {c['average']}%" + (f" ผิดร่วมกันเรื่อง {', '.join(c['weak'])}" if c["weak"] else ""))
    asked = [t["question"] for t in stats["tickets"] if t["askers"] >= stats["minimum"]]
    if asked:
        lines.append("คำถามที่นักศึกษาหลายคนส่งถึงอาจารย์: " + "; ".join(asked[:5]))
    return "\n".join(lines)
