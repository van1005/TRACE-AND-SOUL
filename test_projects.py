"""合作、委託與私訊的整合測試。每項測試皆使用獨立的暫存資料庫。"""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient


class ProjectTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, TRACE_DATA=folder))
        from app import app

        def new_client():
            return stack.enter_context(TestClient(
                app, base_url="https://testserver", client=("192.0.2.23", 50000),
                headers={"X-Requested-With": "TraceSoul"},
            ))

        self.new_client = new_client
        self.guest = new_client()
        self.owner, self.artist, self.other = new_client(), new_client(), new_client()
        self.register(self.owner, "小城書店", "owner", "出版")
        self.artist_id = self.register(self.artist, "藍山", "artist", "版畫、插畫")
        self.other_id = self.register(self.other, "花木", "other", "音樂", public=False)

    def ok(self, response):
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def denied(self, response):
        self.assertIn(response.status_code, (403, 404, 409), response.text)

    def register(self, client, name, alias, skills, public=True):
        return self.ok(client.post("/api/register", json={
            "terms":"2026-12-24.1","name": name, "email": f"{alias}@example.org", "password": "Demo!Test2026",
            "skills": skills, "discoverable": public,
        }))["id"]

    def create(self, kind="collab"):
        project = self.ok(self.owner.post("/api/projects", json={
            "kind": kind, "title": "島嶼詩集", "description": "為詩集繪製封面插畫",
            "style": "版畫", "terms": "書店排版，畫家繪製封面", "budget": 7500,
        }))
        self.assertEqual(project["status"], "open")
        return f'/api/projects/{project["id"]}'

    def apply(self, client, url, quote=6500):
        proposal = self.ok(client.post(url + "/apply", json={
            "message": "想參與封面繪製", "quote": quote,
        }))
        return f'/api/applications/{proposal["id"]}'

    def decide(self, client, thread, action="accept"):
        return client.post(thread + "/decision", json={"action": action})

    def test_listing_filters_privacy_edit_and_close(self):
        url = self.create("commission")
        self.assertEqual(self.guest.get("/api/inbox").status_code, 401)
        self.assertEqual(self.guest.post(url + "/apply", json={"message": "測試"}).status_code, 401)
        self.denied(self.other.patch(url, json={"budget": 1}))
        self.assertEqual(self.owner.patch(url, json={"budget": 0}).status_code, 422)
        self.assertEqual(self.ok(self.owner.get(url))["budget"], 7500)
        self.ok(self.owner.patch(url, json={"budget": 8200}))
        filters = {"kind": "commission", "style": "版畫", "min_budget": 8000, "max_budget": 9000}
        self.assertEqual(len(self.ok(self.artist.get("/api/projects", params=filters))), 1)
        for change in ({"kind": "collab"}, {"style": "水墨"}, {"max_budget": 8100}, {"mine": True}):
            self.assertEqual(self.ok(self.artist.get("/api/projects", params=filters | change)), [])

        thread = self.apply(self.artist, url)
        self.denied(self.artist.post(url + "/progress", json={"status": "closed"}))
        self.ok(self.owner.post(url + "/progress", json={"status": "closed"}))
        self.assertEqual(self.ok(self.artist.get(url))["my_application"]["status"], "rejected")
        self.denied(self.decide(self.owner, thread))
        self.denied(self.other.post(url + "/apply", json={"message": "徵件已截止"}))

    def test_invitation_requires_consent_and_private_chat(self):
        url = self.create()
        creators = self.ok(self.owner.get("/api/creators", params={"q": "版畫"}))
        self.assertEqual([row["id"] for row in creators], [self.artist_id])
        self.assertNotIn("email", creators[0])
        self.assertNotIn(self.other_id, [row["id"] for row in self.ok(self.owner.get("/api/creators"))])
        invitation = {"message": "想邀請你加入新書企劃", "applicant_id": self.artist_id}
        self.denied(self.other.post(url + "/invite", json=invitation))
        self.denied(self.owner.post(url + "/invite", json=invitation | {"applicant_id": self.other_id}))
        invite = self.ok(self.owner.post(url + "/invite", json=invitation))
        thread = f'/api/applications/{invite["id"]}'
        self.assertTrue(self.ok(self.artist.get("/api/inbox"))[0]["can_decide"])
        self.assertEqual(self.ok(self.other.get("/api/inbox")), [])
        self.assertNotIn(invitation["message"], str(self.ok(self.other.get(url))))
        self.denied(self.decide(self.owner, thread))
        self.denied(self.decide(self.other, thread))
        self.denied(self.other.get(thread + "/messages"))
        self.denied(self.other.post(thread + "/messages", json={"body": "未受邀者不能傳訊"}))
        self.denied(self.other.post(thread + "/read", json={}))
        self.ok(self.artist.post(thread + "/read", json={}))
        self.assertEqual(self.ok(self.artist.get("/api/inbox"))[0]["unread"], 0)
        self.ok(self.owner.post(thread + "/messages", json={"body": "方便討論分工嗎？"}))
        self.assertGreater(self.ok(self.artist.get("/api/inbox"))[0]["unread"], 0)
        self.ok(self.artist.post(thread + "/messages", json={"body": "好的"}))
        last = self.ok(self.owner.get(thread + "/messages"))[-1]
        self.assertEqual((last["sender_id"], last["body"]), (self.artist_id, "好的"))
        self.ok(self.decide(self.artist, thread))
        self.assertEqual(self.ok(self.owner.get(url))["status"], "active")

    def test_collab_withdraw_reapply_and_progress(self):
        url = self.create()
        self.denied(self.owner.post(url + "/apply", json={"message": "自己的企劃"}))
        first = self.apply(self.artist, url)
        self.denied(self.artist.post(url + "/apply", json={"message": "重複申請"}))
        self.denied(self.decide(self.artist, first))
        self.ok(self.decide(self.artist, first, "withdraw"))
        self.denied(self.decide(self.owner, first))
        second = self.apply(self.artist, url)
        self.ok(self.decide(self.owner, second, "reject"))
        self.denied(self.artist.post(second + "/messages", json={"body": "討論已結束"}))
        third = self.apply(self.artist, url)
        self.ok(self.decide(self.owner, third))
        self.denied(self.other.post(url + "/progress", json={"progress": 50}))
        self.ok(self.decide(self.owner, self.apply(self.other, url)))
        self.ok(self.artist.post(url + "/progress", json={"progress": 60}))
        self.assertEqual(self.ok(self.other.get(url))["progress"], 60)
        self.denied(self.other.post(url + "/progress", json={"progress": 10}))
        self.denied(self.artist.post(url + "/progress", json={"progress": 100}))
        self.ok(self.owner.post(url + "/progress", json={"progress": 100}))
        self.assertEqual(self.ok(self.artist.get(url))["status"], "completed")

    def test_commission_separates_bids_and_tracks_delivery(self):
        url = self.create("commission")
        winner = self.apply(self.artist, url, 6801)
        other = self.apply(self.other, url, 7202)
        self.assertEqual(len(self.ok(self.owner.get(url))["applications"]), 2)
        self.assertNotIn(6801, [a["quote"] for a in self.ok(self.other.get(url))["applications"]])
        self.denied(self.other.get(winner + "/messages"))
        self.ok(self.decide(self.owner, winner))
        self.denied(self.decide(self.owner, other))
        self.assertEqual(self.ok(self.other.get(url))["my_application"]["status"], "rejected")
        self.denied(self.other.post(url + "/progress", json={"stage": "線稿"}))
        self.assertEqual(self.ok(self.artist.get(url))["stage"], "草圖")
        for stage in ("線稿", "上色", "完稿"):
            self.ok(self.artist.post(url + "/progress", json={"stage": stage}))
            self.assertEqual(self.ok(self.owner.get(url))["stage"], stage)
        self.denied(self.artist.post(url + "/progress", json={"stage": "已結案"}))
        self.ok(self.owner.post(url + "/progress", json={"stage": "已結案"}))
        closed = self.ok(self.artist.get(url))
        self.assertEqual((closed["status"], closed["progress"]), ("completed", 100))
        self.assertTrue({"草圖", "線稿", "上色", "完稿", "已結案"}.issubset(
            {row["stage"] for row in closed["history"]}))
        self.denied(self.artist.post(winner + "/messages", json={"body": "案件已結束"}))

    def test_simultaneous_commission_decisions_pick_one_artist(self):
        """同一位委託者同時從兩個視窗按下接受，仍只能有一人接案。"""
        url = self.create("commission")
        offers = [self.apply(client, url) for client in (self.artist, self.other)]
        another_tab = self.new_client()
        another_tab.cookies.update(self.owner.cookies)
        barrier = Barrier(2, timeout=10)

        def accept(client, offer):
            barrier.wait()
            return self.decide(client, offer).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(accept, [self.owner, another_tab], offers))
        self.assertCountEqual(results, [200, 409])
        apps = self.ok(self.owner.get(url))["applications"]
        self.assertCountEqual([a["status"] for a in apps], ["accepted", "rejected"])


if __name__ == "__main__":
    unittest.main()
