"""จุดบันทึกข้อมูลเดโม และคืนค่ากลับ (ไม่เรียก AI จึงเร็วและไม่เสียค่าใช้จ่าย)

เก็บสำเนาตารางไว้ใน schema demo_snapshot ของฐานข้อมูลเดียวกัน
บัญชีรับแจ้งเตือน กุญแจ และตัวนับการใช้งานไม่ถูกย้อน
"""

# เรียงตามลำดับที่ต้องใส่กลับ (ตารางที่ถูกอ้างถึงมาก่อน)
TABLES = ["users", "courses", "enrollments", "documents", "document_files", "chunks", "conversations", "messages",
          "knowledge_qa", "escalations", "escalation_askers", "quizzes", "lesson_links", "ta_files"]
SERIAL = ["users", "courses", "documents", "chunks", "conversations", "messages", "knowledge_qa", "escalations",
          "quizzes", "lesson_links", "ta_files"]


def exists(conn) -> bool:
    return bool(conn.execute("SELECT to_regclass('demo_snapshot.users') AS t").fetchone()["t"])


def save(conn) -> dict:
    """บันทึกสภาพปัจจุบันเป็นจุดเริ่มต้นของเดโม"""
    with conn.transaction():
        conn.execute("DROP SCHEMA IF EXISTS demo_snapshot CASCADE")
        conn.execute("CREATE SCHEMA demo_snapshot")
        for table in TABLES:
            conn.execute(f"CREATE TABLE demo_snapshot.{table} AS TABLE public.{table}")
    return {t: conn.execute(f"SELECT count(*) AS n FROM demo_snapshot.{t}").fetchone()["n"]
            for t in ("users", "documents", "messages")}


def restore(conn) -> None:
    with conn.transaction():
        subscriptions = conn.execute("SELECT endpoint, user_id FROM push_subscriptions").fetchall()
        conn.execute(f"TRUNCATE {', '.join(TABLES)} CASCADE")
        for table in TABLES:
            columns = ", ".join(r["column_name"] for r in conn.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'demo_snapshot' "
                "AND table_name = %s ORDER BY ordinal_position", (table,)))
            conn.execute(f"INSERT INTO public.{table} ({columns}) SELECT {columns} FROM demo_snapshot.{table}")
        for table in SERIAL:
            conn.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                         f"coalesce((SELECT max(id) FROM {table}), 0) + 1, false)")
        for row in subscriptions:
            conn.execute("INSERT INTO push_subscriptions (endpoint, user_id) SELECT %s, %s "
                         "WHERE EXISTS (SELECT 1 FROM users WHERE id = %s) ON CONFLICT DO NOTHING",
                         (row["endpoint"], row["user_id"], row["user_id"]))
