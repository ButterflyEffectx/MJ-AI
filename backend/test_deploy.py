"""ทดสอบการป้องกันตอน deploy: รหัสเข้าเว็บ โควตา พื้นที่ และจุดบันทึกเดโม (ให้รันผ่าน test_all.sh)

เปิดเซิร์ฟเวอร์อีกตัวที่ตั้งค่าเหมือนบน Render บนฐานข้อมูลทดสอบเดียวกัน
"""
import os
import subprocess
import sys
import time

import httpx

from app import db

PORT = 8123
SITE = f"http://127.0.0.1:{PORT}"
BASE = SITE + "/api"
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


env = os.environ | {"ACCESS_CODE": "รหัส-ทดสอบ 99", "ADMIN_CODE": "admin-secret-1", "AI_PER_MINUTE": "6",
                    "AI_PER_DAY": "0", "STORAGE_LIMIT_MB": "3", "MAX_UPLOAD_MB": "2", "JWT_SECRET": "x" * 40}
server = subprocess.Popen(["uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"], env=env)
try:
    for _ in range(60):
        try:
            httpx.get(f"{BASE}/health", timeout=1)
            break
        except httpx.HTTPError:
            time.sleep(0.5)
    conn = db.connect()
    db.clear_activity(conn)
    conn.execute("DROP SCHEMA IF EXISTS demo_snapshot CASCADE")
    conn.execute("DELETE FROM app_settings WHERE key LIKE 'usage:%%'")
    code = {"X-Access-Code": "%E0%B8%A3%E0%B8%AB%E0%B8%B1%E0%B8%AA-%E0%B8%97%E0%B8%94%E0%B8%AA%E0%B8%AD%E0%B8%9A%2099"}

    check("health ไม่ต้องใช้รหัส (ใช้ ping กันหลับ)", httpx.get(f"{BASE}/health").status_code == 200)
    check("หน้าเว็บโหลดได้โดยไม่มีรหัส", httpx.get(SITE + "/").status_code == 200)
    for path in ("/auth/demo-accounts", "/public/courses", "/demo/status"):
        check(f"ไม่มีรหัส เข้า {path} ไม่ได้", httpx.get(BASE + path).status_code == 403)
    body = {"username": "teacher1", "password": "demo1234"}
    check("ไม่มีรหัส ล็อกอินไม่ได้", httpx.post(f"{BASE}/auth/login", json=body).status_code == 403)
    check("รหัสถูก (ภาษาไทยได้) เข้าได้", httpx.get(f"{BASE}/auth/demo-accounts", headers=code).status_code == 200)

    def login(username):
        res = httpx.post(f"{BASE}/auth/login", headers=code, json={"username": username, "password": "demo1234"})
        return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=120)

    t1, s1 = login("teacher1"), login("student1")
    check("ล็อกอินแล้วใช้ต่อได้ด้วย token", t1.get("/me").json()["max_upload_mb"] == 2)
    course = conn.execute("SELECT id FROM courses WHERE code = 'DEMO-301'").fetchone()["id"]

    big = b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024 + 10)
    check("ไฟล์เกินขนาดไม่รับ", t1.post(f"/courses/{course}/documents", files={"file": ("a.pdf", big)}).status_code == 413)
    conn.execute("INSERT INTO conversations (student_id) SELECT id FROM users WHERE username = 'teacher1'")
    conn.execute("INSERT INTO ta_files (conversation_id, name, content, data) "
                 "SELECT max(id), 'x', 'x', decode(repeat('00', 3 * 1024 * 1024), 'hex') FROM conversations")
    check("พื้นที่เต็มแล้วไม่รับไฟล์เพิ่ม",
          t1.post(f"/courses/{course}/documents", files={"file": ("a.pdf", b"%PDF-1.4 small")}).status_code == 413)
    db.clear_activity(conn)

    codes = [s1.post("/chat", json={"question": "สวัสดีครับ", "course_id": course}).status_code for _ in range(8)]
    check("ถามถี่เกินโควตาถูกพัก", codes[:6] == [200] * 6 and codes[-1] == 429, str(codes))

    # จุดบันทึกเดโม
    check("ยังไม่มีจุดบันทึก คืนค่าไม่ได้", httpx.get(f"{BASE}/demo/status", headers=code).json() == {"reset": False}
          and httpx.post(f"{BASE}/demo/reset", headers=code).status_code == 404)
    check("รหัสทีมผิด บันทึกจุดไม่ได้", httpx.post(f"{BASE}/demo/snapshot", headers={"X-Admin-Code": "nope"}).status_code == 403
          and httpx.post(f"{BASE}/demo/snapshot", headers=code).status_code == 403)
    before = conn.execute("SELECT (SELECT count(*) FROM messages) m, (SELECT count(*) FROM documents) d").fetchone()
    saved = httpx.post(f"{BASE}/demo/snapshot", headers={"X-Admin-Code": "admin-secret-1"})
    check("บันทึกจุดเดโมได้", saved.status_code == 200 and saved.json()["messages"] == before["m"], saved.text[:80])
    conn.execute("DELETE FROM documents WHERE course_id = %s", (course,))
    conn.execute("INSERT INTO messages (student_id, role, content) SELECT id, 'user', 'กรรมการพิมพ์เล่น' FROM users WHERE username='student1'")
    conn.execute("UPDATE courses SET name = 'แก้ชื่อเล่น' WHERE id = %s", (course,))
    check("ไม่มีรหัสเข้าเว็บ คืนค่าไม่ได้", httpx.post(f"{BASE}/demo/reset").status_code == 403)
    check("คืนค่าได้", httpx.post(f"{BASE}/demo/reset", headers=code).status_code == 200)
    after = conn.execute("SELECT (SELECT count(*) FROM messages) m, (SELECT count(*) FROM documents) d").fetchone()
    check("ข้อมูลกลับเป็นจุดบันทึก", dict(after) == dict(before) and conn.execute(
        "SELECT name FROM courses WHERE id = %s", (course,)).fetchone()["name"] != "แก้ชื่อเล่น", f"{dict(before)} {dict(after)}")
    check("เนื้อหาเอกสารและการค้นหากลับมา", conn.execute(
        "SELECT count(*) AS n FROM chunks WHERE course_id = %s", (course,)).fetchone()["n"] > 0)
    new = conn.execute("INSERT INTO conversations (student_id) SELECT id FROM users WHERE username='student1' RETURNING id").fetchone()["id"]
    check("เลขลำดับต่อได้ถูกหลังคืนค่า", new > 0)
    check("token เดิมยังใช้ได้หลังคืนค่า", s1.get("/me").status_code == 200)

    wrong = [httpx.get(f"{BASE}/public/courses", headers={"X-Access-Code": f"x{i}"}).status_code for i in range(12)]
    check("เดารหัสเข้าเว็บรัวๆ ถูกพัก", wrong[0] == 403 and wrong[-1] == 429, str(wrong))
    conn.execute("DROP SCHEMA IF EXISTS demo_snapshot CASCADE")
    db.clear_activity(conn)
finally:
    server.terminate()
    server.wait(timeout=10)

print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
