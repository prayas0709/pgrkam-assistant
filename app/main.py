"""PGRKAM-shaped sample assistant: API, sessions, chat history, admin usage."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import assistant, auth, db

STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "sid"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = FastAPI(title="PGRKAM sample assistant", docs_url=None, redoc_url=None)


@app.on_event("startup")
def _startup() -> None:
    db.init()
    email = os.environ.get("ADMIN_EMAIL")
    password = os.environ.get("ADMIN_PASSWORD")
    if email and password and not auth.find_user(email):
        auth.create_user(email, password, is_admin=True)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=8, max_length=200)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return (forwarded.split(",")[0].strip() or request.client.host) if forwarded else (
        request.client.host if request.client else "unknown")


def current_session(request: Request):
    return auth.session_user(request.cookies.get(COOKIE))


def require_session(request: Request):
    row = current_session(request)
    if row is None:
        raise HTTPException(status_code=401, detail="sign in or continue as a guest")
    return row


def owner_key(row) -> str:
    return f"user:{row['user_id']}" if row["kind"] == "user" else f"guest:{row['token']}"


def _set_cookie(response: Response, token: str, request: Request) -> None:
    secure = request.headers.get("x-forwarded-proto", "http") == "https"
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=secure, max_age=60 * 60 * 12)


def _me(row) -> dict:
    return {
        "kind": row["kind"],
        "email": row["email"] if row["kind"] == "user" else None,
        "is_admin": bool(row["is_admin"]) if row["kind"] == "user" else False,
    }


@app.get("/healthz")
def healthz():
    return {"ok": True, "docs": len(assistant.corpus())}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/app")
def app_page(request: Request):
    if current_session(request) is None:
        return RedirectResponse("/")
    return FileResponse(STATIC / "app.html")


@app.get("/admin")
def admin_page(request: Request):
    row = current_session(request)
    if row is None or row["kind"] != "user" or not row["is_admin"]:
        return RedirectResponse("/")
    return FileResponse(STATIC / "admin.html")


@app.post("/api/auth/signup")
def signup(body: Credentials, request: Request, response: Response):
    if not EMAIL_RE.match(body.email):
        raise HTTPException(status_code=400, detail="that email address does not look right")
    if auth.find_user(body.email):
        raise HTTPException(status_code=409, detail="an account with that email already exists")
    try:
        user_id = auth.create_user(body.email, body.password)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="an account with that email already exists") from None
    token = auth.start_session(user_id, "user")
    _set_cookie(response, token, request)
    return {"ok": True, "user": {"kind": "user", "email": body.email.lower().strip(), "is_admin": False}}


@app.post("/api/auth/login")
def login(body: Credentials, request: Request, response: Response):
    ip = _client_ip(request)
    key_email = f"email:{body.email.lower().strip()}"
    key_ip = f"ip:{ip}"
    if auth.rate_limited(key_email, key_ip):
        raise HTTPException(status_code=429, detail="too many attempts, try again in 15 minutes")
    user = auth.find_user(body.email)
    if user is None or not auth.verify_password(body.password, user["password_hash"], user["salt"]):
        auth.record_attempt(key_email)
        auth.record_attempt(key_ip)
        raise HTTPException(status_code=401, detail="email or password is wrong")
    auth.clear_attempts(key_email)
    token = auth.start_session(int(user["id"]), "user")
    _set_cookie(response, token, request)
    return {"ok": True, "user": {"kind": "user", "email": user["email"], "is_admin": bool(user["is_admin"])}}


@app.post("/api/guest")
def guest(request: Request, response: Response):
    token = auth.start_session(None, "guest")
    _set_cookie(response, token, request)
    return {"ok": True, "user": {"kind": "guest", "email": None, "is_admin": False}}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    auth.end_session(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/me")
def me(row=Depends(require_session)):
    return _me(row)


@app.get("/api/corpus")
def corpus_list():
    return {
        "note": "Sample dataset written for this demo. Not an official PGRKAM feed.",
        "listings": [
            {"id": d.id, "title": d.title, "department": d.fields.get("department", ""),
             "qualification": d.fields.get("qualification", ""), "vacancies": d.fields.get("vacancies"),
             "last_date": d.fields.get("last_date", "")}
            for d in assistant.corpus() if d.kind == "listing"
        ],
        "rules": [{"id": d.id, "title": d.title} for d in assistant.corpus() if d.kind == "rule"],
    }


@app.post("/api/chat")
def chat(body: ChatIn, row=Depends(require_session)):
    result = assistant.answer(body.message)
    owner = owner_key(row)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO messages (owner, role, content, citations, refused) VALUES (?, 'user', ?, '[]', 0)",
            (owner, body.message.strip()),
        )
        conn.execute(
            "INSERT INTO messages (owner, role, content, citations, refused) VALUES (?, 'assistant', ?, ?, ?)",
            (owner, result["answer"], json.dumps(result["citations"]), 1 if result["refused"] else 0),
        )
    return result


@app.get("/api/history")
def history(row=Depends(require_session)):
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT role, content, citations, refused, created_at FROM messages WHERE owner = ? ORDER BY id",
            (owner_key(row),),
        ).fetchall()
    return {"messages": [
        {"role": r["role"], "content": r["content"], "citations": json.loads(r["citations"]),
         "refused": bool(r["refused"]), "at": r["created_at"]}
        for r in rows
    ]}


@app.get("/api/admin/usage")
def usage(row=Depends(require_session)):
    if row["kind"] != "user" or not row["is_admin"]:
        raise HTTPException(status_code=403, detail="admins only")
    with db.connect() as conn:
        users = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        guests = conn.execute("SELECT COUNT(DISTINCT token) AS n FROM sessions WHERE kind = 'guest'").fetchone()["n"]
        questions = conn.execute("SELECT COUNT(*) AS n FROM messages WHERE role = 'user'").fetchone()["n"]
        refusals = conn.execute("SELECT COUNT(*) AS n FROM messages WHERE refused = 1").fetchone()["n"]
        active = conn.execute(
            "SELECT COUNT(*) AS n FROM sessions WHERE expires_at > datetime('now')").fetchone()["n"]
        per_day = conn.execute(
            """SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS n
               FROM messages WHERE role = 'user' GROUP BY day ORDER BY day DESC LIMIT 7""").fetchall()
        recent = conn.execute(
            "SELECT content FROM messages WHERE role = 'user' ORDER BY id DESC LIMIT 8").fetchall()
    return {
        "users": users, "guests": guests, "active_sessions": active,
        "questions": questions, "refusals": refusals,
        "refusal_rate": round(refusals / questions, 3) if questions else 0.0,
        "per_day": [{"day": r["day"], "questions": r["n"]} for r in per_day],
        "recent_questions": [r["content"] for r in recent],
    }


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
