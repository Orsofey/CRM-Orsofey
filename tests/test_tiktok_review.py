import hashlib
import hmac
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from bot import calendar, db, publish, runtime, web, workspaces
from bot.config import _public_url


class TikTokReviewTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = await db.connect(":memory:")
        await workspaces.init(self.conn)
        self.app = web.build_app(self.conn, None)

    async def asyncTearDown(self):
        for conn in workspaces._dbs.values():
            await conn.close()
        workspaces._dbs.clear()

    async def test_reviewer_login_uses_isolated_workspace(self):
        password = "review-test-password"
        reviewer_hash = hmac.new(runtime.secret(), password.encode(), hashlib.sha256).hexdigest()
        await db.set_setting(self.conn, "reviewer_login", "reviewer@example.com")
        await db.set_setting(self.conn, "reviewer_password_hash", reviewer_hash)
        await calendar.create_idea(self.conn, {"title": "Private author data"})
        async with TestClient(TestServer(self.app)) as client:
            bad = await client.post("/api/login", json={"login": "reviewer@example.com", "password": "wrong"})
            self.assertEqual(bad.status, 401)
            response = await client.post("/api/login", json={"login": "Reviewer@Example.com", "password": password})
            self.assertEqual(response.status, 200)
            token = (await response.json())["token"]
            self.assertEqual(web.check_token(token), workspaces.REVIEWER_WS)
            calendar_response = await client.get("/api/calendar")
            self.assertEqual(calendar_response.status, 200)
            self.assertEqual((await calendar_response.json())["items"], [])
        reviewer_db = await workspaces.get_db(workspaces.REVIEWER_WS)
        self.assertEqual(await db.get_setting(reviewer_db, "ws_name", ""), "TikTok Review")

    async def test_manual_done_clears_old_limited_state(self):
        await self.conn.execute("INSERT INTO posts(title,ptype,publish_at,created_at) VALUES('Public','video',1,1)")
        pid = (await (await self.conn.execute("SELECT id FROM posts")).fetchone())[0]
        state = '{"accs":{"50":{"limited":true,"draft":true,"ext":"tt:old"}}}'
        await self.conn.execute(
            "INSERT INTO post_targets(post_id,platform,mode,code,status,state) VALUES(?,'tt','auto','tt_public','limited',?)", (pid, state))
        tid = (await (await self.conn.execute("SELECT id FROM post_targets")).fetchone())[0]
        await publish.mark_done(self.conn, tid, "https://www.tiktok.com/@orsofeystudio/video/7722990877265775890")
        target = (await publish._targets(self.conn, pid))[0]
        self.assertEqual(target["status"], "done")
        self.assertEqual(target["url"], "https://www.tiktok.com/@orsofeystudio/video/7722990877265775890")
        raw = (await (await self.conn.execute("SELECT state FROM post_targets WHERE id=?", (tid,))).fetchone())[0]
        self.assertIn('"limited": false', raw)
        self.assertIn('"draft": false', raw)

    async def test_amvera_dev_domain_migrates_back_to_tech(self):
        with patch.dict(os.environ, {"PUBLIC_URL": "https://orsofeybot-orsofey.mia0.amvera.dev/"}):
            self.assertEqual(_public_url(), "https://orsofeybot-orsofey.mia0.amvera.tech")
            self.assertEqual(os.environ["PUBLIC_URL"], "https://orsofeybot-orsofey.mia0.amvera.tech")

    async def test_media_allows_tiktok_studio_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(publish, "media_dir", return_value=tmp):
                token = "cors_token_123456"
                Path(tmp, token + ".mp4").write_bytes(b"video")
                async with TestClient(TestServer(self.app)) as client:
                    response = await client.get(f"/media/{token}/video.mp4")
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers["Access-Control-Allow-Origin"], "https://www.tiktok.com")
                    self.assertEqual(response.headers["Cross-Origin-Resource-Policy"], "cross-origin")
                    self.assertEqual(await response.read(), b"video")


if __name__ == "__main__":
    unittest.main()
