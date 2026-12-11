"""Accounts, sessions and the login rate limit."""

import sqlite3
import os


def signup(client, email="a@example.test", password="good-password-1"):
    return client.post("/api/auth/signup", json={"email": email, "password": password})


def test_signup_creates_a_session_and_me_works(client, fresh_db):
    res = signup(client)
    assert res.status_code == 200
    assert res.json()["user"]["email"] == "a@example.test"
    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["kind"] == "user"


def test_password_is_stored_hashed_with_a_salt(client, fresh_db):
    signup(client, "hash@example.test", "secret-password-1")
    with sqlite3.connect(os.environ["DATABASE_PATH"]) as conn:
        row = conn.execute(
            "SELECT password_hash, salt FROM users WHERE email = ?", ("hash@example.test",)
        ).fetchone()
    assert row is not None
    stored, salt = row
    assert "secret-password-1" not in stored
    assert len(stored) == 64 and len(salt) == 32


def test_duplicate_email_is_rejected(client, fresh_db):
    assert signup(client, "dup@example.test").status_code == 200
    second = signup(client, "dup@example.test")
    assert second.status_code == 409


def test_short_password_is_rejected(client, fresh_db):
    res = client.post("/api/auth/signup", json={"email": "short@example.test", "password": "short"})
    assert res.status_code == 422


def test_login_logout_login(client, fresh_db):
    signup(client, "cycle@example.test", "cycle-password-1")
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/me").status_code == 401
    ok = client.post("/api/auth/login", json={"email": "cycle@example.test", "password": "cycle-password-1"})
    assert ok.status_code == 200
    assert client.get("/api/me").json()["email"] == "cycle@example.test"


def test_wrong_password_then_rate_limit(client, fresh_db):
    signup(client, "limit@example.test", "limit-password-1")
    client.post("/api/auth/logout")
    codes = []
    for _ in range(6):
        res = client.post("/api/auth/login", json={"email": "limit@example.test", "password": "wrong-password"})
        codes.append(res.status_code)
    assert codes[:5] == [401] * 5
    assert codes[5] == 429


def test_guest_mode_gets_a_session_without_an_account(client, fresh_db):
    res = client.post("/api/guest")
    assert res.status_code == 200
    me = client.get("/api/me").json()
    assert me["kind"] == "guest"
    assert me["email"] is None


def test_logout_ends_the_session_server_side(client, fresh_db):
    res = signup(client, "bye@example.test")
    cookie = res.cookies.get("sid")
    assert cookie
    client.post("/api/auth/logout")
    # Replay the old cookie: the session row is gone, so it must not work.
    client.cookies.set("sid", cookie)
    assert client.get("/api/me").status_code == 401
