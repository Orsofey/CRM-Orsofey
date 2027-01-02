import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
from bot import db, publish, web, workspaces


class QueueTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(publish, "media_dir", return_value=tmp.name))
        self.conn = await db.connect(":memory:")
        self.addAsyncCleanup(self.conn.close)
        self.token = "originalfile_123456"
        self.path = self.root / (self.token + ".mp4")
        self.due = db.now() + 86400
        items = [{"name": "original.mp4", "path": str(self.path), "token": self.token, "size": 4}]
        await self.conn.execute("INSERT INTO posts(id,token,file,files,publish_at,ptype) VALUES(1,?,?,?,?,'video')",
                                (self.token, str(self.path), json.dumps(items), self.due))
        await self.conn.execute("INSERT INTO post_targets(post_id,platform,status) VALUES(1,'vk','scheduled')")
        await self.conn.commit()

    async def test_other_space_does_not_remove_scheduled_video_or_cover(self):
        other = await db.connect(":memory:")
        self.addAsyncCleanup(other.close)
        cover = self.root / "coverfile_1234567.png"
        part = self.root / "unfinished_123456.mp4.part"
        await self.conn.execute("UPDATE posts SET cover='coverfile_1234567'")
        for p in (self.path, cover, part):
            p.write_bytes(b"test")
            os.utime(p, (time.time()-90000,)*2)
        for conn in (self.conn, other):
            await publish.cleanup_media(conn)
        self.assertTrue(self.path.is_file())
        self.assertTrue(cover.is_file())
        self.assertFalse(part.exists())

    async def test_recover_once_with_upload_api(self):
        self.enterContext(patch.dict(workspaces._dbs, {"main": self.conn}))
        self.enterContext(patch.object(web, "_authed", return_value="main"))
        async with TestClient(TestServer(web.build_app(self.conn, None))) as client:
            async def upload(name, data):
                response = await client.post("/api/upload/start", json={"name":name, "size":len(data)})
                token = (await response.json())["token"]
                r = await client.post("/api/upload/chunk?token="+token+"&offset=0", data=data)
                self.assertEqual(r.status, 200)
                return (await client.post("/api/upload/finish", json={"token":token, "restore_post":1})).status
            self.assertEqual(await upload("wrong.mp4", b"test"), 409)
            self.assertEqual(await upload("original.mp4", b"bad"), 409)
            self.assertEqual(await upload("original.mp4", b"test"), 200)
            self.assertEqual(await upload("original.mp4", b"copy"), 409)
        row = dict(await (await self.conn.execute("SELECT * FROM posts")).fetchone())
        self.assertEqual(Path(publish.post_files(row)[0]["path"]).read_bytes(), b"test")
        self.assertIsNone(publish.missing_video(row))
        self.assertEqual(row["publish_at"], self.due)
        self.assertEqual((await (await self.conn.execute("SELECT status FROM post_targets")).fetchone())[0], "scheduled")
