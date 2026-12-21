import json
import unittest
from pathlib import Path
from unittest.mock import patch

from bot import networks, net, posting


class RatingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.account = {"data": {"user": "tester", "api_key": "test"}}
        self.target = {"adult": "mature", "tags": "solo canon solo", "cap": {},
                       "flist": [{"path": str(Path(networks.__file__).parent / "static/favicon.png"),
                                  "name": "test.png", "token": "one"}]}

    async def test_queued_png(self):
        state = {}
        replies = [net.Resp(200, body=json.dumps(data)) for data in (
            {"success": True, "location": "/uploads/42", "upload_id": 42},
            {"status": "processing"}, {"status": "completed", "post_id": 123})]
        with patch.object(net, "request", side_effect=replies) as request:
            for _ in range(2):
                self.assertTrue((await networks.e6_publish(None, self.account, self.target, state))["wait"])
            result = await networks.e6_publish(None, self.account, self.target, state)
            self.assertEqual(result["ext"], "e6:123")
            first, second, last = request.await_args_list
            self.assertEqual(first.kwargs["data"]["upload[rating]"], "q")
            self.assertEqual(first.kwargs["files"][0][-1], "image/png")
            self.assertEqual(second.args, ("GET", "https://e621.net/uploads/42.json"))
            self.assertEqual(second.args, last.args)

    async def test_all_ratings_and_conflict(self):
        for label, rating in [("", "s"), ("mature", "q"), ("adult", "e")]:
            self.assertEqual(networks.e6_rating(label), rating)
        with self.assertRaises(networks.NetError):
            networks.e6_rating("unknown")
        with self.assertRaises(networks.NetError):
            networks.e6_tags("solo RaTiNg:s")
        with patch.object(net, "request", return_value=net.Resp(412, body='{"reason":"duplicate","post_id":22}')):
            with self.assertRaisesRegex(networks.NetError, "уже есть"):
                await networks.e6_publish(None, self.account, self.target, {})

    async def test_unconfirmed_x_stops_before_upload(self):
        for label in ("mature", "adult"):
            for kind in ("image", "video", "gif"):
                target = dict(self.target, adult=label, ptype=kind, cap={"sensitive_accounts": [3]})
                with patch.object(posting, "x_token") as token:
                    with self.assertRaisesRegex(posting.PostError, "не подтверждена"):
                        await posting.x_publish(None, {"id": 4}, target, {}, {})
                    token.assert_not_called()

    async def test_create_crosspost_guards_and_queue(self):
        from bot import db, publish, social
        conn = await db.connect(":memory:")
        self.addAsyncCleanup(conn.close)
        data = dict(ptype="image", files=self.target["flist"], text="test", tags="solo fox red_fur tail",
                    platforms=["e6", "x"], adult="adult", direct_only=True)
        accounts = [{"id": 5, "name": "test", "kind": "x", "data": {"x_access": "test"}}]
        with patch.object(publish, "media_path", return_value=data["files"][0]["path"]), \
             patch.object(publish, "auto_available", return_value={"e6": True, "x": True}), \
             patch.object(social, "publish_accounts", return_value=accounts):
            with self.assertRaisesRegex(ValueError, "рейтинг"):
                await publish.create_post(conn, dict(data, e6_rating="s"))
            with self.assertRaisesRegex(ValueError, "маркировку"):
                await publish.create_post(conn, dict(data, e6_rating="e"))
            self.assertEqual((await (await conn.execute("SELECT COUNT(*) FROM posts")).fetchone())[0], 0)
            pid = await publish.create_post(conn, dict(data, e6_rating="e", x_sensitive=True))
            row = await (await conn.execute("SELECT caption FROM post_targets WHERE platform='x' AND post_id=?", (pid,))).fetchone()
            self.assertEqual(json.loads(row[0])["sensitive_accounts"], [5])
