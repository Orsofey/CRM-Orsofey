"""Тесты режима /video: разбор ссылок, лимиты, сжатие, отправка в чат."""
import asyncio
import os
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import video_dl
from bot.handlers import video as vh
from bot.video_dl import VideoDownloader, VideoError, extract_url, has_ffmpeg


def _message(text: str, user_id: int = 42):
    """Минимальный Message, похожий на aiogram."""
    return SimpleNamespace(
        text=text,
        from_user=SimpleNamespace(id=user_id),
        chat=SimpleNamespace(id=user_id),
        answer=AsyncMock(),
    )


class UrlParsingTests(unittest.TestCase):
    def test_extracts_url_from_text(self):
        self.assertEqual(extract_url("вот https://youtu.be/abc123 смотри"), "https://youtu.be/abc123")
        self.assertEqual(extract_url("https://vk.com/video-25_678"), "https://vk.com/video-25_678")

    def test_strips_trailing_punctuation(self):
        self.assertEqual(extract_url("Смотри https://youtu.be/abc."), "https://youtu.be/abc")
        self.assertEqual(extract_url("(https://youtu.be/abc)"), "https://youtu.be/abc")

    def test_no_url_returns_none(self):
        self.assertIsNone(extract_url("просто текст"))
        self.assertIsNone(extract_url(""))

    def test_direct_file_detected(self):
        self.assertTrue(video_dl._is_direct_file("https://cdn.site/a.mp4"))
        self.assertTrue(video_dl._is_direct_file("https://cdn.site/a.MP4?token=1"))
        self.assertFalse(video_dl._is_direct_file("https://youtube.com/watch?v=1"))

    def test_download_dir_not_doubled(self):
        """VIDEO_TMP_DIR уже задаёт папку — не добавляем crm_video второй раз."""
        import importlib
        with patch.dict(os.environ, {"VIDEO_TMP_DIR": "/data/crm_video"}):
            mod = importlib.reload(video_dl)
            self.assertEqual(str(mod.DOWNLOAD_DIR).replace("\\", "/"), "/data/crm_video")
        with patch.dict(os.environ, {"VIDEO_TMP_DIR": "/data"}):
            mod = importlib.reload(video_dl)
            self.assertEqual(str(mod.DOWNLOAD_DIR).replace("\\", "/"), "/data/crm_video")
        importlib.reload(video_dl)  # возвращаем модуль в исходное состояние

    def test_blocked_host_needs_auth(self):
        self.assertTrue(video_dl._is_blocked("https://www.instagram.com/reel/abc"))
        self.assertFalse(video_dl._is_blocked("https://youtube.com/watch?v=1"))


class DownloaderTests(unittest.TestCase):
    def test_empty_url_rejected(self):
        with TemporaryDirectory() as folder:
            dl = VideoDownloader(Path(folder))
            with self.assertRaises(VideoError):
                dl.download("")

    def test_blocked_url_message(self):
        with TemporaryDirectory() as folder:
            dl = VideoDownloader(Path(folder))
            with self.assertRaisesRegex(VideoError, "авторизац"):
                dl.download("https://www.instagram.com/reel/abc")

    def test_error_reason_is_human(self):
        dl = VideoDownloader(Path("."))
        self.assertIn("приватн", dl._reason(Exception("ERROR: Private video")))
        self.assertIn("удалено", dl._reason(Exception("Video unavailable")))
        self.assertIn("слишком много запросов", dl._reason(Exception("HTTP Error 429: Too Many Requests")))

    def test_compress_shrinks_file(self):
        """ffmpeg реально ужимает файл под лимит."""
        if not has_ffmpeg():
            self.skipTest("ffmpeg недоступен")
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "in.mp4"
            # 10 секунд цветного шума 640x480 — весит заметно больше 0.1 МБ
            import subprocess
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                 "-i", "testsrc=size=640x480:rate=30:duration=10",
                 "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(src)],
                capture_output=True, check=False, timeout=120,
            )
            if not src.exists() or src.stat().st_size == 0:
                self.skipTest("ffmpeg не смог собрать тестовый ролик")
            dl = VideoDownloader(root)
            out = dl._compress(src, 0.05)  # 50 КБ — жёсткий лимит
            self.assertTrue(out.exists())
            self.assertLessEqual(out.stat().st_size, int(0.05 * 1024 * 1024 * 0.97))
            self.assertFalse(src.exists())  # оригинал заменён сжатым

    def test_compress_without_ffmpeg_raises(self):
        """Без ffmpeg сжатие невозможно — понятная ошибка, а не краш."""
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "in.mp4"
            src.write_bytes(b"0" * 1000)
            dl = VideoDownloader(root)
            with patch.object(video_dl, "has_ffmpeg", return_value=False):
                with self.assertRaisesRegex(VideoError, "ffmpeg"):
                    dl._compress(src, 0)

    def test_encoder_falls_back_to_mpeg4(self):
        """Если в сборке ffmpeg нет libx264 — берём mpeg4, а не падаем."""
        dl = VideoDownloader(Path("."))
        with patch.object(video_dl, "_ENCODER", None):
            with patch("subprocess.run") as run:
                run.return_value.stdout = " V..... mpeg4 MPEG-4 part 2\n"
                self.assertEqual(dl._video_encoder(), "mpeg4")
        with patch.object(video_dl, "_ENCODER", None):
            with patch("subprocess.run") as run:
                run.return_value.stdout = " V....D libx264 libx264 H.264\n"
                self.assertEqual(dl._video_encoder(), "libx264")

    def test_scale_fallback_when_quality_not_enough(self):
        """Если по качеству не влезает — уменьшаем разрешение, а не режем ролик."""
        if not has_ffmpeg():
            self.skipTest("ffmpeg недоступен")
        import subprocess
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "in.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                 "-i", "testsrc=size=1280x720:rate=25:duration=8",
                 "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(src)],
                capture_output=True, check=False, timeout=180,
            )
            if not src.exists() or src.stat().st_size == 0:
                self.skipTest("ffmpeg не смог собрать тестовый ролик")
            dl = VideoDownloader(root)
            out = dl._compress(src, 1)
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width", "-of", "csv=p=0", str(out)],
                capture_output=True, text=True,
            )
            width = int((probe.stdout or "0").strip().split(",")[0] or 0)
            self.assertLessEqual(width, 1280)
            self.assertLessEqual(out.stat().st_size, int(1 * 1024 * 1024 * 0.97))
            # Длительность сохранилась — ролик не обрезали
            dur = dl._duration(out)
            self.assertIsNotNone(dur)
            self.assertGreater(dur, 5)

    def test_big_file_without_ffmpeg_reports_limit(self):
        """Файл больше лимита Telegram и без ffmpeg — бот объясняет, а не молчит."""
        with TemporaryDirectory() as folder:
            root = Path(folder)
            dl = VideoDownloader(root)
            big = root / "v_big.mp4"
            big.write_bytes(b"0" * (60 * 1024 * 1024))   # 60 МБ — больше лимита
            with patch.object(video_dl, "has_ffmpeg", return_value=False):
                with patch.object(video_dl.yt_dlp, "YoutubeDL") as ydl:
                    ydl.return_value.__enter__.return_value.extract_info.return_value = {
                        "title": "Большой ролик", "duration": 60,
                    }
                    with patch.object(dl, "_first_file", return_value=big):
                        with self.assertRaisesRegex(VideoError, "ffmpeg"):
                            dl.download("https://youtu.be/abc", max_mb=50)


class RoutingTests(unittest.TestCase):
    """Видео и музыка не должны перехватывать друг друга."""

    def test_video_phrase_not_stolen_by_music(self):
        from bot.handlers import music as mh
        for text in ("скачай видео https://youtu.be/abc", "скачать ролик https://youtu.be/abc",
                     "загрузи видос https://youtu.be/abc"):
            self.assertFalse(re.match(mh._PHRASE_RE, text), text)
            self.assertTrue(re.match(vh._PHRASE_RE, text), text)

    def test_plain_download_stays_music(self):
        """Голое «скачай Mr.Kitty After Dark» — это музыка, не видео."""
        from bot.handlers import music as mh
        text = "скачай Mr.Kitty After Dark"
        self.assertTrue(re.match(mh._PHRASE_RE, text))
        self.assertFalse(re.match(vh._PHRASE_RE, text))

    def test_video_router_before_music_in_main(self):
        """В main.py video идёт раньше music (и оба раньше funnel)."""
        import inspect
        from bot import main as main_mod
        src = inspect.getsource(main_mod)
        line = [ln for ln in src.splitlines() if "include_routers" in ln][0]
        self.assertLess(line.index("video.router"), line.index("music.router"))
        self.assertLess(line.index("music.router"), line.index("funnel.router"))


class HandlerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        vh._MODE.clear()

    async def test_video_command_enables_mode(self):
        msg = _message("/video")
        await vh.cmd_video(msg, SimpleNamespace(args=None))
        self.assertIn(msg.from_user.id, vh._MODE)
        self.assertTrue(msg.answer.await_count)

    async def test_videooff_disables_mode(self):
        vh._MODE[42] = 9e12
        msg = _message("/videooff")
        await vh.cmd_video_off(msg)
        self.assertNotIn(42, vh._MODE)

    async def test_direct_link_without_mode(self):
        """/video <ссылка> — разовое скачивание, режим не включается."""
        msg = _message("/video")
        with patch.object(vh, "_download_and_send", new=AsyncMock()) as dl:
            await vh.cmd_video(msg, SimpleNamespace(args="https://youtu.be/abc"))
            dl.assert_awaited_once()
        self.assertNotIn(msg.from_user.id, vh._MODE)

    async def test_mode_text_without_url_asks_for_link(self):
        msg = _message("просто текст")
        await vh.on_video_mode_text(msg)
        reply = msg.answer.await_args.args[0]
        self.assertIn("ссылку", reply)

    async def test_mode_text_with_url_downloads(self):
        msg = _message("https://youtu.be/abc")
        with patch.object(vh, "_download_and_send", new=AsyncMock()) as dl:
            await vh.on_video_mode_text(msg)
            dl.assert_awaited_once_with(msg, "https://youtu.be/abc")

    async def test_phrase_phrase_downloads(self):
        msg = _message("скачай видео https://youtu.be/abc")
        with patch.object(vh, "_download_and_send", new=AsyncMock()) as dl:
            await vh.on_download_phrase(msg)
            dl.assert_awaited_once_with(msg, "https://youtu.be/abc")

    async def test_phrase_without_url_asks(self):
        msg = _message("скачай видео")
        await vh.on_download_phrase(msg)
        self.assertIn("ссылка", msg.answer.await_args.args[0])

    async def test_caption_contains_title_and_size(self):
        cap = vh._caption("Мой ролик", 12.34, duration=75, compressed=True, source="YouTube")
        self.assertIn("Мой ролик", cap)
        self.assertIn("12.3 МБ", cap)
        self.assertIn("1:15", cap)
        self.assertIn("сжато", cap)
        self.assertIn("YouTube", cap)

    async def test_source_labels(self):
        self.assertEqual(vh._source_label("https://youtu.be/x"), "YouTube")
        self.assertEqual(vh._source_label("https://www.tiktok.com/@a/video/1"), "TikTok")
        self.assertEqual(vh._source_label("https://vkvideo.ru/video_1"), "VK Видео")
        self.assertEqual(vh._source_label("https://t.me/chan/5"), "Telegram")

    async def test_video_error_reported_to_user(self):
        """Ошибка yt-dlp показывается человеческим текстом, а не трейсбеком."""
        msg = _message("https://youtu.be/abc")
        status = SimpleNamespace(edit_text=AsyncMock())
        with patch.object(vh, "send") as send_mock:
            send_mock.answer = AsyncMock(return_value=status)
            send_mock.delete = AsyncMock()
            with patch.object(vh._DOWNLOADER, "download", side_effect=VideoError("видео приватное")):
                await vh._download_and_send(msg, "https://youtu.be/abc")
        status.edit_text.assert_awaited_once()
        self.assertIn("приватное", status.edit_text.await_args.args[0])

    async def test_file_removed_after_send(self):
        """Временный файл удаляется после отправки — на диске ничего не копится."""
        with TemporaryDirectory() as folder:
            root = Path(folder)
            fake = root / "v_test.mp4"
            fake.write_bytes(b"0" * 100)
            result = video_dl.VideoResult(
                path=fake, title="Тест", duration=10, width=100, height=100,
                ext="mp4", size_mb=0.1,
            )
            msg = _message("https://youtu.be/abc")
            status = SimpleNamespace(edit_text=AsyncMock())
            with patch.object(vh, "send") as send_mock:
                send_mock.answer = AsyncMock(return_value=status)
                send_mock.answer_video = AsyncMock()
                send_mock.delete = AsyncMock()
                with patch.object(vh._DOWNLOADER, "download", return_value=result):
                    await vh._download_and_send(msg, "https://youtu.be/abc")
            send_mock.answer_video.assert_awaited_once()
            self.assertFalse(fake.exists())


if __name__ == "__main__":
    unittest.main()
