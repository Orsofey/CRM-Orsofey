"""Сохраняем новые посты Telegram-каналов, в том числе закрытых, в календарь CRM."""
import logging
from aiogram import Router

from .. import social
from ..config import cfg

router = Router()
log = logging.getLogger(__name__)


@router.channel_post()
async def remember_channel_post(message, db):
    """Bot API не отдаёт старую историю закрытого канала, но присылает каждый новый пост админу."""
    try:
        chat = message.chat
        chat_id = str(chat.id)
        accounts = await social.accounts(db, "tg")
        account = next((a for a in accounts if str(a.get("ext") or "") == chat_id
                        or str((a.get("data") or {}).get("chat_id") or "") == chat_id), None)
        if not account:
            return
        username = (chat.username or "").lower()
        private_id = chat_id.removeprefix("-100")
        address = username or "c" + private_id
        message_id = int(message.message_id)
        url = f"https://t.me/{username}/{message_id}" if username else f"https://t.me/c/{private_id}/{message_id}"
        text = message.text or message.caption or ""
        kind = "Видео" if message.video else "Фото" if message.photo else "Пост"
        cover = ""
        if message.photo:
            cover = f"{cfg.public_url}/telegram/file/{message.photo[-1].file_id}"
        elif message.video and getattr(message.video, "thumb", None):
            cover = f"{cfg.public_url}/telegram/file/{message.video.thumb.file_id}"
        item = {
            "ext_id": f"tg:{address}/{message_id}", "vid": str(message_id), "platform": "Telegram", "kind": kind,
            "title": (text.split("\n")[0] or kind)[:120], "codes": social.codes_in(text), "text": text,
            "description": text, "url": url, "views": 0, "likes": 0, "comments": 0, "cover": cover,
            "published_at": int(message.date.timestamp()),
        }
        social.assign_codes([item], lambda it: f"tg_{address}_{message_id}", await social.keyword_map(db))
        await social.upsert_items(db, [item], "telegram", account["id"])
    except Exception as exc:
        log.warning("Не удалось сохранить пост Telegram в календарь: %s", exc)
