"""ทดสอบรับไฟล์ PPTX รูปภาพ PDF สแกน ไฟล์ใหญ่ และการลบ (ให้รันผ่าน test_all.sh)"""
import io
import sys
import time
import zipfile

import httpx
import pymupdf

from app import db

BASE = "http://127.0.0.1:8000/api"
results = []
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def check(name, ok, extra=""):
    results.append(bool(ok))
    print(f"{'ผ่าน' if ok else 'ไม่ผ่าน'} {name} {extra}")


def login(username):
    res = httpx.post(f"{BASE}/auth/login", json={"username": username, "password": "demo1234"})
    return httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {res.json()['token']}"}, timeout=300)


def picture(text: str) -> bytes:
    """ภาพ PNG ที่มีข้อความ (คัดลอกไม่ได้)"""
    doc = pymupdf.open()
    page = doc.new_page(width=900, height=500)
    page.insert_textbox(pymupdf.Rect(40, 40, 860, 460), text, fontsize=34)
    return page.get_pixmap(dpi=110).tobytes("png")


def pptx() -> bytes:
    def slide(*lines):
        body = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in lines)
        return f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>{body}</p:spTree></p:cSld></p:sld>'

    def rels(*items):
        return ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                + "".join(f'<Relationship Id="{i}" Type="{R}/{kind}" Target="{target}"/>' for i, kind, target in items)
                + "</Relationships>")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        # ลำดับนำเสนอกลับด้านกับชื่อไฟล์ เพื่อตรวจว่าใช้ลำดับจริง
        z.writestr("ppt/presentation.xml", f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>'
                   '<p:sldId id="256" r:id="rId2"/><p:sldId id="257" r:id="rId1"/></p:sldIdLst></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels",
                   rels(("rId1", "slide", "slides/slide1.xml"), ("rId2", "slide", "slides/slide2.xml")))
        z.writestr("ppt/slides/slide2.xml", slide(
            "ดัชนีในฐานข้อมูล MongoDB", "คำสั่ง createIndex ใช้สร้างดัชนีเพื่อให้ค้นหาเร็วขึ้น"))
        z.writestr("ppt/slides/slide1.xml", slide(""))
        z.writestr("ppt/slides/_rels/slide1.xml.rels", rels(("rId1", "image", "../media/image1.png")))
        z.writestr("ppt/media/image1.png", picture(
            "Sharding splits data across many servers.\nThe shard key decides where each document goes.\n"
            "Replica sets keep copies for failover."))
    return buffer.getvalue()


def scanned_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=900, height=500)
    page.insert_image(page.rect, stream=picture("Aggregation pipeline stages:\n$match filters documents\n$group sums values"))
    return doc.tobytes()


teacher, other, student = login("teacher1"), login("teacher2"), login("student1")
conn = db.connect()
course = conn.execute("SELECT id FROM courses WHERE code = 'DEMO-301'").fetchone()["id"]
made = []


def send(name, data):
    started = time.time()
    res = teacher.post(f"/courses/{course}/documents", files={"file": (name, data)})
    if res.status_code != 202:
        return {"status": f"HTTP {res.status_code}"}, ""
    doc_id = res.json()["id"]
    made.append(doc_id)
    for _ in range(300):
        doc = next(d for d in teacher.get(f"/courses/{course}/documents").json() if d["id"] == doc_id)
        if doc["status"] != "processing":
            break
        time.sleep(1)
    text = " ".join(r["content"] for r in conn.execute(
        "SELECT content FROM chunks WHERE document_id = %s ORDER BY page, id", (doc_id,)))
    print(f"  {name}: {doc['status']} {time.time() - started:.1f}s {doc.get('error') or ''}")
    return doc, text


doc, text = send("slides.pptx", pptx())
check("PPTX อ่านข้อความตามลำดับสไลด์", doc["status"] == "ready" and text.find("createIndex") >= 0
      and text.find("createIndex") < text.lower().find("shard"), text[:80])
check("PPTX สไลด์ที่เป็นรูปถูกถอดข้อความ", "shard key" in text.lower() and doc["pages"] == 2)
check("ชื่อเอกสารตัดนามสกุล", doc["title"] == "slides")
check("PPTX ที่ไม่มีภาพตัวอย่างในไฟล์ ใช้ข้อความแทน", not doc["has_thumbnail"] and "createIndex" in doc["snippet"])
doc, text = send("board.png", picture("Replication keeps the same data on several servers"))
check("รูป PNG ถูกถอดข้อความ", doc["status"] == "ready" and "several servers" in text.lower(), text[:80])
thumb = teacher.get(f"/documents/{doc['id']}/thumbnail").json()
check("มีภาพหน้าแรก", doc["has_thumbnail"] and thumb["src"].startswith("data:image/jpeg;base64,"))
check("อาจารย์วิชาอื่นดูภาพไม่ได้", other.get(f"/documents/{doc['id']}/thumbnail").status_code == 404)
check("นักศึกษาดูภาพไม่ได้", student.get(f"/documents/{doc['id']}/thumbnail").status_code == 403)
jpeg = pymupdf.Pixmap(picture("Indexes make queries faster")).tobytes("jpeg")
doc, text = send("photo.JPEG", jpeg)
check("รูป JPEG ถูกถอดข้อความ", doc["status"] == "ready" and "queries faster" in text.lower())
doc, text = send("scan.pdf", scanned_pdf())
check("PDF สแกนถูกถอดข้อความ", doc["status"] == "ready" and "$match" in text, text[:80])
big = pymupdf.open()
big.new_page().insert_text((50, 80), "A large file about database backup and restore with mongodump.")
big.embfile_add("blob.bin", bytes(range(256)) * 60_000)  # ราว 15 MB
data = big.tobytes()
doc, text = send("big.pdf", data)
check("ไฟล์เกิน 10 MB รับได้", doc["status"] == "ready" and "mongodump" in text, f"{len(data) / 1e6:.1f} MB {doc['status']}")
doc, _ = send("broken.pdf", b"%PDF-1.7 broken")
check("ไฟล์เสียขึ้นสถานะอ่านไม่สำเร็จพร้อมเหตุผล", doc["status"] == "failed" and doc["error"], doc.get("error"))
check("ไฟล์ zip ที่ไม่ใช่ PPTX ไม่รับ", teacher.post(
    f"/courses/{course}/documents", files={"file": ("a.pptx", b"PK\x03\x04junk")}).status_code == 415)
check("อาจารย์วิชาอื่นลบไม่ได้", other.delete(f"/documents/{made[0]}").status_code == 404)
check("นักศึกษาลบไม่ได้", student.delete(f"/documents/{made[0]}").status_code == 403)
codes = [teacher.delete(f"/documents/{d}").status_code for d in made]
left = conn.execute("SELECT count(*) AS n FROM chunks WHERE document_id = ANY(%s)", (made,)).fetchone()["n"]
check("อาจารย์เจ้าของลบได้ เนื้อหาหายด้วย", set(codes) == {200} and left == 0)

print(f"\nผ่าน {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
