"""บทสนทนาแยกของนักศึกษา (หนึ่งแท็บในหน้าแชต = หนึ่งบทสนทนา)"""


def title_of(text: str) -> str:
    text = " ".join(text.split())
    return text[:40] + ("…" if len(text) > 40 else "")


def create(conn, student_id: int, title: str = "แชตใหม่") -> int:
    return conn.execute("INSERT INTO conversations (student_id, title) VALUES (%s,%s) RETURNING id",
                        (student_id, title)).fetchone()["id"]


def owned(conn, student_id: int, conversation_id: int) -> bool:
    return bool(conn.execute("SELECT 1 FROM conversations WHERE id = %s AND student_id = %s",
                             (conversation_id, student_id)).fetchone())


def current(conn, student_id: int) -> int:
    """บทสนทนาล่าสุด ถ้ายังไม่มีสร้างใหม่"""
    row = conn.execute("SELECT id FROM conversations WHERE student_id = %s ORDER BY id DESC LIMIT 1",
                       (student_id,)).fetchone()
    return row["id"] if row else create(conn, student_id)


def listing(conn, student_id: int) -> list[dict]:
    return conn.execute(
        "SELECT c.id, c.title, c.closed, coalesce(max(m.id), 0) AS last_id, "
        "coalesce(max(m.created_at), c.created_at) AS at, "
        "count(m.id) FILTER (WHERE m.role = 'teacher' AND m.id > c.seen_id) AS unread "
        "FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id "
        "WHERE c.student_id = %s GROUP BY c.id ORDER BY at DESC, c.id DESC", (student_id,)).fetchall()


def update(conn, student_id: int, conversation_id: int, closed: bool | None, seen: int | None) -> bool:
    """closed = ปิดหรือเปิดแท็บ, seen = อ่านถึงข้อความไหนแล้ว (ถอยหลังไม่ได้)"""
    return bool(conn.execute(
        "UPDATE conversations SET closed = coalesce(%s, closed), seen_id = greatest(seen_id, coalesce(%s, 0)) "
        "WHERE id = %s AND student_id = %s RETURNING id", (closed, seen, conversation_id, student_id)).fetchone())


def notifications(conn, student_id: int) -> list[dict]:
    """คำตอบจากอาจารย์ที่ยังไม่ได้เปิดอ่าน"""
    return conn.execute(
        "SELECT m.id, m.conversation_id, c.title, k.name AS course_name, left(m.content, 120) AS content, "
        "m.created_at AS at FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "LEFT JOIN courses k ON k.id = m.course_id "
        "WHERE m.student_id = %s AND m.role = 'teacher' AND m.id > c.seen_id ORDER BY m.id DESC LIMIT 30",
        (student_id,)).fetchall()


def adopt_old_messages(conn) -> None:
    """ข้อความที่มีอยู่ก่อนมีแท็บ รวมเป็นบทสนทนาแรกของเจ้าของ"""
    for row in conn.execute("SELECT DISTINCT student_id FROM messages WHERE conversation_id IS NULL").fetchall():
        conversation_id = create(conn, row["student_id"], "แชตก่อนหน้า")
        conn.execute("UPDATE messages SET conversation_id = %s WHERE conversation_id IS NULL AND student_id = %s",
                     (conversation_id, row["student_id"]))
