"""MySQL database layer for SmartAttend AI Virtual Classroom Attendance System."""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qs, unquote, urlparse

import pymysql
from dotenv import load_dotenv
from pymysql.cursors import DictCursor
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
load_dotenv(BASE_DIR / ".env")


def _mysql_config(include_db: bool = True) -> dict[str, Any]:
    """Build PyMySQL connection kwargs from MYSQL_URL or discrete env vars."""
    db_url = os.getenv("MYSQL_URL") or os.getenv("DATABASE_URL") or ""
    if db_url.startswith(("mysql://", "mysql+pymysql://")):
        parsed = urlparse(db_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 3306
        user = unquote(parsed.username or "root")
        password = unquote(parsed.password or "")
        database = parsed.path.lstrip("/") or "smartattend_db"
        query = parse_qs(parsed.query)
        ssl_requested = any(
            v.lower() in {"required", "verify_ca", "verify_identity", "true", "1"}
            for v in query.get("ssl-mode", []) + query.get("ssl", [])
        )
    else:
        host = os.getenv("MYSQL_HOST") or os.getenv("MYSQLHOST") or "127.0.0.1"
        port = int(os.getenv("MYSQL_PORT") or os.getenv("MYSQLPORT") or "3306")
        user = os.getenv("MYSQL_USER") or os.getenv("MYSQLUSER") or "root"
        password = os.getenv("MYSQL_PASSWORD") or os.getenv("MYSQLPASSWORD") or ""
        database = os.getenv("MYSQL_DB") or os.getenv("MYSQLDATABASE") or "smartattend_db"
        ssl_requested = os.getenv("MYSQL_SSL", "").lower() in {"1", "true", "yes", "required"}

    cfg: dict[str, Any] = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "charset": "utf8mb4",
        "connect_timeout": 5,
        "cursorclass": DictCursor,
        "autocommit": False,
    }
    if ssl_requested:
        cfg["ssl"] = {"check_hostname": False}
    if include_db:
        cfg["database"] = database
    return cfg


@contextmanager
def get_cursor(include_db: bool = True) -> Iterator[DictCursor]:
    """Yield a PyMySQL DictCursor with automatic commit/rollback."""
    conn = pymysql.connect(**_mysql_config(include_db=include_db))
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _serialize_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out: dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, datetime):
            out[k] = v.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(v, date):
            out[k] = v.strftime("%Y-%m-%d")
        else:
            out[k] = v
    return out


def _serialize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_serialize_row(r) for r in rows if r is not None]


def _now_dt() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def init_db() -> None:
    """Create the MySQL database (if missing), tables, and default demo accounts."""
    db_name = str(_mysql_config(include_db=True)["database"]).replace("`", "")
    try:
        with get_cursor(include_db=True):
            pass
    except pymysql.err.OperationalError as exc:
        # 1049 = Unknown database; create it locally when user has CREATE privilege.
        if exc.args and exc.args[0] == 1049:
            with get_cursor(include_db=False) as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
        else:
            raise

    ddl_statements = [
        """
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(120) NOT NULL,
            email VARCHAR(150) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            role ENUM('teacher', 'student') NOT NULL DEFAULT 'teacher',
            department VARCHAR(120) NOT NULL DEFAULT 'Computer Science',
            roll_no VARCHAR(50) NULL,
            created_at DATETIME NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS students (
            id INT AUTO_INCREMENT PRIMARY KEY,
            roll_no VARCHAR(50) NOT NULL UNIQUE,
            name VARCHAR(120) NOT NULL,
            department VARCHAR(120) NOT NULL DEFAULT 'Computer Science',
            email VARCHAR(150) NOT NULL DEFAULT '',
            sample_count INT NOT NULL DEFAULT 0,
            created_at DATETIME NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            teacher_id INT NOT NULL,
            subject VARCHAR(150) NOT NULL,
            session_date DATE NOT NULL,
            started_at DATETIME NOT NULL,
            CONSTRAINT fk_sessions_teacher
                FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE,
            UNIQUE KEY uq_teacher_subject_date (teacher_id, subject, session_date)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS attendance (
            id INT AUTO_INCREMENT PRIMARY KEY,
            session_id INT NOT NULL,
            student_id INT NOT NULL,
            status ENUM('Present', 'Absent') NOT NULL DEFAULT 'Present',
            first_seen DATETIME NOT NULL,
            last_seen DATETIME NOT NULL,
            total_checks INT NOT NULL DEFAULT 1,
            attentive_checks INT NOT NULL DEFAULT 1,
            confidence DOUBLE NOT NULL DEFAULT 0.0,
            source ENUM('AI', 'Manual') NOT NULL DEFAULT 'AI',
            CONSTRAINT fk_attendance_session
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE,
            CONSTRAINT fk_attendance_student
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
            UNIQUE KEY uq_session_student (session_id, student_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INT AUTO_INCREMENT PRIMARY KEY,
            session_id INT NOT NULL,
            sender VARCHAR(120) NOT NULL,
            message TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            CONSTRAINT fk_chat_session
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
        )
        """,
    ]

    with get_cursor() as cur:
        for stmt in ddl_statements:
            cur.execute(stmt)

        cur.execute("SELECT COUNT(*) AS cnt FROM users")
        if cur.fetchone()["cnt"] == 0:
            now = _now_dt()
            demo_users = [
                (
                    "Prof. Sharma",
                    "prof.sharma@college.edu",
                    generate_password_hash("teacher123"),
                    "teacher",
                    "Computer Science",
                    None,
                    now,
                ),
                (
                    "Prof. Verma",
                    "prof.verma@college.edu",
                    generate_password_hash("teacher123"),
                    "teacher",
                    "Information Technology",
                    None,
                    now,
                ),
                (
                    "Aarav Sharma",
                    "student@college.edu",
                    generate_password_hash("student123"),
                    "student",
                    "Computer Science",
                    "CS202601",
                    now,
                ),
            ]
            cur.executemany(
                """
                INSERT INTO users (name, email, password_hash, role, department, roll_no, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                demo_users,
            )


# ---------------------------------------------------------------------------
# Users / Authentication
# ---------------------------------------------------------------------------

def create_user(
    name: str,
    email: str,
    password: str,
    role: str = "teacher",
    department: str = "Computer Science",
    roll_no: str | None = None,
) -> dict[str, Any]:
    """Create a new teacher or student user account."""
    clean_email = email.strip().lower()
    clean_name = name.strip()
    clean_role = "student" if role == "student" else "teacher"
    clean_dept = department.strip() or "Computer Science"
    clean_roll = roll_no.strip().upper() if (roll_no and clean_role == "student") else None

    with get_cursor() as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (clean_email,))
        if cur.fetchone():
            raise ValueError("An account with this email already exists.")

        cur.execute(
            """
            INSERT INTO users (name, email, password_hash, role, department, roll_no, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                clean_name,
                clean_email,
                generate_password_hash(password),
                clean_role,
                clean_dept,
                clean_roll,
                _now_dt(),
            ),
        )
        new_id = cur.lastrowid
        cur.execute(
            "SELECT id, name, email, role, department, roll_no, created_at FROM users WHERE id = %s",
            (new_id,),
        )
        return _serialize_row(cur.fetchone())  # type: ignore[return-value]


def authenticate_user(email: str, password: str) -> dict[str, Any] | None:
    """Verify user credentials and return safe user profile if valid."""
    clean_email = email.strip().lower()
    with get_cursor() as cur:
        cur.execute("SELECT * FROM users WHERE email = %s", (clean_email,))
        user = cur.fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return None
        user.pop("password_hash", None)
        return _serialize_row(user)


def get_user(user_id: int) -> dict[str, Any] | None:
    """Fetch user profile without password hash."""
    with get_cursor() as cur:
        cur.execute(
            "SELECT id, name, email, role, department, roll_no, created_at FROM users WHERE id = %s",
            (user_id,),
        )
        return _serialize_row(cur.fetchone())


# ---------------------------------------------------------------------------
# Students (Face Recognition Roster)
# ---------------------------------------------------------------------------

def create_or_get_student(
    roll_no: str,
    name: str,
    department: str = "Computer Science",
    email: str = "",
) -> dict[str, Any]:
    """Create a new student or update an existing one by roll number."""
    roll_clean = roll_no.strip().upper()
    name_clean = name.strip()
    dept_clean = department.strip() or "Computer Science"
    email_clean = email.strip()

    with get_cursor() as cur:
        cur.execute("SELECT * FROM students WHERE roll_no = %s", (roll_clean,))
        existing = cur.fetchone()
        if existing:
            cur.execute(
                """
                UPDATE students
                SET name = %s, department = %s, email = %s
                WHERE id = %s
                """,
                (name_clean, dept_clean, email_clean, existing["id"]),
            )
            cur.execute("SELECT * FROM students WHERE id = %s", (existing["id"],))
            return _serialize_row(cur.fetchone())  # type: ignore[return-value]

        cur.execute(
            """
            INSERT INTO students (roll_no, name, department, email, sample_count, created_at)
            VALUES (%s, %s, %s, %s, 0, %s)
            """,
            (roll_clean, name_clean, dept_clean, email_clean, _now_dt()),
        )
        new_id = cur.lastrowid
        cur.execute("SELECT * FROM students WHERE id = %s", (new_id,))
        return _serialize_row(cur.fetchone())  # type: ignore[return-value]


def update_student_sample_count(student_id: int, sample_count: int) -> None:
    """Update the stored count of face samples for a student."""
    with get_cursor() as cur:
        cur.execute(
            "UPDATE students SET sample_count = %s WHERE id = %s",
            (sample_count, student_id),
        )


def list_students() -> list[dict[str, Any]]:
    """Return all enrolled students ordered by roll number."""
    with get_cursor() as cur:
        cur.execute("SELECT * FROM students ORDER BY roll_no ASC")
        return _serialize_rows(cur.fetchall())


def get_student(student_id: int) -> dict[str, Any] | None:
    """Fetch a single student by ID."""
    with get_cursor() as cur:
        cur.execute("SELECT * FROM students WHERE id = %s", (student_id,))
        return _serialize_row(cur.fetchone())


def delete_student(student_id: int) -> bool:
    """Delete a student record by ID."""
    with get_cursor() as cur:
        affected = cur.execute("DELETE FROM students WHERE id = %s", (student_id,))
        return affected > 0


# ---------------------------------------------------------------------------
# Sessions (Scoped per Teacher & Subject)
# ---------------------------------------------------------------------------

def get_or_create_session(
    teacher_id: int, subject: str, session_date: str | None = None
) -> dict[str, Any]:
    """Return today's session for a teacher & subject, creating it if needed."""
    subj = subject.strip() or "AI & Machine Learning"
    date_str = session_date or _today_str()

    with get_cursor() as cur:
        cur.execute(
            """
            SELECT s.*, u.name AS teacher_name
            FROM sessions s
            JOIN users u ON u.id = s.teacher_id
            WHERE s.teacher_id = %s AND s.subject = %s AND s.session_date = %s
            ORDER BY s.id DESC
            LIMIT 1
            """,
            (teacher_id, subj, date_str),
        )
        row = cur.fetchone()
        if row:
            return _serialize_row(row)  # type: ignore[return-value]

        cur.execute(
            """
            INSERT INTO sessions (teacher_id, subject, session_date, started_at)
            VALUES (%s, %s, %s, %s)
            """,
            (teacher_id, subj, date_str, _now_dt()),
        )
        new_id = cur.lastrowid
        cur.execute(
            """
            SELECT s.*, u.name AS teacher_name
            FROM sessions s
            JOIN users u ON u.id = s.teacher_id
            WHERE s.id = %s
            """,
            (new_id,),
        )
        return _serialize_row(cur.fetchone())  # type: ignore[return-value]


def get_session(session_id: int) -> dict[str, Any] | None:
    """Fetch a single session with teacher name."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT s.*, u.name AS teacher_name
            FROM sessions s
            JOIN users u ON u.id = s.teacher_id
            WHERE s.id = %s
            """,
            (session_id,),
        )
        return _serialize_row(cur.fetchone())


def list_sessions(
    teacher_id: int | None = None, subject: str | None = None
) -> list[dict[str, Any]]:
    """List classroom sessions, optionally filtered by teacher and/or subject."""
    query = """
        SELECT s.*, u.name AS teacher_name
        FROM sessions s
        JOIN users u ON u.id = s.teacher_id
        WHERE 1=1
    """
    params: list[Any] = []
    if teacher_id is not None:
        query += " AND s.teacher_id = %s"
        params.append(teacher_id)
    if subject:
        query += " AND s.subject = %s"
        params.append(subject.strip())
    query += " ORDER BY s.session_date DESC, s.id DESC"

    with get_cursor() as cur:
        cur.execute(query, params)
        return _serialize_rows(cur.fetchall())


def list_teacher_subjects(teacher_id: int) -> list[str]:
    """Return distinct subjects created by a specific teacher."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT subject
            FROM sessions
            WHERE teacher_id = %s
            ORDER BY subject ASC
            """,
            (teacher_id,),
        )
        return [r["subject"] for r in cur.fetchall()]


# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------

def record_ai_attendance(
    session_id: int,
    student_id: int,
    attentive: bool,
    confidence: float,
) -> dict[str, Any]:
    """Insert or update a student's AI-verified attendance in a session."""
    now = _now_dt()
    att_inc = 1 if attentive else 0

    with get_cursor() as cur:
        cur.execute(
            "SELECT * FROM attendance WHERE session_id = %s AND student_id = %s",
            (session_id, student_id),
        )
        existing = cur.fetchone()

        if existing:
            new_total = existing["total_checks"] + 1
            new_att = existing["attentive_checks"] + att_inc
            avg_conf = round(
                (existing["confidence"] * existing["total_checks"] + confidence)
                / new_total,
                2,
            )
            cur.execute(
                """
                UPDATE attendance
                SET last_seen = %s,
                    total_checks = %s,
                    attentive_checks = %s,
                    confidence = %s,
                    status = 'Present'
                WHERE id = %s
                """,
                (now, new_total, new_att, avg_conf, existing["id"]),
            )
        else:
            cur.execute(
                """
                INSERT INTO attendance (
                    session_id, student_id, status, first_seen, last_seen,
                    total_checks, attentive_checks, confidence, source
                )
                VALUES (%s, %s, 'Present', %s, %s, 1, %s, %s, 'AI')
                """,
                (session_id, student_id, now, now, att_inc, round(confidence, 2)),
            )

        cur.execute(
            "SELECT * FROM attendance WHERE session_id = %s AND student_id = %s",
            (session_id, student_id),
        )
        return _serialize_row(cur.fetchone())  # type: ignore[return-value]


def set_manual_attendance(
    session_id: int, student_id: int, status: str
) -> dict[str, Any]:
    """Manually mark a student Present or Absent for a session."""
    clean_status = "Present" if status.lower() == "present" else "Absent"
    now = _now_dt()

    with get_cursor() as cur:
        cur.execute(
            "SELECT * FROM attendance WHERE session_id = %s AND student_id = %s",
            (session_id, student_id),
        )
        existing = cur.fetchone()

        if existing:
            cur.execute(
                "UPDATE attendance SET status = %s, last_seen = %s, source = 'Manual' WHERE id = %s",
                (clean_status, now, existing["id"]),
            )
        else:
            cur.execute(
                """
                INSERT INTO attendance (
                    session_id, student_id, status, first_seen, last_seen,
                    total_checks, attentive_checks, confidence, source
                )
                VALUES (%s, %s, %s, %s, %s, 1, %s, 100.0, 'Manual')
                """,
                (
                    session_id,
                    student_id,
                    clean_status,
                    now,
                    now,
                    1 if clean_status == "Present" else 0,
                ),
            )

        cur.execute(
            "SELECT * FROM attendance WHERE session_id = %s AND student_id = %s",
            (session_id, student_id),
        )
        return _serialize_row(cur.fetchone())  # type: ignore[return-value]


def get_session_attendance_report(session_id: int) -> list[dict[str, Any]]:
    """Return full class roster joined with attendance data for a session."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT
                s.id AS student_id,
                s.roll_no,
                s.name,
                s.department,
                s.email,
                COALESCE(a.status, 'Absent') AS status,
                COALESCE(DATE_FORMAT(a.first_seen, '%%Y-%%m-%%d %%H:%%i:%%s'), '-') AS first_seen,
                COALESCE(DATE_FORMAT(a.last_seen, '%%Y-%%m-%%d %%H:%%i:%%s'), '-') AS last_seen,
                COALESCE(a.total_checks, 0) AS total_checks,
                COALESCE(a.attentive_checks, 0) AS attentive_checks,
                COALESCE(a.confidence, 0.0) AS confidence,
                COALESCE(a.source, '-') AS source
            FROM students s
            LEFT JOIN attendance a
                ON a.student_id = s.id AND a.session_id = %s
            ORDER BY s.roll_no ASC
            """,
            (session_id,),
        )
        rows = _serialize_rows(cur.fetchall())
        for item in rows:
            total = item["total_checks"]
            item["attention_pct"] = (
                round((item["attentive_checks"] / total) * 100, 1)
                if total > 0
                else 0.0
            )
        return rows


def get_student_attendance_history(roll_no: str) -> list[dict[str, Any]]:
    """Return a student's attendance history across all teachers and subjects."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT
                sess.subject,
                DATE_FORMAT(sess.session_date, '%%Y-%%m-%%d') AS session_date,
                u.name AS teacher_name,
                a.status,
                DATE_FORMAT(a.first_seen, '%%Y-%%m-%%d %%H:%%i:%%s') AS first_seen,
                DATE_FORMAT(a.last_seen, '%%Y-%%m-%%d %%H:%%i:%%s') AS last_seen,
                a.total_checks,
                a.attentive_checks,
                a.confidence,
                a.source
            FROM attendance a
            JOIN students st ON st.id = a.student_id
            JOIN sessions sess ON sess.id = a.session_id
            JOIN users u ON u.id = sess.teacher_id
            WHERE st.roll_no = %s
            ORDER BY sess.session_date DESC, sess.id DESC
            """,
            (roll_no.strip().upper(),),
        )
        rows = _serialize_rows(cur.fetchall())
        for item in rows:
            total = item["total_checks"]
            item["attention_pct"] = (
                round((item["attentive_checks"] / total) * 100, 1)
                if total > 0
                else 0.0
            )
        return rows


# ---------------------------------------------------------------------------
# Virtual Classroom Chat
# ---------------------------------------------------------------------------

def add_chat_message(session_id: int, sender: str, message: str) -> dict[str, Any]:
    """Store a chat message in a virtual classroom session."""
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO chat_messages (session_id, sender, message, created_at)
            VALUES (%s, %s, %s, %s)
            """,
            (session_id, sender.strip() or "Student", message.strip(), _now_dt()),
        )
        new_id = cur.lastrowid
        cur.execute("SELECT * FROM chat_messages WHERE id = %s", (new_id,))
        return _serialize_row(cur.fetchone())  # type: ignore[return-value]


def list_chat_messages(session_id: int, limit: int = 40) -> list[dict[str, Any]]:
    """Return recent chat messages for a session."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT * FROM (
                SELECT * FROM chat_messages
                WHERE session_id = %s
                ORDER BY id DESC
                LIMIT %s
            ) AS recent
            ORDER BY id ASC
            """,
            (session_id, limit),
        )
        return _serialize_rows(cur.fetchall())
