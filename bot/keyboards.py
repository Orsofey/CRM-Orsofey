from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton as B
from .config import cfg


def channel_url() -> str:
    if cfg.channel_url:                      # приватный канал: пригласительная ссылка
        return cfg.channel_url
    if cfg.channel.startswith("@"):
        return f"https://t.me/{cfg.channel[1:]}"
    return "https://t.me/orsofeystudio"


def gift_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[B(text="🎁 Забрать подарок", callback_data="gift")]])


def sub_check_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="📲 Подписаться на канал", url=channel_url())],
        [B(text="✅ Я подписался", callback_data="check_sub")],
    ])


def test_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[B(text="📲 Протестировать приложение", callback_data="test")]])


def app_kb():
    rows = [[B(text="⬇️ Скачать тестовую версию", url=cfg.app_url)]] if cfg.app_url else []
    rows.append([B(text="📣 Канал Orsofey", url=channel_url())])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🎁 Подарок", callback_data="gift")],
        [B(text="📲 Тестовая версия", callback_data="test")],
        [B(text="📣 Канал Orsofey", url=channel_url())],
    ])
