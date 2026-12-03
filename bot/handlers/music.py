"""Хендлер «скачай музыку» для CRM-бота (aiogram).

Подключается в main.py: dp.include_router(music.router)
Команды/текст:
- /music <запрос> — начать скачивание
- любой текст вида «скачай …», «загрузи …», «скачать …» — тоже сюда

Поведение:
1) Красивое «пожалуйста, подождите» (HTML) с клавиатурой «🔄 Попробовать ещё» и «🎧 Открыть в Яндекс Музыке».
2) Локальное скачивание через music_dl (без рекламы).
3) Отправка audio с подписью «🎧 <название> / 🎤 <исполнитель>».
"""
import asyncio
import html
import logging
import re
from urllib.parse import quote_plus

from aiogram import Router, F
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, FSInputFile,
)

from ..music_dl import (
    MusicDownloader, make_progress_message, make_success_message,
    make_not_found_message, make_error_message,
)

log = logging.getLogger("crm.music")
router = Router(name="music")

_DOWNLOADER = MusicDownloader()


def _cut_bytes(text: str, limit: int) -> str:
    """Обрезает строку так, чтобы в UTF-8 она занимала не больше limit байт."""
    return text.encode("utf-8")[:limit].decode("utf-8", errors="ignore")


def _keyboard(query: str) -> InlineKeyboardMarkup:
    # callback_data в Telegram ≤ 64 БАЙТ (кириллица = 2 байта на символ)
    prefix = "music_retry:"
    data = prefix + _cut_bytes(query, 64 - len(prefix.encode("utf-8")))
    btn_try = InlineKeyboardButton(text="🔄 Попробовать ещё", callback_data=data)
    btn_open = InlineKeyboardButton(
        text="🎧 Открыть в Яндекс Музыке",
        url="https://music.yandex.ru/search?text=" + quote_plus(query),
    )
    return InlineKeyboardMarkup(inline_keyboard=[[btn_try, btn_open]])


@router.message(Command("music"))
async def cmd_music(message: Message, command: CommandObject) -> None:
    query = (command.args or "").strip()
    if not query:
        await message.answer("🎵 Пришлите название песни или ссылку. Пример: <i>Believer Imagine Dragons</i>", parse_mode="HTML")
        return
    await _process(message, query)


@router.message(F.text.regexp(r"(?i)^(?:скача[йть]|скачать|загру[зж]и[йть]|загрузить)\b"))
async def on_download_phrase(message: Message) -> None:
    query = re.sub(r"(?i)^(?:скача[йть]|скачать|загру[зж]и[йть]|загрузить)\s*", "", message.text or "").strip()
    if not query:
        await message.answer("🎵 Что скачать? Пример: <i>Believer Imagine Dragons</i>", parse_mode="HTML")
        return
    await _process(message, query)


async def _process(message: Message, query: str) -> None:
    wait_msg = await message.answer(
        make_progress_message(html.escape(query)),
        parse_mode="HTML",
        reply_markup=_keyboard(query),
    )
    try:
        # yt-dlp синхронный и долгий — выносим в поток, чтобы не вешать бота
        path, title, artist = await asyncio.to_thread(_DOWNLOADER.download, query)
    except Exception:
        log.exception("music download failed")
        await wait_msg.edit_text(make_error_message(), parse_mode="HTML")
        return

    if not path or not path.exists():
        await wait_msg.edit_text(make_not_found_message(html.escape(query)), parse_mode="HTML")
        return

    caption = make_success_message(html.escape(title), html.escape(artist))
    try:
        # ВАЖНО: aiogram 3 принимает только InputFile | str (file_id/URL).
        # Открытый файл (open(...)), Path, None или bytes дают
        # ValidationError: 2 validation errors for SendAudio.
        await message.answer_audio(
            audio=FSInputFile(path, filename=path.name),
            title=title,
            performer=artist,
            caption=caption,
            parse_mode="HTML",
            reply_markup=_keyboard(query),
        )
        try:
            await wait_msg.delete()
        except Exception:
            pass
    except Exception:
        log.exception("telegram send failed")
        await wait_msg.edit_text(make_error_message(), parse_mode="HTML")
    finally:
        # не копим файлы на диске контейнера
        try:
            path.unlink(missing_ok=True)
        except Exception:
            log.warning("не удалось удалить %s", path)


@router.callback_query(F.data.startswith("music_retry:"))
async def on_retry(callback: CallbackQuery) -> None:
    query = (callback.data or "").removeprefix("music_retry:")
    if not query:
        await callback.answer("Нет запроса для повтора")
        return
    await callback.answer("Повторяю…")
    # переиспользуем _process, но с тем же chat_id
    class FakeMsg:
        def __init__(self, message):
            self._m = message
        async def answer(self, *a, **k):
            return await self._m.answer(*a, **k)
        async def answer_audio(self, *a, **k):
            return await self._m.answer_audio(*a, **k)

    fake = FakeMsg(callback.message)
    await _process(fake, query)
