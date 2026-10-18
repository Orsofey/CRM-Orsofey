"""Команды автора: /panel — вход в CRM, /stats — воронка, /report — сводка сейчас, /broadcast — рассылка.
Ответ (reply) на уведомление бота о сообщении человека — уходит этому человеку."""
import asyncio, re
from aiogram import Router, Bot, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton as B
from .. import db as dbm, crm
from ..config import cfg
from ..web import issue_login_code, login_link

router = Router()
ID_RE = re.compile(r"id:(\d{3,})\s*$")


def is_admin(m: Message) -> bool:
    return bool(m.from_user and m.from_user.id in cfg.admins)


@router.message(Command("panel"))
async def panel(message: Message):
    if not is_admin(message):
        return
    code = issue_login_code()
    text = (f"🔐 Код входа в CRM: {code}\n(действует 10 минут, одноразовый)\n\n"
            "На телефоне: открой панель → «Поделиться» / меню браузера → «На экран Домой» — "
            "и CRM будет как приложение.")
    if cfg.public_url:
        await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [B(text="📊 Открыть CRM (вход без кода)", url=login_link())]]))
    else:
        await message.answer(text + "\n\n⚠️ Не задан PUBLIC_URL — укажи адрес проекта Amvera в переменных.")


@router.message(Command("stats"))
async def stats(message: Message, db):
    if not is_admin(message):
        return
    s = await dbm.stats(db)
    lines = [f"👥 Всего: {s['users']} · ✅ подписались: {s['subscribed']} · 🎁 подарок: {s['gift']}",
             f"📲 тест: {s['tested']} · ⬇️ скачать: {s['download']} · 💰 оплатили: {s['paid']} (подписка сейчас: {s['paid_now']})",
             f"Звёзд: {s['stars']} · ₽ по сделкам: {int(s['rub'])} · ушли: {s['blocked']}", "",
             "По платформам (пришли / подарок / тест / оплатили):"]
    for r in s["by_platform"]:
        lines.append(f"• {r['platform']}: {r['c']} / {r['g']} / {r['t']} / {r['p']}")
    if cfg.public_url:
        lines += ["", f"Подробно — в CRM: {cfg.public_url}"]
    await message.answer("\n".join(lines))


@router.message(Command("report"))
async def report(message: Message, db):
    if not is_admin(message):
        return
    await message.answer(await crm.daily_report(db), disable_web_page_preview=True)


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
            await dbm.set_blocked(db, uid, True)
        await asyncio.sleep(0.05)   # ~20 сообщений в секунду — в пределах лимитов Telegram
    await message.answer(f"Готово: доставлено {ok}, не доставлено {fail}.")


def _reply_target(message: Message) -> int | None:
    r = message.reply_to_message
    if not (r and is_admin(message) and r.from_user and r.from_user.is_bot):
        return None
    m = ID_RE.search(r.text or r.caption or "")
    return int(m.group(1)) if m else None


@router.message(F.reply_to_message, lambda m: _reply_target(m) is not None)
async def reply_relay(message: Message, bot: Bot, db):
    """Автор отвечает на уведомление — бот пересылает ответ человеку и пишет переписку в CRM."""
    uid = _reply_target(message)
    try:
        await bot.copy_message(uid, message.chat.id, message.message_id)
    except Exception as e:
        await message.reply(f"Не доставлено: {e}")
        await dbm.set_blocked(db, uid, True)
        return
    await dbm.log_event(db, uid, "admin_msg", {"text": (message.text or message.caption or "[вложение]")[:2000]})
    u = await dbm.get_user(db, uid)
    if u and u["lead_status"] in (None, "request"):
        await dbm.set_lead(db, uid, "dialog", by="reply")
    await message.reply("✅ Отправлено")
