"""Тесты кросспостинга: сторис, правка постов в соцсетях, счётчики «в канал»."""
import json
import unittest
from unittest.mock import AsyncMock, patch

from bot import analytics, api, db, net, networks, posting, publish, social


class PublishTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = await db.connect(":memory:")
        self.addAsyncCleanup(self.conn.close)

    # ---------------------------------------------------------------- матрица поддержки
    def test_support_matrix(self):
        s = publish.SUPPORT
        # Сторис: VK умеет сам, Instagram и TikTok — нет (приложения без API для сторис)
        self.assertEqual(s["story"]["vk"], "auto")
        self.assertEqual(s["story"]["ig"], "manual")
        self.assertEqual(s["story"]["tt"], "manual")
        # Текст: Bluesky, Discord, X, VK, Telegram умеют; Patreon и SubscribeStar — нет
        self.assertEqual(s["text"]["bs"], "auto")
        self.assertEqual(s["text"]["dc"], "auto")
        self.assertEqual(s["text"]["x"], "auto")
        self.assertEqual(s["text"]["pt"], "manual")
        self.assertEqual(s["text"]["ss"], "manual")
        # Fur Affinity грузит только картинки и GIF — видео остаётся ручным
        self.assertEqual(s["video"]["fa"], "manual")
        self.assertEqual(s["image"]["fa"], "auto")

    def test_story_check(self):
        self.assertIsNone(publish.story_check({"width": 1080, "height": 1920}, "image", None))
        self.assertIsNone(publish.story_check({"width": 1170, "height": 2532}, "image", None))
        self.assertIsNotNone(publish.story_check({"width": 1920, "height": 1080}, "image", None))
        self.assertIsNotNone(publish.story_check({"width": 1080, "height": 1920}, "video", 90))

    # ---------------------------------------------------------------- создание сториса
    async def test_create_story_post(self):
        c = self.conn
        await c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('post_channel','@chan')")
        # подключаем профиль VK с правом публикации — тогда CRM сама опубликует сторис
        await c.execute("INSERT INTO accounts(kind,ext,name,ref,data,status) "
                        "VALUES('vk','-25','VK','https://vk.com/club25','{\"vk_access\":\"fake\"}','{}')")
        # поддельный файл в папке медиа
        import os
        os.makedirs(publish.media_dir(), exist_ok=True)
        token = "storytoken_test_story_1234"
        path = os.path.join(publish.media_dir(), token + ".jpg")
        with open(path, "wb") as fh:
            fh.write(b"\xff\xd8\xff\xd9")
        pid = await publish.create_post(c, {"ptype": "story", "files": [{"token": token, "name": "s.jpg",
                                                                          "width": 1080, "height": 1920}],
                                             "platforms": ["vk", "ig"], "title": "Сторис", "text": "Привет"})
        cur = await c.execute("SELECT platform, mode, status FROM post_targets WHERE post_id=? ORDER BY platform", (pid,))
        rows = [dict(r) for r in await cur.fetchall()]
        self.assertEqual([r["platform"] for r in rows], ["ig", "vk"])
        # Instagram — вручную (API сторис нет), VK — сама
        self.assertEqual(rows[0]["mode"], "manual")
        self.assertEqual(rows[1]["mode"], "auto")
        os.remove(path)

    async def test_story_rejects_landscape(self):
        import os
        os.makedirs(publish.media_dir(), exist_ok=True)
        token = "storytoken_land_1234567"
        path = os.path.join(publish.media_dir(), token + ".jpg")
        with open(path, "wb") as fh:
            fh.write(b"\xff\xd8\xff\xd9")
        with self.assertRaises(ValueError):
            await publish.create_post(self.conn, {"ptype": "story",
                                                  "files": [{"token": token, "name": "s.jpg", "width": 1920, "height": 1080}],
                                                  "platforms": ["vk"], "title": "Сторис", "text": "Привет"})
        os.remove(path)

    # ---------------------------------------------------------------- счётчики «в канал»
    async def test_channel_stats_and_subscribed(self):
        c = self.conn
        await c.execute("INSERT INTO post_targets(id,post_id,platform,mode,status,code) VALUES(1,1,'tg','auto','done','tg_p1')")
        await c.execute("INSERT INTO post_targets(id,post_id,platform,mode,status,code) VALUES(2,1,'vk','auto','done','vk_p1')")
        await c.execute("INSERT INTO users(id,first_name,source,created_at,subscribed_at) VALUES(1,'A','tg_p1',10,20)")
        await c.execute("INSERT INTO users(id,first_name,source,created_at,subscribed_at) VALUES(2,'B','tg_p1',10,20)")
        await c.execute("INSERT INTO users(id,first_name,source,created_at) VALUES(3,'C','vk_p1',10)")
        stats = await publish.channel_stats(c)
        self.assertEqual(stats["posts"], 1)              # постов в канал — один
        self.assertEqual(stats["subscribed"], 2)          # подписались на канал — двое
        self.assertEqual(stats["with_sub"], 1)            # постов, с которых кто-то подписался
        self.assertEqual(stats["avg_sub"], 2.0)
        # в целевых строках поста — те же числа
        rows = await publish._targets(c, 1)
        by = {r["platform"]: r for r in rows}
        self.assertEqual(by["tg"]["people"], 2)
        self.assertEqual(by["tg"]["subscribed"], 2)
        self.assertEqual(by["vk"]["people"], 1)
        self.assertEqual(by["vk"]["subscribed"], 0)

    async def test_funnel_reports_subscribed(self):
        c = self.conn
        now = db.now()
        await c.execute("INSERT INTO users(id,first_name,source,platform,created_at,subscribed_at) "
                        "VALUES(1,'A','yt_1','YouTube',?,?)", (now - 100, now - 50))
        await c.execute("INSERT INTO users(id,first_name,source,platform,created_at) "
                        "VALUES(2,'B','yt_1','YouTube',?)", (now - 100,))
        from bot import crm
        f = await crm.funnel(c, "30")
        self.assertEqual(f["subscribed"], 1)
        self.assertEqual(f["total"], 2)
        self.assertEqual(f["subscribed_pct"], 50.0)

    # ---------------------------------------------------------------- правка постов
    def test_editable_platforms(self):
        t = {"status": "done", "mode": "auto", "platform": "vk", "state": json.dumps({"accs": {"1": {}}})}
        self.assertTrue(publish.editable(t))
        t["platform"] = "x"
        self.assertTrue(publish.editable(t))
        t["platform"] = "tt"          # у TikTok нет API правки
        self.assertFalse(publish.editable(t))
        t = {"status": "done", "mode": "auto", "platform": "tg", "ext_id": "tg:-100123_45"}
        self.assertTrue(publish.editable(t))
        t["ext_id"] = ""
        self.assertFalse(publish.editable(t))

    async def test_edit_published_via_x(self):
        c = self.conn
        await c.execute("INSERT INTO posts(id,title,text,ptype) VALUES(1,'T','тест','video')")
        await c.execute("INSERT INTO post_targets(id,post_id,platform,mode,status,caption,state,ext_id) "
                        "VALUES(1,1,'x','auto','done','{\"text\":\"старый\"}',?,'x:999')",
                        [json.dumps({"accs": {"1": {"ext": "x:999"}}})])
        await c.execute("INSERT INTO accounts(kind,ext,name,ref,data,status) "
                        "VALUES('x','42','X','@x','{\"x_access\":\"fake\"}','{}')")
        with patch.object(posting, "x_token", new=AsyncMock(return_value="tok")), \
             patch.object(posting.net, "request", new=AsyncMock(return_value=net.Resp(200, {}, '{"data":{"id":"999"}}'))) as req:
            await publish.edit_published(c, None, 1, "новый текст", "старый")
        self.assertIn("tweets/999", req.await_args.args[1])
        row = await (await c.execute("SELECT caption FROM post_targets WHERE id=1")).fetchone()
        self.assertEqual(json.loads(row[0])["text"], "новый текст")

    async def test_prepare_edit_for_platform_without_api(self):
        c = self.conn
        await c.execute("INSERT INTO posts(id,title,text,ptype) VALUES(1,'T','тест','video')")
        await c.execute("INSERT INTO post_targets(id,post_id,platform,mode,status,caption,ext_id,url) "
                        "VALUES(1,1,'tt','auto','done','{}','tt:123','https://tiktok/x')")
        res = await publish.prepare_edit(c, 1, "Новый текст")
        self.assertEqual(res["platform"], "tt")
        self.assertEqual(res["text"], "Новый текст")
        self.assertIn("не даёт править", res["hint"])
        row = await (await c.execute("SELECT status, caption FROM post_targets WHERE id=1")).fetchone()
        self.assertEqual(row["status"], "edited")
        self.assertEqual(json.loads(row["caption"])["text"], "Новый текст")

    async def test_edit_tweet_calls_x_api(self):
        st = {"ext": "x:123456"}
        resp = net.Resp(200, {}, json.dumps({"data": {"id": "123456"}}))
        with patch.object(posting, "x_token", new=AsyncMock(return_value="tok")), \
             patch.object(posting.net, "request", new=AsyncMock(return_value=resp)) as req:
            await posting.edit_tweet(self.conn, {"id": 1, "data": {}}, st, {}, None, "Новый текст поста")
        self.assertEqual(req.await_args.args[0], "POST")
        self.assertIn("tweets/123456", req.await_args.args[1])

    async def test_edit_pin_calls_pinterest_api(self):
        st = {"ext": "pn:999"}
        resp = net.Resp(200, {}, "{}")
        with patch.object(networks, "_pn_token", new=AsyncMock(return_value="tok")), \
             patch.object(networks.net, "request", new=AsyncMock(return_value=resp)) as req:
            await networks.edit_pin(self.conn, {"id": 1, "data": {}}, st, {}, None, "Новое описание")
        self.assertIn("/pins/999", req.await_args.args[1])
        self.assertEqual(req.await_args.kwargs["json"]["description"], "Новое описание")

    async def test_edit_bluesky_post(self):
        from bot import atproto
        acc = {"id": 1, "ext": "did:plc:abc", "data": {"did": "did:plc:abc", "pds": "https://pds.test",
                                                       "access": "tok", "dpop": {}}}
        resp = net.Resp(200, {}, "{}")
        with patch.object(atproto, "call", new=AsyncMock(return_value=resp)) as call:
            await atproto.edit_post(self.conn, acc, {"ext": "bs:abc123"}, None, "Новый текст Bluesky")
        self.assertIn("com.atproto.repo.putRecord", call.await_args.args[3])
        body = call.await_args.kwargs["json_body"]
        self.assertEqual(body["rkey"], "abc123")
        self.assertEqual(body["record"]["text"], "Новый текст Bluesky")

    # ---------------------------------------------------------------- сторис в VK
    async def test_vk_story_publish(self):
        acc = {"id": 1, "ext": "-25", "data": {"vk_access": "fake"}}
        t = {"ptype": "story", "flist": [{"name": "s.jpg", "path": "x.jpg"}], "cap": {"text": "Привет", "title": ""}}
        st = {}
        calls = []

        async def vk(method, token, proxy=None, **params):
            calls.append((method, params))
            if method == "photos.getMessagesUploadServer":
                return {"upload_url": "https://up", "server": 1, "hash": "h"}
            if method == "photos.saveStoryPhoto":
                return [{"owner_id": -25, "id": 777}]
            if method == "stories.publish":
                return {"post_id": 55}
            raise AssertionError(method)

        with patch.object(posting, "_vk", side_effect=vk), \
             patch.object(posting, "_vk_upload", new=AsyncMock(return_value={"photo": "p", "server": 1, "hash": "h"})), \
             patch.object(posting, "vk_token", new=AsyncMock(return_value="tok")):
            res = await posting.vk_story_publish(self.conn, acc, t, st, {})
        self.assertEqual(res["ext"], "vkst:-25_55")
        self.assertIn("stories.publish", [c[0] for c in calls])
        pub = [c for c in calls if c[0] == "stories.publish"][0][1]
        self.assertEqual(pub["photo_id"], 777)
        self.assertEqual(pub["owner_id"], -25)
        self.assertEqual(pub["from_group"], 1)
        self.assertEqual(pub["text"], "Привет")

    # ---------------------------------------------------------------- подписи
    def test_story_caption_has_no_link(self):
        caps = publish.build_captions("Заголовок", "Текст сторис", "AGENT", {"vk": "vk_p1", "ig": "ig_p1"}, True, "story")
        self.assertIn("vk", caps)
        self.assertEqual(caps["vk"]["text"], "Текст сторис")
        # в сторис ссылка на бота не кликается — её не должно быть
        self.assertNotIn("t.me", caps["vk"]["text"])
        self.assertTrue(caps["vk"].get("story"))

    async def test_api_meta_exposes_new_data(self):
        c = self.conn
        ctx = api.Ctx()
        code, body = await api.handle(c, ctx, "GET", "/api/posts", {}, {})
        self.assertEqual(code, 200)
        self.assertIn("story", body)
        self.assertIn("channel_stats", body)
        # TikTok, Instagram, YouTube не дают правки через API — их в списке быть не должно
        self.assertIn("vk", body["edit_api"])
        self.assertIn("x", body["edit_api"])
        self.assertNotIn("tt", body["edit_api"])
        self.assertNotIn("ig", body["edit_api"])
        self.assertIn("yt", body["edit_hint"])


if __name__ == "__main__":
    unittest.main()
