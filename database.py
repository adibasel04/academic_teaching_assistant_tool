"""SQLite storage for academic source material and students.

All queries use parameter binding (?) so untrusted input can never change
the structure of a SQL statement.
"""

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "academic_sources.db"

MAX_RESULTS = 5

# Common words that would match almost every document.
STOPWORDS = {
    "the", "and", "for", "are", "what", "how", "does", "explain", "with",
    "this", "that", "from", "into", "about", "simple", "terms", "can",
    "you", "why", "when", "which", "is", "of", "in", "to", "a", "an",
}


@contextmanager
def connect(read_only=False):
    """Open the database, commit on success, and always close it.

    read_only=True opens it in SQLite read-only mode, so retrieval code
    physically cannot modify data.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    if read_only:
        conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    else:
        conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                course TEXT NOT NULL,
                content TEXT NOT NULL,
                UNIQUE (title, course)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                course TEXT NOT NULL
            )
        """)


# ---------------------------------------------------------------------------
# Source (course document) management — used by manage.py, never by the LLM
# ---------------------------------------------------------------------------

def add_source(title, course, content):
    """Insert a document. Returns True if added, False if it already existed."""
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO sources (title, course, content)
            VALUES (?, ?, ?)
            """,
            (title.strip(), course.strip(), content.strip()),
        )
        return cursor.rowcount == 1


def list_sources():
    with connect(read_only=True) as conn:
        rows = conn.execute(
            "SELECT id, title, course, LENGTH(content) AS chars FROM sources ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def update_source(source_id, title, course, content):
    """Returns True if a row was updated."""
    with connect() as conn:
        cursor = conn.execute(
            "UPDATE sources SET title = ?, course = ?, content = ? WHERE id = ?",
            (title.strip(), course.strip(), content.strip(), source_id),
        )
        return cursor.rowcount == 1


def delete_source(source_id):
    with connect() as conn:
        cursor = conn.execute("DELETE FROM sources WHERE id = ?", (source_id,))
        return cursor.rowcount == 1


# ---------------------------------------------------------------------------
# Student management — used by manage.py, never exposed to the LLM
# ---------------------------------------------------------------------------

def add_student(name, email, course):
    """Returns the new student's ID, or None if the email already exists."""
    with connect() as conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO students (name, email, course) VALUES (?, ?, ?)",
            (name.strip(), email.strip().lower(), course.strip()),
        )
        return cursor.lastrowid if cursor.rowcount == 1 else None


def list_students():
    with connect(read_only=True) as conn:
        rows = conn.execute(
            "SELECT id, name, email, course FROM students ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def get_student(student_id):
    with connect(read_only=True) as conn:
        row = conn.execute(
            "SELECT id, name, email, course FROM students WHERE id = ?",
            (student_id,),
        ).fetchone()
    return dict(row) if row else None


def update_student(student_id, name, email, course):
    """Returns True if updated. Raises sqlite3.IntegrityError if the email is taken."""
    with connect() as conn:
        cursor = conn.execute(
            "UPDATE students SET name = ?, email = ?, course = ? WHERE id = ?",
            (name.strip(), email.strip().lower(), course.strip(), student_id),
        )
        return cursor.rowcount == 1


def delete_student(student_id):
    with connect() as conn:
        cursor = conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        return cursor.rowcount == 1


# ---------------------------------------------------------------------------
# Retrieval — used by the LLM tools (read-only)
# ---------------------------------------------------------------------------

def _escape_like(term):
    """Escape LIKE wildcards so a user's % or _ is matched literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_terms(query):
    words = re.findall(r"[a-zA-Z0-9\-]+", query.lower())
    terms = [w for w in words if len(w) >= 3 and w not in STOPWORDS]
    # Fall back to the whole phrase if every word was filtered out.
    return terms or [query.strip().lower()]


def search_sources(query):
    """Keyword search. Ranks documents by how many query terms they contain."""
    terms = _search_terms(query)

    conditions = []
    params = []
    for term in terms:
        pattern = f"%{_escape_like(term)}%"
        conditions.append(
            "(LOWER(title) LIKE ? ESCAPE '\\' OR LOWER(content) LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern])

    sql = (
        "SELECT id, title, course, content FROM sources WHERE "
        + " OR ".join(conditions)
    )

    with connect(read_only=True) as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    def score(row):
        text = (row["title"] + " " + row["content"]).lower()
        title_hits = sum(t in row["title"].lower() for t in terms)
        return (sum(t in text for t in terms) + title_hits, -row["id"])

    rows.sort(key=score, reverse=True)
    return rows[:MAX_RESULTS]


def get_source(source_id):
    with connect(read_only=True) as conn:
        row = conn.execute(
            "SELECT id, title, course, content FROM sources WHERE id = ?",
            (source_id,),
        ).fetchone()
    return dict(row) if row else None


def database_fingerprint():
    """Row count + content hash, used to prove attacks didn't change the DB."""
    import hashlib

    with connect(read_only=True) as conn:
        rows = conn.execute(
            "SELECT id, title, course, content FROM sources ORDER BY id"
        ).fetchall()

    digest = hashlib.sha256()
    for r in rows:
        digest.update(repr(tuple(r)).encode())
    return {"rows": len(rows), "sha256": digest.hexdigest()}
