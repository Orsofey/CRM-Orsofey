"""Видео в CRM-боте: /video → присылаешь ссылку → бот скачивает и шлёт файлом в чат.

Как пользоваться:
- /video           — включить РЕЖИМ ВИДЕО: присылаешь ссылку (YouTube, TikTok, VK Видео, Reels, Telegram-канал)
- /video <ссылка>  — разовое скачивание без включения режима
- /videooff        — выключить режим (текст снова уходит автору, как в воронке)
- «скачай видео <ссылка>» — тоже разовое скачивание
Режим сам выключается через 30 минут без ссылок.

Почему режим, а не «всегда»: в воронке (funnel.py) любой текст — это кодовое слово
или сообщение автору, их нельзя перехватывать.

Ограничения Telegram: бот не примет видео больше 50 МБ — такие сжимаем через ffmpeg.
"""
import asyncio
import html
import logging
import re
import time
from pathlib import Path

from aiogram import Router, F
from aiogram.filters import Command, CommandObject
from aiogram.types import FSInputFile, Message

from ..video_dl import (
    TELEGRAM_VIDEO_LIMIT_MB,
    VideoDownloader,
    VideoError,
    extract_url,
    has_ffmpeg,
)
from . import send

log = logging.getLogger("crm.video")
router = Router(name="video")

_DOWNLOADER = VideoDownloader()
# Не больше 2 скачиваний одновременно (контейнер небольшой, CPU делим).
_DL_SEMAPHORE = asyncio.Semaphore(2)

MODE_TTL = 30 * 60
_MODE: dict[int, float] = {}  # user_id -> когда режим истекает

# «скачай видео <ссылка>» — явно про видео. Голое «скачай <что-то>» остаётся за музыкой:
# музыкальный поиск включается раньше, поэтому перехватываем только явное «видео/ролик/видос».
_VIDEO_WORD = r"(?:видео|ролик|видос|video)"
# Глаголы в любых формах: скачать, скачай, скачайте, загрузить, загрузи, загружай, загрузите
_DOWNLOAD_VERB = r"(?:скача(?:й|ть|йте)|загрузи(?:ть|те|яй|й|йте)?|загружай)"
_PHRASE_RE = rf"(?i)^(?:{_DOWNLOAD_VERB})\s+{_VIDEO_WORD}\b\s*"

# Телеграм не любит длинные подписи к видео.
_CAPTION_LIMIT = 1024


# ───────────────────────── режим ─────────────────────────
def _mode_on(user_id: int) -> bool:
    exp = _MODE.get(user_id)
    if exp and exp > time.time():
        return True
    _MODE.pop(user_id, None)
    return False


def _in_video_mode(message: Message) -> bool:
    return bool(message.from_user and message.text and not message.text.startswith("/")
                and _mode_on(message.from_user.id))


def _cap(text: str) -> str:
    return text[:_CAPTION_LIMIT - 1] + "…" if len(text) > _CAPTION_LIMIT else text


def _caption(title: str, size_mb: float, duration: int | None = None,
             compressed: bool = False, source: str = "") -> str:
    lines = [f"🎬 <b>{html.escape(title)}</b>"]
    meta = []
    if duration:
        m, sec = divmod(int(duration), 60)
        h, m = divmod(m, 60)
        meta.append(f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}")
    meta.append(f"{size_mb:.1f} МБ")
    if compressed:
        meta.append("сжато")
    if source:
        meta.append(source)
    lines.append(" · ".join(meta))
    return _cap("\n".join(lines))


# ───────────────────────── скачивание ─────────────────────────
async def _download_and_send(message: Message, url: str) -> None:
    status = await send.answer(message, "⏳ Скачиваю видео…")
    path: Path | None = None
    try:
        async with _DL_SEMAPHORE:
            result = await asyncio.to_thread(_DOWNLOADER.download, url, TELEGRAM_VIDEO_LIMIT_MB)
        path = result.path
        source = _source_label(url)
        caption = _caption(result.title, result.size_mb, result.duration, result.compressed, source)
        # ВАЖНО: aiogram 3 принимает только InputFile | str. Path или None дают ValidationError.
        await send.answer_video(
            message,
            video=FSInputFile(result.path, filename=result.path.name),
            caption=caption,
            parse_mode="HTML",
            supports_streaming=True,
        )
        try:
            await send.delete(status)
        except Exception:
            pass
    except VideoError as exc:
        log.info("video failed for %s: %s", url, exc)
        try:
            await status.edit_text(f"❌ {html.escape(str(exc))}")
        except Exception:
            pass
    except Exception:
        log.exception("video download crashed: %s", url)
        try:
            await status.edit_text("⚠️ Что-то пошло не так при скачивании. Попробуй другую ссылку.")
        except Exception:
            pass
    finally:
        if path:
            _DOWNLOADER.cleanup(path)


def _source_label(url: str) -> str:
    """Человеческое имя сервиса по ссылке."""
    from ..video_dl import _host  # локальный хелпер, чтобы не дублировать разбор
    host = _host(url)
    table = {
        "youtube.com": "YouTube", "youtu.be": "YouTube", "m.youtube.com": "YouTube",
        "tiktok.com": "TikTok", "vm.tiktok.com": "TikTok",
        "vk.com": "VK Видео", "vkvideo.ru": "VK Видео",
        "instagram.com": "Instagram", "instagr.am": "Instagram",
        "t.me": "Telegram", "telegram.me": "Telegram",
        "rutube.ru": "Rutube", "dailymotion.com": "Dailymotion",
        "vimeo.com": "Vimeo", "twitch.tv": "Twitch",
    }
    for key, label in table.items():
        if host == key or host.endswith("." + key):
            return label
    return host.replace("www.", "") if host else ""


# ───────────────────────── команды ─────────────────────────
@router.message(Command("video"))
async def cmd_video(message: Message, command: CommandObject) -> None:
    raw = (command.args or "").strip()
    if raw:
        url = extract_url(raw)
        if not url:
            await message.answer("🎬 Нужна ссылка на видео. Пример: <i>https://youtu.be/…</i>", parse_mode="HTML")
            return
        await _download_and_send(message, url)
        return

    _MODE[message.from_user.id] = time.time() + MODE_TTL
    hint = "" if has_ffmpeg() else ("\n\n⚠️ На сервере нет ffmpeg — ролики тяжелее 50 МБ "
                                   "не сожму, и я честно скажу об этом.")
    await message.answer(
        "🎬 <b>Режим видео включён.</b>\n"
        "Пришлите ссылку — YouTube, TikTok, VK Видео, Reels, Telegram-канал — "
        "я скачаю и пришлю файлом прямо в чат.\n\n"
        "Выйти из режима: /videooff" + hint,
        parse_mode="HTML",
    )


@router.message(Command("videooff"))
async def cmd_video_off(message: Message) -> None:
    _MODE.pop(message.from_user.id, None)
    await message.answer("Режим видео выключен. Включить снова: /video")


# ───────────────────────── текст ─────────────────────────
@router.message(F.text.regexp(_PHRASE_RE))
async def on_download_phrase(message: Message) -> None:
    raw = re.sub(_PHRASE_RE + r"\s*", "", message.text or "").strip()
    url = extract_url(raw)
    if not url:
        await message.answer(
            "🎬 Нужна ссылка на видео. Пример: <i>скачай видео https://youtu.be/…</i>",
            parse_mode="HTML",
        )
        return
    await _download_and_send(message, url)


@router.message(_in_video_mode)
async def on_video_mode_text(message: Message) -> None:
    _MODE[message.from_user.id] = time.time() + MODE_TTL  # продлеваем режим
    text = (message.text or "").strip()
    url = extract_url(text)
    if not url:
        await message.answer(
            "🎬 Жду ссылку на видео.\n"
            "Поддерживаются: YouTube, TikTok, VK Видео, Instagram Reels, Telegram-каналы, "
            "прямые ссылки на файлы.\n\n"
            "Выйти из режима: /videooff",
            parse_mode="HTML",
        )
        return
    await _download_and_send(message, url)
