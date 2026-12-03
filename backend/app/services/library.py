"""ไฟล์ต้นฉบับของอาจารย์: ใครเปิดได้ และแปลงเป็นหน้าให้ดูในหน้าเว็บ"""
import pymupdf

from . import heavy
from .ingest import _jpeg, detect, free_cache

PAGE_WIDTH = 1500
MIME = {"pdf": "application/pdf", "image": "image/jpeg",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def save(conn, document_id: int, path: str) -> None:
    with open(path, "rb") as f:
        data = f.read()
    kind = detect(data)
    mime = "image/png" if data.startswith(b"\x89PNG") else MIME[kind]
    conn.execute(
        "INSERT INTO document_files (document_id, data, mime) VALUES (%s,%s,%s) "
        "ON CONFLICT (document_id) DO UPDATE SET data = excluded.data, mime = excluded.mime",
        (document_id, data, mime))


def visible(conn, document_id: int, user: dict) -> dict | None:
    """อาจารย์เจ้าของวิชา หรือนักศึกษาที่ลงวิชานั้น (เฉพาะเอกสารที่พร้อมใช้)"""
    rule = {"teacher": "c.teacher_id = %s",
            "student": "d.status = 'ready' AND EXISTS (SELECT 1 FROM enrollments e "
                       "WHERE e.course_id = c.id AND e.student_id = %s)"}.get(user["role"])
    if not rule:
        return None
    return conn.execute(
        "SELECT d.id, d.title, d.filename, c.id AS course_id, c.name AS course_name, f.mime, "
        "f.document_id IS NOT NULL AS has_file FROM documents d JOIN courses c ON c.id = d.course_id "
        f"LEFT JOIN document_files f ON f.document_id = d.id WHERE d.id = %s AND {rule}",
        (document_id, user["id"])).fetchone()


def kind_of(doc: dict) -> str:
    mime = doc["mime"] or ""
    if mime == MIME["pdf"]:
        return "pdf"
    if mime.startswith("image/"):
        return "image"
    return "pptx" if mime == MIME["pptx"] else "text"


def content(conn, document_id: int) -> bytes | None:
    row = conn.execute("SELECT data FROM document_files WHERE document_id = %s", (document_id,)).fetchone()
    return bytes(row["data"]) if row else None


def page_count(data: bytes) -> int:
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        return pdf.page_count


def render_page(data: bytes, kind: str, number: int) -> bytes | None:
    return heavy.run("view", _render_page, data, kind, number)


def _render_page(data: bytes, kind: str, number: int) -> bytes | None:
    if kind == "image":
        return _jpeg(pymupdf.Pixmap(data)) if number == 1 else None
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if not 1 <= number <= pdf.page_count:
            return None
        page = pdf[number - 1]
        zoom = min(2.5, PAGE_WIDTH / page.rect.width)
        image = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("jpeg", jpg_quality=85)
    free_cache()
    return image


def text_pages(conn, document_id: int) -> list[dict]:
    """ข้อความรายหน้า (ตัดส่วนที่ท่อนซ้อนกันออก) ใช้เมื่อแสดงเป็นภาพไม่ได้"""
    pages: dict[int, str] = {}
    for r in conn.execute("SELECT page, content FROM chunks WHERE document_id = %s ORDER BY page, id", (document_id,)):
        before, text = pages.get(r["page"], ""), r["content"]
        overlap = next((n for n in range(min(len(before), len(text), 200), 10, -1) if before.endswith(text[:n])), 0)
        pages[r["page"]] = before + ("" if overlap or not before else "\n") + text[overlap:]
    return [{"page": number, "text": text} for number, text in sorted(pages.items())]
