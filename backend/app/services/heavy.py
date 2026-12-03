"""งาน PDF ที่กิน CPU ทำในโปรเซสแยก

MuPDF ถอดรูปความละเอียดสูงโดยไม่ปล่อยโปรเซสเป็นเวลาหลายวินาที บนเครื่องฟรีที่ CPU น้อย
เว็บจึงตอบ health check ไม่ทันและถูกรีสตาร์ตกลางคัน
"""
import multiprocessing
import os
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

_pools: dict[str, ProcessPoolExecutor] = {}
_lock = threading.Lock()


def _lower_priority() -> None:
    os.nice(10)  # ให้โปรเซสของเว็บได้ CPU ก่อน


def run(lane: str, func, *args):
    """lane แยกคิว: 'work' อ่านไฟล์ที่ใช้เวลานาน 'view' เปิดอ่านทีละหน้าจะได้ไม่ต้องรอ"""
    with _lock:
        pool = _pools.get(lane)
        if pool is None:
            pool = _pools[lane] = ProcessPoolExecutor(
                1, mp_context=multiprocessing.get_context("spawn"), initializer=_lower_priority)
    try:
        return pool.submit(func, *args).result()
    except BrokenProcessPool:
        with _lock:
            if _pools.get(lane) is pool:
                del _pools[lane]
        raise ValueError("อ่านไฟล์ไม่สำเร็จ ไฟล์อาจใหญ่หรือซับซ้อนเกินไป")
