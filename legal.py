"""Additive schema for consents, private requests and reversible moderation."""
import os
import time
import secrets
from html import escape
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from core import get_db, require_user, is_admin, VERSION

router = APIRouter()


def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS work_labels (
        post_id INTEGER PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
        method TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS tickets (
        ticket TEXT PRIMARY KEY, sender INTEGER NOT NULL REFERENCES users(id),
        kind TEXT NOT NULL, post_id INTEGER, author INTEGER, body TEXT NOT NULL,
        created INTEGER NOT NULL, state TEXT NOT NULL DEFAULT '待處理',
        reply TEXT NOT NULL DEFAULT '', reviewer INTEGER, reviewed INTEGER
    );
    CREATE INDEX IF NOT EXISTS tickets_by_user ON tickets(sender,created);
    CREATE INDEX IF NOT EXISTS tickets_by_author ON tickets(author,created);
    CREATE TABLE IF NOT EXISTS hidden_works (
        post_id INTEGER PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
        ticket TEXT NOT NULL REFERENCES tickets(ticket)
    );
    CREATE TABLE IF NOT EXISTS review_log (
        ticket TEXT NOT NULL, actor INTEGER NOT NULL, decision TEXT NOT NULL,
        note TEXT NOT NULL, changed INTEGER NOT NULL
    );
    """)


@router.get("/legal", response_class=HTMLResponse)
def policies():
    template = Path(__file__).with_name("policies.html").read_text(encoding="utf-8")
    return template.replace("{{version}}", VERSION).replace("{{operator}}", escape(
        os.getenv("TRACE_OPERATOR") or "營運者尚未設定（測試版）")).replace("{{contact}}", escape(
        os.getenv("TRACE_CONTACT") or "尚未設定公開信箱，會員可先使用「我的申請」"))


class RequestForm(BaseModel):
    kind: Literal["著作權侵害", "冒用身分", "騷擾或不當內容", "疑似詐騙", "其他違規",
                  "下架申訴", "個資權利申請", "刪除帳號申請", "其他問題"]
    post_id: int | None = Field(default=None, ge=1, le=2**63-1)
    body: str = Field(max_length=1500)


@router.post("/api/tickets")
def send(data: RequestForm, db=Depends(get_db), user=Depends(require_user)):
    uid, pid, body = user["id"], data.post_id, data.body.strip()
    if len(body) < 5:
        raise HTTPException(422, "請至少提供五個字的具體說明。")
    owner = None
    if data.kind in ("個資權利申請", "刪除帳號申請", "其他問題"):
        pid = None
    else:
        row = db.execute("""SELECT p.owner_id,h.ticket FROM posts p
                            LEFT JOIN hidden_works h ON p.id=h.post_id WHERE p.id=?""", (pid,)).fetchone()
        if not row or (row["ticket"] and row["owner_id"] != uid):
            raise HTTPException(404, "找不到作品。")
        owner = row["owner_id"]
        if data.kind == "下架申訴":
            if owner != uid or not row["ticket"]:
                raise HTTPException(403, "僅作者可就自己的下架作品申訴。")
        elif owner == uid or row["ticket"]:
            raise HTTPException(422, "請選擇可檢舉的作品。")
    now = int(time.time())
    if db.execute("SELECT COUNT(*) AS n FROM tickets WHERE sender=? AND created>?",
                  (uid, now-3600)).fetchone()["n"] >= 10:
        raise HTTPException(429, "每小時最多送出十件，急件請使用規範頁的聯絡信箱。")
    ticket = secrets.token_hex(8)
    db.execute("INSERT INTO tickets(ticket,sender,kind,post_id,author,body,created) VALUES(?,?,?,?,?,?,?)",
               (ticket,uid,data.kind,pid,owner,body,now))
    return {"ticket":ticket}


def admin(user=Depends(require_user)):
    if not is_admin(user):
        raise HTTPException(403,"限管理員使用。")
    return user


@router.get("/api/tickets")
def mine(db=Depends(get_db), user=Depends(require_user)):
    uid=user["id"]
    sent=db.execute("SELECT ticket,kind,post_id,created,state,reply FROM tickets WHERE sender=? ORDER BY created DESC",(uid,))
    notices=db.execute("""SELECT h.post_id,p.title,t.reply FROM hidden_works h JOIN posts p
                         ON p.id=h.post_id JOIN tickets t ON t.ticket=h.ticket WHERE p.owner_id=?""",(uid,))
    return {"sent":[dict(r) for r in sent],"hidden":[dict(r) for r in notices]}


@router.get("/api/review")
def queue(db=Depends(get_db), user=Depends(admin)):
    rows=db.execute("""SELECT t.*,p.title,h.ticket AS hidden FROM tickets t
                       LEFT JOIN posts p ON t.post_id=p.id LEFT JOIN hidden_works h ON t.post_id=h.post_id
                       ORDER BY (t.reviewed IS NULL) DESC,t.created DESC""")
    return [dict(r) for r in rows]


class Decision(BaseModel):
    action: Literal["下架","恢復","結案","處理中"]
    note: str = Field(max_length=600)


@router.post("/api/review/{ticket}")
def review(ticket:str, data:Decision, db=Depends(get_db), user=Depends(admin)):
    row=db.execute("SELECT * FROM tickets WHERE ticket=?", (ticket,)).fetchone()
    if not row:
        raise HTTPException(404,"查無此案。")
    note,action,pid=data.note.strip(),data.action,row["post_id"]
    if not note:
        raise HTTPException(422,"請說明處理理由。")
    if action in ("下架","恢復"):
        if not pid or not db.execute("SELECT id FROM posts WHERE id=?", (pid,)).fetchone():
            raise HTTPException(409,"無可操作的作品。")
        if action=="下架":
            if db.execute("SELECT 1 FROM hidden_works WHERE post_id=?", (pid,)).fetchone():
                raise HTTPException(409,"已下架，請重整。")
            db.execute("INSERT INTO hidden_works(post_id,ticket) VALUES(?,?)",(pid,ticket))
        else:
            if not db.execute("DELETE FROM hidden_works WHERE post_id=?",(pid,)).rowcount:
                raise HTTPException(409,"目前未下架。")
    elif db.execute("SELECT 1 FROM hidden_works WHERE ticket=?",(ticket,)).fetchone():
        raise HTTPException(409,"此案已下架，請使用恢復或處理另一件申訴。")
    now=int(time.time())
    db.execute("UPDATE tickets SET state=?,reply=?,reviewer=?,reviewed=? WHERE ticket=?",
               (action,note,user["id"],now,ticket))
    db.execute("INSERT INTO review_log(ticket,actor,decision,note,changed) VALUES(?,?,?,?,?)",
               (ticket,user["id"],action,note,now))
    return {"ok":True}
