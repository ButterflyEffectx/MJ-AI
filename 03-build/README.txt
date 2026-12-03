MJ AI - วิธีรันระบบ
======================
สิ่งที่ต้องมี: Docker Desktop (ไม่ต้องลง Python หรือ Node)

1) คัดลอก .env.example เป็น .env แล้วใส่ GEMINI_API_KEY
2) ในโฟลเดอร์โปรเจกต์:
     docker compose up -d --build
     docker compose exec backend python seed.py
3) เปิด http://localhost:8000
   บัญชีเดโม: student1, student2, teacher1, teacher2 (รหัส demo1234)

เครื่องอื่นในเครือข่ายเดียวกัน: http://<IP ของเครื่องนี้>:8000   (ดู IP: ipconfig getifaddr en0)
หยุดระบบ:      docker compose down
ดู log:        docker compose logs -f backend

ทดสอบทั้งหมดบนฐานข้อมูลแยก (ไม่แตะข้อมูลเดโม)
     docker compose run --rm backend sh test_all.sh

เช็กความพร้อมของฐานข้อมูลและ AI
     docker compose exec backend python check.py
(ชุดทดสอบอื่นอ้างข้อมูลจำลองชุด v2 ให้รันผ่าน test_all.sh เท่านั้น)

กู้ฐานข้อมูลจากสำรอง (ทับข้อมูลปัจจุบัน)
     docker compose exec -T db psql -U mj -d mj < 03-build/db_backup/mj_demo_v4.sql
     docker compose restart backend
