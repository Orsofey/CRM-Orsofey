import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from bot import networks, net, posting


class RatingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.image = str(Path(self.tmp.name) / "test.png")
        Image.new("RGB", (256, 256), "white").save(self.image)
        self.account = {"data": {"user": "tester", "api_key": "test"}}
        self.target = {"adult": "mature", "tags": "solo canon solo", "cap": {},
                       "flist": [{"path": self.image, "name": "test.png", "token": "one"}]}

    async def test_queued_png(self):
        self.target["cap"]["source"] = "https://example.com/original"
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
            self.assertEqual(first.kwargs["data"]["upload[source]"], "https://example.com/original")
            self.assertEqual(first.kwargs["files"][0][-1], "image/png")
            self.assertEqual(second.args, ("GET", "https://e621.net/uploads/42.json"))
            self.assertEqual(second.args, last.args)

    async def test_e621_rate_limit_waits_for_next_attempt(self):
        with patch.object(net, "request", return_value=net.Resp(429, body="{}")) as request:
            result = await networks.e6_publish(None, self.account, self.target, {})
        self.assertTrue(result["wait"])
        request.assert_awaited_once()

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

    async def test_e621_file_and_source_limits(self):
        with self.assertRaisesRegex(networks.NetError, "ссылку"):
            networks.e6_check(self.target["flist"], "solo fox", "not-a-url")
        with self.assertRaisesRegex(networks.NetError, "100 МиБ"):
            networks.e6_check([dict(self.target["flist"][0], size=101 * 1024 * 1024)], "solo fox", "")
        small = str(Path(self.tmp.name) / "small.png")
        Image.new("RGB", (32, 32), "white").save(small)
        with self.assertRaisesRegex(networks.NetError, "256"):
            networks.e6_check([dict(self.target["flist"][0], path=small)], "solo fox", "")

    def test_global_link_does_not_replace_e621_source(self):
        from bot import publish
        caps = {"x": {"text": "X"}, "tg": {"text": "TG"}, "e6": {"text": "E6", "source": "https://example.com/art"}}
        publish.set_custom_link(caps, "https://example.com/global")
        self.assertEqual(caps["x"]["link"], "https://example.com/global")
        self.assertEqual(caps["tg"]["link"], "https://example.com/global")
        self.assertNotIn("link", caps["e6"])
        self.assertEqual(caps["e6"]["source"], "https://example.com/art")

    async def test_delete_published_tweet(self):
        from bot import db, publish, social
        conn = await db.connect(":memory:")
        self.addAsyncCleanup(conn.close)
        await conn.execute("INSERT INTO post_targets(id,platform,status,state) VALUES(49,'x','done',?)",
                           (json.dumps({"accs": {"5": {"ext": "x:123"}}}),))
        accounts = [{"id": 5, "kind": "x", "data": {"x_access": "tok"}}]
        with patch.object(social, "publish_accounts", return_value=accounts), \
             patch.object(posting, "x_token", return_value="tok"), \
             patch.object(net, "request", return_value=net.Resp(200, body="{}")) as request:
            await publish.delete_published(conn, 49)
        self.assertEqual(request.await_args.args, ("DELETE", "https://api.x.com/2/tweets/123"))
        row = await (await conn.execute("SELECT status FROM post_targets WHERE id=49")).fetchone()
        self.assertEqual(row[0], "deleted")

    async def test_invalid_x_warning_stops_before_upload(self):
        for label in ("mature", "adult"):
            for kind in ("image", "video", "gif"):
                target = dict(self.target, adult=label, ptype=kind, cap={"x_warning": "unknown"})
                with patch.object(posting, "x_token") as token:
                    with self.assertRaisesRegex(posting.PostError, "предупреждения"):
                        await posting.x_publish(None, {"id": 4}, target, {}, {})
                    token.assert_not_called()

    async def test_x_image_is_marked_before_post(self):
        target = dict(self.target, ptype="image", cap={"text": "test", "x_warning": "other"})
        state = {}
        replies = [
            net.Resp(200, body='{"data":{"id":"media-1"}}'),
            net.Resp(200, body='{"data":{"id":"media-1","associated_metadata":{"sensitive_media_warning":{"other":true}}}}'),
            net.Resp(201, body='{"data":{"id":"123"}}'),
        ]
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=replies) as request:
            result = await posting.x_publish(None, {"id": 4, "name": "tester"}, target, state, {})
        self.assertEqual(result["ext"], "x:123")
        self.assertIn("Деликатный контент", result["note"])
        self.assertEqual([call.args[1] for call in request.await_args_list], [
            "https://api.x.com/2/media/upload", "https://api.x.com/2/media/metadata", "https://api.x.com/2/tweets"])
        metadata = request.await_args_list[1].kwargs["json"]
        self.assertEqual(metadata["id"], "media-1")
        self.assertEqual(metadata["metadata"]["sensitive_media_warning"], {"other": True})
        self.assertEqual(state["media"][0]["sensitive_warning"], "other")

    async def test_x_metadata_failure_blocks_post_and_retry_does_not_reupload(self):
        target = dict(self.target, ptype="image", cap={"text": "test", "x_warning": "other"})
        state = {}
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=[
                net.Resp(200, body='{"data":{"id":"media-1"}}'), net.Resp(403, body='{"detail":"no scope"}')]) as request:
            with self.assertRaises(posting.PostError):
                await posting.x_publish(None, {"id": 4}, target, state, {})
        self.assertEqual(len(request.await_args_list), 2)
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=[
                net.Resp(200, body='{"data":{"id":"media-1"}}'), net.Resp(201, body='{"data":{"id":"123"}}')]) as request:
            await posting.x_publish(None, {"id": 4}, target, state, {})
        self.assertEqual([call.args[1] for call in request.await_args_list], [
            "https://api.x.com/2/media/metadata", "https://api.x.com/2/tweets"])

    async def test_x_metadata_unavailable_uses_sensitive_status_fallback(self):
        target = dict(self.target, ptype="image", cap={"text": "test", "x_warning": "other"})
        state = {}
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=[
                net.Resp(200, body='{"data":{"id":"media-1"}}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(201, body='{"data":{"id":"123"}}')]) as request:
            result = await posting.x_publish(None, {"id": 4}, target, state, {})
        self.assertEqual(result["ext"], "x:123")
        self.assertEqual(len(request.await_args_list), 5)
        fallback = request.await_args_list[-1]
        self.assertEqual(fallback.args[1], "https://api.x.com/2/tweets")
        self.assertIs(fallback.kwargs["json"]["possibly_sensitive"], True)
        self.assertEqual(fallback.kwargs["json"]["media"]["media_ids"], ["media-1"])

    async def test_x_metadata_uses_twitter_api_fallback(self):
        target = dict(self.target, ptype="image", cap={"text": "test", "x_warning": "other"})
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=[
                net.Resp(200, body='{"data":{"id":"media-1"}}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(200, body='{"data":{"id":"media-1"}}'),
                net.Resp(201, body='{"data":{"id":"123"}}')]) as request:
            result = await posting.x_publish(None, {"id": 4}, target, {}, {})
        self.assertEqual(result["ext"], "x:123")
        self.assertEqual(request.await_args_list[1].args[1], "https://api.x.com/2/media/metadata")
        self.assertEqual(request.await_args_list[2].args[1], "https://api.twitter.com/2/media/metadata")

    async def test_x_metadata_uses_v11_fallback(self):
        target = dict(self.target, ptype="image", cap={"text": "test", "x_warning": "other"})
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=[
                net.Resp(200, body='{"data":{"id":"media-1"}}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(200, body=""),
                net.Resp(201, body='{"data":{"id":"123"}}')]) as request:
            result = await posting.x_publish(None, {"id": 4}, target, {}, {})
        self.assertEqual(result["ext"], "x:123")
        v1 = request.await_args_list[3]
        self.assertEqual(v1.args[1], "https://upload.twitter.com/1.1/media/metadata/create.json")
        self.assertEqual(v1.kwargs["json"]["media_id"], "media-1")
        self.assertTrue(v1.kwargs["json"]["sensitive_media_warning"]["other"])

    async def test_x_v11_error_includes_http_status(self):
        target = dict(self.target, ptype="image", cap={"text": "test", "x_warning": "other"})
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=[
                net.Resp(200, body='{"data":{"id":"media-1"}}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(503, body='{"detail":"Service Unavailable"}'),
                net.Resp(403, body=""), net.Resp(403, body="")]):
            with self.assertRaisesRegex(posting.PostError, "HTTP 403"):
                await posting.x_publish(None, {"id": 4}, target, {}, {})

    async def test_x_ready_video_is_marked_without_reupload(self):
        target = dict(self.target, adult="adult", ptype="video", cap={"text": "test", "x_warning": "adult_content"})
        state = {"media": [{"token": "one", "id": "video-1", "ready": True}]}
        with patch.object(posting, "x_token", return_value="tok"), patch.object(net, "request", side_effect=[
                net.Resp(200, body='{"data":{"id":"video-1"}}'), net.Resp(201, body='{"data":{"id":"123"}}')]) as request:
            await posting.x_publish(None, {"id": 4}, target, state, {})
        self.assertEqual([call.args[1] for call in request.await_args_list], [
            "https://api.x.com/2/media/metadata", "https://api.x.com/2/tweets"])
        flags = request.await_args_list[0].kwargs["json"]["metadata"]["sensitive_media_warning"]
        self.assertTrue(flags["adult_content"])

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
            self.assertEqual((await (await conn.execute("SELECT COUNT(*) FROM posts")).fetchone())[0], 0)
            pid = await publish.create_post(conn, dict(data, e6_rating="e", x_warning="nudity",
                                                       captions={"e6": {"source": "https://example.com/art"}}))
            row = await (await conn.execute("SELECT caption FROM post_targets WHERE platform='x' AND post_id=?", (pid,))).fetchone()
            self.assertEqual(json.loads(row[0])["x_warning"], "nudity")
            row = await (await conn.execute("SELECT caption FROM post_targets WHERE platform='e6' AND post_id=?", (pid,))).fetchone()
            self.assertEqual(json.loads(row[0])["source"], "https://example.com/art")

    async def test_individual_links_and_source_do_not_mix(self):
        from bot import db, publish, social
        conn = await db.connect(":memory:")
        self.addAsyncCleanup(conn.close)
        data = dict(ptype="image", files=self.target["flist"], text="Common", tags="solo fox red_fur tail",
                    platforms=["e6", "x", "tg"], adult="adult", e6_rating="e", direct_only=True,
                    source="https://example.com/common",
                    captions={
                        "e6": {"source": "https://example.com/e621"},
                        "x": {"text": "For X", "link": "https://example.com/x", "x_warning": "other"},
                        "tg": {"text": "For Telegram", "link": "https://example.com/tg"},
                    })
        accounts = {
            "e6": [{"id": 3, "name": "e6", "kind": "e6", "data": {"user": "tester", "api_key": "key"}}],
            "x": [{"id": 5, "name": "x", "kind": "x", "data": {"x_access": "test"}}],
        }
        with patch.object(publish, "media_path", return_value=data["files"][0]["path"]), \
             patch.object(publish, "auto_available", return_value={"e6": True, "x": True, "tg": True, "tg_adult": True}), \
             patch.object(social, "publish_accounts", side_effect=lambda db, kind: accounts[kind]):
            pid = await publish.create_post(conn, data)
        rows = await (await conn.execute("SELECT platform,caption FROM post_targets WHERE post_id=?", (pid,))).fetchall()
        captions = {row[0]: json.loads(row[1]) for row in rows}
        self.assertEqual(captions["e6"]["source"], "https://example.com/e621")
        self.assertEqual(captions["x"]["link"], "https://example.com/x")
        self.assertNotIn("https://example.com/x", captions["x"]["text"])
        self.assertTrue(captions["tg"]["text"].endswith("https://example.com/tg"))
        self.assertEqual(captions["x"]["x_warning"], "other")

    async def test_tiktok_unaudited_direct_post_falls_back_to_inbox(self):
        target = {"ptype": "video", "duration": 35.67, "title": "Test",
                  "flist": [{"path": self.image, "name": "test.mp4", "size": 3, "token": "one"}],
                  "cap": {"text": "test", "tt_options": {"accounts": [1], "privacy": "SELF_ONLY"}}}
        replies = [
            net.Resp(200, body='{"data":{"privacy_level_options":["SELF_ONLY"]}}'),
            net.Resp(200, body='{"error":{"code":"unaudited_client_can_only_post_to_private_accounts"}}'),
            net.Resp(200, body='{"data":{"publish_id":"p1","upload_url":"https://upload.test"}}'),
            net.Resp(200, body=""),
            net.Resp(200, body='{"data":{"status":"SEND_TO_USER_INBOX"}}'),
        ]
        with patch.object(posting, "tt_token", return_value="tok"), patch.object(net, "request", side_effect=replies) as request:
            state = {}
            self.assertTrue((await posting.tt_publish(None, {"id": 1, "data": {"access": "tok"}}, target, state, {}))["wait"])
            result = await posting.tt_publish(None, {"id": 1, "data": {"access": "tok"}}, target, state, {})
        self.assertTrue(result["draft"])
        self.assertEqual(request.await_args_list[2].kwargs["json"]["post_mode"], "MEDIA_UPLOAD")
        self.assertNotIn("post_info", request.await_args_list[2].kwargs["json"])
        self.assertEqual(state["mode"], "inbox")

    async def test_open_publication_media_is_not_deleted(self):
        from bot import db, publish
        conn = await db.connect(":memory:")
        self.addAsyncCleanup(conn.close)
        old = db.now() - 40 * 86400
        open_path = str(Path(self.tmp.name) / "open.mp4")
        done_path = str(Path(self.tmp.name) / "done.mp4")
        Path(open_path).write_bytes(b"open")
        Path(done_path).write_bytes(b"done")
        await conn.execute("INSERT INTO posts(id,token,file,publish_at,deleted_file) VALUES(1,'open_token_123456',?, ?,0)", (open_path, old))
        await conn.execute("INSERT INTO posts(id,token,file,publish_at,deleted_file) VALUES(2,'done_token_123456',?, ?,0)", (done_path, old))
        await conn.execute("INSERT INTO post_targets(post_id,platform,status) VALUES(1,'x','error')")
        await conn.execute("INSERT INTO post_targets(post_id,platform,status) VALUES(2,'x','done')")
        with patch.object(publish, "media_dir", return_value=self.tmp.name):
            await publish.cleanup_media(conn)
        self.assertTrue(Path(open_path).exists())
        self.assertFalse(Path(done_path).exists())
        self.assertEqual((await (await conn.execute("SELECT deleted_file FROM posts WHERE id=1")).fetchone())[0], 0)
        self.assertEqual((await (await conn.execute("SELECT deleted_file FROM posts WHERE id=2")).fetchone())[0], 1)
