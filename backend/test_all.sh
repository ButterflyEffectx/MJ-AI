#!/bin/sh
# รันชุดทดสอบทั้งหมดบนฐานข้อมูลแยก (mj_test) ข้อมูลเดโมที่ใช้อยู่ไม่ถูกแตะ
#   docker compose run --rm backend sh test_all.sh
set -e
BASE="${DATABASE_URL%/*}"
python -c "
import psycopg
with psycopg.connect('$BASE/mj', autocommit=True) as c:
    c.execute('DROP DATABASE IF EXISTS mj_test WITH (FORCE)')
    c.execute('CREATE DATABASE mj_test')
"
export DATABASE_URL="$BASE/mj_test"
# ชุดทดสอบอ้างวิชาและเอกสารจำลองชุดนี้ ไม่ใช่ข้อมูลที่ใช้งานจริง
export SEED_FILE=seed_data_v2.json
python seed.py
uvicorn app.main:app --port 8000 --log-level warning > /tmp/server.log 2>&1 &
sleep 3
failed=0
for t in run_tests.py test_policy.py test_freshness.py test_quiz.py test_api.py test_links.py test_files.py test_notice.py test_viewer.py test_chats.py test_assistant.py test_slides.py test_deploy.py test_work.py test_plain_math.py; do
  echo "===== $t"
  python "$t" > /tmp/out.log 2>&1 || failed=1
  grep -E "ไม่ผ่าน|พลาด|ผ่าน [0-9]+/|Traceback|Error" /tmp/out.log || true
  echo "ข้อที่ผ่าน: $(grep -cE '^ผ่าน |>>> ผ่าน|  ผ่าน ' /tmp/out.log)"
  if [ "$t" = test_freshness.py ] && [ -n "$VERBOSE" ]; then cat /tmp/out.log; fi
  if [ "$t" = run_tests.py ]; then grep -E -A2 "^\[escalated\]" /tmp/out.log | grep -v "^meta" | head -4; fi
done
[ $failed = 0 ] && echo "ทุกชุดผ่าน" || { echo "มีชุดที่ไม่ผ่าน"; exit 1; }
