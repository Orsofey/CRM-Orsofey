"""Бесплатное скачивание музыки без рекламы для CRM-бота (aiogram).

Живёт в проекте CRM: C:\OS\CRM\bot\handlers\music_dl.py (в пакете bot.handlers).
Архитектура:
- Локальный загрузчик на yt-dlp (без внешних сервисов, без рекламы).
- Принимает запрос (название/исполнитель или URL), ищет на YouTube Music/YouTube.
- Скачивает в ./downloads/music/<название>.m4a (или .opus/.mp3).
- Возвращает (путь, название, исполнитель) для отправки как audio.

Требования (в окружении CRM-бота):
- pip install yt-dlp
- ffmpeg в PATH (для mp3; m4a/opus — без ffmpeg)
"""
import json
import logging
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple

log = logging.getLogger("crm.music_dl")

try:
    import yt_dlp
except ImportError:  # pragma: no cover
    yt_dlp = None

DOWNLOAD_DIR = Path(__file__).resolve().parent.parent / "downloads" / "music"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

MSG_DOWNLOADING = "🎵 <b>Ищу и скачиваю</b> <i>{query}</i>\n⏳ Пожалуйста, подождите…"
MSG_SUCCESS = "🎧 <b>{title}</b>\n🎤 {artist}\n💾 Файл прикреплён ниже."
MSG_NOT_FOUND = "❌ Не нашёл «{query}». Попробуйте точнее: исполнитель + название."
MSG_ERROR = "⚠️ Ошибка загрузки. Попробуйте позже."

_QUERY_RE = re.compile(r"^(?P<artist>[^—-]+?)\s*[—–-]\s*(?P<title>.+)$")


def _sanitize(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()[:120]


class MusicDownloader:
    def __init__(self, download_dir: Optional[Path] = None):
        self.dir = download_dir or DOWNLOAD_DIR
        self.dir.mkdir(parents=True, exist_ok=True)

    def _ydl_opts(self, outtmpl: str) -> dict:
        ffmpeg_path = shutil.which("ffmpeg")
        opts = {
            "outtmpl": outtmpl,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "extract_flat": False,
            "prefer_ffmpeg": ffmpeg_path is not None,
        }
        if ffmpeg_path:
            # ffmpeg есть — можно mux в m4a (лучше для Telegram)
            opts["format"] = "bestaudio[ext=m4a]/bestaudio/best"
            opts["postprocessors"] = [{"key": "FFmpegMetadata", "add_metadata": True}]
        else:
            # ffmpeg нет — качаем как есть (opus/webm), Telegram принимает как audio
            opts["format"] = "bestaudio/best"
            opts.pop("postprocessors", None)
        return opts

    def _search(self, query: str) -> Optional[dict]:
        if yt_dlp is None:
            raise RuntimeError("yt-dlp не установлен: pip install yt-dlp")
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True}) as ydl:
            try:
                res = ydl.extract_info(f"ytsearch1:{query}", download=False)
                return res.get("entries", [None])[0]
            except Exception:
                return None

    def download(self, query: str) -> Tuple[Optional[Path], str, str]:
        query = (query or "").strip()
        m = _QUERY_RE.match(query)
        if m:
            artist, title = m["artist"].strip(), m["title"].strip()
        else:
            parts = query.rsplit(" ", 1)
            if len(parts) == 2 and len(parts[1]) < 40:
                artist, title = parts[0], parts[1]
            else:
                artist, title = "Исполнитель", query

        safe_title = _sanitize(title)
        outtmpl = str(self.dir / f"{safe_title}.%(ext)s")

        info = self._search(query)
        if not info or not info.get("url"):
            log.warning("music search returned nothing for %r", query)
            return None, title, artist

        try:
            opts = self._ydl_opts(outtmpl)
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([info["url"]])
        except Exception as exc:
            # фолбэк: без mux (ffmpeg может отсутствовать в контейнере) — берём как есть
            print(f"[crm.music_dl] mux failed ({exc}), fallback to bestaudio/best")
            try:
                fb_opts = dict(opts)
                fb_opts["format"] = "bestaudio/best"
                fb_opts.pop("postprocessors", None)
                with yt_dlp.YoutubeDL(fb_opts) as ydl:
                    ydl.download([info["url"]])
            except Exception as exc2:
                print(f"[crm.music_dl] fallback failed: {exc2}")
                return None, title, artist

        candidates = sorted(self.dir.glob(f"{safe_title}.*"))
        if not candidates:
            log.warning("no file found for %r in %s", query, self.dir)
            return None, title, artist

        path = candidates[0]
        try:
            if path.suffix.lower() in (".m4a", ".mp3", ".ogg", ".opus"):
                res = subprocess.run(
                    ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                    capture_output=True, text=True, timeout=20,
                )
                data = json.loads(res.stdout)
                fmt = data.get("format", {})
                artist = fmt.get("tags", {}).get("artist", artist) or artist
                title = fmt.get("tags", {}).get("title", title) or title
        except Exception:
            pass

        return path, title, artist


def make_progress_message(query: str) -> str:
    return MSG_DOWNLOADING.format(query=query)


def make_success_message(title: str, artist: str) -> str:
    return MSG_SUCCESS.format(title=title, artist=artist)


def make_not_found_message(query: str) -> str:
    return MSG_NOT_FOUND.format(query=query)


def make_error_message() -> str:
    return MSG_ERROR
