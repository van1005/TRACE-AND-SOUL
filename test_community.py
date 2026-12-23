"""會員、匿名投稿、作品隱私與權限整合測試。"""

import io
import os
import unittest
from contextlib import ExitStack, closing
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image


class CommunityTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, TRACE_DATA=folder, TRACE_HTTPS="1"))
        from app import app

        def client():
            return stack.enter_context(TestClient(
                app, base_url="https://testserver", client=("192.0.2.45", 50000),
                headers={"X-Requested-With": "TraceSoul"},
            ))

        self.guest, self.author, self.reader = client(), client(), client()
        self.login = {"email": "ink@example.org", "password": "TestGallery!2026"}
        self.account = {**self.login, "terms":"2026-12-24.1", "name": "林試作者", "skills": "鉛筆素描"}
        self.register = self.author.post("/api/register", json=self.account)
        self.author_id = self.ok(self.register)["id"]
        self.ok(self.reader.post("/api/register", json={
            **self.login, "terms":"2026-12-24.1", "email": "reader@example.org", "name": "張試讀者",
        }))
        self.post = {"rights":"2026-12-24.1","method":"攝影", "title": "遠方的燈塔", "category": "插畫", "content": "夜航",
                     "tags": "#航海，燈光、航海, 港口"}

    def ok(self, response):
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_authentication_login_logout_and_cookie_revocation(self):
        from core import connect

        cookie = self.register.headers["set-cookie"].lower()
        for attribute in ("httponly", "secure", "samesite=lax"):
            self.assertIn(attribute, cookie)
        self.assertNotIn("password", self.register.text)
        with closing(connect()) as db:
            hashes = [row[0] for row in db.execute("SELECT password_hash FROM users")]
        # 同一組測試密碼在兩個帳號應有不同的加鹽雜湊。
        self.assertEqual(len(set(hashes)), 2)
        self.assertTrue(all(self.login["password"] not in value for value in hashes))
        duplicate = self.guest.post("/api/register", json=self.account | {"email": "INK@example.org"})
        self.assertEqual(duplicate.status_code, 409)
        self.guest.cookies.update(self.author.cookies)
        self.assertEqual(self.ok(self.guest.get("/api/me"))["id"], self.author_id)
        self.ok(self.author.post("/api/logout"))
        self.assertIsNone(self.ok(self.guest.get("/api/me")))
        self.assertEqual(self.guest.post("/api/posts", data=self.post).status_code, 401)
        wrong = self.login | {"password": "WrongPass!2468"}
        self.assertEqual(self.author.post("/api/login", json=wrong).status_code, 401)
        self.assertIsNone(self.ok(self.author.get("/api/me")))
        self.assertEqual(self.ok(self.author.post("/api/login", json=self.login))["id"], self.author_id)

    def test_writes_require_the_app_header(self):
        post = self.ok(self.author.post("/api/posts", data=self.post))
        cross_site = self.author.post("/api/posts", data=self.post, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(cross_site.status_code, 403)
        del self.author.headers["X-Requested-With"]
        self.assertEqual(self.author.post("/api/posts", data=self.post).status_code, 403)
        self.assertEqual(self.author.delete(f'/api/posts/{post["id"]}').status_code, 403)
        self.author.headers["X-Requested-With"] = "Other"
        self.assertEqual(self.author.patch("/api/me", json={"name": "測試"}).status_code, 403)
        self.assertEqual(self.ok(self.author.get("/api/me"))["name"], self.account["name"])
        self.assertEqual(len(self.ok(self.author.get("/api/posts"))), 1)

    def test_public_profile_opt_in_and_personal_pricing(self):
        self.assertEqual(self.ok(self.reader.get("/api/creators")), [])
        rates = [1550, 3300, 5000, 5750, 7500]
        self.ok(self.author.patch("/api/me", json={"discoverable": True, "rates": rates}))
        profile = self.ok(self.reader.get("/api/creators", params={"q": "素描"}))[0]
        self.assertEqual(profile["name"], self.account["name"])
        self.assertTrue({"email", "password_hash", "rates"}.isdisjoint(profile))
        self.assertEqual(self.ok(self.author.get("/api/creators")), [])
        for invalid in ([0] * 5, rates[:-1]):
            self.assertEqual(self.author.patch("/api/me", json={"rates": invalid}).status_code, 422)
        self.ok(self.author.post("/api/logout"))
        self.assertEqual(self.ok(self.author.post("/api/login", json=self.login))["rates"], rates)
        self.assertNotEqual(self.ok(self.reader.get("/api/me"))["rates"], rates)
        self.ok(self.author.patch("/api/me", json={"discoverable": False}))
        self.assertEqual(self.ok(self.reader.get("/api/creators")), [])

    def test_artwork_strips_metadata_honors_orientation_and_can_be_removed(self):
        # 使用合成的 JPEG 測試資料，沒有真實個資或相片。
        exif = Image.Exif()
        exif[274] = 6
        exif[315] = "Private Artist Metadata"
        buf = io.BytesIO()
        Image.new("RGB", (40, 26), "navy").save(buf, "JPEG", exif=exif)
        files = {"image": ("private-name.jpg", buf.getvalue(), "image/jpeg")}
        post = self.ok(self.author.post("/api/posts", data=self.post | {"content": ""}, files=files))
        url = f'/api/posts/{post["id"]}'
        image = self.reader.get(post["image"])
        self.assertEqual(image.headers["content-type"], "image/webp")
        self.assertNotIn(b"Private Artist Metadata", image.content)
        self.assertNotIn("private-name.jpg", str(post) + str(image.headers))
        with Image.open(io.BytesIO(image.content)) as decoded:
            self.assertEqual(decoded.size, (26, 40))
            self.assertFalse(decoded.getexif())
        self.assertEqual(self.reader.patch(url, data={"remove_image": "1"}).status_code, 403)
        self.assertEqual(self.author.patch(url, data={"remove_image": "1"}).status_code, 422)
        self.assertEqual(self.reader.get(post["image"]).content, image.content)
        edited = self.ok(self.author.patch(url, data={"method":"攝影","rights":"2026-12-24.1","content": "補充說明", "remove_image": "1"}))
        self.assertIsNone(edited["image"])
        self.assertEqual(self.reader.get(post["image"]).status_code, 404)

    def test_members_only_and_revoked_session(self):
        buf = io.BytesIO()
        Image.new("RGB", (16, 16), "white").save(buf, "PNG")
        post = self.ok(self.author.post("/api/posts", data=self.post,
                       files={"image": ("sample.png", buf.getvalue(), "image/png")}))
        paths = ["/api/posts", "/api/posts?q=abc", "/api/posts?sort=popular",
                 f"/api/posts/{post['id']}", post["image"]]
        for path in paths:
            self.assertEqual(self.guest.get(path).status_code, 401)
            response = self.reader.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response.headers["cache-control"])
        self.guest.cookies.update(self.reader.cookies)
        self.ok(self.reader.post("/api/logout"))
        for path in paths:
            self.assertEqual(self.guest.get(path).status_code, 401)
            self.assertEqual(self.reader.get(path).status_code, 401)

    def test_invalid_upload_and_oversized_tags_leave_no_posts(self):
        invalid = {"image": ("draft.jpg", b"no image data", "image/jpeg")}
        self.assertEqual(self.author.post("/api/posts", data=self.post, files=invalid).status_code, 422)
        large = {"image": ("oversized.jpg", bytes(8 * 1024**2 + 1), "image/jpeg")}
        self.assertEqual(self.author.post("/api/posts", data=self.post, files=large).status_code, 413)
        for bad in ({"title": " "}, {"tags": "字" * 25}, {"content": ""}):
            self.assertEqual(self.author.post("/api/posts", data=self.post | bad).status_code, 422)
        self.assertEqual(self.ok(self.reader.get("/api/posts")), [])

    def test_anonymous_comments_votes_search_and_ownership(self):
        post = self.ok(self.author.post("/api/posts", data=self.post))
        url = f'/api/posts/{post["id"]}'
        self.assertEqual(post["tags"], ["航海", "燈光", "港口"])
        self.assertTrue(post["mine"])
        self.assertFalse(self.ok(self.reader.get(url))["mine"])
        self.assertEqual(self.ok(self.reader.get("/api/posts?mine=true")), [])
        self.assertEqual(self.guest.get("/api/posts?mine=true").status_code, 401)
        found = self.ok(self.reader.get("/api/posts", params={"q": "#航海", "category": "插畫"}))
        self.assertEqual([p["id"] for p in found], [post["id"]])
        self.assertEqual(self.reader.patch(url, data={"title": "轉貼"}).status_code, 403)
        self.assertEqual(self.reader.delete(url).status_code, 403)
        self.assertEqual(self.guest.post(url + "/like").status_code, 401)
        self.assertTrue(self.ok(self.reader.post(url + "/like"))["liked"])
        self.assertFalse(self.ok(self.author.get(url))["liked"])
        self.assertEqual(self.ok(self.reader.post(url + "/like"))["likes"], 0)
        self.assertEqual(self.author.put(url + "/rating", json={"score": 5}).status_code, 403)
        self.assertEqual(self.reader.put(url + "/rating", json={"score": 6}).status_code, 422)
        for rating in (3, 5):
            score = self.ok(self.reader.put(url + "/rating", json={"score": rating}))
            self.assertEqual((score["ratings"], score["rating"]), (1, rating))
        for writer, text in ((self.reader, "好看"), (self.author, "謝謝"), (self.reader, "期待續作")):
            self.ok(writer.post(url + "/comments", json={"content": text}))
        public = self.ok(self.author.get(url))
        self.assertEqual(public["my_rating"], 0)
        for private in ("owner_id", "user_id", "林試作者", "張試讀者", "@example.org"):
            self.assertNotIn(private, str(public))
        first, reply, last = public["discussion"]
        self.assertEqual(first["alias"], last["alias"])
        self.assertEqual(reply["alias"], post["alias"])
        self.assertTrue(reply["is_author"])
        self.assertFalse(first["is_author"])
        comment = f'{url}/comments/{first["id"]}'
        self.assertEqual(self.author.delete(comment).status_code, 403)
        self.assertEqual(self.ok(self.reader.delete(comment))["comments"], 2)
        self.ok(self.author.delete(url))
        self.assertEqual(self.reader.get(url).status_code, 404)
        self.assertEqual(self.ok(self.reader.get("/api/posts")), [])



    def test_rules(self):
        self.assertEqual(self.guest.get("/legal").status_code,200)
        self.assertEqual(self.guest.post("/api/register",json=self.account | {"terms":""}).status_code,422)
        for field in ("rights","method"):
            self.assertEqual(self.author.post("/api/posts",data=self.post | {field:""}).status_code,422)
        row=self.ok(self.author.post("/api/posts",data=self.post))
        self.assertEqual(row["method"],"攝影")
        from core import connect
        with closing(connect()) as db:
            scopes={r["scope"] for r in db.execute("SELECT scope FROM consent_log WHERE member_id=?",(self.author_id,))}
            self.assertEqual(scopes,{"register","work"})
            db.execute("DELETE FROM work_labels")
            db.commit()
        self.assertIsNone(self.ok(self.reader.get("/api/posts"))[0]["method"])

    def test_reports(self):
        buf=io.BytesIO()
        Image.new("RGB",(8,8),"red").save(buf,"PNG")
        p=self.ok(self.author.post("/api/posts",data=self.post,files={"image":("a.png",buf.getvalue(),"image/png")}))
        detail=f"/api/posts/{p['id']}"
        self.assertEqual(self.guest.get("/api/review").status_code,401)
        self.assertEqual(self.author.get("/api/review").status_code,403)
        case=self.ok(self.reader.post("/api/tickets",json={"kind":"著作權侵害","body":"說明這件事的經過","post_id":p["id"]}))
        self.assertFalse(self.ok(self.author.get("/api/tickets"))["sent"])
        path="/api/review/"+case["ticket"]
        action={"action":"下架","note":"權利待確認"}
        self.assertEqual(self.reader.post(path,json=action).status_code,403)
        admin=self.ok(self.guest.post("/api/register",json=self.account|{"email":"mod@example.org"}))
        with patch.dict(os.environ,TRACE_ADMIN_ID=str(admin["id"])):
            self.assertEqual(self.ok(self.guest.get("/api/review"))[0]["post_id"],p["id"])
            self.ok(self.guest.post(path,json=action))
            self.assertFalse(self.ok(self.reader.get("/api/posts")))
            for url in [p["image"],detail]:
                self.assertEqual(self.reader.get(url).status_code,404)
                self.assertEqual(self.guest.get(url).status_code,200)
            self.assertEqual(self.author.patch(detail,data=self.post).status_code,404)
            self.assertEqual(self.ok(self.author.get("/api/tickets"))["hidden"][0]["post_id"],p["id"])
            a=self.ok(self.author.post("/api/tickets",json={"post_id":p["id"],"kind":"下架申訴","body":"已取得創作授權"}))
            self.ok(self.guest.post("/api/review/"+a["ticket"],json={"action":"恢復","note":"核對授權完成"}))
            self.assertEqual(self.reader.get(p["image"]).status_code,200)
            self.assertEqual(self.ok(self.reader.get(detail))["title"],self.post["title"])
