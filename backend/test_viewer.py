"""ทดสอบเปิดเอกสาร ดาวน์โหลด จุดแจ้งเตือน push และ PWA (ให้รันผ่าน test_all.sh)"""
import io
import sys
import zipfile

import httpx
import jwt
import pymupdf
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app import db
from app.services import library, push

BASE = "http://127.0.0.1:8000/api"
SITE = "http://127.0.0.1:8000"
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=120)


conn = db.connect()
db.clear_activity(conn)
s1, s2, t1, t2, admin = map(login, ["student1", "student2", "teacher1", "teacher2", "admin"])
courses = {c["code"]: c["id"] for c in conn.execute("SELECT * FROM courses")}
doc = {r["course_id"]: r["id"] for r in conn.execute("SELECT id, course_id FROM documents ORDER BY id DESC")}
d301, d302 = doc[courses["DEMO-301"]], doc[courses["DEMO-302"]]  # student2 ไม่ได้ลง 302

info = s1.get(f"/documents/{d301}/view").json()
check("นักศึกษาเปิดเอกสารวิชาที่ลงได้", info["kind"] == "pdf" and info["pages"] == 4 and info["has_file"], str(info.get("pages")))
page = s1.get(f"/documents/{d301}/pages/3")
check("ได้ภาพรายหน้า", page.status_code == 200 and page.headers["content-type"] == "image/jpeg" and len(page.content) > 5000)
check("หน้าที่ไม่มีได้ 404", s1.get(f"/documents/{d301}/pages/9").status_code == 404)
got = s1.get(f"/documents/{d301}/file")
check("ดาวน์โหลดไฟล์ต้นฉบับได้", got.content[:4] == b"%PDF" and "attachment" in got.headers["content-disposition"])
check("ไม่ได้ลงวิชา เปิดไม่ได้", all(s2.get(f"/documents/{d302}{p}").status_code == 404 for p in ("/view", "/pages/1", "/file")))
check("อาจารย์วิชาอื่นเปิดไม่ได้", t2.get(f"/documents/{d301}/file").status_code == 404)
check("ไม่ล็อกอินเปิดไม่ได้", httpx.get(f"{BASE}/documents/{d301}/file").status_code == 401)
listing = s1.get(f"/courses/{courses['DEMO-301']}/library").json()
check("รายการเอกสารของวิชา", [d["id"] for d in listing] == [d301])
check("รายการเอกสารวิชาที่ไม่ได้ลง ดูไม่ได้", s2.get(f"/courses/{courses['DEMO-302']}/library").status_code == 403)
conn.execute("CREATE TEMP TABLE kept AS SELECT * FROM document_files WHERE document_id = %s", (d301,))
conn.execute("DELETE FROM document_files WHERE document_id = %s", (d301,))
info = s1.get(f"/documents/{d301}/view").json()
check("เอกสารเก่าที่ไม่มีไฟล์ แสดงข้อความแทน", info["kind"] == "text" and not info["has_file"] and len(info["text"]) == 4)
check("ข้อความไม่ซ้ำส่วนที่ท่อนซ้อนกัน", info["text"][0]["text"].count("LOW หรือ HIGH") == 1)
check("ไม่มีไฟล์ ดาวน์โหลดไม่ได้พร้อมบอกเหตุ", s1.get(f"/documents/{d301}/file").status_code == 404)
conn.execute("INSERT INTO document_files SELECT * FROM kept")

# จุดแจ้งเตือน
check("เริ่มต้นไม่มีคำถามค้าง", t1.get("/escalations/count").json() == {"pending": 0})
s1.post("/chat", json={"question": "สอบกลางภาคสมองกลออกบทไหนบ้างครับ", "course_id": courses["DEMO-301"]})
check("มีคำถามส่งต่อแล้วตัวเลขขึ้น", t1.get("/escalations/count").json() == {"pending": 1})
check("อาจารย์อื่นไม่เห็นตัวเลขของเรา", t2.get("/escalations/count").json() == {"pending": 0})
check("นักศึกษาเรียกจำนวนไม่ได้", s1.get("/escalations/count").status_code == 403)

# push
good = "https://fcm.googleapis.com/fcm/send/abc123"
check("อาจารย์สมัครรับแจ้งเตือนได้", t1.post("/push/subscribe", json={"endpoint": good}).status_code == 200)
for bad in ("http://fcm.googleapis.com/x", "https://localhost/x", "https://fcm.googleapis.com.evil.test/x",
            "https://169.254.169.254/latest"):
    check(f"ปฏิเสธที่อยู่แปลก {bad[:40]}", t1.post("/push/subscribe", json={"endpoint": bad}).status_code == 422)
mine = "https://fcm.googleapis.com/fcm/send/student1"
check("นักศึกษาสมัครรับแจ้งเตือนของตัวเองได้", s1.post("/push/subscribe", json={"endpoint": mine}).status_code == 200)
check("ไม่ล็อกอินสมัครไม่ได้", httpx.post(f"{BASE}/push/subscribe", json={"endpoint": good}).status_code == 401)
check("ลบการสมัครของคนอื่นไม่ได้", s2.request("DELETE", "/push/subscribe", json={"endpoint": mine}).status_code == 200
      and conn.execute("SELECT count(*) AS n FROM push_subscriptions WHERE endpoint = %s", (mine,)).fetchone()["n"] == 1)
key = t1.get("/push/key").json()["key"]
check("กุญแจสาธารณะคงเดิม", key == t1.get("/push/key").json()["key"] and len(key) == 87)

sent = []
status = 201


def fake_post(url, **kwargs):
    sent.append((url, kwargs))
    return httpx.Response(status)


push.httpx.post = fake_post
teacher = conn.execute("SELECT id FROM users WHERE username = 'teacher1'").fetchone()["id"]
check("ส่ง push ถึงอุปกรณ์ของอาจารย์", push.notify(conn, teacher) == 1 and sent[0][0] == good)
headers = sent[0][1]["headers"]
token = headers["Authorization"].split("t=")[1].split(",")[0]
pem = conn.execute("SELECT value FROM app_settings WHERE key = 'vapid'").fetchone()["value"]
public = serialization.load_pem_private_key(pem.encode(), None).public_key()
claims = jwt.decode(token, public, algorithms=["ES256"], audience="https://fcm.googleapis.com")
check("ลายเซ็น VAPID ถูกต้อง", claims["sub"].startswith("mailto:") and "data" not in sent[0][1] and "json" not in sent[0][1])
student = conn.execute("SELECT id FROM users WHERE username = 'student1'").fetchone()["id"]
sent.clear()
check("ส่ง push คำตอบถึงเครื่องนักศึกษา", push.notify(conn, student) == 1 and sent[0][0] == mine)
status = 410
push.notify(conn, teacher)
push.notify(conn, student)
check("อุปกรณ์ที่ยกเลิกแล้วถูกลบ", conn.execute("SELECT count(*) AS n FROM push_subscriptions").fetchone()["n"] == 0)

# PWA
manifest = httpx.get(f"{SITE}/manifest.webmanifest")
check("manifest ถูกชนิดและมีไอคอนครบ", manifest.headers["content-type"].startswith("application/manifest+json")
      and all(httpx.get(SITE + i["src"]).status_code == 200 for i in manifest.json()["icons"]))
sw = httpx.get(f"{SITE}/sw.js")
check("service worker เสิร์ฟได้และไม่แคช /api", "javascript" in sw.headers["content-type"] and "startsWith('/api/')" in sw.text
      and "พี่เอ็มเจตอบแล้ว" in sw.text and "MJ AI" in manifest.text)

db.clear_activity(conn)
print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
