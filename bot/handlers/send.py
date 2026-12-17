"""Устойчивая отправка сообщений в Telegram для CRM-бота.

Amvere иногда рвёт исходящие TCP-соединения к api.telegram.org
('Connection reset by peer' / ConnectionError). aiogram сам ретраит только
5xx/timeout, но не socket-level reset — поэтому здесь оборачиваем основные
send-методы в retry с бэкоффом, чтобы обычные команды (и /music) не терялись
молча при разовом сбое сети.
"""
import asyncio
import logging
from typing import Any, Callable, Optional

log = logging.getLogger("crm.send")

RETRIES = 3
BASE_DELAY = 0.5


async def _retry(fn: Callable, *args: Any, **kwargs: Any) -> Any:
    last: Optional[BaseException] = None
    for attempt in range(RETRIES):
        try:
            return await fn(*args, **kwargs)
        except (ConnectionError, OSError, RuntimeError) as exc:
            # RuntimeError оборачивает 'connection failed' у aiogram
            last = exc
            if attempt + 1 < RETRIES:
                delay = BASE_DELAY * (2 ** attempt)
                log.warning("send failed (%s), retry in %.1fs", exc, delay)
                await asyncio.sleep(delay)
    log.exception("send failed after %d retries", RETRIES)
    raise last


async def answer(message, text: str, **kwargs: Any):
    return await _retry(message.answer, text, **kwargs)


async def answer_audio(message, *args: Any, **kwargs: Any):
    return await _retry(message.answer_audio, *args, **kwargs)


async def answer_video(message, *args: Any, **kwargs: Any):
    return await _retry(message.answer_video, *args, **kwargs)


async def answer_document(message, *args: Any, **kwargs: Any):
    return await _retry(message.answer_document, *args, **kwargs)


async def edit_text(message, text: str, **kwargs: Any):
    return await _retry(message.edit_text, text, **kwargs)


async def delete(message):
    try:
        return await _retry(message.delete)
    except Exception:
        return None
