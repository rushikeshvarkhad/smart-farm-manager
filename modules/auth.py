"""User accounts, password hashing, login sessions and invite codes.

Passwords are never stored. Only a salted PBKDF2 hash is saved.
A login session is a random token: the browser keeps the token, the database
keeps only its SHA-256 hash. The OWNER is the first account created.
"""
import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from database import db

SESSION_DAYS = 30
INVITE_DAYS = 7
ITERATIONS = 200_000
MIN_USERNAME_LEN = 3
MIN_PASSWORD_LEN = 8

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    token_hash  TEXT NOT NULL UNIQUE,
    expires_at  TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS invite_codes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code_hash   TEXT NOT NULL UNIQUE,
    created_by  INTEGER NOT NULL,
    expires_at  TEXT NOT NULL,
    used_by     INTEGER
);
"""


def _connect():
    """Connection to the SHARED main file; makes sure the auth tables exist."""
    conn = db.get_connection(shared=True)
    conn.executescript(SCHEMA)
    return conn


def _fmt(dt_obj):
    return dt_obj.strftime("%Y-%m-%d %H:%M:%S")


def _utcnow():
    return datetime.now(timezone.utc)


def _hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------- passwords ----------------
def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt),
                                 ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def verify_password(password, stored):
    try:
        scheme, iterations, salt, digest = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt),
                                    int(iterations)).hex()
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(check, digest)


_DUMMY_HASH = hash_password("dummy-password-for-timing")


def _clean_username(username):
    username = (username or "").strip().lower()
    if len(username) < MIN_USERNAME_LEN:
        raise ValueError(f"Username must be at least {MIN_USERNAME_LEN} characters.")
    return username


def _check_password(password):
    if not password or len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LEN} characters.")


# ---------------- users ----------------
def user_count():
    with closing(_connect()) as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]


def create_user(username, password):
    username = _clean_username(username)
    _check_password(password)
    with closing(_connect()) as conn:
        try:
            with conn:
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, hash_password(password)),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            raise ValueError("This username already exists.")


def create_first_user(username, password):
    """Used by the first-time screen. Works ONLY when no account exists yet."""
    if user_count() > 0:
        raise ValueError("An account already exists. Please log in.")
    return create_user(username, password)


def authenticate(username, password):
    """Return {'id', 'username'} if the login is correct, otherwise None."""
    username = (username or "").strip().lower()
    password = password or ""
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    if row is None:
        verify_password(password, _DUMMY_HASH)  # keep timing similar
        return None
    if verify_password(password, row["password_hash"]):
        return {"id": row["id"], "username": row["username"]}
    return None


def reset_password(username, new_password):
    """Set a new password and log the user out everywhere."""
    username = _clean_username(username)
    _check_password(new_password)
    with closing(_connect()) as conn:
        with conn:
            row = conn.execute("SELECT id FROM users WHERE username = ?",
                               (username,)).fetchone()
            if row is None:
                raise ValueError("User not found.")
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                         (hash_password(new_password), row["id"]))
            conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (row["id"],))


def list_users():
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT id, username, created_at FROM users ORDER BY id").fetchall()
    return [dict(r) for r in rows]


# ---------------- owner and per-user database file ----------------
def owner_id():
    """The owner is the first account (lowest id). None if there are no users."""
    with closing(_connect()) as conn:
        row = conn.execute("SELECT MIN(id) AS m FROM users").fetchone()
    return row["m"]


def is_owner(user_id):
    return user_id is not None and user_id == owner_id()


def user_db_path(user_id):
    """The owner keeps the main farm.db. Everyone else gets their own file."""
    if user_id == owner_id():
        return db.DB_PATH
    folder = db.DB_PATH.parent / "users"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"user_{int(user_id)}.db"


def delete_user(user_id):
    """Delete a friend's account, login sessions AND all their farm data."""
    if user_id == owner_id():
        raise ValueError("The owner account cannot be deleted.")
    path = user_db_path(user_id)
    with closing(_connect()) as conn:
        with conn:
            conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (user_id,))
            cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            if cur.rowcount == 0:
                raise ValueError("User not found.")
    path.unlink(missing_ok=True)


# ---------------- invite codes ----------------
def create_invite(created_by, now=None):
    """Make a one-time invite code. Show it to the owner ONCE; only its hash is stored."""
    now = now or _utcnow()
    code = secrets.token_hex(5).upper()          # 10 characters, e.g. 9F3A1C7B02
    with closing(_connect()) as conn:
        with conn:
            conn.execute(
                "INSERT INTO invite_codes (code_hash, created_by, expires_at) VALUES (?, ?, ?)",
                (_hash_token(code), created_by, _fmt(now + timedelta(days=INVITE_DAYS))),
            )
    return code


def create_user_with_invite(username, password, code, now=None):
    """Create an account using a valid, unused, unexpired invite code."""
    username = _clean_username(username)
    _check_password(password)
    now = now or _utcnow()
    code = (code or "").strip().upper()
    with closing(_connect()) as conn:
        try:
            with conn:  # any error below rolls everything back (code stays unused)
                inv = conn.execute(
                    """SELECT id FROM invite_codes
                       WHERE code_hash = ? AND used_by IS NULL AND expires_at > ?""",
                    (_hash_token(code), _fmt(now)),
                ).fetchone()
                if inv is None:
                    raise ValueError("Invalid, already used or expired invite code.")
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, hash_password(password)),
                )
                conn.execute("UPDATE invite_codes SET used_by = ? WHERE id = ?",
                             (cur.lastrowid, inv["id"]))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            raise ValueError("This username already exists.")


# ---------------- sessions ----------------
def create_session(user_id, now=None):
    """Create a login session. Returns the token to store in the browser."""
    now = now or _utcnow()
    token = secrets.token_urlsafe(32)
    with closing(_connect()) as conn:
        with conn:
            conn.execute("DELETE FROM auth_sessions WHERE expires_at < ?", (_fmt(now),))
            conn.execute(
                "INSERT INTO auth_sessions (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
                (user_id, _hash_token(token), _fmt(now + timedelta(days=SESSION_DAYS))),
            )
    return token


def get_user_by_token(token, now=None):
    """Return {'id', 'username'} if the token is valid and not expired, else None."""
    if not token or not isinstance(token, str):
        return None
    now = now or _utcnow()
    with closing(_connect()) as conn:
        row = conn.execute(
            """SELECT u.id, u.username FROM auth_sessions s
               JOIN users u ON u.id = s.user_id
               WHERE s.token_hash = ? AND s.expires_at > ?""",
            (_hash_token(token), _fmt(now)),
        ).fetchone()
    return {"id": row["id"], "username": row["username"]} if row else None


def delete_session(token):
    if not token or not isinstance(token, str):
        return
    with closing(_connect()) as conn:
        with conn:
            conn.execute("DELETE FROM auth_sessions WHERE token_hash = ?",
                         (_hash_token(token),))