import psycopg
from psycopg.rows import dict_row

from . import config

TABLES = (
    "quizzes, escalation_askers, escalations, messages, knowledge_qa, chunks, "
    "documents, enrollments, courses, users, lesson_links, document_files, push_subscriptions, app_settings, conversations, ta_files"
)

SCHEMA = """
CREATE TABLE users (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('student','teacher','admin')),
  username TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  student_code TEXT,
  major TEXT
);
CREATE TABLE courses (
  id SERIAL PRIMARY KEY,
  code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  description TEXT,
  teacher_id INT REFERENCES users(id)
);
CREATE TABLE enrollments (
  student_id INT REFERENCES users(id),
  course_id INT REFERENCES courses(id),
  PRIMARY KEY (student_id, course_id)
);
CREATE TABLE documents (
  id SERIAL PRIMARY KEY,
  course_id INT REFERENCES courses(id),
  title TEXT NOT NULL,
  filename TEXT NOT NULL,
  source TEXT,
  status TEXT DEFAULT 'processing',
  outline JSONB,   -- บทและขอบเขตสอบที่อ่านจากเอกสาร อาจารย์แก้ได้
  uploaded_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE chunks (
  id SERIAL PRIMARY KEY,
  document_id INT REFERENCES documents(id) ON DELETE CASCADE,
  course_id INT REFERENCES courses(id),
  page INT,
  content TEXT NOT NULL,
  embedding vector({dim})
);
CREATE TABLE knowledge_qa (
  id SERIAL PRIMARY KEY,
  course_id INT REFERENCES courses(id),   -- NULL = คำถามทั่วไป (แอดมิน)
  question TEXT NOT NULL,
  answer TEXT NOT NULL,
  answered_by INT REFERENCES users(id),
  embedding vector({dim}),
  times_used INT DEFAULT 0,
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE messages (
  id SERIAL PRIMARY KEY,
  student_id INT REFERENCES users(id),
  role TEXT CHECK (role IN ('user','assistant','teacher')),
  content TEXT NOT NULL,
  course_id INT,
  meta JSONB,
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE escalations (
  id SERIAL PRIMARY KEY,
  course_id INT REFERENCES courses(id),
  target_user_id INT REFERENCES users(id),
  question TEXT NOT NULL,
  embedding vector({dim}),
  status TEXT DEFAULT 'pending',
  answer TEXT,
  created_at TIMESTAMPTZ DEFAULT now(),
  answered_at TIMESTAMPTZ
);
CREATE TABLE quizzes (
  id SERIAL PRIMARY KEY,
  student_id INT REFERENCES users(id),
  course_id INT REFERENCES courses(id),
  chapter_key TEXT NOT NULL,
  chapter_title TEXT NOT NULL,
  questions JSONB NOT NULL,
  answers JSONB NOT NULL DEFAULT '{{}}',
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE escalation_askers (
  escalation_id INT REFERENCES escalations(id),
  student_id INT REFERENCES users(id),
  message_id INT REFERENCES messages(id),
  PRIMARY KEY (escalation_id, student_id)
);
"""


# แยกออกมาเพราะสร้างเพิ่มในฐานข้อมูลเดิมได้โดยไม่ต้อง seed ใหม่
LINKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS lesson_links (
  id SERIAL PRIMARY KEY,
  doc_a INT REFERENCES documents(id) ON DELETE CASCADE,
  key_a TEXT NOT NULL,
  page_a INT NOT NULL,
  doc_b INT REFERENCES documents(id) ON DELETE CASCADE,
  key_b TEXT NOT NULL,
  page_b INT NOT NULL,
  concept TEXT NOT NULL,
  common TEXT NOT NULL,
  difference TEXT NOT NULL,
  hidden BOOLEAN NOT NULL DEFAULT false
)
"""


# คอลัมน์ที่เพิ่มภายหลัง ใส่ในฐานข้อมูลเดิมได้โดยไม่ต้อง seed ใหม่
UPGRADES = """
ALTER TABLE documents ADD COLUMN IF NOT EXISTS progress TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS error TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS thumbnail BYTEA
"""


EXTRA_TABLES = """
CREATE TABLE IF NOT EXISTS document_files (
  document_id INT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
  data BYTEA NOT NULL,
  mime TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS push_subscriptions (
  endpoint TEXT PRIMARY KEY,
  user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversations (
  id SERIAL PRIMARY KEY,
  student_id INT NOT NULL REFERENCES users(id),
  title TEXT NOT NULL DEFAULT 'แชตใหม่',
  created_at TIMESTAMPTZ DEFAULT now()
);
ALTER TABLE messages ADD COLUMN IF NOT EXISTS conversation_id INT REFERENCES conversations(id) ON DELETE CASCADE;
ALTER TABLE quizzes ADD COLUMN IF NOT EXISTS conversation_id INT;
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS closed BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS seen_id INT NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS ta_files (
  id SERIAL PRIMARY KEY,
  conversation_id INT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  content TEXT NOT NULL
);
ALTER TABLE ta_files ADD COLUMN IF NOT EXISTS data BYTEA
"""


def connect() -> psycopg.Connection:
    return psycopg.connect(config.DATABASE_URL, row_factory=dict_row, autocommit=True)


def reset_schema(conn: psycopg.Connection) -> None:
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute(f"DROP TABLE IF EXISTS {TABLES} CASCADE")
    conn.execute(SCHEMA.format(dim=config.EMBED_DIM))
    conn.execute(LINKS_SCHEMA)
    conn.execute(UPGRADES)
    conn.execute(EXTRA_TABLES)


def clear_activity(conn: psycopg.Connection) -> None:
    """ล้างแชต คำถามส่งต่อ และคลังถาม-ตอบ โดยไม่ต้อง ingest เอกสารใหม่"""
    conn.execute(
        "TRUNCATE quizzes, escalation_askers, escalations, messages, knowledge_qa, conversations, ta_files RESTART IDENTITY"
    )


def vec(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.8f}" for v in values) + "]"
