"""Public listings and private two-person threads for TRACE & SOUL.

Every mutating endpoint uses the write transaction opened by core.get_db.
In particular, selecting one artist and declining other offers is atomic.
"""
from datetime import date, datetime, timedelta, timezone
from sqlite3 import Connection, Row
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from core import current_user, get_db, require_user

router = APIRouter(prefix="/api")
DB = Annotated[Connection, Depends(get_db)]
Member = Annotated[Row, Depends(require_user)]
Viewer = Annotated[Row | None, Depends(current_user)]
Id = Annotated[int, Path(ge=1, le=2**63 - 1)]
Money = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]
Kind = Literal["collab", "commission"]
Status = Literal["open", "active", "completed", "closed"]
STAGES = {"草圖": 10, "線稿": 35, "上色": 65, "完稿": 90, "已結案": 100}
TAIPEI = timezone(timedelta(hours=8))


def setup(db: Connection):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL CHECK(kind IN ('collab','commission')),
        owner_id INTEGER NOT NULL REFERENCES users(id),
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        style TEXT NOT NULL,
        terms TEXT NOT NULL,
        budget INTEGER NOT NULL CHECK(budget >= 0),
        deadline TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('open','active','completed','closed')),
        stage TEXT NOT NULL,
        progress INTEGER NOT NULL CHECK(progress BETWEEN 0 AND 100),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS project_by_owner ON projects(owner_id,updated_at);
    CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        applicant_id INTEGER NOT NULL REFERENCES users(id),
        direction TEXT NOT NULL CHECK(direction IN ('apply','invite')),
        status TEXT NOT NULL CHECK(status IN ('pending','accepted','rejected','withdrawn')),
        quote INTEGER NOT NULL,
        message TEXT NOT NULL,
        owner_unread INTEGER NOT NULL DEFAULT 0,
        applicant_unread INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE UNIQUE INDEX IF NOT EXISTS active_application
        ON applications(project_id,applicant_id) WHERE status IN ('pending','accepted');
    CREATE INDEX IF NOT EXISTS app_by_project ON applications(project_id,status);
    CREATE INDEX IF NOT EXISTS app_by_member ON applications(applicant_id,updated_at);
    CREATE TABLE IF NOT EXISTS project_messages (
        id INTEGER PRIMARY KEY,
        application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
        sender_id INTEGER NOT NULL REFERENCES users(id),
        body TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS messages_by_thread ON project_messages(application_id,id);
    CREATE TABLE IF NOT EXISTS project_history (
        id INTEGER PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        stage TEXT NOT NULL,
        progress INTEGER NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS history_by_project ON project_history(project_id,id);
    """)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Edit(Input):
    title: str | None = Field(None, min_length=1, max_length=80)
    description: str | None = Field(None, min_length=1, max_length=3000)
    style: str | None = Field(None, min_length=1, max_length=120)
    terms: str | None = Field(None, max_length=1000)
    budget: Money | None = None
    deadline: str | None = Field(None, max_length=10)


class Listing(Input):
    kind: Kind
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=3000)
    style: str = Field(min_length=1, max_length=120)
    terms: str = Field("", max_length=1000)
    budget: Money = 0
    deadline: str = Field("", max_length=10)


class Offer(Input):
    message: str = Field(min_length=1, max_length=1500)
    quote: Money = 0


class Invitation(Offer):
    applicant_id: int = Field(strict=True, ge=1, le=2**63 - 1)


class Decision(Input):
    action: Literal["accept", "reject", "withdraw"]


class Progress(Input):
    status: Status | None = None
    progress: int | None = Field(None, strict=True, ge=0, le=100)
    stage: str | None = Field(None, max_length=12)


class Message(Input):
    body: str = Field(min_length=1, max_length=2000)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _validate_listing(kind, budget, deadline):
    if kind == "commission" and not budget:
        raise HTTPException(422, "請填寫至少 1 元的委託預算。")
    if deadline:
        try:
            target = date.fromisoformat(deadline)
            if target.isoformat() != deadline:
                raise ValueError
        except ValueError:
            raise HTTPException(422, "請使用 YYYY-MM-DD 格式填寫日期。") from None
        if target < datetime.now(TAIPEI).date():
            raise HTTPException(422, "截止日不能早於今天。")


_PROJECT = """
SELECT p.*, u.name AS owner_name,
    (SELECT COUNT(*) FROM applications a WHERE a.project_id=p.id
      AND a.status IN ('pending','accepted')) AS application_count
FROM projects p JOIN users u ON u.id=p.owner_id
"""
# Owner and applicant are the only people who may see the offer, private
# quotation and conversation. Other partners on the same project are excluded.
_OFFER = """
SELECT a.id,a.project_id,a.applicant_id,a.direction,a.status,a.quote,a.message,
       a.created_at,a.updated_at,a.owner_unread,a.applicant_unread,
       p.title AS project_title,p.kind,p.status AS project_status,p.stage,p.progress,
       p.owner_id,p.style AS project_style,p.budget,p.deadline,
       owner.name AS owner_name,artist.name AS applicant_name,
       CASE WHEN artist.discoverable THEN artist.skills ELSE '' END AS applicant_skills,
       COALESCE((SELECT body FROM project_messages m WHERE m.application_id=a.id
         ORDER BY m.id DESC LIMIT 1),a.message) AS last_message
FROM applications a JOIN projects p ON a.project_id=p.id
JOIN users owner ON owner.id=p.owner_id JOIN users artist ON artist.id=a.applicant_id
"""


def _project(db, pid):
    row = db.execute(_PROJECT + " WHERE p.id=?", (pid,)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到這個企劃或委託。")
    return dict(row)


def _offer_view(row, uid):
    a = dict(row)
    owner = uid == a["owner_id"]
    initiator = owner == (a["direction"] == "invite")
    a["can_decide"] = a["status"] == "pending" and not initiator
    a["can_withdraw"] = a["status"] == "pending" and initiator
    for_owner, for_artist = a.pop("owner_unread"), a.pop("applicant_unread")
    a["unread"] = for_owner if owner else for_artist
    return a


def _offer(db, aid, uid):
    row = db.execute(_OFFER + " WHERE a.id=? AND (p.owner_id=? OR a.applicant_id=?)",
                     (aid, uid, uid)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到這筆申請或邀請。")
    return _offer_view(row, uid)


def _detail(db, pid, uid):
    p = _project(db, pid)
    p.update(mine=uid == p["owner_id"], my_application=None, applications=[], history=[])
    if uid is None:
        return p
    rows = db.execute(_OFFER + """ WHERE p.id=? AND (p.owner_id=? OR a.applicant_id=?)
                                  ORDER BY a.id DESC""", (pid, uid, uid))
    p["applications"] = [_offer_view(r, uid) for r in rows]
    if not p["mine"] and p["applications"]:
        p["my_application"] = p["applications"][0]
    if p["mine"] or any(a["status"] == "accepted" for a in p["applications"]):
        p["history"] = [dict(r) for r in db.execute(
            "SELECT stage,progress,created_at FROM project_history WHERE project_id=? ORDER BY id",
            (pid,))]
    return p


@router.get("/projects")
def listings(db: DB, user: Viewer, kind: Kind | None = None,
             q: str = Query("", max_length=200), style: str = Query("", max_length=120),
             min_budget: int = Query(0, ge=0, le=100_000_000),
             max_budget: int = Query(100_000_000, ge=0, le=100_000_000),
             mine: bool = False, status: Status | None = None):
    if mine and not user:
        raise HTTPException(401, "請先登入。")
    if max_budget < min_budget:
        raise HTTPException(422, "預算上限不能低於下限。")
    uid = user["id"] if user else None
    rows = db.execute(_PROJECT + """
        WHERE (:kind IS NULL OR p.kind=:kind) AND (:status IS NULL OR p.status=:status)
        AND (:mine=0 OR p.owner_id=:uid) AND p.budget BETWEEN :lo AND :hi
        AND instr(lower(p.style), lower(:style))>0
        AND instr(lower(p.title || ' ' || p.description || ' ' || p.style || ' ' ||
                        p.terms || ' ' || u.name),lower(:q))>0
        ORDER BY p.updated_at DESC,p.id DESC""",
        dict(kind=kind, status=status, mine=mine, uid=uid, lo=min_budget, hi=max_budget,
             style=style.strip(), q=q.strip()))
    projects = [dict(r) for r in rows]
    latest = {}
    if uid and projects:
        for a in db.execute(_OFFER + """ WHERE a.id IN (SELECT MAX(id) FROM applications
                                  WHERE applicant_id=? GROUP BY project_id)""", (uid,)):
            latest[a["project_id"]] = _offer_view(a, uid)
    for p in projects:
        p.update(mine=uid == p["owner_id"], my_application=latest.get(p["id"]))
    return projects


@router.get("/projects/{pid}")
def detail(pid: Id, db: DB, user: Viewer):
    return _detail(db, pid, user["id"] if user else None)


def _record(db, pid, stage, percent, now):
    db.execute("INSERT INTO project_history(project_id,stage,progress,created_at) VALUES(?,?,?,?)",
               (pid, stage, percent, now))


@router.post("/projects")
def create(data: Listing, db: DB, user: Member):
    _validate_listing(data.kind, data.budget, data.deadline)
    now = _now()
    stage = "招募中" if data.kind == "collab" else "待接案"
    pid = db.execute("""
        INSERT INTO projects(kind,owner_id,title,description,style,terms,budget,deadline,
                             status,stage,progress,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,'open',?,0,?,?)""",
        (data.kind, user["id"], data.title, data.description, data.style, data.terms,
         data.budget, data.deadline, stage, now, now)).lastrowid
    _record(db, pid, stage, 0, now)
    return _detail(db, pid, user["id"])


@router.patch("/projects/{pid}")
def edit(pid: Id, data: Edit, db: DB, user: Member):
    p = _project(db, pid)
    if user["id"] != p["owner_id"]:
        raise HTTPException(403, "只有發起人能編輯內容。")
    if p["status"] != "open":
        raise HTTPException(409, "確定人選或結束招募後，無法修改刊登內容。")
    fields = data.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(422, "請填寫要修改的內容。")
    p.update(fields)
    _validate_listing(p["kind"], p["budget"], p["deadline"])
    now = _now()
    db.execute("""UPDATE projects SET title=?,description=?,style=?,terms=?,budget=?,
                  deadline=?,updated_at=? WHERE id=?""",
               (p["title"], p["description"], p["style"], p["terms"], p["budget"],
                p["deadline"], now, pid))
    db.execute("""UPDATE applications SET applicant_unread=applicant_unread+1,updated_at=?
                  WHERE project_id=? AND status='pending'""", (now, pid))
    return _detail(db, pid, user["id"])


def _create_offer(db, p, uid, artist, direction, data):
    if p["status"] != "open" and not (p["kind"] == "collab" and p["status"] == "active"):
        raise HTTPException(409, "這個案件已停止受理申請。")
    if artist == p["owner_id"]:
        raise HTTPException(403, "不能邀請自己或申請自己發布的案件。")
    if db.execute("""SELECT 1 FROM applications WHERE project_id=? AND applicant_id=?
                     AND status IN ('pending','accepted')""", (p["id"], artist)).fetchone():
        raise HTTPException(409, "雙方已有待回覆或已接受的申請。")
    now = _now()
    aid = db.execute("""INSERT INTO applications(project_id,applicant_id,direction,status,quote,
                        message,owner_unread,applicant_unread,created_at,updated_at)
                        VALUES(?,?,?,'pending',?,?,?,?,?,?)""",
                     (p["id"], artist, direction, data.quote, data.message,
                      direction == "apply", direction == "invite", now, now)).lastrowid
    return _offer(db, aid, uid)


@router.post("/projects/{pid}/apply")
def apply(pid: Id, data: Offer, db: DB, user: Member):
    return _create_offer(db, _project(db, pid), user["id"], user["id"], "apply", data)


@router.post("/projects/{pid}/invite")
def invite(pid: Id, data: Invitation, db: DB, user: Member):
    p = _project(db, pid)
    if user["id"] != p["owner_id"]:
        raise HTTPException(403, "只有發起人能邀請合作者。")
    if p["kind"] != "collab":
        raise HTTPException(409, "只有聯名合作企劃能發送邀請。")
    if not db.execute("SELECT 1 FROM users WHERE id=? AND discoverable=1",
                      (data.applicant_id,)).fetchone():
        raise HTTPException(404, "找不到這位公開招募的創作者。")
    return _create_offer(db, p, user["id"], data.applicant_id, "invite", data)


def _reject_rest(db, pid, now):
    db.execute("""UPDATE applications SET status='rejected',updated_at=?,
                  applicant_unread=applicant_unread+1 WHERE project_id=? AND status='pending'""",
               (now, pid))


@router.post("/applications/{aid}/decision")
def decision(aid: Id, data: Decision, db: DB, user: Member):
    uid = user["id"]
    a = _offer(db, aid, uid)
    if a["status"] != "pending":
        raise HTTPException(409, "對方已回覆，或申請已失效。")
    if (data.action == "withdraw") != a["can_withdraw"]:
        raise HTTPException(403, "只有提出的一方能撤回，收到的一方能接受或拒絕。")
    now = _now()
    status = {"accept": "accepted", "reject": "rejected", "withdraw": "withdrawn"}[data.action]
    owner = uid == a["owner_id"]
    db.execute("""UPDATE applications SET status=?,updated_at=?,owner_unread=owner_unread+?,
                  applicant_unread=applicant_unread+? WHERE id=?""",
               (status, now, not owner, owner, aid))
    if status == "accepted" and a["project_status"] == "open":
        pid = a["project_id"]
        if a["kind"] == "commission":
            stage, percent = "草圖", STAGES["草圖"]
            _reject_rest(db, pid, now)
        else:
            stage, percent = "進行中", 0
        db.execute("""UPDATE projects SET status='active',stage=?,progress=?,updated_at=?
                      WHERE id=?""", (stage, percent, now, pid))
        _record(db, pid, stage, percent, now)
    return _offer(db, aid, uid)


def _next_stage(p, data, owner):
    if p["status"] in ("closed", "completed"):
        raise HTTPException(409, "案件已結束。")
    if data.status == "closed":
        if not owner:
            raise HTTPException(403, "只有發起人能關閉案件。")
        if p["status"] != "open":
            raise HTTPException(409, "已媒合的案件須透過更新進度來結案。")
        return "closed", "已關閉", 0
    if p["status"] != "active":
        raise HTTPException(409, "請先確認合作或接案人選。")
    if p["kind"] == "collab":
        percent = data.progress
        if percent is None and data.status == "completed":
            percent = 100
        if percent is None or data.stage is not None:
            raise HTTPException(422, "請填寫合作進度百分比。")
        stage = "已完成" if percent == 100 else "進行中"
    else:
        stage = data.stage
        if stage not in STAGES or data.progress is not None:
            raise HTTPException(422, "請選擇草圖、線稿、上色、完稿或已結案。")
        percent = STAGES[stage]
    if percent == 100 and not owner:
        raise HTTPException(403, "請由發起人確認並結案。")
    if percent <= p["progress"]:
        raise HTTPException(409, "請選擇比目前更後面的進度。")
    status = "completed" if percent == 100 else "active"
    if data.status and data.status != status:
        raise HTTPException(422, "狀態與進度不符。")
    return status, stage, percent


@router.post("/projects/{pid}/progress")
def progress(pid: Id, data: Progress, db: DB, user: Member):
    p = _project(db, pid)
    uid = user["id"]
    owner = uid == p["owner_id"]
    if not owner and not db.execute("""SELECT 1 FROM applications WHERE project_id=?
                                    AND applicant_id=? AND status='accepted'""",
                                    (pid, uid)).fetchone():
        raise HTTPException(403, "只有發起人和已確認的夥伴能更新進度。")
    status, stage, percent = _next_stage(p, data, owner)
    now = _now()
    db.execute("UPDATE projects SET status=?,stage=?,progress=?,updated_at=? WHERE id=?",
               (status, stage, percent, now, pid))
    _record(db, pid, stage, percent, now)
    if status in ("completed", "closed"):
        _reject_rest(db, pid, now)
    # A change by one collaborator should produce just one alert for the owner.
    db.execute("""UPDATE applications SET updated_at=?,
                  owner_unread=owner_unread+(applicant_id=?),
                  applicant_unread=applicant_unread+(applicant_id<>?)
                  WHERE project_id=? AND status='accepted'""", (now, uid, uid, pid))
    return _detail(db, pid, uid)


@router.get("/inbox")
def inbox(db: DB, user: Member):
    uid = user["id"]
    rows = db.execute(_OFFER + """ WHERE p.owner_id=? OR a.applicant_id=?
                                  ORDER BY a.updated_at DESC,a.id DESC""", (uid, uid))
    return [_offer_view(r, uid) for r in rows]


@router.post("/applications/{aid}/read")
def mark_read(aid: Id, db: DB, user: Member):
    a = _offer(db, aid, user["id"])
    if user["id"] == a["owner_id"]:
        db.execute("UPDATE applications SET owner_unread=0 WHERE id=?", (aid,))
    else:
        db.execute("UPDATE applications SET applicant_unread=0 WHERE id=?", (aid,))
    return {"ok": True}


@router.get("/applications/{aid}/messages")
def messages(aid: Id, db: DB, user: Member):
    _offer(db, aid, user["id"])
    return [dict(r) for r in db.execute("""
        SELECT m.id,m.sender_id,u.name AS sender_name,m.body,m.created_at FROM project_messages m
        JOIN users u ON u.id=m.sender_id WHERE m.application_id=? ORDER BY m.id""", (aid,))]


@router.post("/applications/{aid}/messages")
def send(aid: Id, data: Message, db: DB, user: Member):
    uid = user["id"]
    a = _offer(db, aid, uid)
    if a["status"] not in ("pending", "accepted") or a["project_status"] in ("closed", "completed"):
        raise HTTPException(409, "對話已結束，可以查閱過去訊息。")
    now = _now()
    mid = db.execute("""INSERT INTO project_messages(application_id,sender_id,body,created_at)
                        VALUES(?,?,?,?)""", (aid, uid, data.body, now)).lastrowid
    owner = uid == a["owner_id"]
    db.execute("""UPDATE applications SET updated_at=?,owner_unread=owner_unread+?,
                  applicant_unread=applicant_unread+? WHERE id=?""", (now, not owner, owner, aid))
    return {"id": mid, "sender_id": uid, "sender_name": user["name"], "body": data.body,
            "created_at": now}
