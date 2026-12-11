"""Accounts, server-side sessions and login rate limiting.

Passwords are hashed with scrypt from the standard library, one random salt per
user, compared in constant time. Sessions are rows, not signed cookies: logout
deletes the row, so a stolen cookie stops working immediately.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from app import db

SCRYPT_N = 2 ** 14
SCRYPT_R = 8
SCRYPT_P = 1
SESSION_HOURS = 12
GUEST_HOURS = 3
MAX_ATTEMPTS = 5
ATTEMPT_WINDOW_MINUTES = 15


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    return digest.hex(), salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, stored_hash)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def create_user(email: str, password: str, *, is_admin: bool = False) -> int:
    password_hash, salt = hash_password(password)
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, salt, is_admin) VALUES (?, ?, ?, ?)",
            (email.lower().strip(), password_hash, salt, 1 if is_admin else 0),
        )
        return int(cur.lastrowid)


def find_user(email: str):
    with db.connect() as conn:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email.lower().strip(),)).fetchone()


def start_session(user_id: int | None, kind: str) -> str:
    token = secrets.token_urlsafe(32)
    hours = SESSION_HOURS if kind == "user" else GUEST_HOURS
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, kind, expires_at) VALUES (?, ?, ?, ?)",
            (token, user_id, kind, _iso(_now() + timedelta(hours=hours))),
        )
    return token


def session_user(token: str | None):
    """Return the live session row, or None if it is missing or expired."""
    if not token:
        return None
    with db.connect() as conn:
        row = conn.execute(
            """SELECT s.token, s.kind, s.user_id, s.expires_at, u.email, u.is_admin
               FROM sessions s LEFT JOIN users u ON u.id = s.user_id
               WHERE s.token = ?""",
            (token,),
        ).fetchone()
        if row is None:
            return None
        if row["expires_at"] < _iso(_now()):
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            return None
        return row


def end_session(token: str | None) -> None:
    if not token:
        return
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def record_attempt(key: str) -> None:
    with db.connect() as conn:
        conn.execute("INSERT INTO login_attempts (key) VALUES (?)", (key,))


def recent_attempts(key: str) -> int:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM login_attempts WHERE key = ? AND at > datetime('now', ?)",
            (key, f"-{ATTEMPT_WINDOW_MINUTES} minutes"),
        ).fetchone()
        return int(row["n"])


def clear_attempts(key: str) -> None:
    with db.connect() as conn:
        conn.execute("DELETE FROM login_attempts WHERE key = ?", (key,))


def rate_limited(*keys: str) -> bool:
    return any(recent_attempts(key) >= MAX_ATTEMPTS for key in keys if key)
