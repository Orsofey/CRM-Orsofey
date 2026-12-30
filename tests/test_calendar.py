import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from bot import calendar, db, net, networks, posting, publish, social


class CalendarTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = await db.connect(":memory:")
        self.addAsyncCleanup(self.conn.close)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.image = str(Path(self.tmp.name) / "cover.png")
        Image.new("RGB", (256, 256), "navy").save(self.image)

    async def test_idea_stage_update_and_cover(self):
        pid = await calendar.create_idea(self.conn, {"title": "New video", "text": "Notes"})
        items = await calendar.list_items(self.conn)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["stage"], "work")
        with patch.object(publish, "media_path", return_value=self.image):
            await calendar.update_item(self.conn, pid, {"title": "Updated", "cover": "covertoken_123456"})
        item = (await calendar.list_items(self.conn))[0]
        self.assertEqual(item["title"], "Updated")
        self.assertEqual(item["stage"], "work")
        self.assertTrue(item["cover_url"].endswith("/media/covertoken_123456/cover.jpg")
                        if item["cover_url"] else False)
        await self.conn.execute("INSERT INTO post_targets(post_id,platform,mode,status) VALUES(?, 'x', 'auto', 'done')", (pid,))
        self.assertEqual((await calendar.list_items(self.conn))[0]["stage"], "published")

    async def test_open_only_queue_and_cover_on_post(self):
        token = "covertoken_123456"
        with patch.object(publish, "media_path", return_value=self.image):
            pid = await publish.create_post(self.conn, {"ptype": "image", "files": [{"token": token, "name": "cover.png"}],
                                                        "title": "Post", "text": "Body", "platforms": ["vk"], "cover": token})
        row = await (await self.conn.execute("SELECT cover FROM posts WHERE id=?", (pid,))).fetchone()
        self.assertEqual(row[0], token)
        await self.conn.execute("UPDATE post_targets SET status='done' WHERE post_id=?", (pid,))
        self.assertEqual((await publish.list_posts(self.conn, open_only=True)), [])
        await self.conn.execute("INSERT INTO post_targets(post_id,platform,status) VALUES(?, 'tt', 'error')", (pid,))
        self.assertEqual(len(await publish.list_posts(self.conn, open_only=True)), 1)

    async def test_vk_thumbnail(self):
        acc = {"ext": "-42", "data": {}}
        with patch.object(posting, "vk_token", return_value="tok"), patch.object(
            publish, "media_path", return_value=self.image
        ), patch.object(posting, "_vk_upload", return_value={"hash":"abc", "server":1}) as upload, patch.object(
            posting, "_vk", side_effect=[{"upload_url": "upload"}, {"photo_id": 7}]
        ) as vk:
            self.assertTrue(await posting.vk_video_cover(self.conn, acc, {"cover":"img"}, {"video":"-42_55"}, {}))
            self.assertEqual(upload.await_args.args[:2], ("upload", "file"))
            self.assertEqual(vk.await_args.args[0], "video.saveUploadedThumb")
            self.assertEqual(vk.await_args.kwargs["video_id"], 55)
            self.assertEqual(vk.await_args.kwargs["set_thumb"], 1)

    async def test_youtube_thumbnail_and_edit(self):
        acc = {"id": 1, "data": {"g_access": "tok"}}
        thumb = net.Resp(200, body='{"items":[{"default":{"url":"thumb"}}]}')
        snippet = {"title": "Old", "description": "Old text", "categoryId": "27", "tags": ["keep"]}
        with patch.object(posting, "google_token", return_value="tok"), \
             patch.object(publish, "media_path", return_value=self.image), \
             patch.object(net, "request", side_effect=[thumb, net.Resp(200, body=json.dumps({"items": [{"snippet": snippet}]})),
                                                        net.Resp(200), thumb]) as request:
            self.assertTrue(await posting.yt_thumbnail(self.conn, acc, "vid1", "covertoken_123456", {}))
            await posting.yt_edit(self.conn, acc, {"video": "vid1"}, {}, "Description", title="Title", cover="covertoken_123456")
        urls = [call.args[1] for call in request.await_args_list]
        self.assertEqual(request.await_args_list[0].kwargs["params"]["uploadType"], "media")
        self.assertTrue(request.await_args_list[0].kwargs["body"])
        self.assertEqual(urls[0], "https://www.googleapis.com/upload/youtube/v3/thumbnails/set")
        self.assertEqual(urls[1], "https://www.googleapis.com/youtube/v3/videos")
        self.assertEqual(urls[2], "https://www.googleapis.com/youtube/v3/videos")
        updated = request.await_args_list[2].kwargs["json"]["snippet"]
        self.assertEqual(updated["title"], "Title")
        self.assertEqual(updated["categoryId"], "27")
        self.assertEqual(updated["tags"], ["keep"])
        self.assertEqual(urls[3], "https://www.googleapis.com/upload/youtube/v3/thumbnails/set")

    async def test_external_content_is_included_without_crosspost_duplicates(self):
        with patch.object(publish, "media_path", return_value=self.image):
            pid = await publish.create_post(self.conn, {"ptype": "image", "files": [{"token": "covertoken_123456", "name": "cover.png"}],
                                                        "title": "Crosspost", "text": "Body", "platforms": ["vk"]})
        target = await (await self.conn.execute("SELECT code FROM post_targets WHERE post_id=?", (pid,))).fetchone()
        await self.conn.execute(
            "INSERT INTO content(code,platform,kind,title,url,ext_id,published_at,created_at) VALUES('yt_external','YouTube','Видео','External','https://youtu.be/external','yt:external',1,1)")
        await self.conn.execute(
            "INSERT INTO content(code,platform,kind,title,url,ext_id,published_at,created_at) VALUES('tt_external','TikTok','Видео','External','https://tiktok.com/@user/video/2','tt:2',100,100)")
        await self.conn.execute(
            "INSERT INTO content(code,platform,kind,title,url,ext_id,published_at,created_at) VALUES('yt_second','YouTube','Видео','External','https://youtu.be/second','yt:second',200,200)")
        items = await calendar.list_items(self.conn)
        self.assertEqual(len([item for item in items if any(t.get("code") == target[0] for t in item["targets"])]), 1)
        self.assertEqual(len([item for item in items if item["entry_type"] == "post" and item["id"] == pid]), 1)
        external = next(item for item in items if item.get("code") == "yt_external")
        self.assertEqual(external["entry_type"], "content")
        self.assertEqual(external["stage"], "published")
        self.assertEqual([target["platform"] for target in external["targets"]], ["yt"])
        grouped = next(item for item in items if item.get("code") == "yt_second")
        self.assertEqual({target["platform"] for target in grouped["targets"]}, {"yt", "tt"})
        self.assertEqual(len(grouped["related"]), 1)

    async def test_pending_caption_edit_preserves_network_options(self):
        with patch.object(publish, "media_path", return_value=self.image):
            pid = await publish.create_post(self.conn, {"ptype": "image", "files": [{"token": "covertoken_123456", "name": "cover.png"}],
                                                        "title": "Post", "text": "Body", "platforms": ["vk"]})
        row = await (await self.conn.execute("SELECT id FROM post_targets WHERE post_id=?", (pid,))).fetchone()
        original = {"title": "Old", "text": "Old", "link": "https://example.com", "tt_options": {"privacy": "SELF_ONLY"}}
        await self.conn.execute("UPDATE post_targets SET caption=? WHERE id=?", (json.dumps(original), row[0]))
        await publish.update_caption(self.conn, row[0], {"title": "New", "text": "New text"})
        updated = json.loads((await (await self.conn.execute("SELECT caption FROM post_targets WHERE id=?", (row[0],))).fetchone())[0])
        self.assertEqual(updated["title"], "New")
        self.assertEqual(updated["text"], "New text")
        self.assertEqual(updated["link"], "https://example.com")
        self.assertEqual(updated["tt_options"], {"privacy": "SELF_ONLY"})

    async def test_external_youtube_editor_and_cover_sync(self):
        acc = await social.add_account(self.conn, "yt", name="Channel", data={"g_access": "tok"}, ext="channel")
        await self.conn.execute(
            "INSERT INTO content(code,platform,kind,title,url,ext_id,published_at,created_at,account) "
            "VALUES('yt_external','YouTube','Видео','Old','https://youtu.be/vid1','yt:vid1',1,1,?)", (acc["id"],))
        with patch.object(posting, "yt_details", return_value={"title": "Current", "description": "Description"}):
            item = await calendar.get_external(self.conn, "yt_external")
        self.assertTrue(item["can_api"])
        self.assertEqual(item["text"], "Description")
        with patch.object(publish, "media_path", return_value=self.image), patch.object(posting, "yt_edit") as edit:
            await calendar.update_external(self.conn, "yt_external", {"title": "Updated", "text": "New", "cover": "covertoken_123456"})
        edit.assert_awaited_once()
        title = (await (await self.conn.execute("SELECT title FROM content WHERE code='yt_external'")).fetchone())[0]
        self.assertEqual(title, "Updated")

    async def test_new_cover_is_applied_to_published_youtube_target(self):
        acc = await social.add_account(self.conn, "yt", name="Channel", data={"g_access": "tok"}, ext="channel")
        pid = await calendar.create_idea(self.conn, {"title": "Published"})
        state = json.dumps({"accs": {str(acc["id"]): {"video": "vid1", "ext": "yt:vid1"}}})
        await self.conn.execute("INSERT INTO post_targets(post_id,platform,mode,status,state) VALUES(?,'yt','auto','done',?)", (pid, state))
        with patch.object(publish, "media_path", return_value=self.image), \
             patch.object(posting, "yt_thumbnail", return_value=True) as thumbnail:
            warnings = await calendar.update_item(self.conn, pid, {"cover": "covertoken_123456"})
        self.assertEqual(warnings, [])
        self.assertEqual(thumbnail.await_args.args[2], "vid1")

    async def test_e621_edit(self):
        acc = {"data": {"user": "tester", "api_key": "test"}}
        with patch.object(networks, "_e6_request", return_value=net.Resp(200, body="{}")) as request:
            await networks.e6_edit(self.conn, acc, {"ext": "e6:123"}, {}, text="Description", source="https://example.com", rating="e")
        call = request.await_args
        self.assertEqual(call.args[0], "PATCH")
        self.assertEqual(call.kwargs["data"]["post[description]"], "Description")
        self.assertEqual(call.kwargs["data"]["post[source]"], "https://example.com")
        self.assertEqual(call.kwargs["data"]["post[rating]"], "e")


if __name__ == "__main__":
    unittest.main()
