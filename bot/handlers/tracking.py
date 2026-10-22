"""Служебные обновления: человек заблокировал/разблокировал бота; бота сделали админом канала."""
from aiogram import Router, Bot
from aiogram.enums import ChatMemberStatus as S
from aiogram.types import ChatMemberUpdated
from .. import db as dbm, notify, runtime

router = Router()


@router.my_chat_member()
async def my_member(ev: ChatMemberUpdated, bot: Bot, db):
    new, old = ev.new_chat_member.status, ev.old_chat_member.status
    if ev.chat.type == "private":
        if new == S.KICKED:
            await dbm.set_blocked(db, ev.from_user.id, True)
        elif new == S.MEMBER and old == S.KICKED:
            await dbm.set_blocked(db, ev.from_user.id, False)
        return
    if ev.chat.type == "channel" and new == S.ADMINISTRATOR and old != S.ADMINISTRATOR:
        # Бота добавили админом канала — проверяем подписку на нём (так работает и приватный канал)
        await dbm.set_setting(db, "channel_id", str(ev.chat.id))
        await dbm.set_setting(db, "channel_title", ev.chat.title or "")
        await runtime.refresh(db)
        await notify.admins(bot, f"✅ Бот стал админом канала «{ev.chat.title}» (id {ev.chat.id}).\n"
                                 f"Теперь подписка проверяется на этом канале. Кнопка «Подписаться» ведёт на: "
                                 f"{runtime.channel_url()}\nПоменять можно в CRM → Настройки.")
