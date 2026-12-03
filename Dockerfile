# อิมเมจสำหรับ deploy (Render): รวมหน้าเว็บไว้ในตัว ข้อมูลอยู่ในฐานข้อมูลภายนอกทั้งหมด
# เครื่องพัฒนายังใช้ docker compose ซึ่ง build จาก backend/Dockerfile เหมือนเดิม
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 FRONTEND_DIR=/frontend
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ /app/
COPY frontend/ /frontend/
RUN useradd --system app
USER app
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
