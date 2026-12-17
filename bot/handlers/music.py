"""Музыка в CRM-боте: поиск списком кнопок → нажал → пришёл mp3/m4a.

Как пользоваться:
- /music            — включить РЕЖИМ МУЗЫКИ: любой текст = поисковый запрос (как в музыкальных ботах)
- /music <запрос>   — разовый поиск без включения режима
- «скачай <запрос>» — тоже разовый поиск
- /musicoff         — выключить режим (текст снова уходит автору, как в воронке)
Режим сам выключается через 30 минут без запросов.

Почему режим, а не «всегда»: в воронке (funnel.py) любой текст — это кодовое слово
или сообщение автору, их нельзя перехватывать.
"""
import asyncio
import html
import logging
import re
import time
import uuid
from collections import OrderedDict
from urllib.parse import quote_plus

from aiogram import Router, F
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, FSInputFile,
)

from ..music_dl import MusicDownloader, fmt_duration, make_success_message

log = logging.getLogger("crm.music")
router = Router(name="music")

_DOWNLOADER = MusicDownloader()
_DL_SEMAPHORE = asyncio.Semaphore(2)   # не больше 2 скачиваний одновременно (контейнер маленький)

PAGE_SIZE = 8
MODE_TTL = 30 * 60
_MODE: dict[int, float] = {}                                   # user_id -> когда режим истекает
_SEARCHES: "OrderedDict[str, tuple[str, list]]" = OrderedDict()  # token -> (query, results)
_SEARCHES_MAX = 200

# «скачай …» — разовый поиск. Видео-ссылки уходят в /video, поэтому
# слова «видео/ролик/видос» из музыкального поиска исключены.
# Глаголы в любых формах: скачать, скачай, скачайте, загрузить, загрузи, загружай, загрузите
_PHRASE_RE = (r"(?i)^(?:скача(?:й|ть|йте)|загрузи(?:ть|те|яй|й|йте)?|загружай)\b"
              r"(?!\s*(?:видео|ролик|видос)\b)")


# ───────────────────────── режим ─────────────────────────
def _mode_on(user_id: int) -> bool:
    exp = _MODE.get(user_id)
    if exp and exp > time.time():
        return True
    _MODE.pop(user_id, None)
    return False


def _in_music_mode(message: Message) -> bool:
    return bool(message.from_user and message.text and not message.text.startswith("/")
                and _mode_on(message.from_user.id))


# ───────────────────────── клавиатура ─────────────────────────
def _btn_text(item: dict) -> str:
    label = f"{fmt_duration(item['duration'])} {item['artist']} - {item['title']}"
    return label if len(label) <= 60 else label[:59] + "…"


def _results_kb(token: str, results: list, page: int, query: str) -> InlineKeyboardMarkup:
    pages = max(1, (len(results) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(page, 0), pages - 1)
    rows = [
        [InlineKeyboardButton(text=_btn_text(it), callback_data=f"mdl:{it['id']}")]
        for it in results[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    ]
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="◀️", callback_data=f"mpg:{token}:{page - 1}"))
        nav.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="mnoop"))
        if page < pages - 1:
            nav.append(InlineKeyboardButton(text="▶️", callback_data=f"mpg:{token}:{page + 1}"))
        rows.append(nav)
    rows.append([InlineKeyboardButton(
        text="🎧 Искать в Яндекс Музыке",
        url="https://music.yandex.ru/search?text=" + quote_plus(query),
    )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _remember(query: str, results: list) -> str:
    token = uuid.uuid4().hex[:8]
    _SEARCHES[token] = (query, results)
    while len(_SEARCHES) > _SEARCHES_MAX:
        _SEARCHES.popitem(last=False)
    return token


# ───────────────────────── поиск ─────────────────────────
async def _search(message: Message, query: str) -> None:
    query = query.strip()
    if not query:
        return
    wait = await message.answer(f"🔎 Ищу «<b>{html.escape(query[:100])}</b>»…", parse_mode="HTML")
    try:
        results = await asyncio.to_thread(_DOWNLOADER.search_many, query, 20)
    except Exception:
        log.exception("music search failed")
        await wait.edit_text("⚠️ Поиск не удался. Попробуйте позже.")
        return
    if not results:
        await wait.edit_text(f"❌ Ничего не нашёл по запросу «{html.escape(query[:100])}». "
                             "Попробуйте точнее: исполнитель + название.", parse_mode="HTML")
        return
    token = _remember(query, results)
    await wait.edit_text(
        f"Аудиозаписи по запросу «<b>{html.escape(query[:100])}</b>»",
        parse_mode="HTML",
        reply_markup=_results_kb(token, results, 0, query),
    )


@router.message(Command("music"))
async def cmd_music(message: Message, command: CommandObject) -> None:
    query = (command.args or "").strip()
    if query:
        await _search(message, query)
        return
    _MODE[message.from_user.id] = time.time() + MODE_TTL
    await message.answer(
        "🎵 <b>Режим музыки включён.</b>\nПришлите название песни или исполнителя — "
        "я покажу список, нажмите на трек, и я пришлю файл.\n\n"
        "Выйти из режима: /musicoff",
        parse_mode="HTML",
    )


@router.message(Command("musicoff"))
async def cmd_music_off(message: Message) -> None:
    _MODE.pop(message.from_user.id, None)
    await message.answer("Режим музыки выключен. Включить снова: /music")


@router.message(F.text.regexp(_PHRASE_RE))
async def on_download_phrase(message: Message) -> None:
    query = re.sub(_PHRASE_RE + r"\s*", "", message.text or "").strip()
    if not query:
        await message.answer("🎵 Что скачать? Пример: <i>Mr.Kitty After Dark</i>", parse_mode="HTML")
        return
    await _search(message, query)


@router.message(_in_music_mode)
async def on_music_mode_text(message: Message) -> None:
    _MODE[message.from_user.id] = time.time() + MODE_TTL   # продлеваем режим
    await _search(message, message.text or "")


# ───────────────────────── кнопки ─────────────────────────
@router.callback_query(F.data == "mnoop")
async def on_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("mpg:"))
async def on_page(callback: CallbackQuery) -> None:
    try:
        _, token, page = (callback.data or "").split(":")
        query, results = _SEARCHES[token]
    except (ValueError, KeyError):
        await callback.answer("Результаты устарели — повторите поиск", show_alert=True)
        return
    try:
        await callback.message.edit_reply_markup(reply_markup=_results_kb(token, results, int(page), query))
    except Exception:
        pass  # «message is not modified» и т.п.
    await callback.answer()


@router.callback_query(F.data.startswith("mdl:"))
async def on_pick(callback: CallbackQuery) -> None:
    video_id = (callback.data or "").removeprefix("mdl:")
    if not re.fullmatch(r"[\w-]{6,20}", video_id):
        await callback.answer("Неверный трек", show_alert=True)
        return
    await callback.answer("⏳ Скачиваю…")
    msg = callback.message
    status = await msg.answer("⏳ Скачиваю трек, подождите…")
    path = None
    try:
        async with _DL_SEMAPHORE:
            path, title, artist, duration = await asyncio.to_thread(_DOWNLOADER.download_id, video_id)
        if not path or not path.exists():
            await status.edit_text("❌ Не удалось скачать трек (возможно, он слишком большой или недоступен).")
            return
        # ВАЖНО: aiogram 3 принимает только InputFile | str. Открытый файл / Path / None дают
        # ValidationError: 2 validation errors for SendAudio.
        await msg.answer_audio(
            audio=FSInputFile(path, filename=path.name),
            title=title or None,
            performer=artist or None,
            duration=int(duration) if duration else None,
            caption=make_success_message(html.escape(title), html.escape(artist)),
            parse_mode="HTML",
        )
        try:
            await status.delete()
        except Exception:
            pass
    except Exception:
        log.exception("music pick failed: %s", video_id)
        try:
            await status.edit_text("⚠️ Ошибка загрузки. Попробуйте другой трек.")
        except Exception:
            pass
    finally:
        if path:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                log.warning("не удалось удалить %s", path)
