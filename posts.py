"""Member-owned artwork posts with member-only, per-thread pseudonyms."""
from __future__ import annotations

import io
import json
import re
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from PIL import Image, ImageOps
from pydantic import BaseModel, StrictInt
from starlette.datastructures import UploadFile

from core import get_db, require_user, record_acceptance, VERSION, is_admin

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])
Id = Annotated[int, Path(ge=1, le=2**63 - 1)]
IMAGE_LIMIT = 8 * 1024 * 1024
PIXEL_LIMIT = 20_000_000


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            alias TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT NOT NULL,
            tags TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
        );
        CREATE INDEX IF NOT EXISTS post_owners ON posts(owner_id, id);
        CREATE TABLE IF NOT EXISTS post_images (
            post_id INTEGER PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
            data BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS post_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            alias TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
        );
        CREATE INDEX IF NOT EXISTS post_discussion ON post_comments(post_id, id);
        CREATE TABLE IF NOT EXISTS post_likes (
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            PRIMARY KEY(post_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS post_ratings (
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5),
            PRIMARY KEY(post_id, user_id)
        );
    """)


def _image_data(upload: UploadFile) -> bytes:
    """Decode supported still images and discard EXIF, original names and trailers."""
    raw = upload.file.read(IMAGE_LIMIT + 1)
    if len(raw) > IMAGE_LIMIT:
        raise HTTPException(413, "圖片大小請控制在 8 MB 以內。")
    try:
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as src:
            if src.width * src.height > PIXEL_LIMIT:
                raise HTTPException(413, "圖片解析度過大，請縮小至 2,000 萬像素以內。")
            if getattr(src, "is_animated", False):
                raise HTTPException(422, "僅支援靜態圖片。")
            src.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
            decoded = ImageOps.exif_transpose(src)
            alpha = "A" in decoded.getbands() or "transparency" in decoded.info
            image = decoded.convert("RGBA" if alpha else "RGB")
            image.info.clear()
            result = io.BytesIO()
            image.save(result, format="WEBP", quality=90, method=4)
            return result.getvalue()
    except HTTPException:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, EOFError):
        raise HTTPException(422, "無法讀取圖片，請選擇有效的 JPG、PNG 或 WebP 檔案。") from None


def _tags(raw: str) -> list[str]:
    items = [s.strip().lstrip("#").strip() for s in re.split("[,，、]", raw)]
    tags = list(dict.fromkeys(t for t in items if t))
    if len(tags) > 8 or any(len(t) > 24 for t in tags):
        raise HTTPException(422, "最多 8 個標籤，每個標籤最多 24 字。")
    return tags


def _alias():
    # No persistent public user ID or nickname links different discussions.
    return "匿名創作者 " + secrets.token_hex(3).upper()


def _find(db, pid, owner=None):
    post = db.execute("SELECT * FROM posts WHERE id=? AND id NOT IN (SELECT post_id FROM hidden_works)", (pid,)).fetchone()
    if post is None:
        raise HTTPException(404, "找不到這篇投稿。")
    if owner is not None and owner != post["owner_id"]:
        raise HTTPException(403, "只有投稿者可以管理這篇投稿。")
    return post


# The only viewer-specific fields are ownership and that viewer's own interactions.
_SUMMARY = """
    SELECT (SELECT method FROM work_labels WHERE post_id=p.id) AS method, p.id, p.title, p.content, p.category, p.tags, p.created_at, p.alias,
           p.owner_id=:uid AS mine,
           EXISTS(SELECT 1 FROM post_images WHERE post_id=p.id) AS image,
           (SELECT COUNT(*) FROM post_likes WHERE post_id=p.id) AS likes,
           EXISTS(SELECT 1 FROM post_likes WHERE post_id=p.id AND user_id=:uid) AS liked,
           (SELECT COALESCE(ROUND(AVG(score),1),0) FROM post_ratings WHERE post_id=p.id) AS rating,
           (SELECT COUNT(*) FROM post_ratings WHERE post_id=p.id) AS ratings,
           COALESCE((SELECT score FROM post_ratings WHERE post_id=p.id AND user_id=:uid),0) AS my_rating,
           (SELECT COUNT(*) FROM post_comments WHERE post_id=p.id) AS comments
    FROM posts p
"""


def _summary(row):
    post = dict(row)
    post["tags"] = json.loads(post["tags"])
    post["mine"] = bool(post["mine"])
    post["liked"] = bool(post["liked"])
    post["image"] = f"/api/posts/{row['id']}/image" if post["image"] else None
    return post


def _detail(db, pid, uid, admin=False):
    if not admin and db.execute("SELECT 1 FROM hidden_works WHERE post_id=?", (pid,)).fetchone():
        raise HTTPException(404, "找不到這篇投稿。")
    row = db.execute(_SUMMARY + " WHERE p.id=:pid", {"pid": pid, "uid": uid}).fetchone()
    if row is None:
        raise HTTPException(404, "找不到這篇投稿。")
    post = _summary(row)
    rows = db.execute("""
        SELECT c.id, c.alias, c.content, c.created_at,
               c.user_id=? AS mine, c.user_id=p.owner_id AS is_author
        FROM post_comments c JOIN posts p ON c.post_id=p.id
        WHERE p.id=? ORDER BY c.id
    """, (uid, pid))
    post["discussion"] = [
        {**dict(c), "mine": bool(c["mine"]), "is_author": bool(c["is_author"])}
        for c in rows
    ]
    return post


@router.get("/posts")
def list_posts(q: str = Query("", max_length=200), category: str = Query("", max_length=40),
               mine: bool = False, sort: Literal["new", "popular"] = "new",
               limit: int = Query(60, ge=1, le=100), offset: int = Query(0, ge=0, le=2**63 - 1),
               db=Depends(get_db), user=Depends(require_user)):
    order = "likes DESC, comments DESC, p.id DESC" if sort == "popular" else "p.id DESC"
    rows = db.execute(_SUMMARY + """
        WHERE p.id NOT IN (SELECT post_id FROM hidden_works) AND (:mine=0 OR p.owner_id=:uid)
          AND (:category='' OR p.category=:category)
          AND instr(lower(p.title || ' ' || p.content || ' ' || p.tags),lower(:q))>0
        ORDER BY """ + order + " LIMIT :limit OFFSET :offset", {
            "uid": user["id"], "mine": int(mine),
            "category": category.strip(), "q": q.strip().lstrip("#"),
            "limit": limit, "offset": offset,
        })
    return [_summary(row) for row in rows]


@router.get("/posts/{pid}")
def get_post(pid: Id, db=Depends(get_db), user=Depends(require_user)):
    return _detail(db, pid, user["id"], is_admin(user))


@router.get("/posts/{pid}/image")
def get_image(pid: Id, db=Depends(get_db), user=Depends(require_user)):
    if not is_admin(user):
        _find(db,pid)
    row = db.execute("SELECT data FROM post_images WHERE post_id=?", (pid,)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到這張圖片。")
    return Response(row["data"], media_type="image/webp",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


async def _post_form(request: Request):
    # Keep absent PATCH fields distinct from fields intentionally cleared by the user.
    async with request.form(max_files=1, max_fields=10, max_part_size=65536) as form:
        yield form


def _save(db, uid, form, pid=None):
    old = _find(db, pid, uid) if pid is not None else None
    for key, value in form.multi_items():
        if key not in {"title", "content", "category", "tags", "image", "remove_image", "rights", "method"}:
            raise HTTPException(422, "投稿包含無法辨識的欄位。")
        if key != "image" and not isinstance(value, str):
            raise HTTPException(422, "請檢查投稿欄位格式。")
    method = form.get("method")
    if method not in ("手繪","數位繪圖","攝影","AI 輔助創作","AI 生成作品","混合媒材","其他"):
        raise HTTPException(422,"請標示創作方式。")
    if form.get("rights") != VERSION:
        raise HTTPException(422,"請確認作品權利及展示授權。")
    title = form.get("title", old["title"] if old else "").strip()
    content = form.get("content", old["content"] if old else "").strip()
    category = form.get("category", old["category"] if old else "").strip()
    tags = (json.dumps(_tags(form["tags"]), ensure_ascii=False)
            if "tags" in form else old["tags"] if old else "[]")
    if not 1 <= len(title) <= 100:
        raise HTTPException(422, "請輸入 1 至 100 字的作品標題。")
    if not 1 <= len(category) <= 40:
        raise HTTPException(422, "請選擇作品分類，最多 40 字。")
    if len(content) > 3000:
        raise HTTPException(422, "作品說明最多 3,000 字。")
    remove = form.get("remove_image", "").lower() in {"1", "true", "yes", "on"}
    upload = form.get("image")
    if upload and not isinstance(upload, UploadFile):
        raise HTTPException(422, "請上傳圖片檔案。")
    image = _image_data(upload) if upload and upload.filename else None
    if not content and not image:
        if remove or not old or not db.execute(
            "SELECT 1 FROM post_images WHERE post_id=?", (pid,)
        ).fetchone():
            raise HTTPException(422, "請上傳作品或填寫作品說明。")
    if old is None:
        pid = db.execute("""
            INSERT INTO posts(owner_id,alias,title,content,category,tags) VALUES (?,?,?,?,?,?)
        """, (uid, _alias(), title, content, category, tags)).lastrowid
    else:
        db.execute("UPDATE posts SET title=?,content=?,category=?,tags=? WHERE id=?",
                   (title, content, category, tags, pid))
    if image:
        db.execute("INSERT OR REPLACE INTO post_images(post_id,data) VALUES(?,?)", (pid, image))
    elif remove:
        db.execute("DELETE FROM post_images WHERE post_id=?", (pid,))
    db.execute("""INSERT INTO work_labels(post_id,method) VALUES (?,?)
                  ON CONFLICT(post_id) DO UPDATE SET method=excluded.method""",(pid,method))
    record_acceptance(db,uid,"work",pid)
    return _detail(db, pid, uid)


@router.post("/posts")
def add_post(user=Depends(require_user), form=Depends(_post_form), db=Depends(get_db)):
    return _save(db, user["id"], form)


@router.patch("/posts/{pid}")
def update_post(pid: Id, user=Depends(require_user), form=Depends(_post_form), db=Depends(get_db)):
    return _save(db, user["id"], form, pid)


@router.delete("/posts/{pid}")
def delete_post(pid: Id, user=Depends(require_user), db=Depends(get_db)):
    _find(db, pid, user["id"])
    db.execute("DELETE FROM posts WHERE id=?", (pid,))
    return {"ok": True}


@router.post("/posts/{pid}/like")
def toggle_like(pid: Id, user=Depends(require_user), db=Depends(get_db)):
    _find(db, pid)
    key = (pid, user["id"])
    removed = db.execute("DELETE FROM post_likes WHERE post_id=? AND user_id=?", key).rowcount
    if not removed:
        db.execute("INSERT INTO post_likes(post_id,user_id) VALUES (?,?)", key)
    return _detail(db, *key)


class Rating(BaseModel):
    score: StrictInt


@router.put("/posts/{pid}/rating")
def rate(pid: Id, data: Rating, user=Depends(require_user), db=Depends(get_db)):
    post = _find(db, pid)
    if post["owner_id"] == user["id"]:
        raise HTTPException(403, "不能為自己的投稿評分。")
    if not 1 <= data.score <= 5:
        raise HTTPException(422, "請選擇 1 至 5 顆星。")
    db.execute("""
        INSERT INTO post_ratings(post_id,user_id,score) VALUES (?,?,?)
        ON CONFLICT(post_id,user_id) DO UPDATE SET score=excluded.score
    """, (pid, user["id"], data.score))
    return _detail(db, pid, user["id"])


class Comment(BaseModel):
    content: str


@router.post("/posts/{pid}/comments")
def comment(pid: Id, data: Comment, user=Depends(require_user), db=Depends(get_db)):
    post = _find(db, pid)
    content = data.content.strip()
    if not 1 <= len(content) <= 800:
        raise HTTPException(422, "請輸入 1 至 800 字的留言。")
    uid = user["id"]
    if uid == post["owner_id"]:
        alias = post["alias"]
    else:
        previous = db.execute("SELECT alias FROM post_comments WHERE post_id=? AND user_id=? LIMIT 1",
                              (pid, uid)).fetchone()
        alias = previous["alias"] if previous else _alias()
    db.execute("INSERT INTO post_comments(post_id,user_id,alias,content) VALUES(?,?,?,?)",
               (pid, uid, alias, content))
    return _detail(db, pid, uid)


@router.delete("/posts/{pid}/comments/{cid}")
def delete_comment(pid: Id, cid: Id, user=Depends(require_user), db=Depends(get_db)):
    row = db.execute("SELECT user_id FROM post_comments WHERE id=? AND post_id=?", (cid, pid)).fetchone()
    if not row:
        raise HTTPException(404, "找不到這則留言。")
    if row["user_id"] != user["id"]:
        raise HTTPException(403, "只能刪除自己發表的留言。")
    db.execute("DELETE FROM post_comments WHERE id=?", (cid,))
    return _detail(db, pid, user["id"])
