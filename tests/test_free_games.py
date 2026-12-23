import datetime as dt
import unittest
from unittest.mock import AsyncMock, patch

from bot import db, free_games


class FreeGamesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = await db.connect(":memory:")
        self.addAsyncCleanup(self.conn.close)
        self.end = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=2)).isoformat()

    async def sync(self):
        return await free_games.sync_agent(self.conn, {
            "version": "2.0.0",
            "chrome": "ready",
            "signedOut": ["GOG"],
            "games": [
                {"title": "Free one", "platform": "Epic Games", "link": "https://store.epicgames.com/p/one",
                 "endDate": self.end},
                {"title": "Owned", "platform": "Steam", "link": "https://store.steampowered.com/app/2", "claimed": True},
                {"title": "Later", "platform": "Epic Games", "link": "https://store.epicgames.com/p/later", "future": True},
                {"title": "Prime only", "platform": "Prime Gaming", "link": "https://gaming.amazon.com/prime-only"},
                {"title": "Bad", "platform": "Steam", "link": "http://example.test/no"},
            ],
        })

    async def test_snapshot_digest_and_public_fields(self):
        await self.sync()
        games = await free_games.current_games(self.conn)
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0]["title"], "Free one")
        self.assertNotIn("cookies", games[0])
        text, markup, ids = await free_games.digest(self.conn, daily=True)
        self.assertIn("Free one", text)
        self.assertIn("до", text)
        self.assertEqual(len(ids), 1)
        self.assertEqual(markup.inline_keyboard[0][0].callback_data, "games:claim")

    async def test_daily_marks_only_new_games(self):
        await self.sync()
        text, _, ids = await free_games.digest(self.conn, daily=True)
        self.assertEqual(len(ids), 1)
        await db.set_setting(self.conn, free_games.NOTIFIED_KEY, __import__("json").dumps(ids))
        text, _, ids = await free_games.digest(self.conn, daily=True)
        self.assertIn("Новых раздач", text)
        self.assertEqual(ids, [])

    async def test_command_queue_and_result(self):
        await self.sync()
        command, created = await free_games.enqueue(self.conn, "claim")
        self.assertTrue(created)
        self.assertEqual((await free_games.pending_command(self.conn))["id"], command["id"])
        _, created = await free_games.enqueue(self.conn, "refresh")
        self.assertFalse(created)
        bot = AsyncMock()
        with patch.object(free_games.notify, "admins", new=AsyncMock()) as send:
            result = await free_games.finish_command(self.conn, bot, {"id": command["id"], "ok": True, "message": "Готово"})
            self.assertTrue(result["ok"])
            send.assert_awaited_once()
        self.assertIsNone(await free_games.pending_command(self.conn))

    async def test_daily_runs_only_during_report_hour(self):
        await self.sync()
        real_datetime = dt.datetime

        class MorningDateTime(real_datetime):
            @classmethod
            def now(cls, tz=None):
                return real_datetime(2026, 12, 23, 18, 0, tzinfo=tz)

        with patch.object(free_games.dt, "datetime", MorningDateTime), \
             patch.object(free_games.crm, "tz", return_value=dt.timezone.utc), \
             patch.object(free_games.notify, "admins", new=AsyncMock()) as send:
            await free_games.maybe_daily(AsyncMock(), self.conn)
            send.assert_not_called()

        class ReportHourDateTime(real_datetime):
            @classmethod
            def now(cls, tz=None):
                return real_datetime(2026, 12, 23, 9, 30, tzinfo=tz)

        with patch.object(free_games.dt, "datetime", ReportHourDateTime), \
             patch.object(free_games.crm, "tz", return_value=dt.timezone.utc), \
             patch.object(free_games.notify, "admins", new=AsyncMock()) as send:
            await free_games.maybe_daily(AsyncMock(), self.conn)
            send.assert_awaited_once()

    async def test_agent_online_uses_heartbeat(self):
        self.assertFalse(await free_games.agent_online(self.conn))
        await self.sync()
        self.assertTrue(await free_games.agent_online(self.conn))


if __name__ == "__main__":
    unittest.main()
