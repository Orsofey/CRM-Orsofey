"""Команды автора для бесплатных игр. Получение выполняет локальный помощник на ПК."""
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from .. import free_games
from ..config import cfg

router = Router()


def _admin(user_id: int) -> bool:
    return user_id in cfg.admins


@router.message(Command("games"))
async def games_list(message: Message, db):
    if not message.from_user or not _admin(message.from_user.id):
        return
    text, markup, _ = await free_games.digest(db)
    await message.answer(text, reply_markup=markup, disable_web_page_preview=True)


@router.callback_query(F.data.in_({"games:claim", "games:refresh"}))
async def games_action(call: CallbackQuery, bot: Bot, db):
    if not _admin(call.from_user.id):
        await call.answer("Только для автора", show_alert=True)
        return
    action = "claim" if call.data == "games:claim" else "refresh"
    _, created = await free_games.enqueue(db, action)
    online = await free_games.agent_online(db)
    if not created:
        await call.answer("Команда уже ждёт выполнения на ПК")
        return
    if online:
        await call.answer("Команда отправлена на ПК. Результат придёт сюда")
    else:
        await call.answer("ПК сейчас не на связи. Команда сохранена и выполнится после запуска помощника", show_alert=True)
