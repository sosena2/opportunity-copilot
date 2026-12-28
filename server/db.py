"""Multi-user database storage supporting PostgreSQL (DATABASE_URL) and SQLite fallback."""
from contextlib import contextmanager
from datetime import date, timedelta
import hashlib
import hmac
import logging
import os
import secrets
import sqlite3
from typing import Any

from server.errors import InputError

log = logging.getLogger("copilot.db")
DB_PATH = os.environ.get("DB_PATH", "data/copilot.db")
STATUS_ORDER = ["saved", "applied", "interview", "accepted", "rejected"]
_PBKDF2_ITERATIONS = 200_000


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def is_postgres() -> bool:
    return bool(_database_url())


def _adapt_sql(sql: str, pg: bool) -> str:
    if not pg:
        return sql
    return sql.replace("?", "%s")


@contextmanager
def _conn():
    url = _database_url()
    if url:
        import psycopg
        from psycopg.rows import dict_row

        con = psycopg.connect(url, row_factory=dict_row)
        try:
            yield con, True
            con.commit()
        except psycopg.errors.UniqueViolation as exc:
            con.rollback()
            raise sqlite3.IntegrityError(str(exc)) from exc
        except psycopg.Error:
            con.rollback()
            log.exception("postgres database error")
            raise InputError("Database error. Please try again.")
        finally:
            con.close()
        return

    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con, False
        con.commit()
    except sqlite3.IntegrityError:
        con.rollback()
        raise
    except sqlite3.Error:
        con.rollback()
        log.exception("sqlite database error")
        raise InputError("Database error. Please try again.")
    finally:
        con.close()


def _fetchall(con: Any, pg: bool, sql: str, params: tuple | list = ()) -> list[dict]:
    cur = con.execute(_adapt_sql(sql, pg), tuple(params))
    return [dict(r) for r in cur.fetchall()]


def _fetchone(con: Any, pg: bool, sql: str, params: tuple | list = ()) -> dict | None:
    cur = con.execute(_adapt_sql(sql, pg), tuple(params))
    row = cur.fetchone()
    return dict(row) if row is not None else None


def _execute(con: Any, pg: bool, sql: str, params: tuple | list = ()) -> None:
    con.execute(_adapt_sql(sql, pg), tuple(params))


def _insert_returning_id(con: Any, pg: bool, sql: str, params: tuple | list = ()) -> int:
    if pg:
        cur = con.execute(_adapt_sql(sql + " RETURNING id", True), tuple(params))
        row = cur.fetchone()
        return int(row["id"])
    cur = con.execute(sql, tuple(params))
    return int(cur.lastrowid)


def _sqlite_has_column(con: sqlite3.Connection, table: str, column: str) -> bool:
    rows = con.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r["name"] == column for r in rows)


def init_db() -> None:
    with _conn() as (con, pg):
        pk = "SERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        _execute(
            con,
            pg,
            f"""
            CREATE TABLE IF NOT EXISTS users (
                id {pk},
                username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        )
        _execute(
            con,
            pg,
            f"""
            CREATE TABLE IF NOT EXISTS opportunities (
                id {pk},
                user_id TEXT NOT NULL DEFAULT 'default',
                title TEXT NOT NULL,
                organization TEXT NOT NULL,
                category TEXT NOT NULL,
                deadline TEXT NOT NULL DEFAULT '',
                url TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'saved',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, title, organization)
            )
            """,
        )
        _execute(
            con,
            pg,
            f"""
            CREATE TABLE IF NOT EXISTS status_history (
                id {pk},
                user_id TEXT NOT NULL DEFAULT 'default',
                opportunity_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        )
        _execute(
            con,
            pg,
            f"""
            CREATE TABLE IF NOT EXISTS user_cvs (
                id {pk},
                user_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                content TEXT NOT NULL,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, filename)
            )
            """,
        )
        _execute(
            con,
            pg,
            f"""
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id {pk},
                user_id TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT 'New conversation',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        )
        _execute(
            con,
            pg,
            f"""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id {pk},
                session_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        )

        # Lightweight migration for pre-existing local SQLite databases.
        if not pg:
            if not _sqlite_has_column(con, "opportunities", "user_id"):
                con.execute("ALTER TABLE opportunities ADD COLUMN user_id TEXT NOT NULL DEFAULT 'default'")
            if not _sqlite_has_column(con, "status_history", "user_id"):
                con.execute("ALTER TABLE status_history ADD COLUMN user_id TEXT NOT NULL DEFAULT 'default'")


# --- Users & Authentication ---

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iters_s, salt_hex, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            iters,
        )
        return hmac.compare_digest(digest.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def _normalize_username(username: str) -> str:
    cleaned = (username or "").strip().lower()
    if len(cleaned) < 3 or len(cleaned) > 100 or any(c.isspace() for c in cleaned):
        raise InputError("Username or email must be 3-100 characters with no spaces.")
    return cleaned


def create_user(username: str, password: str, display_name: str = "") -> dict:
    norm = _normalize_username(username)
    if not password or len(password) < 6:
        raise InputError("Password must be at least 6 characters.")
    disp = (display_name or "").strip()[:80] or norm.split("@")[0]
    pw_hash = hash_password(password)
    try:
        with _conn() as (con, pg):
            uid = _insert_returning_id(
                con,
                pg,
                "INSERT INTO users (username, display_name, password_hash) VALUES (?, ?, ?)",
                (norm, disp, pw_hash),
            )
            return {"id": uid, "username": norm, "display_name": disp}
    except sqlite3.IntegrityError:
        raise InputError(f"An account for '{norm}' already exists.")


def authenticate_user(username: str, password: str) -> dict:
    norm = (username or "").strip().lower()
    if not norm or not password:
        raise InputError("Please enter both username/email and password.")
    with _conn() as (con, pg):
        row = _fetchone(
            con,
            pg,
            "SELECT id, username, display_name, password_hash FROM users WHERE username = ?",
            (norm,),
        )
    if row is None or not verify_password(password, row["password_hash"]):
        raise InputError("Invalid username/email or password.")
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
    }


def get_user(user_id: int) -> dict | None:
    with _conn() as (con, pg):
        return _fetchone(
            con,
            pg,
            "SELECT id, username, display_name, created_at FROM users WHERE id = ?",
            (user_id,),
        )


# --- Opportunities Tracker ---

def insert_opportunity(
    title: str,
    organization: str,
    category: str,
    deadline: str,
    url: str,
    description: str,
    user_id: str = "default",
) -> int:
    try:
        with _conn() as (con, pg):
            new_id = _insert_returning_id(
                con,
                pg,
                "INSERT INTO opportunities (user_id, title, organization, category, deadline, url, description) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (str(user_id), title, organization, category, deadline, url, description),
            )
            _execute(
                con,
                pg,
                "INSERT INTO status_history (user_id, opportunity_id, status) VALUES (?, ?, 'saved')",
                (str(user_id), new_id),
            )
            return new_id
    except sqlite3.IntegrityError:
        raise InputError(f"'{title}' at {organization} is already saved.")


def fetch_opportunities(
    status: str,
    category: str,
    limit: int,
    user_id: str = "default",
) -> list[dict]:
    query = "SELECT * FROM opportunities WHERE user_id = ?"
    params: list = [str(user_id)]
    if status:
        query += " AND status = ?"
        params.append(status)
    if category:
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY CASE WHEN deadline = '' THEN 1 ELSE 0 END, deadline ASC LIMIT ?"
    params.append(limit)
    with _conn() as (con, pg):
        return _fetchall(con, pg, query, params)


def get_opportunity(opp_id: int, user_id: str = "default") -> dict:
    with _conn() as (con, pg):
        row = _fetchone(
            con,
            pg,
            "SELECT * FROM opportunities WHERE id = ? AND user_id = ?",
            (opp_id, str(user_id)),
        )
    if row is None:
        raise InputError(
            f"No saved opportunity with id {opp_id}. Use list_saved_opportunities to see the ids."
        )
    return row


def set_status(opp_id: int, status: str, user_id: str = "default") -> str:
    """Change the status and record it in the history. Returns the old status."""
    with _conn() as (con, pg):
        row = _fetchone(
            con,
            pg,
            "SELECT status FROM opportunities WHERE id = ? AND user_id = ?",
            (opp_id, str(user_id)),
        )
        if row is None:
            raise InputError(
                f"No saved opportunity with id {opp_id}. Use list_saved_opportunities to see the ids."
            )
        old = row["status"]
        if old == status:
            raise InputError(f"Opportunity #{opp_id} already has the status '{status}'.")
        _execute(
            con,
            pg,
            "UPDATE opportunities SET status = ? WHERE id = ? AND user_id = ?",
            (status, opp_id, str(user_id)),
        )
        _execute(
            con,
            pg,
            "INSERT INTO status_history (user_id, opportunity_id, status) VALUES (?, ?, ?)",
            (str(user_id), opp_id, status),
        )
    return old


def status_counts(user_id: str = "default") -> dict[str, int]:
    counts = {s: 0 for s in STATUS_ORDER}
    with _conn() as (con, pg):
        for r in _fetchall(
            con,
            pg,
            "SELECT status, COUNT(*) AS n FROM opportunities WHERE user_id = ? GROUP BY status",
            (str(user_id),),
        ):
            counts[r["status"]] = int(r["n"])
    return counts


def category_counts(user_id: str = "default") -> dict[str, int]:
    with _conn() as (con, pg):
        rows = _fetchall(
            con,
            pg,
            "SELECT category, COUNT(*) AS n FROM opportunities WHERE user_id = ? GROUP BY category ORDER BY n DESC",
            (str(user_id),),
        )
    return {r["category"]: int(r["n"]) for r in rows}


def upcoming(days: int, user_id: str = "default") -> list[dict]:
    """Saved (not yet applied) opportunities whose deadline falls in the next N days."""
    today = date.today()
    end = today + timedelta(days=days)
    with _conn() as (con, pg):
        return _fetchall(
            con,
            pg,
            "SELECT * FROM opportunities WHERE user_id = ? AND status = 'saved' AND deadline != '' "
            "AND deadline BETWEEN ? AND ? ORDER BY deadline ASC",
            (str(user_id), today.isoformat(), end.isoformat()),
        )


# --- User CVs ---

def save_user_cv(user_id: str, filename: str, content: str) -> None:
    with _conn() as (con, pg):
        existing = _fetchone(
            con,
            pg,
            "SELECT id FROM user_cvs WHERE user_id = ? AND filename = ?",
            (str(user_id), filename),
        )
        if existing is not None:
            _execute(
                con,
                pg,
                "UPDATE user_cvs SET content = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (content, existing["id"]),
            )
        else:
            _execute(
                con,
                pg,
                "INSERT INTO user_cvs (user_id, filename, content) VALUES (?, ?, ?)",
                (str(user_id), filename, content),
            )


def list_user_cvs(user_id: str) -> list[str]:
    with _conn() as (con, pg):
        rows = _fetchall(
            con,
            pg,
            "SELECT filename FROM user_cvs WHERE user_id = ? ORDER BY updated_at DESC, id DESC",
            (str(user_id),),
        )
    return [r["filename"] for r in rows]


def get_user_cv(user_id: str, filename: str = "") -> tuple[str, str] | None:
    with _conn() as (con, pg):
        if filename:
            row = _fetchone(
                con,
                pg,
                "SELECT filename, content FROM user_cvs WHERE user_id = ? AND filename = ?",
                (str(user_id), filename),
            )
        else:
            row = _fetchone(
                con,
                pg,
                "SELECT filename, content FROM user_cvs WHERE user_id = ? ORDER BY updated_at DESC, id DESC LIMIT 1",
                (str(user_id),),
            )
    if row is None:
        return None
    return row["filename"], row["content"]


# --- Chat Sessions & Messages ---

def create_chat_session(user_id: str, title: str = "New conversation") -> int:
    clean_title = (title or "New conversation").strip()[:80] or "New conversation"
    with _conn() as (con, pg):
        return _insert_returning_id(
            con,
            pg,
            "INSERT INTO chat_sessions (user_id, title) VALUES (?, ?)",
            (str(user_id), clean_title),
        )


def list_chat_sessions(user_id: str, limit: int = 20) -> list[dict]:
    with _conn() as (con, pg):
        return _fetchall(
            con,
            pg,
            "SELECT id, title, created_at, updated_at FROM chat_sessions "
            "WHERE user_id = ? ORDER BY updated_at DESC, id DESC LIMIT ?",
            (str(user_id), limit),
        )


def update_chat_session_title(session_id: int, user_id: str, title: str) -> None:
    clean_title = (title or "New conversation").strip()[:80] or "New conversation"
    with _conn() as (con, pg):
        _execute(
            con,
            pg,
            "UPDATE chat_sessions SET title = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
            (clean_title, session_id, str(user_id)),
        )


def add_chat_message(session_id: int, user_id: str, role: str, content: str) -> None:
    with _conn() as (con, pg):
        _execute(
            con,
            pg,
            "INSERT INTO chat_messages (session_id, user_id, role, content) VALUES (?, ?, ?, ?)",
            (session_id, str(user_id), role, content),
        )
        _execute(
            con,
            pg,
            "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
            (session_id, str(user_id)),
        )


def get_chat_messages(session_id: int, user_id: str) -> list[dict]:
    with _conn() as (con, pg):
        return _fetchall(
            con,
            pg,
            "SELECT role, content, created_at FROM chat_messages "
            "WHERE session_id = ? AND user_id = ? ORDER BY id ASC",
            (session_id, str(user_id)),
        )


def delete_chat_session(session_id: int, user_id: str) -> None:
    with _conn() as (con, pg):
        _execute(
            con,
            pg,
            "DELETE FROM chat_messages WHERE session_id = ? AND user_id = ?",
            (session_id, str(user_id)),
        )
        _execute(
            con,
            pg,
            "DELETE FROM chat_sessions WHERE id = ? AND user_id = ?",
            (session_id, str(user_id)),
        )
