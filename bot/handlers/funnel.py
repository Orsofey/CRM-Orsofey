"""Воронка: /start → подписка на канал → подарок (лид-магнит) → тест приложения."""
import logging, os
from aiogram import Router, F, Bot
from aiogram.enums import ChatMemberStatus
from aiogram.filters import CommandStart, CommandObject, Command
from aiogram.types import Message, CallbackQuery, FSInputFile
from .. import texts, keyboards as kb, db as dbm
from ..config import cfg

router = Router()
log = logging.getLogger(__name__)
_admin_warned = False


async def _warn_admins(bot: Bot, text: str):
    global _admin_warned
    if _admin_warned:
        return
    _admin_warned = True
    for admin in cfg.admins:
        try:
            await bot.send_message(admin, text)
        except Exception:
            pass


async def is_subscribed(bot: Bot, user_id: int) -> bool | None:
    """True — подписан, False — нет, None — проверить не удалось (бот не админ канала / канал указан неверно)."""
    if not cfg.channel:
        return True
    try:
        m = await bot.get_chat_member(cfg.channel, user_id)
    except Exception as e:
        log.error("Проверка подписки не удалась: %s", e)
        await _warn_admins(bot, f"⚠️ Не могу проверить подписку на {cfg.channel}: {e}\n"
                                "Добавь бота администратором канала — пока подарок никто не получит.")
        return None
    if m.status in (ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR):
        return True
    return m.status == ChatMemberStatus.RESTRICTED and bool(getattr(m, "is_member", False))


async def send_lead_magnet(bot: Bot, chat_id: int):
    if cfg.lead_file and os.path.isfile(cfg.lead_file):
        try:
            await bot.send_document(chat_id, FSInputFile(cfg.lead_file), caption=texts.GIFT)
            return
        except Exception as e:
            log.error("Не отправился файл лид-магнита %s: %s", cfg.lead_file, e)
    elif cfg.lead_file:
        log.error("Файл лид-магнита не найден: %s", cfg.lead_file)
    await bot.send_message(chat_id, texts.GIFT + (f"\n\n{cfg.lead_url}" if cfg.lead_url else ""))


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, db):
    await dbm.upsert_user(db, message.from_user, command.args)   # метка источника: ?start=yt01
    if cfg.welcome_image and os.path.isfile(cfg.welcome_image):
        try:
            await message.answer_photo(FSInputFile(cfg.welcome_image), caption=texts.WELCOME, reply_markup=kb.gift_kb())
            return
        except Exception as e:
            log.error("Не отправилась картинка приветствия %s: %s", cfg.welcome_image, e)
    await message.answer(texts.WELCOME, reply_markup=kb.gift_kb())


@router.message(Command("menu"))
async def menu(message: Message):
    await message.answer(texts.MENU, reply_markup=kb.menu_kb())


@router.message(Command("help"))
async def help_(message: Message):
    await message.answer(texts.HELP)


async def deliver_gift(bot: Bot, chat_id: int, user, db):
    await send_lead_magnet(bot, chat_id)
    await dbm.mark(db, user.id, "gift_at")
    await bot.send_message(chat_id, texts.OFFER_TEST, reply_markup=kb.test_kb())


async def give_gift(bot: Bot, chat_id: int, user, db):
    """Шаг 1: всегда сначала просим подписаться. Файл — только после «Я подписался» и проверки."""
    await dbm.upsert_user(db, user, None)
    await bot.send_message(chat_id, texts.NEED_SUB, reply_markup=kb.sub_check_kb())


@router.callback_query(F.data == "gift")
async def gift_cb(call: CallbackQuery, bot: Bot, db):
    await give_gift(bot, call.message.chat.id, call.from_user, db)
    await call.answer()


@router.callback_query(F.data == "check_sub")
async def check_sub_cb(call: CallbackQuery, bot: Bot, db):
    """Шаг 2, кнопка «Я подписался»: подписан — файл, нет — всплывающее окно без нового сообщения."""
    await dbm.upsert_user(db, call.from_user, None)
    sub = await is_subscribed(bot, call.from_user.id)
    if sub is None:
        await call.answer(texts.SUB_CHECK_FAILED, show_alert=True)
        return
    if not sub:
        await call.answer(texts.NOT_SUBSCRIBED, show_alert=True)
        return
    await call.answer("✅ Подписка есть!")
    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await deliver_gift(bot, call.message.chat.id, call.from_user, db)


@router.message(F.text.lower().contains("orsofey") | F.text.lower().contains("орсофей"))
async def keyword(message: Message, bot: Bot, db):
    """Кодовое слово из роликов — сразу подарок."""
    await give_gift(bot, message.chat.id, message.from_user, db)


@router.callback_query(F.data == "test")
async def test_cb(call: CallbackQuery, db):
    await dbm.upsert_user(db, call.from_user, None)
    await dbm.mark(db, call.from_user.id, "tested_at")
    await call.message.answer(texts.TEST_SENT, reply_markup=kb.app_kb())
    await call.answer()


@router.message(F.text & ~F.text.startswith("/"))
async def feedback(message: Message, bot: Bot, db):
    """Любой текст — отзыв: сохраняем и пересылаем админам."""
    await dbm.add_feedback(db, message.from_user.id, message.text)
    for admin in cfg.admins:
        try:
            await bot.send_message(admin, f"💬 Отзыв от @{message.from_user.username or message.from_user.id}:\n{message.text}")
        except Exception:
            pass
    await message.answer(texts.FEEDBACK_THANKS)
