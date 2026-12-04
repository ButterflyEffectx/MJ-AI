"""แปลงไฟล์ของอาจารย์ (PDF, PPTX, รูปภาพ) เป็นข้อความรายหน้าแล้วตัดเป็นท่อน

หน้าที่ไม่มีข้อความให้คัดลอก (สแกน ภาพถ่าย สไลด์ที่เป็นรูป) ให้โมเดลถอดข้อความจากภาพ
"""
import logging
import posixpath
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from xml.etree import ElementTree

import pymupdf

from . import heavy

log = logging.getLogger("mj.ingest")

CHUNK_SIZE = 800
OVERLAP = 150
MAX_IMAGE_SIDE = 2400   # ย่อก่อนส่งให้โมเดล ไฟล์ต้นฉบับใหญ่แค่ไหนก็ได้
THUMB_SIDE = 640
SCANNED_TEXT = 30       # หน้า PDF ที่มีข้อความน้อยกว่านี้และมีรูป ถือว่าเป็นหน้าสแกน
PICTURE_SLIDE_TEXT = 40
NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
UNSUPPORTED = "รองรับ PDF, PPTX, JPG และ PNG (ไฟล์ .ppt รุ่นเก่าให้บันทึกเป็น .pptx ก่อน)"


def split_text(text: str) -> list[str]:
    """ตัดราว 800 ตัวอักษร ซ้อนกัน 150 โดยพยายามตัดที่ท้ายบรรทัดหรือช่องว่าง"""
    chunks, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            cut = max(text.rfind("\n", start + CHUNK_SIZE // 2, end),
                      text.rfind(" ", start + CHUNK_SIZE // 2, end))
            if cut > 0:
                end = cut
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = end - OVERLAP
    return [c for c in chunks if c]


def detect(source: str | bytes) -> str | None:
    """ดูชนิดจากเนื้อไฟล์ ไม่เชื่อนามสกุล คืน 'pdf' 'pptx' 'image' หรือ None"""
    if isinstance(source, bytes):
        head = source[:8]
    else:
        with open(source, "rb") as f:
            head = f.read(8)
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        return "image"
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(BytesIO(source) if isinstance(source, bytes) else source) as z:
                return "pptx" if "ppt/presentation.xml" in z.namelist() else None
        except zipfile.BadZipFile:
            return None
    return None


def free_cache() -> None:
    """MuPDF เก็บรูปที่ถอดแล้วค้างไว้ได้หลายร้อย MB สไลด์ที่เป็นรูปความละเอียดสูงจึงทำเครื่อง 512 MB ล่ม"""
    pymupdf.TOOLS.store_shrink(100)


def _jpeg(pix: pymupdf.Pixmap) -> bytes:
    if pix.colorspace and pix.colorspace.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    while max(pix.width, pix.height) > MAX_IMAGE_SIDE:
        pix.shrink(1)  # ลดครึ่งหนึ่ง
    return pix.tobytes("jpeg")


def _pdf_pages(pdf) -> tuple[dict, list]:
    texts, pictures = {}, []
    for number, page in enumerate(pdf, start=1):
        text = page.get_text("text").strip()
        texts[number] = text
        if len(text) < SCANNED_TEXT and page.get_images():
            zoom = min(2.0, MAX_IMAGE_SIDE / max(page.rect.width, page.rect.height))
            pictures.append((number, _jpeg(page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)))))
        free_cache()
    return texts, pictures


def _relations(z: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """{rId: (ชนิด, path ในไฟล์)} ของส่วนหนึ่งใน pptx"""
    folder, name = posixpath.split(part)
    path = f"{folder}/_rels/{name}.rels"
    if path not in z.namelist():
        return {}
    return {r.get("Id"): (r.get("Type", "").rsplit("/", 1)[-1],
                          posixpath.normpath(posixpath.join(folder, r.get("Target", ""))).lstrip("/"))
            for r in ElementTree.fromstring(z.read(path)) if r.get("TargetMode") != "External"}


def _pptx_pages(z: zipfile.ZipFile) -> tuple[dict, list]:
    """ข้อความรายสไลด์ตามลำดับที่นำเสนอ ไม่อ่านโน้ตผู้บรรยาย (อาจมีเฉลยของอาจารย์)"""
    main = "ppt/presentation.xml"
    relations = _relations(z, main)
    order = [relations[s.get(f"{{{NS['r']}}}id")][1]
             for s in ElementTree.fromstring(z.read(main)).findall("p:sldIdLst/p:sldId", NS)]
    texts, pictures = {}, []
    for number, part in enumerate(order, start=1):
        root = ElementTree.fromstring(z.read(part))
        lines = ("".join(t.text or "" for t in p.findall(".//a:t", NS)) for p in root.iter(f"{{{NS['a']}}}p"))
        texts[number] = "\n".join(line for line in lines if line.strip())
        if len(texts[number]) >= PICTURE_SLIDE_TEXT:
            continue
        images = [path for kind, path in _relations(z, part).values()
                  if kind == "image" and path.lower().endswith((".png", ".jpg", ".jpeg"))
                  and path in z.namelist() and z.getinfo(path).file_size > 15_000]  # ข้ามไอคอน
        for path in images[:3]:
            try:
                pictures.append((number, _jpeg(pymupdf.Pixmap(z.read(path)))))
            except Exception as exc:  # รูปเสียหนึ่งรูปไม่ควรทำให้ทั้งไฟล์พัง
                log.warning("อ่านรูปในสไลด์ %s ไม่ได้: %s", number, exc)
    return texts, pictures


def _small(pix: pymupdf.Pixmap) -> bytes:
    if pix.colorspace and pix.colorspace.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    scale = THUMB_SIDE / max(pix.width, pix.height)
    if scale < 1:
        pix = pymupdf.Pixmap(pix, round(pix.width * scale), round(pix.height * scale))
    return pix.tobytes("jpeg", jpg_quality=75)


def thumbnail(source: str) -> bytes | None:
    try:
        return heavy.run("work", _thumbnail, source)
    except Exception as exc:
        log.warning("ทำภาพหน้าแรกไม่ได้: %s", exc)
        return None


def _thumbnail(source: str) -> bytes | None:
    """ภาพหน้าแรกสำหรับแสดงในรายการ ทำไม่ได้คืน None (หน้าเว็บจะแสดงข้อความแทน)

    PPTX ใช้ภาพตัวอย่างที่โปรแกรมนำเสนอบันทึกไว้ในไฟล์ ซึ่งบางไฟล์ไม่มี
    """
    try:
        kind = detect(source)
        if kind == "pdf":
            with pymupdf.open(source) as pdf:
                page = pdf[0]
                zoom = THUMB_SIDE / max(page.rect.width, page.rect.height)
                image = _small(page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)))
            free_cache()
            return image
        if kind == "image":
            return _small(pymupdf.Pixmap(source))
        if kind == "pptx":
            with zipfile.ZipFile(source) as z:
                name = next((n for n in z.namelist() if n.lower() in
                             ("docprops/thumbnail.jpeg", "docprops/thumbnail.jpg", "docprops/thumbnail.png")), None)
                return _small(pymupdf.Pixmap(z.read(name))) if name else None
    except Exception as exc:
        log.warning("ทำภาพหน้าแรกไม่ได้: %s", exc)
    return None


def work_pages(path: str, max_pages: int) -> tuple[list[bytes], str, int]:
    """ไฟล์วิธีทำของนักศึกษา คืน (ภาพ JPEG, ข้อความ, จำนวนหน้าทั้งหมด)"""
    kind = detect(path)
    if kind == "image":
        return [_jpeg(pymupdf.Pixmap(path))], "", 1
    if kind == "pptx":
        with zipfile.ZipFile(path) as z:
            texts, pictures = _pptx_pages(z)
        return [image for _, image in pictures[:max_pages]], "\n".join(texts[n] for n in sorted(texts)[:max_pages]), len(texts)
    if kind != "pdf":
        raise ValueError(UNSUPPORTED)
    images = []
    with pymupdf.open(path) as pdf:
        total = pdf.page_count
        for number in range(min(total, max_pages)):
            page = pdf[number]
            zoom = min(2.5, 1600 / max(page.rect.width, page.rect.height))
            images.append(_jpeg(page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))))
            free_cache()
    return images, "", total


def read_pages(source: str | bytes) -> tuple[dict, list]:
    """ข้อความรายหน้า และภาพ JPEG ของหน้าที่ต้องให้โมเดลถอดข้อความ"""
    kind = detect(source)
    if kind == "pdf":
        opened = (pymupdf.open(stream=source, filetype="pdf") if isinstance(source, bytes)
                  else pymupdf.open(source))
        with opened as pdf:
            texts, pictures = _pdf_pages(pdf)
    elif kind == "pptx":
        with zipfile.ZipFile(BytesIO(source) if isinstance(source, bytes) else source) as z:
            texts, pictures = _pptx_pages(z)
    elif kind == "image":
        texts, pictures = {1: ""}, [(1, _jpeg(pymupdf.Pixmap(source)))]
    else:
        raise ValueError(UNSUPPORTED)
    return texts, pictures


def pdf_deck(data: bytes, max_pages: int, width: int) -> list[dict]:
    """ข้อความและภาพของทุกหน้า สำหรับรีวิวสไลด์"""
    pages = []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for number, page in enumerate(pdf, start=1):
            if number > max_pages:
                break
            zoom = min(2.0, width / page.rect.width)
            pages.append({"page": number, "text": page.get_text("text").strip(),
                          "image": page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("jpeg", jpg_quality=75)})
            free_cache()
    return pages


def extract_chunks(source: str | bytes, progress=lambda text: None) -> list[tuple[int, str]]:
    """รับ path หรือเนื้อไฟล์ คืน [(เลขหน้าหรือสไลด์, ข้อความ)]"""
    from . import llm
    texts, pictures = heavy.run("work", read_pages, source)
    if pictures:
        progress(f"อ่านข้อความจากภาพ 0/{len(pictures)}")
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {pool.submit(llm.read_image, image): number for number, image in pictures}
            found = {}
            for done, job in enumerate(as_completed(jobs), start=1):
                found[job] = job.result()
                progress(f"อ่านข้อความจากภาพ {done}/{len(pictures)}")
        for job, number in jobs.items():  # ต่อท้ายตามลำดับเดิม
            texts[number] = f"{texts[number]}\n{found[job]}".strip()
    return [(number, chunk) for number, text in sorted(texts.items()) for chunk in split_text(text.strip())]
