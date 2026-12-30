import json
import unittest
from unittest.mock import AsyncMock, patch

from bot import analytics, db, net, posting, publish, social


class MediaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = await db.connect(":memory:")
        self.addAsyncCleanup(self.conn.close)

    async def test_youtube_schedule(self):
        from bot import calendar
        status = {"publishAt": "2099-01-02T05:30:00Z", "privacyStatus": "private"}
        async def fetch(url, params):
            if url.endswith("channels"):
                return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "list"}}}]}
            if url.endswith("playlistItems"):
                return {"items": [{"contentDetails": {"videoId": "abc"}}]}
            self.assertIn("status", params["part"])
            return {"items": [{"id": "abc", "snippet": {"title": "A", "publishedAt": "2025-01-01T00:00:00Z"}, "status": status}]}
        for day in ("02", "05", None):
            status["publishAt"] = f"2099-01-{day}T05:30:00Z" if day else None
            await social.youtube_sync(self.conn, fetch, "key", "@sample")
            item, = await calendar.list_items(self.conn)
            self.assertEqual(item["stage"], "scheduled" if day else "published")
            self.assertEqual(item["publish_at"], social._iso_ts(status["publishAt"] or "2025-01-01T00:00:00Z"))
            video, = await analytics.video_list(self.conn)
            self.assertEqual(video["scheduled"], bool(day))

    async def test_archive_and_funnel(self):
        async def fetch(url, params):
            if url.endswith("channels"):
                return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "list"}}}]}
            if url.endswith("playlistItems"):
                i = int(params.get("pageToken", 0))
                return {"items": [{"contentDetails": {"videoId": str(n)}} for n in range(i, i+50)],
                        "nextPageToken": str(i+50) if i < 500 else None}
            return {"items": [{"id": n, "snippet": {"title": n, "thumbnails": {"medium": {"url": "https://img"}}}}
                              for n in params["id"].split(",")]}
        c = self.conn
        self.assertEqual((await social.youtube_sync(c, fetch, "key", "@sample"))["videos"], 550)
        await social.youtube_sync(c, fetch, "key", "@sample", 50)
        await c.execute("INSERT INTO users(id,first_name,source,created_at,gift_at,paid_at) VALUES(1,'Anna','yt_504',1,2,3)")
        videos = await analytics.video_list(c)
        self.assertEqual(len(videos), 550)
        self.assertEqual(sum(v["people"] for v in videos), 1)
        v = await analytics.video_detail(c, "yt_504")
        self.assertEqual(v["cover"], "https://img")
        self.assertEqual([s["count"] for s in v["steps"]], [1,0,1,0,0,0,1])
        self.assertEqual(v["leads"][0]["times"][2], 2)

    async def test_tiktok_archive(self):
        async def http(*args, **kw):
            i = kw["json"].get("cursor", 0)
            return {"data": {"videos": [{"id": str(n), "cover_image_url": "https://img"} for n in range(i,i+20)],
                             "has_more": i < 300, "cursor": i+20}, "error": {"code":"ok"}}
        acc = {"id": 1, "name":"test", "data":{"access":"fake", "expires":db.now()+86400}}
        self.assertEqual((await social.tiktok_sync(self.conn,http,acc))["videos"],320)

    async def test_vk_wall(self):
        acc = {"ext":"-25","data":{"vk_access":"fake"}}
        t = {"ptype":"video","flist":[{}],"cap":{"text":"test"}}
        st = {}
        with patch.object(posting,"_vk",side_effect=[{"owner_id":-25,"upload_url":"test"},{"post_id":8}]) as vk, \
             patch.object(posting,"_vk_upload",return_value={"video_id":17}) as upload:
            self.assertTrue((await posting.vk_publish(self.conn,acc,t,st,{}))["wait"])
            result = await posting.vk_publish(self.conn,acc,t,st,{})
            self.assertEqual(result["ext"],"vk:-25_8")
            self.assertEqual(vk.await_args.kwargs["attachments"],"video-25_17")
            self.assertEqual(vk.await_args.kwargs["from_group"],1)
            upload.assert_awaited_once()

    async def test_partial_retry(self):
        c = self.conn
        state = {"accs":{"1":{"url":"ok","ext":"vk:1"},"2":{"video":"2_1","error":"busy","guid":"abc"}}}
        await c.execute("INSERT INTO post_targets(id,platform,mode,status,state) VALUES(1,'vk','auto','error',?)",
                        [json.dumps(state)])
        await publish.retry(c,1)
        row = await (await c.execute("SELECT status,state FROM post_targets")).fetchone()
        self.assertEqual(row[0],"queued")
        self.assertEqual(json.loads(row[1])["accs"]["2"],{"video":"2_1","guid":"abc"})
        self.assertEqual(json.loads(row[1])["accs"]["1"]["url"],"ok")

    async def test_tiktok_inbox(self):
        resp = net.Resp(200,body='{"error":{"code":"ok"},"data":{"status":"SEND_TO_USER_INBOX"}}')
        with patch.object(posting,"tt_token",return_value="fake"), patch.object(net,"request",return_value=resp):
            out = await posting.tt_publish(self.conn,{"name":"test","data":{}},{"cap":{}},{"publish_id":"p"},{})
            self.assertTrue(out["draft"])

    async def test_youtube_upload(self):
        t = {"cap":{"title":"title","text":"body"},"ptype":"video","flist":[{"size":3,"path":"example.mp4"}]}
        with patch.object(posting,"google_token",return_value="fake"), patch.object(posting,"_chunk",return_value=b"abc"), \
             patch.object(net,"request",side_effect=[net.Resp(200,{"location":"upload"}),net.Resp(201,body='{"id":"abc"}')]) as req:
            out = await posting.yt_publish(self.conn,{},t,{},{})
            self.assertEqual(out["ext"],"yt:abc")
            meta = req.await_args_list[0].kwargs["json"]
            self.assertEqual(meta["status"]["privacyStatus"],"public")
            self.assertEqual((meta["snippet"]["title"],meta["snippet"]["description"]),("title","body"))
            self.assertTrue((await posting._yt_done({},net.Resp(200,body='{"id":"abc","status":{"privacyStatus":"private"}}')))["limited"])

    async def test_x_text(self):
        with patch.object(posting,"x_token",return_value="fake"), \
             patch.object(net,"request",return_value=net.Resp(201,body='{"data":{"id":"123"}}')):
            out = await posting.x_publish(self.conn,{},{"cap":{"text":"test"},"ptype":"text"},{},{})
            self.assertEqual(out["ext"],"x:123")

    async def test_vk_library_and_wall(self):
        def video(i):
            return {"id":i,"owner_id":-25,"title":"movie","views":41}
        async def fetch(url, params):
            if url.endswith("wall.get"):
                return {"response":{"items":[{"id":7,"attachments":[{"type":"video","video":video(1)}]}]}}
            if url.endswith("video.get"):
                return {"response":{"items":[video(1),video(2)],"count":2}}
            return {"response":[]}
        for limit in (None,100):
            await social.vk_sync(self.conn,fetch,"fake","club25",limit)
        videos = await analytics.video_list(self.conn)
        self.assertEqual({v["ext_id"] for v in videos},{"vk:-25_7","vkv:-25_2"})
        self.assertEqual(len(videos),2)

    async def test_instagram_reel(self):
        c = self.conn
        await c.execute("INSERT INTO post_targets(id,status) VALUES(1,'queued')")
        t = {"id":1,"state":None,"status":"queued","caption":"{}","flist":[{}],"ptype":"video","code":"ig_p1"}
        http = AsyncMock(side_effect=[{"id":"container"},{"status_code":"FINISHED"},{"id":"17"},{"permalink":"url"}])
        with patch.object(social,"main_account",return_value={"data":{"token":"fake","user_id":"a"}}), \
             patch.object(publish,"file_url",return_value="https://example.test/test.mp4"):
            await publish._publish_ig(c,http,t)
            t.update(await (await c.execute("SELECT state,status FROM post_targets")).fetchone())
            await publish._publish_ig(c,http,t)
        self.assertEqual(tuple(await (await c.execute("SELECT status,ext_id FROM post_targets")).fetchone()),("done","ig:17"))

    async def test_telegram(self):
        from types import SimpleNamespace
        c = self.conn
        await c.execute("INSERT INTO post_targets(id,status) VALUES(1,'queued')")
        bot = AsyncMock()
        bot.send_message.return_value = SimpleNamespace(chat=SimpleNamespace(id=-10022,username="example"),message_id=7)
        with patch.object(publish,"channel_for_posts",return_value="@example"):
            await publish._publish_tg(c,bot,{"id":1,"caption":"{}","flist":[],"ptype":"text","code":"tg_p1"})
        self.assertEqual(tuple(await (await c.execute("SELECT status,url FROM post_targets")).fetchone()),
                         ("done","https://t.me/example/7"))

    async def test_recent_schedule(self):
        c = self.conn
        accs = [{"id":i,"kind":k} for i,k in enumerate(["yt","tt","ig","vk","x"],1)]
        with patch.object(social,"accounts",return_value=accs), patch.object(social,"sync_account",return_value={}) as run:
            await db.set_setting(c,"social_sync_at",db.now())
            self.assertEqual(len(await social.sync_all(c,http=AsyncMock())),4)
            self.assertTrue(run.await_args.kwargs["recent"])
            self.assertEqual(await social.sync_all(c,http=AsyncMock()),{})
            self.assertEqual(len(await social.sync_all(c,http=AsyncMock(),force=True)),5)

    async def test_vk_document(self):
        acc = {"ext":"-25","data":{"vk_access":"fake"}}
        t = {"ptype":"document","flist":[{"name":"guide.pdf"}],"cap":{"text":"Guide"}}
        replies = [{"upload_url":"upload"},{"doc":{"id":7,"owner_id":-25}},{"post_id":98}]
        with patch.object(posting,"_vk",side_effect=replies) as vk, patch.object(posting,"_vk_upload",return_value={"file":"ref"}):
            await posting.vk_publish(self.conn,acc,t,{},{})
            self.assertEqual(vk.await_args.kwargs["attachments"],"doc-25_7")
            self.assertEqual(vk.await_args_list[1].kwargs["title"],"guide.pdf")

    async def test_tg_document(self):
        from types import SimpleNamespace
        bot = AsyncMock()
        bot.send_document.return_value = SimpleNamespace(chat=SimpleNamespace(id=-10022,username="example"),message_id=7)
        with patch.object(publish,"channel_for_posts",return_value="@example"):
            await publish._publish_tg(self.conn,bot,{"id":1,"caption":"{}","flist":[{"name":"file.pdf","path":"test"}],
                                                     "ptype":"document","code":"tg_p2"})
        bot.send_document.assert_awaited_once()
        bot.send_video.assert_not_awaited()

    async def test_delete_scheduled_post(self):
        c = self.conn
        pid = await publish.create_post(c, {"ptype":"text","text":"test","platforms":["vk"],"publish_at":db.now()+600})
        await publish.delete_post(c,pid)
        self.assertIsNone(await publish.get_post(c,pid))
        self.assertFalse(await publish._targets(c,pid))

    async def test_pinterest_destination(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        c = self.conn
        profiles = [{"id":i,"data":{"boards":[{"id":str(i),"name":"Board"}]}} for i in (5,6)]
        with TemporaryDirectory() as folder, patch.object(publish,"auto_available",return_value={"pn":True}), patch.object(social,"publish_accounts",return_value=profiles):
            f = Path(folder)/"photo.jpg"
            f.write_bytes(b"test")
            data = {"ptype":"image","text":"test","platforms":["pn"],"files":[{"name":f.name,"token":"fake"}],"pn_account":"5","pn_board":"6"}
            with patch.object(publish,"media_path",return_value=str(f)):
                with self.assertRaises(ValueError):
                    await publish.create_post(c,data)
                pid = await publish.create_post(c,dict(data,pn_board="5"))
                post = await publish.get_post(c,pid)
                self.assertEqual((post["pn_account"],post["pn_board"]),(5,"5"))

    async def test_edit_published_telegram(self):
        c = self.conn
        await c.execute("INSERT INTO posts(id,ptype) VALUES(1,'image')")
        await c.execute("INSERT INTO post_targets(id,post_id,platform,status,mode,ext_id,caption) "
                        "VALUES(1,1,'tg','done','auto','tg:-1002_7',?)", (json.dumps({"text":"old"}),))
        bot = AsyncMock()
        await publish.edit_published(c,bot,1,"<i>new</i>","old")
        bot.edit_message_caption.assert_awaited_once_with(chat_id=-1002,message_id=7,caption="<i>new</i>",parse_mode="HTML")
        with self.assertRaises(ValueError):
            await publish.edit_published(c,bot,1,"stale","old")
        await c.execute("UPDATE post_targets SET state=?", (json.dumps({"text_message_id":8,"caption_mode":True}),))
        bot.edit_message_text.side_effect = RuntimeError("fail")
        with self.assertRaises(ValueError):
            await publish.edit_published(c,bot,1,"more","<i>new</i>")
        self.assertEqual(bot.edit_message_text.await_args.kwargs["message_id"], 8)
        self.assertEqual((await publish.get_post(c,1))["targets"][0]["caption"]["text"], "<i>new</i>")

    async def test_edit_wall_preserves_attachments(self):
        post = {"owner_id":-50,"id":1,"attachments":[{"type":"photo","photo":{"owner_id":-50,"id":2}}]}
        with patch.object(posting,"vk_token",return_value="test"), patch.object(posting,"_vk",side_effect=[{"items":[post]},1]) as vk:
            await posting.edit_wall(self.conn,{"ext":"-50"},{"ext":"vk:-50_1"},{},None,"new")
            vk.assert_awaited_with("wall.edit","test",None,owner_id=-50,post_id=1,message="new",attachments="photo-50_2")

    async def test_telegram_length_checked_before_insert(self):
        with self.assertRaisesRegex(ValueError,"4096"):
            await publish.create_post(self.conn,{"ptype":"text","platforms":["tg"],"text":"x"*4097})
        self.assertEqual((await (await self.conn.execute("SELECT COUNT(*) FROM posts")).fetchone())[0],0)

    async def test_draft_uses_final_tracking_code(self):
        pid = await publish.create_post(self.conn, {
            "ptype": "text", "platforms": ["vk"], "text": "Hello",
            "captions": {"vk": {"text": "Draft " + publish.bot_link("vk_p99"), "previewCode": "vk_p99"}}})
        target = (await publish.get_post(self.conn,pid))["targets"][0]
        self.assertEqual(target["caption"]["text"], "Draft " + publish.bot_link(target["code"]))

    def test_upload_only_is_not_direct(self):
        acc = {"kind":"tt","data":{"access":"fake","scope":"video.list,video.upload"}}
        self.assertFalse(posting.can_publish(acc))
        acc["data"]["scope"] += ",video.publish"
        self.assertTrue(posting.can_publish(acc))

    async def test_tiktok_direct_video_and_audit_error(self):
        info = {"privacy_level_options":["PUBLIC_TO_EVERYONE","SELF_ONLY"],"comment_disabled":True}
        acc = {"id":2,"kind":"tt","data":{"access":"fake","scope":"video.publish,video.upload","expires":db.now()+3600}}
        cap = publish.build_captions("Заголовок","Описание #тест","",{"tt":"tt_p1"})["tt"]
        cap["tt_options"] = {"accounts":[2],"privacy":"PUBLIC_TO_EVERYONE","comment":True}
        target = {"cap":cap,"ptype":"video","flist":[{"size":3,"path":"clip.mp4"}]}
        creator = net.Resp(200,body=json.dumps({"data":info}))
        reject = net.Resp(403,body='{"error":{"code":"unaudited_client_can_only_post_to_private_accounts"}}')
        cap["tt_options"]["privacy"] = "SELF_ONLY"
        with patch.object(net,"request",side_effect=[creator,reject]) as private_request:
            with self.assertRaisesRegex(posting.PostError,"закрытый аккаунт.*Только я"):
                await posting.tt_publish(self.conn,acc,target,{}, {})
            self.assertEqual(private_request.await_count,2)
            self.assertEqual(private_request.await_args_list[1].kwargs["json"]["post_info"]["privacy_level"],"SELF_ONLY")
        cap["tt_options"].update(privacy="PUBLIC_TO_EVERYONE", cover_ms=300)
        with patch.object(net,"request",side_effect=[creator,reject]) as request:
            with self.assertRaisesRegex(posting.PostError,"аудит"):
                await posting.tt_publish(self.conn,acc,target,{}, {})
            self.assertEqual(request.await_count,2)
            self.assertTrue(request.await_args.args[1].endswith("/video/init/"))
            opts = request.await_args_list[1].kwargs["json"]["post_info"]
            self.assertEqual(opts["title"],"Заголовок\n\nОписание #тест")
            self.assertEqual(opts["video_cover_timestamp_ms"],300)
            self.assertTrue(opts["disable_comment"])
        state = {}
        init = net.Resp(200,body='{"data":{"upload_url":"upload","publish_id":"post"}}')
        complete = net.Resp(200,body='{"data":{"status":"PUBLISH_COMPLETE","publicaly_available_post_id":["23"]}}')
        with patch.object(posting,"_chunk",return_value=b"abc"), patch.object(net,"request",side_effect=[creator,init,net.Resp(201),complete]):
            self.assertTrue((await posting.tt_publish(self.conn,acc,target,state,{}))["wait"])
            self.assertEqual(state["mode"],"direct")
            self.assertEqual((await posting.tt_publish(self.conn,acc,target,state,{}))["ext"],"tt:23")

    async def test_tiktok_direct_photo(self):
        acc = {"id":2,"data":{"access":"fake"}}
        target = {"cap":{"title":"Title","text":"Body","tt_options":{"accounts":[2],"privacy":"PUBLIC_TO_EVERYONE"}},
                  "ptype":"image","flist":[{}]}
        info = {"privacy_level_options":["PUBLIC_TO_EVERYONE"]}
        with patch.object(posting,"tt_creator",return_value=info), patch.object(posting,"cfg") as cfg, \
             patch.object(publish,"ig_jpeg",return_value="photo"), patch.object(net,"request",return_value=net.Resp(200,body='{"data":{"publish_id":"ok"}}')) as req:
            cfg.public_url = "https://example.org"
            await posting.tt_publish(self.conn,acc,target,{}, {})
            payload = req.await_args.kwargs["json"]
            self.assertEqual(payload["post_mode"],"DIRECT_POST")
            self.assertEqual((payload["post_info"]["title"],payload["post_info"]["description"]),("Title","Body"))

    async def test_vk_caption_on_wall_and_video(self):
        acc = {"ext":"-25","data":{"vk_access":"fake"}}
        for kind in ("video","image","text"):
            cap = publish.build_captions("Заголовок","Описание","",{"vk":"vk_p1"},True,kind)["vk"]
            target = {"ptype":kind,"flist":[{}],"cap":cap}
            state = {}
            answers = [{"post_id":42}]
            if kind == "video":
                answers.insert(0,{"upload_url":"upload","owner_id":-25,"video_id":5})
            if kind == "image":
                answers[:0] = [{"upload_url":"upload"},[{"owner_id":-25,"id":6}]]
            with patch.object(posting,"_vk",side_effect=answers) as vk, patch.object(posting,"_vk_upload",return_value={"server":1,"photo":"p","hash":"h"}):
                if kind == "video":
                    await posting.vk_publish(self.conn,acc,target,state,{})
                    self.assertEqual(vk.await_args.kwargs["name"],"Заголовок")
                    self.assertIn("Описание",vk.await_args.kwargs["description"])
                await posting.vk_publish(self.conn,acc,target,state,{})
                self.assertTrue(vk.await_args.kwargs["message"].startswith("Заголовок\n\nОписание"))
                self.assertEqual(vk.await_args.args[0],"wall.post")

    async def test_direct_only_rejects_manual_before_creation(self):
        with self.assertRaisesRegex(ValueError,"YouTube"):
            await publish.create_post(self.conn,{"ptype":"text","text":"Hi","platforms":["yt"],"direct_only":True})
        self.assertFalse(await publish.list_posts(self.conn))
