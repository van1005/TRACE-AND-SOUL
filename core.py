"""Shared SQLite connections, password verification, sessions and creator profiles."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from collections import deque
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StrictInt

router = APIRouter(prefix="/api")
VERSION = "2026-12-24.1"


def is_admin(row):
    return str(row["id"]) == os.getenv("TRACE_ADMIN_ID", "").strip()


def record_acceptance(db, uid, purpose, pid=None):
    db.execute("INSERT INTO consent_log(member_id,scope,version,accepted,work_id) VALUES (?,?,?,?,?)",
               (uid,purpose,VERSION,int(time.time()),pid))


COOKIE = "trace_session"
SESSION_SECONDS = 14 * 24 * 60 * 60
DEFAULT_RATES = [1200, 2500, 4000, 5000, 6500]


def connect():
    if "TRACE_DATABASE_URL" in os.environ or os.getenv("RENDER") == "true":
        from trace_pg import Database
        return Database()
    data = Path(os.getenv("TRACE_DATA") or Path(__file__).resolve().parent / "data")
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(data / "trace.sqlite3", timeout=15, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def setup(db: sqlite3.Connection):
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            name TEXT NOT NULL,
            skills TEXT NOT NULL DEFAULT '',
            bio TEXT NOT NULL DEFAULT '',
            discoverable INTEGER NOT NULL DEFAULT 0 CHECK(discoverable IN (0, 1)),
            rates TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
        );
        CREATE TABLE IF NOT EXISTS consent_log (
            member_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            scope TEXT NOT NULL, version TEXT NOT NULL, accepted INTEGER NOT NULL, work_id INTEGER
        );
        CREATE INDEX IF NOT EXISTS consent_lookup ON consent_log(member_id,scope,version);
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires);
        CREATE TABLE IF NOT EXISTS password_resets (
            member INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            digest TEXT NOT NULL, issued INTEGER NOT NULL, failures INTEGER NOT NULL
        );
    """)


def get_db(request: Request):
    """Use one transaction per request; the writer reserves its lock before reading."""
    db = connect()
    try:
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            db.execute("BEGIN")
        else:
            db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def _session_key(request: Request) -> str:
    raw = request.cookies.get(COOKIE, "")
    return hashlib.sha256(raw.encode()).hexdigest()


def current_user(request: Request, db=Depends(get_db)):
    if COOKIE not in request.cookies:
        return None
    return db.execute("""
        SELECT u.id, u.name, u.email, u.skills, u.bio, u.discoverable, u.rates
        FROM users u JOIN sessions s ON u.id=s.user_id
        WHERE s.token_hash=? AND s.expires>?
    """, (_session_key(request), int(time.time()))).fetchone()


def require_user(user=Depends(current_user)):
    if user is None:
        raise HTTPException(401, "請先登入會員。")
    return user


def _profile(row: sqlite3.Row):
    return {
        "is_admin": is_admin(row), "id": row["id"], "email": row["email"], "name": row["name"],
        "skills": row["skills"], "bio": row["bio"],
        "discoverable": bool(row["discoverable"]), "rates": json.loads(row["rates"]),
    }


def _start_session(db, request, response, uid):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE expires<=? OR token_hash=?",
               (now, _session_key(request)))
    db.execute("INSERT INTO sessions(token_hash,user_id,expires) VALUES (?,?,?)",
               (hashlib.sha256(token.encode()).hexdigest(), uid, now + SESSION_SECONDS))
    response.set_cookie(
        COOKIE, token, httponly=True, samesite="lax", max_age=SESSION_SECONDS,
        secure=os.getenv("TRACE_HTTPS") == "1", path="/",
    )


def _hash(password: str, salt: bytes) -> str:
    digest = hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3,
                            maxmem=64 * 1024**2, dklen=32)
    return f"scrypt-v1${salt.hex()}${digest.hex()}"


# Sliding window per client address. Runs inside the single application process.
_history: dict[tuple[str, str], deque[float]] = {}
_history_lock = Lock()


def _throttle(request: Request, action: str, record: bool = False):
    key = (action, request.client.host if request.client else "local")
    now = time.monotonic()
    limit = 15 if action == "login" else 30
    with _history_lock:
        if len(_history) >= 4096:
            for other in list(_history):
                if not _history[other] or _history[other][-1] <= now - 600:
                    del _history[other]
            if len(_history) >= 4096 and key not in _history:
                raise HTTPException(429, "目前請求過多，請稍後再試。")
        attempts = _history.setdefault(key, deque())
        while attempts and attempts[0] <= now - 600:
            attempts.popleft()
        if len(attempts) >= limit:
            raise HTTPException(429, "嘗試次數過多，請於 10 分鐘後再試。")
        if record:
            attempts.append(now)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: str


class Register(Credentials):
    terms: str = ""
    name: str
    skills: str = ""
    bio: str = ""
    discoverable: bool = False


class ProfileChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    skills: str | None = None
    bio: str | None = None
    discoverable: bool | None = None
    rates: list[StrictInt] | None = None


def _fields(name, skills, bio):
    name, skills, bio = name.strip(), skills.strip(), bio.strip()
    if not 1 <= len(name) <= 40 or any(ord(c) < 32 for c in name):
        raise HTTPException(422, "請輸入 1 至 40 字的暱稱。")
    if len(skills) > 200 or len(bio) > 600:
        raise HTTPException(422, "專長最多 200 字，簡介最多 600 字。")
    return name, skills, bio


@router.get("/me")
def me(user=Depends(current_user)):
    return _profile(user) if user else None


@router.post("/register")
def register(data: Register, request: Request, response: Response, db=Depends(get_db)):
    if data.terms != VERSION:
        raise HTTPException(422,"請閱讀最新版規範並勾選同意後註冊。")
    email = data.email.strip().casefold()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email):
        raise HTTPException(422, "請輸入完整的電子信箱。")
    if not 8 <= len(data.password) <= 128 or not data.password.strip():
        raise HTTPException(422, "密碼需為 8 至 128 字，不能只有空白。")
    name, skills, bio = _fields(data.name, data.skills, data.bio)
    _throttle(request, "register", record=True)
    hashed = _hash(data.password, secrets.token_bytes(16))
    try:
        uid = db.execute("""
            INSERT INTO users(email,password_hash,name,skills,bio,discoverable,rates)
            VALUES (?,?,?,?,?,?,?)
        """, (email, hashed, name, skills, bio, int(data.discoverable),
              json.dumps(DEFAULT_RATES))).lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "此信箱已註冊，請直接登入。") from None
    record_acceptance(db,uid,"register")
    _start_session(db, request, response, uid)
    return _profile(db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())


@router.post("/login")
def login(data: Credentials, request: Request, response: Response, db=Depends(get_db)):
    _throttle(request, "login")
    email = data.email.strip().casefold()
    row = db.execute("SELECT * FROM users WHERE email=?", (email[:255],)).fetchone()
    # Cost is equivalent for a missing account and an incorrect password.
    salt = bytes.fromhex(row["password_hash"].split("$")[1]) if row else bytes(16)
    candidate = _hash(data.password[:129], salt)
    if not row or not hmac.compare_digest(row["password_hash"], candidate):
        _throttle(request, "login", record=True)
        raise HTTPException(401, "信箱或密碼不正確。")
    _start_session(db, request, response, row["id"])
    return _profile(row)


@router.post("/logout")
def logout(request: Request, response: Response, db=Depends(get_db)):
    db.execute("DELETE FROM sessions WHERE token_hash=?", (_session_key(request),))
    response.delete_cookie(COOKIE, path="/", httponly=True,
                           secure=os.getenv("TRACE_HTTPS") == "1", samesite="lax")
    return {"ok": True}


@router.patch("/me")
def update_me(data: ProfileChange, user=Depends(require_user), db=Depends(get_db)):
    change = data.model_dump(exclude_none=True)
    name, skills, bio = _fields(*(change.get(k, user[k]) for k in ("name", "skills", "bio")))
    rates = change.get("rates", json.loads(user["rates"]))
    if len(rates) != 5 or any(not 100 <= r <= 10_000_000 for r in rates):
        raise HTTPException(422, "請填寫 5 個基礎價格，各項需為 100 至 10,000,000 的整數。")
    db.execute("UPDATE users SET name=?, skills=?, bio=?, discoverable=?, rates=? WHERE id=?",
               (name, skills, bio, int(change.get("discoverable", user["discoverable"])),
                json.dumps(rates), user["id"]))
    return _profile(db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone())


@router.get("/creators")
def creators(q: str = Query("", max_length=200), limit: int = Query(60, ge=1, le=100),
             offset: int = Query(0, ge=0, le=2**63 - 1), user=Depends(current_user), db=Depends(get_db)):
    # Only explicitly public fields. instr() keeps '%' and '_' literal for searches.
    rows = db.execute("""
        SELECT id, name, skills, bio FROM users
        WHERE discoverable=1 AND id!=?
          AND instr(lower(name || ' ' || skills || ' ' || bio),lower(?))>0
        ORDER BY id DESC LIMIT ? OFFSET ?
    """, (user["id"] if user else 0, q.strip(), limit, offset))
    return [dict(r) for r in rows]

# Password recovery for existing local and Postgres accounts.
from fastapi import BackgroundTasks
from http.client import HTTPSConnection
import logging


class RecoveryAddress(BaseModel):
    email: str


class RecoveryChange(RecoveryAddress):
    code: str
    password: str


def _mail_settings():
    key = os.getenv("BREVO_API_KEY", "").strip()
    sender = os.getenv("TRACE_MAIL_FROM", "").strip()
    if not key or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", sender):
        raise HTTPException(503, "重設密碼寄信服務尚未設定，請聯絡網站管理員。")
    return key, sender


def _reset_digest(key, uid, code):
    return hmac.digest(key.encode(), f"reset:{uid}:{code}".encode(), "sha256").hex()


def _deliver_code(key, sender, email, code):
    payload = {"sender": {"email": sender, "name": "TRACE & SOUL"},
               "to": [{"email": email}], "subject": "TRACE & SOUL｜重設密碼驗證碼",
               "textContent": f"你的重設密碼驗證碼為 {code}，10 分鐘內有效。請勿轉交他人。若非本人申請，請忽略此信。"}
    conn = HTTPSConnection("api.brevo.com", timeout=12)
    try:
        conn.request("POST", "/v3/smtp/email", json.dumps(payload).encode(),
                     {"api-key": key, "Content-Type": "application/json", "Accept": "application/json"})
        res = conn.getresponse()
        if not 200 <= res.status < 300:
            logging.warning("Password email rejected by Brevo (HTTP %s)", res.status)
    except Exception:
        logging.warning("Password email delivery unavailable")
    finally:
        conn.close()


@router.post("/forgot-password")
def request_code(data: RecoveryAddress, request: Request, tasks: BackgroundTasks, db=Depends(get_db)):
    key, sender = _mail_settings()
    _throttle(request, "forgot", True)
    email = data.email.strip().casefold()
    if len(email) > 254 or not re.fullmatch(r"[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+", email):
        raise HTTPException(422, "請輸入有效的電子信箱。")
    now = int(time.time())
    db.execute("DELETE FROM password_resets WHERE issued<=?", (now-600,))
    row = db.execute("SELECT id,email FROM users WHERE email=?", (email,)).fetchone()
    if row:
        uid = row["id"]
        old = db.execute("SELECT issued FROM password_resets WHERE member=?", (uid,)).fetchone()
        if not old or old["issued"] <= now-60:
            code = f"{secrets.randbelow(10**10):010d}"
            db.execute("DELETE FROM password_resets WHERE member=?", (uid,))
            db.execute("INSERT INTO password_resets(member,digest,issued,failures) VALUES (?,?,?,0)",
                       (uid, _reset_digest(key, uid, code), now))
            tasks.add_task(_deliver_code, key, sender, row["email"], code)
    return {"ok": True}


@router.post("/reset-password")
def change_password(data: RecoveryChange, request: Request, response: Response, db=Depends(get_db)):
    key, _ = _mail_settings()
    _throttle(request, "reset", True)
    if not 8 <= len(data.password) <= 128 or not data.password.strip():
        raise HTTPException(422, "密碼需為 8 至 128 字，不能只有空白。")
    row = db.execute("""SELECT r.member,r.digest FROM password_resets r
                       JOIN users u ON r.member=u.id WHERE u.email=? AND r.issued>? AND r.failures<5""",
                     (data.email.strip().casefold(), int(time.time())-600)).fetchone()
    if not row or not hmac.compare_digest(row["digest"], _reset_digest(key, row["member"], data.code.strip())):
        if row:
            db.execute("UPDATE password_resets SET failures=failures+1 WHERE member=?", (row["member"],))
        # Return normally so the transaction retains the failed attempt.
        response.status_code = 400
        return {"detail": "驗證碼錯誤或已失效，請確認信箱與最新驗證碼，或重新申請。"}
    uid = row["member"]
    db.execute("UPDATE users SET password_hash=? WHERE id=?", (_hash(data.password, secrets.token_bytes(16)), uid))
    db.execute("DELETE FROM password_resets WHERE member=?", (uid,))
    db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    return {"ok": True}
