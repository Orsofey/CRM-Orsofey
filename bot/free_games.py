"""Бесплатные игры: снимок от локального Chrome-помощника, дайджест и команды из Telegram.

На сервер попадают только публичные данные раздач и технический статус. Cookies, пароли и
содержимое вкладок остаются на компьютере автора.
"""
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import time
from urllib.parse import urlparse

from aiogram import Bot
from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup

from . import crm, db as dbm, notify, runtime
from .config import cfg

SNAPSHOT_KEY = "free_games_snapshot"
AGENT_KEY = "free_games_agent"
PENDING_KEY = "free_games_pending"
NOTIFIED_KEY = "free_games_notified"
LAST_DAILY_KEY = "free_games_last_daily"
MAX_AGE_SECONDS = 6 * 3600
DAILY_MAX_AGE_SECONDS = 3600


def agent_token() -> str:
    configured = os.getenv("GAMES_AGENT_TOKEN", "").strip()
    if configured:
        return configured
    return hmac.new(runtime.secret(), b"free-games-agent-v1", hashlib.sha256).hexdigest()


def authorized(header: str) -> bool:
    expected = agent_token()
    return bool(expected and header.startswith("Bearer ") and hmac.compare_digest(header[7:], expected))


def game_id(game: dict) -> str:
    return hashlib.sha256(f"{game['platform']}|{game['link']}".encode()).hexdigest()[:16]


def clean_games(items) -> list[dict]:
    """Ограничиваем снимок публичными полями, даже если помощник прислал лишнее."""
    result = []
    for raw in (items if isinstance(items, list) else [])[:200]:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()[:200]
        link = str(raw.get("link") or "").strip()[:1000]
        platform = str(raw.get("platform") or "Store").strip()[:60]
        if not title or not link or urlparse(link).scheme != "https" or not urlparse(link).netloc:
            continue
        if platform.casefold() == "prime gaming":
            continue  # Бесплатная редакция: предложения платной подписки Amazon не показываем.
        game = {
            "id": "", "title": title, "link": link, "platform": platform,
            "claimed": raw.get("claimed") is True, "future": raw.get("future") is True,
            "unavailable": raw.get("unavailable") is True,
            "store": str(raw.get("store") or "")[:60],
        }
        for field in ("startDate", "endDate"):
            value = str(raw.get(field) or "").strip()
            if value:
                try:
                    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
                    if parsed.timestamp() > 0:
                        game[field] = parsed.isoformat()
                except (ValueError, OSError):
                    pass
        game["id"] = game_id(game)
        result.append(game)
    return result


async def _read_json(db, key: str, default):
    try:
        return json.loads(await dbm.get_setting(db, key, ""))
    except (ValueError, TypeError):
        return default


async def pending_command(db) -> dict | None:
    command = await _read_json(db, PENDING_KEY, None)
    return command if isinstance(command, dict) and command.get("id") and command.get("action") else None


async def sync_agent(db, body: dict) -> dict:
    now = int(time.time())
    snapshot = {"updatedAt": now, "games": clean_games((body or {}).get("games"))}
    await dbm.set_setting(db, SNAPSHOT_KEY, json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")))
    agent = {
        "lastSeen": now,
        "version": str((body or {}).get("version") or "")[:30],
        "chrome": str((body or {}).get("chrome") or "")[:80],
        "signedOut": [str(x)[:60] for x in (body or {}).get("signedOut", [])[:10]] if isinstance((body or {}).get("signedOut"), list) else [],
    }
    await dbm.set_setting(db, AGENT_KEY, json.dumps(agent, ensure_ascii=False, separators=(",", ":")))
    return {"ok": True, "serverTime": now, "command": await pending_command(db)}


async def snapshot(db) -> dict:
    value = await _read_json(db, SNAPSHOT_KEY, {})
    return value if isinstance(value, dict) else {}


async def current_games(db) -> list[dict]:
    now = time.time()
    games = []
    for game in (await snapshot(db)).get("games", []):
        if game.get("claimed") or game.get("future") or game.get("unavailable"):
            continue
        end = game.get("endDate")
        if end:
            try:
                if dt.datetime.fromisoformat(end.replace("Z", "+00:00")).timestamp() <= now:
                    continue
            except (ValueError, OSError):
                pass
        games.append(game)
    return games


def _deadline(game: dict) -> str:
    value = game.get("endDate")
    if not value:
        return "без указанного срока"
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        local = parsed.astimezone(crm.tz())
        return f"до {local:%d.%m %H:%M} МСК"
    except (ValueError, OSError):
        return "срок уточняется"


def keyboard(games: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    if games:
        rows.append([B(text=f"🎁 Забрать всё ({len(games)})", callback_data="games:claim")])
    rows.append([B(text="🔄 Обновить список", callback_data="games:refresh")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def digest(db, daily: bool = False) -> tuple[str, InlineKeyboardMarkup, list[str]]:
    games = await current_games(db)
    notified = set(await _read_json(db, NOTIFIED_KEY, []))
    selected = [g for g in games if g["id"] not in notified] if daily else games
    local = dt.datetime.now(crm.tz())
    if daily:
        heading = f"🎮 Новые раздачи платных игр — {local:%d.%m}"
        if not selected:
            text = heading + "\n\nНовых раздач с прошлой проверки нет."
            if games:
                text += f"\nРанее найденные ещё можно забрать: {len(games)}."
            return text, keyboard(games), []
    else:
        heading = "🎮 Бесплатные игры сейчас"
        if not games:
            agent = await _read_json(db, AGENT_KEY, {})
            seen = int(agent.get("lastSeen") or 0)
            if not seen:
                text = heading + "\n\nПомощник на ПК ещё не подключён. Запусти Free Game Claimer Login."
            elif time.time() - seen > MAX_AGE_SECONDS:
                text = heading + "\n\nПК не на связи. Запусти Free Game Claimer Login и Chrome, затем нажми «Обновить»."
            else:
                text = heading + "\n\nСейчас доступных раздач не найдено. Нажми «Обновить», чтобы проверить магазины снова."
            return text, keyboard([]), []

    lines = [heading, ""]
    for game in selected[:12]:
        store = game["platform"] + (f" → {game['store']}" if game.get("store") else "")
        lines.append(f"• {game['title']}\n  {store} · {_deadline(game)}")
    if len(selected) > 12:
        lines.append(f"…и ещё {len(selected) - 12}")
    lines += ["", "Кнопка «Забрать всё» отправит команду на твой ПК. Получение пройдёт в авторизованном Chrome."]
    return "\n".join(lines)[:4000], keyboard(games), [g["id"] for g in selected]


async def maybe_daily(bot: Bot, db):
    local = dt.datetime.now(crm.tz())
    today = local.date().isoformat()
    # Только утренний час: при запуске CRM днём или вечером дайджест не отправляем.
    if local.hour != cfg.report_hour or await dbm.get_setting(db, LAST_DAILY_KEY, "") == today:
        return
    snap = await snapshot(db)
    if time.time() - int(snap.get("updatedAt") or 0) > DAILY_MAX_AGE_SECONDS:
        return  # Не шлём устаревший список: помощник должен успеть обновить его этим утром.
    text, markup, ids = await digest(db, daily=True)
    await notify.admins(bot, text, reply_markup=markup)
    if ids:
        notified = set(await _read_json(db, NOTIFIED_KEY, [])) | set(ids)
        await dbm.set_setting(db, NOTIFIED_KEY, json.dumps(sorted(notified)[-1000:]))
    await dbm.set_setting(db, LAST_DAILY_KEY, today)


async def enqueue(db, action: str) -> tuple[dict, bool]:
    if action not in ("claim", "refresh"):
        raise ValueError("Неизвестное действие")
    existing = await pending_command(db)
    if existing:
        return existing, False
    command = {"id": secrets.token_hex(8), "action": action, "createdAt": int(time.time())}
    await dbm.set_setting(db, PENDING_KEY, json.dumps(command, separators=(",", ":")))
    return command, True


async def agent_online(db) -> bool:
    agent = await _read_json(db, AGENT_KEY, {})
    return time.time() - int(agent.get("lastSeen") or 0) < 90


async def finish_command(db, bot: Bot, body: dict) -> dict:
    pending = await pending_command(db)
    command_id = str((body or {}).get("id") or "")
    if not pending or pending["id"] != command_id:
        return {"ok": True, "stale": True}
    await dbm.set_setting(db, PENDING_KEY, "")
    message = str((body or {}).get("message") or "Команда выполнена")[:1200]
    ok = (body or {}).get("ok") is True
    await notify.admins(bot, ("✅ " if ok else "⚠️ ") + message)
    return {"ok": True}
