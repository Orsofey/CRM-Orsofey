"""Скачивание видео по ссылке для CRM-бота (aiogram).

Это НЕ часть Ai_Agent — живёт в проекте CRM: bot/video_dl.py
Архитектура:
- Локальный загрузчик на yt-dlp (без внешних сервисов, без рекламы).
- Принимает URL (YouTube, TikTok, VK Видео, Instagram Reels, Telegram-каналы, Rutube, Dailymotion...).
- Скачивает в ./downloads/video/<id>.<ext> (временная папка, файлы удаляются после отправки).
- Если файл больше лимита Telegram (50 МБ) — сжимает через ffmpeg до нужного размера.

Требования (в окружении CRM-бота):
- pip install yt-dlp
- ffmpeg в PATH (обязателен: без него не склеить дорожки и не сжать)
"""
import glob
import json
import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

try:
    import yt_dlp
except ImportError:  # pragma: no cover
    yt_dlp = None

import tempfile

# Временная папка: файлы удаляются после отправки, в проекте (git) ничего не копится.
# На Amvera /data — постоянное хранилище, но чистим сами, чтобы не копить мусор.
# VIDEO_TMP_DIR задаёт папку целиком; без него берём /data (Amvera) или системный tmp.
_BASE_DIR = Path(os.getenv("VIDEO_TMP_DIR") or (Path("/data") if os.path.isdir("/data") else Path(tempfile.gettempdir())))
DOWNLOAD_DIR = _BASE_DIR if _BASE_DIR.name == "crm_video" else _BASE_DIR / "crm_video"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Лимиты Telegram Bot API: sendVideo — до 50 МБ.
TELEGRAM_VIDEO_LIMIT_MB = 50
TELEGRAM_VIDEO_LIMIT = TELEGRAM_VIDEO_LIMIT_MB * 1024 * 1024

# Дальше этого ролика мы не лезем: экономим место и время (час — достаточный потолок).
MAX_DURATION_SECONDS = 60 * 60

# Прямые ссылки на файлы — качаем как есть, без yt-dlp.
_DIRECT_EXT = (".mp4", ".webm", ".mkv", ".mov", ".avi", ".flv", ".m4v", ".ts", ".3gp", ".ogv")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

# Хосты, которые мы точно не умеем (или не должны) обрабатывать.
_BLOCKED_HOSTS = (
    "instagram.com",  # требует авторизации — yt-dlp без куки не возьмёт Reels
)

# Кодек ffmpeg для сжатия: определяется один раз при первом сжатии.
_ENCODER: Optional[str] = None


class VideoError(Exception):
    """Ошибка скачивания с понятным человеку текстом."""


@dataclass
class VideoResult:
    path: Path
    title: str
    duration: Optional[int]
    width: Optional[int]
    height: Optional[int]
    ext: str
    size_mb: float
    compressed: bool = False


def has_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg"))


def extract_url(text: str) -> Optional[str]:
    """Достаёт первую ссылку из текста сообщения."""
    if not text:
        return None
    m = _URL_RE.search(text.strip())
    if not m:
        return None
    url = m.group(0).rstrip(".,;:!?)]}'\"")
    return url


def _sanitize(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|\r\n\t]', "", name).strip()[:100]


def _host(url: str) -> str:
    m = re.match(r"https?://([^/?#]+)", url or "", re.IGNORECASE)
    return (m.group(1).lower() if m else "")


def _is_direct_file(url: str) -> bool:
    """Прямая ссылка на видеофайл (окончание пути — известное расширение)."""
    path = re.sub(r"[?#].*$", "", url or "").lower()
    return path.endswith(_DIRECT_EXT)


def _is_blocked(url: str) -> bool:
    host = _host(url)
    return any(host == h or host.endswith("." + h) for h in _BLOCKED_HOSTS)


def _human_size(size: int) -> str:
    mb = size / (1024 * 1024)
    return f"{mb:.1f} МБ" if mb < 100 else f"{mb / 1024:.2f} ГБ"


class VideoDownloader:
    """Скачивает видео по URL и приводит его к размеру, который Telegram примет."""

    def __init__(self, download_dir: Optional[Path] = None):
        self.dir = download_dir or DOWNLOAD_DIR
        self.dir.mkdir(parents=True, exist_ok=True)

    # ───────────────────────── опции yt-dlp ─────────────────────────
    def _ydl_opts(self, outtmpl: str, max_mb: Optional[int] = None) -> dict:
        opts = {
            "outtmpl": outtmpl,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "extract_flat": False,
            "merge_output_format": "mp4",
            "format": "bv*+ba/b",
            "retries": 5,
            "fragment_retries": 5,
            "socket_timeout": 60,
            "read_timeout": 60,
            "no_color": True,
            "ignoreerrors": False,
        }
        if max_mb:
            opts["max_filesize"] = max_mb * 1024 * 1024
        return opts

    # ───────────────────────── прямая ссылка ─────────────────────────
    def _download_direct(self, url: str) -> VideoResult:
        """Скачивает файл по прямой ссылке (yt-dlp умеет и это, но без лишних запросов)."""
        base = self.dir / ("v_" + uuid.uuid4().hex[:12])
        outtmpl = str(base) + ".%(ext)s"
        if yt_dlp is None:
            raise VideoError("yt-dlp не установлен на сервере")
        opts = self._ydl_opts(outtmpl)
        opts["format"] = "best"
        opts["merge_output_format"] = None
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True) or {}
        except Exception as exc:
            raise VideoError(f"Не удалось скачать файл: {self._reason(exc)}") from exc
        path = self._first_file(base)
        if not path:
            raise VideoError("Файл не найден по ссылке")
        return VideoResult(
            path=path,
            title=info.get("title") or path.stem,
            duration=info.get("duration"),
            width=info.get("width"),
            height=info.get("height"),
            ext=path.suffix.lower().lstrip("."),
            size_mb=path.stat().st_size / (1024 * 1024),
        )

    # ───────────────────────── основной путь ─────────────────────────
    def download(self, url: str, max_mb: int = TELEGRAM_VIDEO_LIMIT_MB) -> VideoResult:
        url = (url or "").strip()
        if not url:
            raise VideoError("Пустая ссылка")
        if _is_blocked(url):
            raise VideoError("Этот сервис требует авторизацию — ссылку не удалось обработать")
        if _is_direct_file(url):
            return self._download_direct(url)
        return self._download_ytdlp(url, max_mb)

    def _download_ytdlp(self, url: str, max_mb: int) -> VideoResult:
        if yt_dlp is None:
            raise VideoError("yt-dlp не установлен на сервере")
        base = self.dir / ("v_" + uuid.uuid4().hex[:12])
        outtmpl = str(base) + ".%(ext)s"
        opts = self._ydl_opts(outtmpl)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True) or {}
        except Exception as exc:
            raise VideoError(self._reason(exc)) from exc

        if info.get("_type") == "playlist" or info.get("entries"):
            entries = [e for e in (info.get("entries") or []) if e]
            if not entries:
                raise VideoError("В плейлисте нет доступных видео")
            info = entries[0]
            path = self._first_file(base)
            if not path:
                raise VideoError("Не удалось скачать видео из плейлиста")
        else:
            path = self._first_file(base)
            if not path:
                raise VideoError("Файл не найден после загрузки")

        duration = info.get("duration")
        if duration and duration > MAX_DURATION_SECONDS:
            raise VideoError("Видео длиннее часа — не скачаю, слишком тяжёлое")

        size = path.stat().st_size
        compressed = False
        if size > max_mb * 1024 * 1024:
            if not has_ffmpeg():
                raise VideoError(
                    f"Видео {_human_size(size)} — больше, чем Telegram примет ({max_mb} МБ), "
                    "а на сервере нет ffmpeg для сжатия"
                )
            path = self._compress(path, max_mb)
            compressed = True
            size = path.stat().st_size

        return VideoResult(
            path=path,
            title=info.get("title") or "Видео",
            duration=duration,
            width=info.get("width"),
            height=info.get("height"),
            ext=path.suffix.lower().lstrip("."),
            size_mb=size / (1024 * 1024),
            compressed=compressed,
        )

    # ───────────────────────── вспомогательное ─────────────────────────
    def _first_file(self, base: Path) -> Optional[Path]:
        files = [
            Path(c) for c in sorted(glob.glob(glob.escape(str(base)) + "*"))
            if not c.endswith((".part", ".ytdl", ".json", ".temp"))
        ]
        return files[0] if files else None

    def _reason(self, exc: Exception) -> str:
        """Человеческое объяснение ошибки yt-dlp."""
        text = str(exc)
        low = text.lower()
        if "private" in low or "not available" in low or "members-only" in low:
            return "видео приватное или недоступное"
        if "login" in low or "sign in" in low or "confirm your age" in low:
            return "нужна авторизация — сервис не отдаёт файл без входа"
        if "unsupported url" in low:
            return "сервис не поддерживается"
        if "video unavailable" in low:
            return "видео удалено или недоступно"
        if "429" in low or "too many requests" in low:
            return "сервис временно не отдаёт файлы (слишком много запросов)"
        if "403" in low or "forbidden" in low:
            return "сервис заблокировал запрос"
        if "timed out" in low or "timeout" in low:
            return "сервис не ответил вовремя"
        if "dns" in low or "name or service not known" in low:
            return "не удалось подключиться к сервису"
        return text[:200] or "неизвестная ошибка"

    def _compress(self, path: Path, max_mb: int) -> Path:
        """Сжимает видео до max_mb МБ через ffmpeg.

        Стратегия: сначала подбираем CRF (качество важнее скорости), если не влезает —
        уменьшаем разрешение, и только в самом конце режем длительность.
        """
        if not has_ffmpeg():
            raise VideoError(
                f"Видео больше {max_mb} МБ, а на сервере нет ffmpeg для сжатия"
            )
        target = max_mb * 1024 * 1024
        # Запас 3% — Telegram считает размер с накладными расходами.
        limit = int(target * 0.97)
        out = path.with_name(path.stem + "_c" + path.suffix)
        duration = self._duration(path) or 0

        # ── Шаг 1: качество (CRF) на исходном разрешении ──
        for crf in (28, 32, 36, 40, 44):
            ok = self._run_ffmpeg(path, out, crf, scale=None, duration=None, audio_bitrate="128k")
            if ok and out.exists() and 0 < out.stat().st_size <= limit:
                path.unlink(missing_ok=True)
                return out
            out.unlink(missing_ok=True)

        # ── Шаг 2: уменьшаем разрешение (длинное видео иначе не влезает) ──
        for width in (854, 640, 480):
            for crf in (30, 34, 38):
                ok = self._run_ffmpeg(path, out, crf, scale=width, duration=None, audio_bitrate="96k")
                if ok and out.exists() and 0 < out.stat().st_size <= limit:
                    path.unlink(missing_ok=True)
                    return out
                out.unlink(missing_ok=True)

        # ── Шаг 3: крайний случай — режем длительность, чтобы уложиться в лимит ──
        if duration > 10:
            # Оценка: во сколько раз надо ужать, чтобы влезть (берём лучший из шагов выше).
            for keep in (0.75, 0.5, 0.35, 0.25, 0.15):
                seconds = max(5, int(duration * keep))
                ok = self._run_ffmpeg(path, out, 34, scale=640, duration=seconds, audio_bitrate="64k")
                if ok and out.exists() and 0 < out.stat().st_size <= limit:
                    path.unlink(missing_ok=True)
                    return out
                out.unlink(missing_ok=True)

        raise VideoError(
            f"Не удалось сжать видео до {max_mb} МБ — исходник слишком тяжёлый"
        )

    def _run_ffmpeg(self, src: Path, out: Path, crf: int, scale: Optional[int],
                    duration: Optional[int], audio_bitrate: str) -> bool:
        """Один прогон ffmpeg. Возвращает True, если файл получился."""
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(src),
        ]
        if duration:
            cmd += ["-t", str(duration)]
        cmd += ["-c:v", self._video_encoder(), "-preset", "veryfast", "-crf", str(crf)]
        if scale:
            # -2 — чётная высота, чтобы не ломать чётность кадров.
            cmd += ["-vf", f"scale={scale}:-2"]
        cmd += [
            "-c:a", "aac", "-b:a", audio_bitrate,
            "-movflags", "+faststart",
            str(out),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, timeout=1800, check=False)
        except subprocess.TimeoutExpired:
            return False
        return res.returncode == 0 and out.exists() and out.stat().st_size > 0

    def _video_encoder(self) -> str:
        """libx264, если есть; иначе mpeg4 (он есть в любой сборке ffmpeg)."""
        global _ENCODER
        if _ENCODER is None:
            _ENCODER = "libx264"
            try:
                res = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"],
                                     capture_output=True, text=True, timeout=30)
                if "libx264" not in (res.stdout or ""):
                    _ENCODER = "mpeg4"
            except Exception:
                pass
        return _ENCODER

        raise VideoError(
            f"Не удалось сжать видео до {max_mb} МБ — исходник слишком тяжёлый"
        )

    def _duration(self, path: Path) -> Optional[int]:
        if not shutil.which("ffprobe"):
            return None
        try:
            res = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
                capture_output=True, text=True, timeout=30,
            )
            data = json.loads(res.stdout or "{}")
            return int(float(data.get("format", {}).get("duration") or 0)) or None
        except Exception:
            return None

    def cleanup(self, path: Optional[Path]) -> None:
        if not path:
            return
        try:
            Path(path).unlink(missing_ok=True)
        except Exception:
            pass
