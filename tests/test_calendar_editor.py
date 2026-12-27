import datetime as dt
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import calendar, db, publish, social
from bot.handlers.channel_posts import remember_channel_post


class CalendarEditorTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = await db.connect(":memory:")
        self.addAsyncCleanup(self.conn.close)

    async def _idea_with_target(self, status="scheduled", platform="tt", mode="auto"):
        pid = await calendar.create_idea(self.conn, {"title": "Old title", "text": "Old text", "publish_at": 100})
        caption = json.dumps({"title": "Old title", "text": "Old text #old", "tags": "#old", "tt_options": {"privacy": "SELF_ONLY"}})
        state = json.dumps({"accs": {"1": {"ext": f"{platform}:1"}}}) if status == "done" else "{}"
        await self.conn.execute(
            "INSERT INTO post_targets(post_id,platform,mode,code,caption,status,state) VALUES(?,?,?,?,?,?,?)",
            (pid, platform, mode, platform + "_test", caption, status, state))
        await self.conn.commit()
        return pid

    async def test_pending_editor_updates_title_text_tags_and_date(self):
        pid = await self._idea_with_target()
        await calendar.update_item(self.conn, pid, {"title": "New title", "text": "New text", "tags": "#new #ai", "publish_at": 200})
        post = await publish.get_post(self.conn, pid)
        target = post["targets"][0]
        self.assertEqual((post["title"], post["text"], post["tags"], post["publish_at"]), ("New title", "New text", "#new #ai", 200))
        self.assertEqual(target["caption"]["title"], "New title")
        self.assertEqual(target["caption"]["text"], "New text\n\n#new #ai")
        self.assertEqual(target["caption"]["tags"], "#new #ai")
        self.assertEqual(target["caption"]["tt_options"], {"privacy": "SELF_ONLY"})

    async def test_published_editor_uses_api_and_marks_manual_network(self):
        pid = await self._idea_with_target(status="done", platform="yt")
        await self.conn.execute(
            "INSERT INTO post_targets(post_id,platform,mode,code,caption,status) VALUES(?,'tt','manual','tt_manual',?,'done')",
            (pid, '{"text":"Old text #old","tags":"#old"}'))
        await self.conn.commit()
        with patch.object(publish, "edit_published", new=AsyncMock()) as edit:
            warnings = await calendar.update_item(self.conn, pid, {"title": "New title", "text": "New text", "tags": "#new"})
        self.assertEqual(edit.await_count, 1)
        self.assertTrue(any("примени новый текст вручную" in warning for warning in warnings))
        manual = next(target for target in (await publish.get_post(self.conn, pid))["targets"] if target["platform"] == "tt")
        self.assertEqual(manual["status"], "edited")
        self.assertIn("#new", manual["caption"]["text"])

    async def test_manual_checklist_buttons_override_automatic_status(self):
        pid = await calendar.create_idea(self.conn, {"title": "Manual"})
        await calendar.toggle_check(self.conn, {"entry_type": "post", "id": pid, "key": "script", "done": True})
        item = next(item for item in await calendar.list_items(self.conn) if item["id"] == pid)
        self.assertTrue(next(check for check in item["checks"] if check["key"] == "script")["done"])
        await calendar.toggle_check(self.conn, {"entry_type": "post", "id": pid, "key": "shot", "done": True})
        item = next(item for item in await calendar.list_items(self.conn) if item["id"] == pid)
        self.assertTrue(next(check for check in item["checks"] if check["key"] == "shot")["done"])
        await calendar.toggle_check(self.conn, {"entry_type": "post", "id": pid, "key": "script", "done": False})
        item = next(item for item in await calendar.list_items(self.conn) if item["id"] == pid)
        self.assertFalse(next(check for check in item["checks"] if check["key"] == "script")["done"])
        await self.conn.execute(
            "INSERT INTO content(code,platform,kind,title,url,ext_id,published_at,created_at,description) "
            "VALUES('tg_text','Telegram','Пост','Post','https://t.me/c/1/1','tg:c1/1',1,1,'Written')")
        await self.conn.commit()
        await calendar.toggle_check(self.conn, {"entry_type": "content", "code": "tg_text", "key": "written", "done": False})
        item = next(item for item in await calendar.list_items(self.conn) if item.get("code") == "tg_text")
        self.assertFalse(next(check for check in item["checks"] if check["key"] == "written")["done"])

    async def test_telegram_media_preview_and_no_empty_cover(self):
        html = '''<div data-post="orsofey/61"><img class="userpic" src="https://cdn.example/avatar.jpg">
        <div class="tgme_widget_message_photo"><img src="https://cdn.example/photo.jpg"></div>
        <time datetime="2026-01-01T00:00:00+00:00"></time><div class="tgme_widget_message_views">1K</div></div>'''
        posts, _ = social.parse_tg_page(html)
        self.assertEqual(posts[0]["cover"], "https://cdn.example/photo.jpg")
        html = '''<div data-post="orsofey/62"><img class="userpic" src="https://cdn.example/avatar.jpg">
        <div class="tgme_widget_message_text">Text only</div><time datetime="2026-01-01T00:00:00+00:00"></time></div>'''
        posts, _ = social.parse_tg_page(html)
        self.assertEqual(posts[0]["cover"], "")

    async def test_private_channel_photo_gets_preview_url(self):
        await social.add_account(self.conn, "tg", name="Private", ext="-1002735821538", data={"chat_id": "-1002735821538"})
        message = SimpleNamespace(
            chat=SimpleNamespace(id=-1002735821538, username=None), message_id=62, video=None,
            photo=[SimpleNamespace(file_id="small_file"), SimpleNamespace(file_id="large_file")],
            text="Photo", caption=None, date=dt.datetime.now(dt.timezone.utc))
        await remember_channel_post(message, self.conn)
        item = next(item for item in await calendar.list_items(self.conn) if item.get("ext_id") == "tg:c2735821538/62")
        self.assertTrue(item["cover_url"].endswith("/telegram/file/large_file"))

    async def test_checklist_uploaded_but_unpublished_video_is_shot(self):
        pid = await calendar.create_idea(self.conn, {"title": "Uploaded", "text": "Scenario"})
        await self.conn.execute("UPDATE posts SET token='videotoken_123456',file_name='video.mp4' WHERE id=?", (pid,))
        await self.conn.commit()
        item = next(item for item in await calendar.list_items(self.conn) if item["id"] == pid)
        self.assertTrue(item["media_ready"])
        self.assertEqual([check["done"] for check in item["checks"]], [True, True, False])

    async def test_checklist_tracks_script_shoot_and_publication(self):
        pid = await calendar.create_idea(self.conn, {"title": "Only title"})
        item = next(item for item in await calendar.list_items(self.conn) if item["id"] == pid)
        self.assertEqual([check["done"] for check in item["checks"]], [False, False, False])
        await calendar.update_item(self.conn, pid, {"text": "Full scenario"})
        await self.conn.execute("UPDATE posts SET token='videotoken_123456',file_name='video.mp4' WHERE id=?", (pid,))
        await self.conn.execute(
            "INSERT INTO post_targets(post_id,platform,mode,code,caption,status) VALUES(?,'tt','auto','tt_test','{}','done')", (pid,))
        await self.conn.commit()
        item = next(item for item in await calendar.list_items(self.conn) if item["id"] == pid)
        self.assertEqual([check["done"] for check in item["checks"]], [True, True, True])
        await self.conn.execute(
            "INSERT INTO content(code,platform,kind,title,url,ext_id,published_at,created_at,description) "
            "VALUES('tg_text','Telegram','Пост','Post','https://t.me/c/1/1','tg:c1/1',1,1,'Written')")
        await self.conn.commit()
        text_item = next(item for item in await calendar.list_items(self.conn) if item.get("code") == "tg_text")
        self.assertEqual([check["label"] for check in text_item["checks"]], ["написан", "выложен"])
        self.assertEqual([check["done"] for check in text_item["checks"]], [True, True])

    async def test_delete_open_target_keeps_post_and_last_target_deletes_post(self):
        pid = await self._idea_with_target(status="error", platform="tt")
        other = await self._idea_with_target(status="done", platform="yt")
        self.assertNotEqual(pid, other)
        target_id = (await (await self.conn.execute("SELECT id FROM post_targets WHERE post_id=?", (pid,))).fetchone())[0]
        remaining = await publish.delete_target(self.conn, target_id)
        self.assertEqual(remaining, 0)
        self.assertIsNone(await publish.get_post(self.conn, pid))
        with self.assertRaisesRegex(ValueError, "уже опубликована или отправляется"):
            done_target = (await (await self.conn.execute("SELECT id FROM post_targets WHERE post_id=?", (other,))).fetchone())[0]
            await publish.delete_target(self.conn, done_target)

    async def test_delete_one_of_two_targets_keeps_other_network(self):
        pid = await self._idea_with_target(status="error", platform="tt")
        await self.conn.execute(
            "INSERT INTO post_targets(post_id,platform,mode,code,caption,status) VALUES(?,'x','auto','x_test','{}','scheduled')", (pid,))
        await self.conn.commit()
        tt_id = (await (await self.conn.execute("SELECT id FROM post_targets WHERE post_id=? AND platform='tt'", (pid,))).fetchone())[0]
        remaining = await publish.delete_target(self.conn, tt_id)
        self.assertEqual(remaining, 1)
        post = await publish.get_post(self.conn, pid)
        self.assertEqual([target["platform"] for target in post["targets"]], ["x"])

    async def test_external_telegram_read_and_edit(self):
        account = await social.add_account(self.conn, "tg", name="Channel", ext="-1002735821538", data={"chat_id": "-1002735821538"})
        await self.conn.execute(
            "INSERT INTO content(code,platform,kind,title,url,ext_id,published_at,created_at,account,description,tags) "
            "VALUES('tg_test','Telegram','Пост','Old','https://t.me/orsofey/61','tg:orsofey/61',1,1,?,'Old text #old','#old')",
            (account["id"],))
        bot = SimpleNamespace(edit_message_text=AsyncMock(), edit_message_caption=AsyncMock())
        item = await calendar.get_external(self.conn, "tg_test", bot=bot)
        self.assertTrue(item["can_api"])
        self.assertEqual(item["text"], "Old text #old")
        await calendar.update_external(self.conn, "tg_test", {"title": "New title", "text": "New text", "tags": "#new #ai", "publish_at": 200}, bot=bot)
        call = bot.edit_message_text.await_args
        self.assertEqual(call.kwargs["chat_id"], "-1002735821538")
        self.assertEqual(call.kwargs["message_id"], 61)
        self.assertIn("#new #ai", call.kwargs["text"])
        self.assertNotIn("#old", call.kwargs["text"])
        updated = await calendar.get_external(self.conn, "tg_test", bot=bot)
        self.assertEqual(updated["title"], "New title")
        self.assertEqual(updated["publish_at"], 200)
        await calendar.update_external(self.conn, "tg_test", {"title": "Local only", "text": "Local text", "tags": "#local", "publish_at": 300}, bot=None)
        updated = await calendar.get_external(self.conn, "tg_test", bot=bot)
        self.assertEqual(updated["title"], "Local only")
        self.assertEqual(updated["tags"], "#local")
        self.assertEqual(updated["publish_at"], 300)

    async def test_private_channel_post_is_added_to_calendar(self):
        account = await social.add_account(self.conn, "tg", name="Private", ext="-1002735821538", data={"chat_id": "-1002735821538"})
        message = SimpleNamespace(
            chat=SimpleNamespace(id=-1002735821538, username=None), message_id=61, video=None, photo=None,
            text="Private post #ai", caption=None, date=dt.datetime.now(dt.timezone.utc))
        await remember_channel_post(message, self.conn)
        items = await calendar.list_items(self.conn)
        item = next(item for item in items if item.get("ext_id") == "tg:c2735821538/61")
        self.assertEqual(item["targets"][0]["platform"], "tg")
        self.assertEqual(item["description"], "Private post #ai")
        self.assertEqual(item["url"], "https://t.me/c/2735821538/61")
        self.assertEqual(item["account"], account["id"])


if __name__ == "__main__":
    unittest.main()
