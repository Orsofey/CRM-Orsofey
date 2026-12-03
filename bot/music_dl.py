"""Бесплатное скачивание музыки без рекламы для CRM-бота (aiogram).

Это НЕ часть Ai_Agent — живёт в проекте CRM: bot/music_dl.py
Архитектура:
- Локальный загрузчик на yt-dlp (без внешних сервисов, без рекламы).
- Принимает запрос (название/исполнитель или URL), ищет на YouTube Music/YouTube.
- Скачивает в ./downloads/music/<название>.m4a (или .opus/.mp3).
- Возвращает (путь, название, исполнитель) для отправки как audio.

Требования (в окружении CRM-бота):
- pip install yt-dlp
- ffmpeg в PATH (для mp3; m4a/opus — без ffmpeg)
"""
import glob
import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Optional, Tuple

try:
    import yt_dlp
except ImportError:  # pragma: no cover
    yt_dlp = None

import tempfile
# временная папка: файлы удаляются после отправки, в проекте (git) ничего не копится
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "crm_music"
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
        opts = {
            "format": "bestaudio[ext=m4a]/bestaudio/best",
            "outtmpl": outtmpl,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "extract_flat": False,
            "max_filesize": 48 * 1024 * 1024,  # лимит Telegram для ботов — 50 МБ
        }
        if shutil.which("ffmpeg"):  # без ffmpeg этот постпроцессор роняет загрузку
            opts["postprocessors"] = [{"key": "FFmpegMetadata", "add_metadata": True}]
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

    MAX_TRACK_SECONDS = 20 * 60  # длинные миксы/сеты в выдачу не берём

    def search_many(self, query: str, limit: int = 20) -> list:
        """Список результатов для кнопок: [{id, title, artist, duration, url}]."""
        if yt_dlp is None:
            raise RuntimeError("yt-dlp не установлен: pip install yt-dlp")
        opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "noplaylist": True}
        with yt_dlp.YoutubeDL(opts) as ydl:
            res = ydl.extract_info(f"ytsearch{limit}:{query}", download=False) or {}
        out, seen = [], set()
        for e in res.get("entries") or []:
            if not e or not e.get("id") or e["id"] in seen:
                continue
            dur = e.get("duration")
            if dur and dur > self.MAX_TRACK_SECONDS:
                continue
            seen.add(e["id"])
            artist, title = split_artist_title(e.get("title") or "", e.get("uploader") or e.get("channel") or "")
            out.append({
                "id": e["id"],
                "title": title,
                "artist": artist,
                "duration": dur,
                "url": e.get("url") or f"https://www.youtube.com/watch?v={e['id']}",
            })
        return out

    def download_id(self, video_id: str) -> Tuple[Optional[Path], str, str, Optional[int]]:
        """Скачивает конкретный трек. Возвращает (путь, название, исполнитель, длительность)."""
        if yt_dlp is None:
            raise RuntimeError("yt-dlp не установлен: pip install yt-dlp")
        base = "t_" + uuid.uuid4().hex[:10]
        outtmpl = str(self.dir / f"{base}.%(ext)s")
        url = f"https://www.youtube.com/watch?v={video_id}"
        with yt_dlp.YoutubeDL(self._ydl_opts(outtmpl)) as ydl:
            info = ydl.extract_info(url, download=True) or {}
        files = [
            Path(c) for c in sorted(glob.glob(glob.escape(str(self.dir / base)) + ".*"))
            if not c.endswith((".part", ".ytdl", ".json"))
        ]
        if not files:
            return None, "", "", None
        artist, title = split_artist_title(info.get("title") or "", info.get("uploader") or "")
        artist = info.get("artist") or artist
        title = info.get("track") or title
        return files[0], title, artist, info.get("duration")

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

        # уникальный префикс: два пользователя с одним запросом не перетрут файл друг друга
        safe_title = (_sanitize(title) or "track") + "_" + uuid.uuid4().hex[:8]
        outtmpl = str(self.dir / f"{safe_title}.%(ext)s")

        info = self._search(query)
        if not info or not (info.get("url") or info.get("webpage_url")):
            return None, title, artist

        try:
            opts = self._ydl_opts(outtmpl)
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([info.get("url") or info.get("webpage_url")])
        except Exception:
            return None, title, artist

        candidates = [
            Path(c) for c in sorted(glob.glob(glob.escape(str(self.dir / safe_title)) + ".*"))
            if not c.endswith((".part", ".ytdl", ".json"))
        ]
        if not candidates:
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


def fmt_duration(seconds) -> str:
    """263 -> '4:23', 3725 -> '1:02:05', None -> '–:––'."""
    try:
        sec = int(seconds)
    except (TypeError, ValueError):
        return "–:––"
    h, rem = divmod(sec, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def split_artist_title(raw_title: str, uploader: str = "") -> Tuple[str, str]:
    """('Mr.Kitty - After Dark', 'Mr.Kitty - Topic') -> ('Mr.Kitty', 'After Dark')."""
    uploader = re.sub(r"\s*-\s*Topic$", "", uploader or "").strip()
    m = re.match(r"^\s*(?P<a>.+?)\s+[—–-]\s+(?P<t>.+?)\s*$", raw_title or "")
    if m:
        return m["a"].strip(), m["t"].strip()
    return (uploader or "Исполнитель"), (raw_title or "Без названия").strip()


def make_progress_message(query: str) -> str:
    return MSG_DOWNLOADING.format(query=query)


def make_success_message(title: str, artist: str) -> str:
    return MSG_SUCCESS.format(title=title, artist=artist)


def make_not_found_message(query: str) -> str:
    return MSG_NOT_FOUND.format(query=query)


def make_error_message() -> str:
    return MSG_ERROR
