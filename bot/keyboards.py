from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton as B
from .config import cfg


def channel_url() -> str:
    return f"https://t.me/{cfg.channel.lstrip('@')}" if cfg.channel else "https://t.me/orsofeystudio"


def gift_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[B(text="🎁 Забрать подарок", callback_data="gift")]])


def sub_check_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="📲 Подписаться на канал", url=channel_url())],
        [B(text="✅ Я подписался", callback_data="gift")],
    ])


def test_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[B(text="📲 Протестировать приложение", callback_data="test")]])


def app_kb():
    rows = [[B(text="⬇️ Скачать тестовую версию", url=cfg.app_url)]] if cfg.app_url else []
    rows.append([B(text="⭐ Полная версия по подписке", callback_data="sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pay_kb(invoice_link: str):
    rows = [[B(text=f"⭐ Оформить за {cfg.price_stars} звёзд / мес", url=invoice_link)]]
    if cfg.external_pay_url:
        rows.append([B(text="💳 Оплатить картой", url=cfg.external_pay_url)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text="🎁 Подарок", callback_data="gift")],
        [B(text="📲 Тестовая версия", callback_data="test")],
        [B(text="⭐ Подписка", callback_data="sub")],
        [B(text="📣 Канал Orsofey", url=channel_url())],
    ])
