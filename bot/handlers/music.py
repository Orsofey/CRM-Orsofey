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
import logging
from pathlib import Path

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from ..config import cfg

log = logging.getLogger("crm.music")
router = Router(name="music")


def _downloader():
    # Ленивый импорт: yt-dlp может отсутствовать в venv на сервере — бот всё равно стартует,
    # а /music ответит понятной ошибкой вместо падения всего процесса.
    from .music_dl import MusicDownloader, make_progress_message, make_success_message, make_not_found_message, make_error_message
    return MusicDownloader(), make_progress_message, make_success_message, make_not_found_message, make_error_message


def _keyboard(query: str) -> InlineKeyboardMarkup:
    btn_try = InlineKeyboardButton("🔄 Попробовать ещё", callback_data=f"music_retry:{query[:64]}")
    btn_open = InlineKeyboardButton(
        "🎧 Открыть в Яндекс Музыке",
        url=f"https://music.yandex.ru/search?text={query.replace(' ', '+')}",
    )
    return InlineKeyboardMarkup(inline_keyboard=[[btn_try, btn_open]])


@router.message(Command("music"))
async def cmd_music(message: Message, command: Command) -> None:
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
        make_progress_message(query),
        parse_mode="HTML",
        reply_markup=_keyboard(query),
    )
    try:
        path, title, artist = _DOWNLOADER.download(query)
    except Exception as exc:
        log.exception("music download failed")
        await wait_msg.edit_text(make_error_message(), parse_mode="HTML")
        return

    if not path or not path.exists():
        await wait_msg.edit_text(make_not_found_message(query), parse_mode="HTML")
        return

    caption = make_success_message(title, artist)
    try:
        with open(path, "rb") as f:
            await message.answer_audio(
                audio=f,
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
    except Exception as exc:
        log.exception("telegram send failed")
        await wait_msg.edit_text(make_error_message(), parse_mode="HTML")


@router.callback_query(F.data.startswith("music_retry:"))
async def on_retry(callback: CallbackQuery) -> None:
    query = (callback.data or "").removeprefix("music_retry:")
    if not query:
        await callback.answer("Нет запроса для повтора")
        return
    await callback.answer("Повторяю…")
    # переиспользуем _process с тем же chat_id
    class FakeMsg:
        def __init__(self, message):
            self._m = message
        async def answer(self, *a, **k):
            return await self._m.answer(*a, **k)
        async def answer_audio(self, *a, **k):
            return await self._m.answer_audio(*a, **k)

    fake = FakeMsg(callback.message)
    await _process(fake, query)
