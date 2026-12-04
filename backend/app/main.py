"""API ของ MJ และเสิร์ฟหน้าเว็บจากโฟลเดอร์ frontend"""
import base64
import hmac
import logging
import mimetypes
import os
import re
import shutil
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote

from fastapi import BackgroundTasks, Depends, FastAPI, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import auth, config, db, guard, persona
from .services import assistant, chats, demo, library, llm, links, pipeline, progress, push, quiz, scope, work
from .services.embed import embed
from .services.ingest import UNSUPPORTED, detect, extract_chunks, split_text, thumbnail
from .services.outline import read_outline

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
logging.getLogger("mj").setLevel(logging.INFO)
log = logging.getLogger("mj.api")
mimetypes.add_type("application/manifest+json", ".webmanifest")



@asynccontextmanager
async def lifespan(_: FastAPI):
    if config.SEED_ON_EMPTY:
        with db.connect() as conn:
            empty = not conn.execute("SELECT to_regclass('users') AS t").fetchone()["t"]
        if empty:
            import seed
            seed.main()
    with db.connect() as conn:
        # ฐานข้อมูลที่ seed ไว้ก่อนมีแผนที่เชื่อมบท
        if conn.execute("SELECT to_regclass('documents') AS t").fetchone()["t"]:
            conn.execute(db.LINKS_SCHEMA)
            conn.execute(db.UPGRADES)
            conn.execute(db.EXTRA_TABLES)
            chats.adopt_old_messages(conn)
            # งานอ่านไฟล์อยู่ในโปรเซสนี้ รีสตาร์ตแล้วงานที่ค้างจะไม่ทำต่อ
            conn.execute("UPDATE documents SET status = 'failed', progress = NULL, "
                         "error = 'ระบบรีสตาร์ตระหว่างอ่าน ลบแล้วอัปโหลดใหม่' WHERE status = 'processing'")
    yield


app = FastAPI(title="MJ AI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                               "font-src 'self' data:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-src https://www.youtube-nocookie.com; "
                               "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
# เดารหัสผ่านผิดได้ไม่เกินนี้ต่อช่วงเวลา (เก็บในหน่วยความจำ พอสำหรับเซิร์ฟเวอร์ตัวเดียว)
LOGIN_LIMIT, LOGIN_WINDOW = 8, 300
failed_logins: dict[str, list[float]] = {}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


student = auth.require("student")
teacher = auth.require("teacher")
staff = auth.require("teacher", "admin")
chatter = auth.require("student", "teacher")  # บทสนทนาของใครของมัน


class Login(BaseModel):
    username: str = Field(max_length=60)
    password: str = Field(max_length=200)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1500)
    course_id: int | None = None
    conversation_id: int | None = None
    document_id: int | None = None  # ห้องผู้ช่วยสอน: ไฟล์ที่เลือกให้รีวิว


class Answer(BaseModel):
    answer: str = Field(min_length=1, max_length=3000)


class NewCourse(BaseModel):
    code: str = Field(max_length=24)
    name: str = Field(min_length=1, max_length=100)


class Note(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=3, max_length=3000)


class QuizRequest(BaseModel):
    course_id: int
    chapter_key: str = Field(max_length=40)
    count: int = 5
    conversation_id: int | None = None


class QuizAnswer(BaseModel):
    index: int
    choice: int


class NoticeScope(BaseModel):
    midterm: list[str] = Field(max_length=200)
    final: list[str] = Field(max_length=200)


class ExamScope(BaseModel):
    midterm: list[int] = Field(max_length=100)
    final: list[int] = Field(max_length=100)


def _owned_course(conn, course_id: int, user: dict) -> dict:
    course = conn.execute(
        "SELECT * FROM courses WHERE id = %s AND teacher_id = %s", (course_id, user["id"])).fetchone()
    if not course:
        raise HTTPException(404, "ไม่พบรายวิชาที่คุณดูแล")
    return course


def _client(request: Request) -> str:
    return request.client.host if request.client else "-"


def gate(request: Request, x_access_code: str = Header(default="")) -> None:
    """รหัสเข้าเว็บ ใช้กับทางเข้าที่ยังไม่มี token (หลังเข้าแล้วใช้ token)"""
    guard.check_access(unquote(x_access_code), _client(request))


last_reset = 0.0


@app.get("/api/demo/status", dependencies=[Depends(gate)])
def demo_status():
    with db.connect() as conn:
        return {"reset": bool(config.ACCESS_CODE) and demo.exists(conn)}


@app.post("/api/demo/reset", dependencies=[Depends(gate)])
def demo_reset():
    global last_reset
    if not config.ACCESS_CODE:
        raise HTTPException(404, "ปิดใช้งาน")
    if time.time() - last_reset < 60:
        raise HTTPException(429, "เพิ่งคืนค่าไป รอสักครู่แล้วลองใหม่")
    with db.connect() as conn:
        if not demo.exists(conn):
            raise HTTPException(404, "ยังไม่มีจุดบันทึกข้อมูลเดโม")
        last_reset = time.time()
        demo.restore(conn)
    return {"ok": True}


@app.post("/api/demo/snapshot")
def demo_snapshot(request: Request, x_admin_code: str = Header(default="")):
    if not config.ADMIN_CODE or not hmac.compare_digest(unquote(x_admin_code).encode(), config.ADMIN_CODE.encode()):
        log.warning("ขอบันทึกจุดเดโมด้วยรหัสผิดจาก %s", _client(request))
        raise HTTPException(403, "ไม่มีสิทธิ์")
    with db.connect() as conn:
        return demo.save(conn)


@app.get("/api/health")
async def health():  # ตอบได้แม้เธรดทำงานเต็ม
    return {"ok": True}  # ไม่แตะฐานข้อมูล ใช้ ping กันหลับได้


@app.post("/api/auth/login", dependencies=[Depends(gate)])
def login(body: Login, request: Request):
    key = f"{request.client.host if request.client else '-'}|{body.username.strip().lower()}"
    now = time.time()
    recent = [t for t in failed_logins.get(key, []) if now - t < LOGIN_WINDOW]
    if len(recent) >= LOGIN_LIMIT:
        raise HTTPException(429, "ลองผิดหลายครั้งเกินไป รอ 5 นาทีแล้วลองใหม่")
    with db.connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE username = %s", (body.username.strip(),)).fetchone()
    if not user or not auth.verify_password(body.password, user["password_hash"]):
        failed_logins[key] = recent + [now]
        raise HTTPException(401, "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")
    return {"token": auth.create_token(user["id"]), "role": user["role"]}


@app.get("/api/auth/demo-accounts", dependencies=[Depends(gate)])
def demo_accounts():
    with db.connect() as conn:
        return conn.execute("SELECT username, name, role FROM users ORDER BY role, username").fetchall()


@app.get("/api/public/courses", dependencies=[Depends(gate)])
def public_courses():
    """รายชื่อวิชาสำหรับหน้าแรกก่อนเข้าสู่ระบบ"""
    with db.connect() as conn:
        return conn.execute(
            "SELECT c.id, c.code, c.name, u.name AS teacher FROM courses c "
            "LEFT JOIN users u ON u.id = c.teacher_id ORDER BY c.id").fetchall()


@app.get("/api/me")
def me(user: dict = Depends(auth.current_user)):
    where = {"student": "JOIN enrollments e ON e.course_id = c.id WHERE e.student_id = %s",
             "teacher": "WHERE c.teacher_id = %s"}.get(user["role"])
    with db.connect() as conn:
        courses = conn.execute(
            "SELECT c.id, c.code, c.name, u.name AS teacher FROM courses c "
            f"LEFT JOIN users u ON u.id = c.teacher_id {where} ORDER BY c.id",
            (user["id"],)).fetchall() if where else []
        greeting = ""
        assistant_greeting = persona.TA_GREETING.format(name=user["name"]) if user["role"] == "teacher" else ""
        if user["role"] == "student":
            greeting = persona.STUDENT_GREETING.format(name=user["name"])
        else:
            count = len(pipeline.pending_escalations(conn, user["id"]))
            greeting = persona.STAFF_GREETING.format(name=user["name"], count=count)
    return user | {"courses": courses, "greeting": greeting, "assistant_greeting": assistant_greeting,
                   "max_upload_mb": config.MAX_UPLOAD_MB}


@app.get("/api/courses")
def my_courses(user: dict = Depends(teacher)):
    with db.connect() as conn:
        return conn.execute(
            "SELECT id, code, name FROM courses WHERE teacher_id = %s ORDER BY id", (user["id"],)).fetchall()


@app.post("/api/courses", status_code=201)
def create_course(body: NewCourse, user: dict = Depends(teacher)):
    code, name = body.code.strip().upper(), body.name.strip()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{1,23}", code) or not name:
        raise HTTPException(422, "รหัสวิชาใช้ตัวอักษรอังกฤษ ตัวเลข หรือขีดกลาง 2–24 ตัว และต้องมีชื่อวิชา")
    with db.connect() as conn:
        row = conn.execute(
            "INSERT INTO courses (code, name, description, teacher_id) VALUES (%s,%s,'',%s) "
            "ON CONFLICT (code) DO NOTHING RETURNING id, code, name", (code, name, user["id"])).fetchone()
    if not row:
        raise HTTPException(409, "มีรหัสวิชานี้แล้ว")
    return row


def _save_thumbnail(document_id: int, image: bytes | None) -> None:
    if image:
        with db.connect() as conn:
            conn.execute("UPDATE documents SET thumbnail = %s WHERE id = %s", (image, document_id))


def _owned_document(conn, document_id: int, user: dict) -> dict:
    doc = conn.execute(
        "SELECT d.id, d.thumbnail FROM documents d JOIN courses c ON c.id = d.course_id "
        "WHERE d.id = %s AND c.teacher_id = %s", (document_id, user["id"])).fetchone()
    if not doc:
        raise HTTPException(404, "ไม่พบเอกสารในวิชาของคุณ")
    return doc


@app.get("/api/documents/{document_id}/thumbnail")
def document_thumbnail(document_id: int, user: dict = Depends(teacher)):
    with db.connect() as conn:
        image = _owned_document(conn, document_id, user)["thumbnail"]
    if not image:
        raise HTTPException(404, "เอกสารนี้ไม่มีภาพหน้าแรก")
    return {"src": "data:image/jpeg;base64," + base64.b64encode(image).decode()}


def _ingest(document_id: int, course_id: int, path: str) -> None:
    def progress(text: str) -> None:
        with db.connect() as conn:
            conn.execute("UPDATE documents SET progress = %s WHERE id = %s", (text, document_id))

    try:
        with db.connect() as conn:
            library.save(conn, document_id, path)
        _save_thumbnail(document_id, thumbnail(path))
        progress("กำลังอ่านไฟล์")
        chunks = extract_chunks(path, progress)
        if not chunks:
            raise ValueError("ไม่พบเนื้อหาในไฟล์")
        vectors = []
        for start in range(0, len(chunks), 100):
            progress(f"ทำดัชนีค้นหา {start}/{len(chunks)}")
            vectors += embed([text for _, text in chunks[start:start + 100]], "document")
        progress("อ่านโครงบท")
        with db.connect() as conn:
            row = conn.execute("SELECT title FROM documents WHERE id = %s", (document_id,)).fetchone()
        if not row:  # อาจารย์ลบระหว่างอ่าน
            return
        outline = read_outline(chunks, row["title"])
        with db.connect() as conn, conn.transaction():
            for (page, text), vector in zip(chunks, vectors):
                conn.execute(
                    "INSERT INTO chunks (document_id, course_id, page, content, embedding) "
                    "VALUES (%s,%s,%s,%s,%s::vector)", (document_id, course_id, page, text, db.vec(vector)))
            conn.execute("UPDATE documents SET status = 'ready', outline = %s, progress = NULL WHERE id = %s",
                         (Jsonb(outline), document_id))
    except Exception as exc:  # งานเบื้องหลัง: ต้องไม่ทิ้งสถานะค้าง 'processing'
        log.error("ingest document=%s ล้มเหลว: %s", document_id, exc)
        reason = str(exc) if isinstance(exc, ValueError) else "อ่านไฟล์ไม่สำเร็จ ลองอัปโหลดใหม่อีกครั้ง"
        with db.connect() as conn:
            conn.execute("UPDATE documents SET status = 'failed', progress = NULL, error = %s WHERE id = %s",
                         (reason[:300], document_id))
        return
    finally:
        os.unlink(path)  # ไฟล์ต้นฉบับอยู่ในฐานข้อมูลแล้ว
    try:  # ประกาศสอบอาจมาก่อนหรือหลังบทเรียน จึงจับคู่ใหม่ทุกครั้งที่มีเอกสารเข้า
        with db.connect() as conn:
            scope.resolve(conn, course_id)
    except Exception as exc:
        log.error("จับขอบเขตสอบ course=%s ล้มเหลว: %s", course_id, exc)
    try:  # เอกสารพร้อมใช้แล้ว การเชื่อมบทเป็นงานเสริม พังได้โดยไม่กระทบ
        with db.connect() as conn:
            log.info("เชื่อมบทใหม่ %s คู่", links.build(conn, document_id))
    except Exception as exc:
        log.error("เชื่อมบท document=%s ล้มเหลว: %s", document_id, exc)


@app.post("/api/courses/{course_id}/documents", status_code=202)
def upload_document(course_id: int, file: UploadFile, tasks: BackgroundTasks, user: dict = Depends(teacher)):
    with db.connect() as conn:
        _owned_course(conn, course_id, user)
        guard.check_storage(conn, file.size or 0)
    guard.spend(user["id"], 3)
    # พักลงดิสก์ ไม่อ่านทั้งไฟล์เข้าหน่วยความจำ
    with tempfile.NamedTemporaryFile(delete=False, prefix="mj-upload-") as target:
        shutil.copyfileobj(file.file, target, 1024 * 1024)
        path = target.name
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    problem = None
    if limit and os.path.getsize(path) > limit:
        problem = (413, f"ไฟล์ใหญ่เกิน {config.MAX_UPLOAD_MB} MB")
    elif not detect(path):
        problem = (415, UNSUPPORTED)
    if problem:
        os.unlink(path)
        raise HTTPException(*problem)
    filename = (file.filename or "document").replace("\\", "/").split("/")[-1][:150]
    with db.connect() as conn:
        row = conn.execute(
            "INSERT INTO documents (course_id, title, filename) VALUES (%s,%s,%s) RETURNING id, title, status",
            (course_id, re.sub(r"\.(pdf|pptx|jpe?g|png)$", "", filename, flags=re.I), filename)).fetchone()
    tasks.add_task(_ingest, row["id"], course_id, path)
    return row


def _resolve_scope(course_id: int) -> None:
    try:
        with db.connect() as conn:
            scope.resolve(conn, course_id)
    except Exception as exc:
        log.error("จับขอบเขตสอบ course=%s ล้มเหลว: %s", course_id, exc)


@app.post("/api/courses/{course_id}/notes", status_code=201)
def add_note(course_id: int, body: Note, tasks: BackgroundTasks, user: dict = Depends(teacher)):
    """โน้ตสั้นของอาจารย์ ใช้ตอบได้ทันทีเหมือนประกาศ (ไม่นับเป็นบทเรียน)"""
    title, text = body.title.strip(), body.text.strip()
    if not title or len(text) < 3:
        raise HTTPException(422, "กรุณาใส่หัวข้อและข้อความ")
    guard.spend(user["id"], 2)
    with db.connect() as conn:
        _owned_course(conn, course_id, user)
    now = datetime.now(timezone(timedelta(hours=7)))
    today = f"{now:%d/%m}/{now.year + 543}"
    chunks = split_text(f"ประกาศจากอาจารย์ (บันทึกเมื่อ {today}) เรื่อง {title}\n{text}")
    try:
        vectors = embed(chunks, "document")
    except Exception as exc:
        log.error("ทำดัชนีโน้ตไม่ได้: %s", exc)
        raise HTTPException(503, "บันทึกโน้ตไม่สำเร็จ ลองใหม่อีกครั้ง")
    with db.connect() as conn, conn.transaction():
        row = conn.execute(
            "INSERT INTO documents (course_id, title, filename, source, status, outline) "
            "VALUES (%s,%s,'note.txt','note','ready',%s) RETURNING id, title",
            (course_id, title, Jsonb({"kind": "notice", "chapters": [], "exams": []}))).fetchone()
        for content, vector in zip(chunks, vectors):
            conn.execute("INSERT INTO chunks (document_id, course_id, page, content, embedding) VALUES (%s,%s,1,%s,%s::vector)",
                         (row["id"], course_id, content, db.vec(vector)))
    tasks.add_task(_resolve_scope, course_id)  # ถ้าโน้ตบอกบทที่ออกสอบ จับคู่กับบทเรียน
    return row


@app.get("/api/courses/{course_id}/documents")
def documents(course_id: int, user: dict = Depends(teacher)):
    with db.connect() as conn:
        _owned_course(conn, course_id, user)
        return conn.execute(
            "SELECT d.id, d.title, d.filename, d.source, d.status, d.outline, d.progress, d.error, d.uploaded_at, "
            "(SELECT max(page) FROM chunks WHERE document_id = d.id) AS pages, "
            "d.thumbnail IS NOT NULL AS has_thumbnail, "
            "(SELECT left(content, 260) FROM chunks WHERE document_id = d.id ORDER BY page, id LIMIT 1) AS snippet "
            "FROM documents d WHERE d.course_id = %s ORDER BY d.id", (course_id,)).fetchall()


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: int, user: dict = Depends(teacher)):
    with db.connect() as conn:
        row = conn.execute(
            "DELETE FROM documents WHERE id = %s AND course_id IN "
            "(SELECT id FROM courses WHERE teacher_id = %s) RETURNING id", (document_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "ไม่พบเอกสารในวิชาของคุณ")
    return row


@app.put("/api/documents/{document_id}/notice-scope")
def edit_notice_scope(document_id: int, body: NoticeScope, user: dict = Depends(teacher)):
    """อาจารย์แก้ว่าประกาศฉบับนี้ให้สอบบทไหน หลังแก้ระบบจะไม่เขียนทับ"""
    with db.connect() as conn:
        doc = conn.execute(
            "SELECT d.id, d.course_id, d.outline FROM documents d JOIN courses c ON c.id = d.course_id "
            "WHERE d.id = %s AND c.teacher_id = %s", (document_id, user["id"])).fetchone()
        if not doc or (doc["outline"] or {}).get("kind") != "notice":
            raise HTTPException(404, "ไม่พบประกาศในวิชาของคุณ")
        known = {c["key"] for c in quiz.chapters_of(conn, doc["course_id"])[0]}
        cross = []
        for exam, keys in (("midterm", body.midterm), ("final", body.final)):
            if set(keys) - known:
                raise HTTPException(422, "มีบทที่ไม่อยู่ในวิชานี้")
            old = next((e for e in doc["outline"].get("cross") or [] if e["exam"] == exam), None)
            if keys:
                cross.append({"exam": exam, "keys": list(dict.fromkeys(keys)), "page": old["page"] if old else 1})
        outline = doc["outline"] | {"cross": cross, "edited": True}
        conn.execute("UPDATE documents SET outline = %s WHERE id = %s", (Jsonb(outline), document_id))
    return outline


@app.get("/api/courses/{course_id}/chapters")
def course_chapters(course_id: int, user: dict = Depends(teacher)):
    with db.connect() as conn:
        _owned_course(conn, course_id, user)
        return [{"key": c["key"], "label": quiz.chapter_label(c)} for c in quiz.chapters_of(conn, course_id)[0]]


@app.put("/api/documents/{document_id}/exam-scope")
def edit_exam_scope(document_id: int, body: ExamScope, user: dict = Depends(teacher)):
    """อาจารย์แก้ขอบเขตสอบที่ AI อ่านจากเอกสาร"""
    with db.connect() as conn:
        doc = conn.execute(
            "SELECT d.id, d.outline FROM documents d JOIN courses c ON c.id = d.course_id "
            "WHERE d.id = %s AND c.teacher_id = %s", (document_id, user["id"])).fetchone()
        if not doc or not doc["outline"]:
            raise HTTPException(404, "ไม่พบเอกสารในวิชาของคุณ")
        known = {c["number"] for c in doc["outline"]["chapters"]}
        exams = []
        for exam, numbers in (("midterm", body.midterm), ("final", body.final)):
            if set(numbers) - known:
                raise HTTPException(422, "มีเลขบทที่ไม่อยู่ในเอกสาร")
            old = next((e for e in doc["outline"]["exams"] if e["exam"] == exam), None)
            if numbers:
                exams.append({"exam": exam, "chapters": sorted(set(numbers)), "page": old["page"] if old else 1})
        outline = doc["outline"] | {"exams": exams}
        conn.execute("UPDATE documents SET outline = %s WHERE id = %s", (Jsonb(outline), document_id))
    return outline


@app.post("/api/quiz")
def create_quiz(body: QuizRequest, user: dict = Depends(student)):
    with db.connect() as conn:
        if body.course_id not in {c["id"] for c in pipeline.enrolled_courses(conn, user["id"])}:
            raise HTTPException(403, "คุณไม่ได้ลงวิชานี้")
        try:
            _check_conversation(conn, user, body.conversation_id)
            guard.spend(user["id"], 2)
            return quiz.create(conn, user, body.course_id, body.chapter_key, body.count, body.conversation_id)
        except quiz.QuizError as exc:
            raise HTTPException(422, str(exc))


@app.post("/api/quiz/{quiz_id}/answer")
def answer_quiz(quiz_id: int, body: QuizAnswer, user: dict = Depends(student)):
    with db.connect() as conn:
        try:
            return quiz.answer(conn, user, quiz_id, body.index, body.choice)
        except quiz.QuizError as exc:
            raise HTTPException(409, str(exc))


@app.get("/api/progress")
def my_progress(user: dict = Depends(student)):
    with db.connect() as conn:
        return progress.of(conn, user["id"], pipeline.enrolled_courses(conn, user["id"]))


@app.delete("/api/me/data")
def delete_my_data(user: dict = Depends(student)):
    with db.connect() as conn:
        return progress.delete_all(conn, user["id"])


@app.get("/api/courses/{course_id}/knowledge")
def knowledge(course_id: int, user: dict = Depends(teacher)):
    with db.connect() as conn:
        _owned_course(conn, course_id, user)
        return conn.execute(
            "SELECT id, question, answer, times_used FROM knowledge_qa WHERE course_id = %s ORDER BY id DESC",
            (course_id,)).fetchall()


@app.put("/api/knowledge/{knowledge_id}")
def edit_knowledge(knowledge_id: int, body: Answer, user: dict = Depends(teacher)):
    with db.connect() as conn:
        row = conn.execute(
            "UPDATE knowledge_qa SET answer = %s WHERE id = %s AND course_id IN "
            "(SELECT id FROM courses WHERE teacher_id = %s) RETURNING id, question, answer",
            (body.answer.strip(), knowledge_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "ไม่พบคำตอบนี้ในวิชาของคุณ")
    return row


@app.delete("/api/knowledge/{knowledge_id}")
def delete_knowledge(knowledge_id: int, user: dict = Depends(teacher)):
    with db.connect() as conn:
        row = conn.execute(
            "DELETE FROM knowledge_qa WHERE id = %s AND course_id IN "
            "(SELECT id FROM courses WHERE teacher_id = %s) RETURNING id",
            (knowledge_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "ไม่พบคำตอบนี้ในวิชาของคุณ")
    return row


@app.post("/api/ta/chat")
def ta_chat(body: Question, user: dict = Depends(teacher)):
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "กรุณาพิมพ์คำขอ")
    guard.spend(user["id"], 4)  # ข้อสอบและรีวิวสไลด์เรียก AI หลายครั้ง
    with db.connect() as conn:
        courses = conn.execute("SELECT id, code, name FROM courses WHERE teacher_id = %s ORDER BY id",
                               (user["id"],)).fetchall()
        if not courses:
            raise HTTPException(422, "ยังไม่มีรายวิชาที่คุณดูแล")
        _check_conversation(conn, user, body.conversation_id)
        conversation_id = body.conversation_id or chats.current(conn, user["id"])
        return assistant.chat(conn, user, courses, question, body.course_id, conversation_id, body.document_id)


@app.post("/api/ta/conversations/{conversation_id}/files")
def ta_attach(conversation_id: int, file: UploadFile, user: dict = Depends(teacher)):
    """ร่างข้อสอบที่อาจารย์ให้ตรวจ เก็บเฉพาะข้อความ แยกจากเอกสารของวิชา"""
    guard.spend(user["id"], 2)
    with db.connect() as conn:
        _check_conversation(conn, user, conversation_id)
        guard.check_storage(conn, file.size or 0)
    with tempfile.NamedTemporaryFile(delete=False, prefix="mj-ta-") as target:
        shutil.copyfileobj(file.file, target, 1024 * 1024)
        path = target.name
    try:
        limit = config.MAX_UPLOAD_MB * 1024 * 1024
        if limit and os.path.getsize(path) > limit:
            raise HTTPException(413, f"ไฟล์ใหญ่เกิน {config.MAX_UPLOAD_MB} MB")
        if not detect(path):
            raise HTTPException(415, UNSUPPORTED)
        text = "\n".join(chunk for _, chunk in extract_chunks(path))
        with open(path, "rb") as f:
            data = f.read()
    except (llm.LLMUnavailable, llm.LLMBadOutput, ValueError, RuntimeError) as exc:
        log.error("อ่านไฟล์แนบไม่ได้: %s", exc)
        raise HTTPException(422, "อ่านไฟล์ไม่สำเร็จ ลองใหม่อีกครั้ง")
    finally:
        os.unlink(path)
    if not text.strip():
        raise HTTPException(422, "ไม่พบข้อความในไฟล์")
    name = (file.filename or "draft").replace("\\", "/").split("/")[-1][:150]
    with db.connect() as conn:
        conn.execute("INSERT INTO ta_files (conversation_id, name, content, data) VALUES (%s,%s,%s,%s)",
                     (conversation_id, name, text, data))
        pipeline._save(conn, user["id"], "assistant", persona.TA_ATTACHED.format(name=name), None,
                       {"source": "ta_file"}, conversation_id)
    return {"name": name}


@app.post("/api/chat")
def chat(body: Question, tasks: BackgroundTasks, user: dict = Depends(student)):
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "กรุณาพิมพ์คำถาม")
    guard.spend(user["id"])
    with db.connect() as conn:
        _check_conversation(conn, user, body.conversation_id)
        result = pipeline.chat(conn, user, question, body.course_id, body.conversation_id)
    meta = result["meta"]
    for escalation_id in meta.get("escalation_ids") or ([meta["escalation_id"]] if meta["source"] == "escalated" else []):
        tasks.add_task(_notify_staff, escalation_id)
    result["meta"].pop("detail", None)  # ไม่ส่งรายละเอียด error ภายในออกไป
    return result


@app.post("/api/chat/files")
def chat_file(file: UploadFile, question: str = Form("", max_length=1500), course_id: int | None = Form(None),
              conversation_id: int | None = Form(None), user: dict = Depends(student)):
    """นักศึกษาแนบรูปหรือไฟล์มาถาม ไฟล์ใช้แล้วลบทันที"""
    guard.spend(user["id"], 3)
    with db.connect() as conn:
        _check_conversation(conn, user, conversation_id)
    with tempfile.NamedTemporaryFile(delete=False, prefix="mj-work-") as target:
        shutil.copyfileobj(file.file, target, 1024 * 1024)
        path = target.name
    try:
        if os.path.getsize(path) > work.MAX_MB * 1024 * 1024:
            raise HTTPException(413, f"ไฟล์ใหญ่เกิน {work.MAX_MB} MB")
        if not detect(path):
            raise HTTPException(415, UNSUPPORTED)
        try:
            content = work.read(path)
        except (ValueError, RuntimeError) as exc:
            log.error("อ่านไฟล์แนบของนักศึกษาไม่ได้: %s", exc)
            raise HTTPException(422, "อ่านไฟล์ไม่สำเร็จ ลองถ่ายหรือบันทึกไฟล์ใหม่")
    finally:
        os.unlink(path)
    name = (file.filename or "งานของฉัน").replace("\\", "/").split("/")[-1][:150]
    with db.connect() as conn:
        return work.check(conn, user, content, name, question, course_id, conversation_id)


@app.get("/api/chat/messages")
def messages(after: int = 0, conversation_id: int | None = None, user: dict = Depends(chatter)):
    with db.connect() as conn:
        return conn.execute(
            "SELECT id, role, content, course_id, meta FROM messages WHERE student_id = %s AND id > %s "
            "AND (%s::int IS NULL OR conversation_id = %s) ORDER BY id",
            (user["id"], after, conversation_id, conversation_id)).fetchall()


def _check_conversation(conn, user: dict, conversation_id: int | None) -> None:
    if conversation_id is not None and not chats.owned(conn, user["id"], conversation_id):
        raise HTTPException(404, "ไม่พบบทสนทนานี้")


class ConversationChange(BaseModel):
    closed: bool | None = None
    seen: int | None = None


@app.patch("/api/conversations/{conversation_id}")
def change_conversation(conversation_id: int, body: ConversationChange, user: dict = Depends(chatter)):
    with db.connect() as conn:
        if not chats.update(conn, user["id"], conversation_id, body.closed, body.seen):
            raise HTTPException(404, "ไม่พบบทสนทนานี้")
    return {"ok": True}


@app.get("/api/notifications")
def notifications(user: dict = Depends(student)):
    with db.connect() as conn:
        return chats.notifications(conn, user["id"])


@app.get("/api/conversations")
def conversations(user: dict = Depends(chatter)):
    with db.connect() as conn:
        return chats.listing(conn, user["id"])


@app.post("/api/conversations", status_code=201)
def new_conversation(user: dict = Depends(chatter)):
    with db.connect() as conn:
        return {"id": chats.create(conn, user["id"])}


def _notify_staff(escalation_id: int) -> None:
    try:
        with db.connect() as conn:
            row = conn.execute("SELECT target_user_id FROM escalations WHERE id = %s", (escalation_id,)).fetchone()
            if row:
                push.notify(conn, row["target_user_id"])
    except Exception as exc:  # แจ้งเตือนพังต้องไม่กระทบการส่งคำถาม
        log.error("แจ้งเตือนไม่ได้: %s", exc)


def _notify_askers(escalation_id: int) -> None:
    try:
        with db.connect() as conn:
            for row in conn.execute("SELECT student_id FROM escalation_askers WHERE escalation_id = %s",
                                    (escalation_id,)).fetchall():
                push.notify(conn, row["student_id"])
    except Exception as exc:  # แจ้งเตือนพังต้องไม่กระทบการส่งคำตอบ
        log.error("แจ้งเตือนนักศึกษาไม่ได้: %s", exc)


class Subscription(BaseModel):
    endpoint: str = Field(max_length=1000)


@app.get("/api/escalations/count")
def pending_count(user: dict = Depends(staff)):
    with db.connect() as conn:
        return {"pending": len(pipeline.pending_escalations(conn, user["id"]))}


@app.get("/api/push/key")
def push_key(user: dict = Depends(auth.current_user)):
    with db.connect() as conn:
        return {"key": push.keys(conn)[1]}


@app.post("/api/push/subscribe")
def push_subscribe(body: Subscription, user: dict = Depends(auth.current_user)):
    if not push.allowed(body.endpoint):
        raise HTTPException(422, "ที่อยู่รับแจ้งเตือนไม่ถูกต้อง")
    with db.connect() as conn:
        conn.execute("INSERT INTO push_subscriptions (endpoint, user_id) VALUES (%s,%s) "
                     "ON CONFLICT (endpoint) DO UPDATE SET user_id = excluded.user_id", (body.endpoint, user["id"]))
    return {"ok": True}


@app.delete("/api/push/subscribe")
def push_unsubscribe(body: Subscription, user: dict = Depends(auth.current_user)):
    with db.connect() as conn:
        conn.execute("DELETE FROM push_subscriptions WHERE endpoint = %s AND user_id = %s",
                     (body.endpoint, user["id"]))
    return {"ok": True}


def _visible(conn, document_id: int, user: dict) -> dict:
    doc = library.visible(conn, document_id, user)
    if not doc:
        raise HTTPException(404, "ไม่พบเอกสารนี้ในวิชาของคุณ")
    return doc


@app.get("/api/courses/{course_id}/library")
def course_library(course_id: int, user: dict = Depends(chatter)):
    with db.connect() as conn:
        if user["role"] == "teacher":
            _owned_course(conn, course_id, user)
        elif course_id not in {c["id"] for c in pipeline.enrolled_courses(conn, user["id"])}:
            raise HTTPException(403, "คุณไม่ได้ลงวิชานี้")
        return conn.execute(
            "SELECT id, title, filename, (SELECT max(page) FROM chunks WHERE document_id = d.id) AS pages "
            "FROM documents d WHERE course_id = %s AND status = 'ready' ORDER BY id", (course_id,)).fetchall()


@app.get("/api/documents/{document_id}/view")
def view_document(document_id: int, user: dict = Depends(auth.current_user)):
    """ข้อมูลสำหรับเปิดในหน้าเว็บ: PDF และรูปแสดงเป็นภาพรายหน้า นอกนั้นแสดงข้อความ"""
    with db.connect() as conn:
        doc = _visible(conn, document_id, user)
        kind = library.kind_of(doc)
        result = {k: doc[k] for k in ("id", "title", "filename", "course_id", "course_name", "has_file")} | {"kind": kind}
        if kind == "pdf":
            result["pages"] = library.page_count(library.content(conn, document_id))
        elif kind == "image":
            result["pages"] = 1
        else:
            result["text"] = library.text_pages(conn, document_id)
    return result


@app.get("/api/documents/{document_id}/pages/{number}")
def document_page(document_id: int, number: int, user: dict = Depends(auth.current_user)):
    with db.connect() as conn:
        kind = library.kind_of(_visible(conn, document_id, user))
        data = library.content(conn, document_id)
    image = library.render_page(data, kind, number) if data and kind in ("pdf", "image") else None
    if not image:
        raise HTTPException(404, "ไม่พบหน้านี้")
    return Response(image, media_type="image/jpeg")


@app.get("/api/documents/{document_id}/file")
def document_file(document_id: int, user: dict = Depends(auth.current_user)):
    with db.connect() as conn:
        doc = _visible(conn, document_id, user)
        data = library.content(conn, document_id)
    if data is None:
        raise HTTPException(404, "เอกสารนี้อัปโหลดก่อนระบบเก็บไฟล์ต้นฉบับ ให้อาจารย์อัปโหลดใหม่")
    name = doc["filename"].split("/")[-1]
    return Response(data, media_type=doc["mime"],
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@app.get("/api/escalations")
def escalations(status: str = "all", user: dict = Depends(staff)):
    with db.connect() as conn:
        return conn.execute(
            "SELECT e.id, e.question, e.status, e.answer, e.created_at, e.course_id, c.code, "
            "c.name AS course_name, count(a.student_id) AS askers "
            "FROM escalations e LEFT JOIN courses c ON c.id = e.course_id "
            "JOIN escalation_askers a ON a.escalation_id = e.id "
            "WHERE e.target_user_id = %s AND (%s = 'all' OR e.status = %s) "
            "GROUP BY e.id, c.code, c.name ORDER BY e.id DESC",
            (user["id"], status, status)).fetchall()


@app.post("/api/escalations/{escalation_id}/answer")
def answer(escalation_id: int, body: Answer, tasks: BackgroundTasks, user: dict = Depends(staff)):
    text = body.answer.strip()
    if not text:
        raise HTTPException(422, "กรุณาพิมพ์คำตอบ")
    with db.connect() as conn:
        try:
            done = pipeline.answer_escalation(conn, user["id"], escalation_id, text)
        except ValueError as exc:
            raise HTTPException(409, str(exc))
    tasks.add_task(_notify_askers, escalation_id)
    return done | {"message": persona.delivery_note(done)}


@app.get("/api/stats/course/{course_id}")
def stats(course_id: int, user: dict = Depends(teacher)):
    with db.connect() as conn:
        _owned_course(conn, course_id, user)
        rows = conn.execute(
            "SELECT meta->>'source' AS source, count(*) AS n FROM messages "
            "WHERE course_id = %s AND role = 'assistant' GROUP BY 1", (course_id,)).fetchall()
    counts = {r["source"]: r["n"] for r in rows}
    result = {"ai": counts.get("rag", 0) + counts.get("general", 0),
              "kb": counts.get("kb", 0), "escalated": counts.get("escalated", 0)}
    return {"total": sum(result.values())} | result


# ต้องอยู่ท้ายสุด ไม่งั้นจะบังเส้นทาง /api
class WebFiles(StaticFiles):
    """ให้เบราว์เซอร์ถามเซิร์ฟเวอร์ทุกครั้งว่าไฟล์หน้าเว็บเปลี่ยนหรือยัง (ไม่เปลี่ยนจะได้ 304 ไม่โหลดซ้ำ)"""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", WebFiles(directory=config.FRONTEND_DIR, html=True), name="web")
