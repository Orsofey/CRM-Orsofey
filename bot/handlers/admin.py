"""Команды автора: /stats — воронка по источникам, /broadcast — рассылка (ответом на сообщение)."""
import asyncio
from aiogram import Router, Bot
from aiogram.filters import Command
from aiogram.types import Message
from .. import db as dbm
from ..config import cfg

router = Router()


def is_admin(m: Message) -> bool:
    return m.from_user and m.from_user.id in cfg.admins


@router.message(Command("stats"))
async def stats(message: Message, db):
    if not is_admin(message):
        return
    s = await dbm.stats(db)
    lines = [f"👥 Всего: {s['users']} · 🎁 подарок: {s['gift']} · 📲 тест: {s['tested']} · ⭐ подписка сейчас: {s['paid_now']}",
             f"Оплат: {s['payments']} · звёзд: {s['stars']} · заблокировали бота: {s['blocked']}", "", "По источникам (пришли / подарок / тест / оплатили):"]
    for r in s["by_source"]:
        lines.append(f"• {r['source']}: {r['c']} / {r['g']} / {r['t']} / {r['p']}")
    await message.answer("\n".join(lines))


@router.message(Command("broadcast"))
async def broadcast(message: Message, bot: Bot, db):
    """Ответь командой /broadcast на сообщение — оно уйдёт всем (копией)."""
    if not is_admin(message):
        return
    src = message.reply_to_message
    if not src:
        await message.answer("Ответь командой /broadcast на сообщение, которое нужно разослать.")
        return
    cur = await db.execute("SELECT id FROM users WHERE blocked=0")
    ids = [r[0] for r in await cur.fetchall()]
    ok = fail = 0
    for uid in ids:
        try:
            await bot.copy_message(uid, src.chat.id, src.message_id)
            ok += 1
        except Exception:
            fail += 1
            await dbm.mark(db, uid, "blocked", 1)
        await asyncio.sleep(0.05)   # ~20 сообщений в секунду — в пределах лимитов Telegram
    await message.answer(f"Готово: доставлено {ok}, не доставлено {fail}.")
