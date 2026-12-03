"""ทดสอบแผนที่เชื่อมบทข้ามวิชา พัฒนาการ และความเป็นส่วนตัว (ล้างข้อมูล ให้รันผ่าน test_all.sh)"""
import sys

import httpx
from psycopg.types.json import Jsonb

from app import db
from app.services import links, pipeline, privacy, quiz

BASE = "http://127.0.0.1:8000/api"
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=120)


conn = db.connect()
db.clear_activity(conn)
users = {u["username"]: u for u in conn.execute("SELECT * FROM users")}
courses = {c["code"]: c["id"] for c in conn.execute("SELECT * FROM courses")}
c301, c302, c101 = courses["DEMO-301"], courses["DEMO-302"], courses["DEMO-101"]
me, friend = users["student1"], users["student2"]
everything = list(courses.values())
sides = links.for_courses(conn, everything)
pairs = {(s["course_id"], s["other_course_id"]) for s in sides}
check("เชื่อมสมองกลกับเว็บได้ทั้งสองทิศ", (c301, c302) in pairs and (c302, c301) in pairs, str(pairs))
check("ไม่เชื่อมวิชาภาษาอังกฤษ", not any(c101 in p for p in pairs))

meta = pipeline.chat(conn, me, "ช่วยติวเรื่อง Interrupt หน่อย", c301)["meta"]
bridge = meta.get("bridge") or {}
check("ถาม interrupt แล้วพี่ทักวิชาเว็บ", bridge.get("other_course_id") == c302, str(bridge.get("concept")))
check("ทักแล้วไม่ซ้ำชิปเชื่อมวิชาเดิม", not any(c["course_id"] == c302 for c in meta.get("cross_links", [])))
meta = pipeline.chat(conn, me, "อธิบาย interrupt อีกรอบได้มั้ยครับ", c301)["meta"]
check("เรื่องเดิมทักครั้งเดียว", "bridge" not in meta)
db.clear_activity(conn)
meta = pipeline.chat(conn, me, "ตัวต้านทาน pull-up ของปุ่มกดมีไว้ทำไม", c301)["meta"]
check("คำถามนอกแนวคิดที่เชื่อมไม่ทัก", "bridge" not in meta, str(meta.get("bridge", {}).get("concept")))
db.clear_activity(conn)
meta = pipeline.chat(conn, friend, "ช่วยติวเรื่อง Interrupt หน่อย", c301)["meta"]
check("คนที่ไม่ได้ลงวิชาเว็บไม่ถูกทักถึงวิชาเว็บ", "bridge" not in meta and meta["source"] == "rag", meta["source"])


# ผลข้อฝึกจำลอง: อ่อนสมองกล ถนัดเว็บ
def take(course_id, wrong: int, topic="Interrupt", text="ISR ถูกเรียกเมื่อใด"):
    chapter = quiz.chapters_of(conn, course_id)[0][0]
    page = next(s["page"] for s in sides if s["course_id"] == course_id)
    questions = [{"question": f"{text} (ข้อ {i})", "choices": list("abcd"), "answer_index": 0, "explanation": "-",
                  "page": page, "topic": topic, "skill": "ความเข้าใจ"} for i in range(5)]
    quiz_id = conn.execute(
        "INSERT INTO quizzes (student_id, course_id, chapter_key, chapter_title, questions) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (me["id"], course_id, chapter["key"], chapter["title"], Jsonb(questions))).fetchone()["id"]
    for i in range(5):
        quiz.answer(conn, me, quiz_id, i, 1 if i < wrong else 0)


db.clear_activity(conn)
take(c302, 0)
take(c301, 3)
result = conn.execute("SELECT meta FROM messages WHERE meta->>'source' = 'quiz_result' ORDER BY id DESC").fetchone()
bridge = result["meta"].get("bridge") or {}
check("ผลควิซอ่อน interrupt ชี้วิชาที่ถนัด", bridge.get("other_course_id") == c302 and bridge.get("strength") == "5/5",
      str(bridge))
take(c301, 1, "GPIO Interrupt", "เมื่อเกิด GPIO interrupt ซีพียูมีลำดับการทำงานอย่างไร")
result = conn.execute("SELECT meta FROM messages WHERE meta->>'source' = 'quiz_result' ORDER BY id DESC").fetchone()
check("ผิดเรื่องลำดับการทำงานของ interrupt ก็ทัก", "bridge" in result["meta"])
take(c301, 1, "พื้นฐาน GPIO", "ตัวต้านทาน pull-up ทำให้ขาอ่านค่าอะไรเมื่อปล่อยปุ่ม")
result = conn.execute("SELECT meta FROM messages WHERE meta->>'source' = 'quiz_result' ORDER BY id DESC").fetchone()
check("ผิดเรื่องอื่นในบทเดียวกันไม่ทัก", "bridge" not in result["meta"], str(result["meta"].get("bridge", {}).get("concept")))

s1, s2, t1, t2 = map(login, ["student1", "student2", "teacher1", "teacher2"])
data = {c["id"]: c for c in s1.get("/progress").json()}
attempts = data[c301]["chapters"][0]["attempts"]
check("พัฒนาการเก็บทุกครั้ง", [a["score"] for a in attempts] == [2, 4, 4], str(attempts))
check("พัฒนาการรวมตามแนวข้อ", data[c301]["skills"]["ความเข้าใจ"] == {"right": 10, "total": 15})
check("เพื่อนไม่เห็นผลของเรา",
      all(not ch["attempts"] for c in s2.get("/progress").json() for ch in c["chapters"]))
check("อาจารย์เรียกดูพัฒนาการรายคนไม่ได้", t1.get("/progress").status_code == 403)

# AI ตัดสินว่าควรเชื่อมไหม: คู่ที่ฝืนต้องไม่ผ่าน
good = next(x for x in sides if x["course_id"] == c301)
told = links.worthwhile(conn, good, "คำถามของน้อง: ช่วยอธิบาย interrupt ให้เห็นภาพหน่อย")
check("คู่ที่ช่วยได้จริง มีตัวอย่างให้เห็นภาพ", told and len(told["example"]) > 40, str(told and told["example"][:90]))
english = conn.execute("SELECT id FROM documents WHERE course_id = %s", (c101,)).fetchone()["id"]
forced = good | {"concept": "การรอสัญญาณ", "other_doc_id": english, "other_page": 1, "other_course": "ภาษาอังกฤษเพื่อการสื่อสาร", "other_course_id": c101}
check("คู่ที่ต้องฝืน ไม่เชื่อม", links.worthwhile(conn, forced, "คำถามของน้อง: interrupt ทำงานอย่างไร") is None)
check("หน้าอาจารย์ไม่มีเส้นทางจุดเชื่อมแล้ว", t1.get(f"/courses/{c301}/links").status_code == 404)

# ความเป็นส่วนตัว
raw = "ผมรหัส 6504101234 เบอร์ 081-234-5678 เมล a.b@mju.ac.th บัตร 1-2345-67890-12-3 ครับ"
safe = privacy.redact(raw)
check("ตัดรหัส เบอร์ อีเมล เลขบัตร", not any(x in safe for x in ("6504101234", "081", "@", "67890")), safe)
check("โจทย์ตัวเลขไม่ถูกตัด", privacy.redact("ADC 10 บิต อ่านได้ 1023 ที่ 3.3 โวลต์ 9600 baud 72000000 Hz")
      == "ADC 10 บิต อ่านได้ 1023 ที่ 3.3 โวลต์ 9600 baud 72000000 Hz")
sent = []
real = pipeline.llm.ask_json
pipeline.llm.ask_json = lambda system, user, *a, **k: (sent.append(user), real(system, user, *a, **k))[1]
pipeline.chat(conn, me, "ผมรหัส 6504101234 ช่วยอธิบาย GPIO หน่อยครับ", c301)
pipeline.llm.ask_json = real
check("ข้อความที่ส่งให้ AI ไม่มีรหัสและชื่อนักศึกษา",
      sent and not any("6504101234" in u or me["name"] in u for u in sent))
stored = conn.execute("SELECT content FROM messages WHERE role = 'user' ORDER BY id DESC").fetchone()["content"]
check("แชตของเจ้าของยังเก็บข้อความเดิม", "6504101234" in stored)

page = httpx.get(BASE.removesuffix("/api") + "/")
check("หน้าเว็บมี security headers", "default-src 'self'" in page.headers.get("content-security-policy", "")
      and page.headers.get("x-content-type-options") == "nosniff")
check("ข้อมูล API ไม่ถูกเก็บในแคช", s1.get("/me").headers.get("cache-control") == "no-store")
codes = [httpx.post(f"{BASE}/auth/login", json={"username": "nobody", "password": "x"}).status_code
         for _ in range(10)]
check("เดารหัสผ่านรัวๆ ถูกพัก", codes[0] == 401 and codes[-1] == 429, str(codes))

deleted = s1.delete("/me/data").json()
check("ลบข้อมูลของตัวเองได้", deleted["messages"] > 0 and deleted["quizzes"] == 4, str(deleted))
check("ลบแล้วไม่เหลือแชตและผล", s1.get("/chat/messages").json() == []
      and all(not ch["attempts"] for c in s1.get("/progress").json() for ch in c["chapters"]))
check("อาจารย์ใช้คำสั่งลบข้อมูลนักศึกษาไม่ได้", t1.delete("/me/data").status_code == 403)

db.clear_activity(conn)
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
