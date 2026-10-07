"""Дожимающие сообщения: раз в 5 минут ищем, кому пора написать."""
import asyncio, logging
from aiogram import Bot
from . import texts, keyboards as kb, db as dbm
from .config import cfg

log = logging.getLogger(__name__)
H = 3600


async def tick(bot: Bot, db):
    now = dbm.now()
    steps = [
        # (поле-флаг, условие SQL, текст, клавиатура)
        ("f_test", f"gift_at IS NOT NULL AND tested_at IS NULL AND gift_at < {now - int(cfg.followup_test_h * H)}", texts.FOLLOWUP_TEST, kb.test_kb),
        ("f_feedback", f"tested_at IS NOT NULL AND paid_until IS NULL AND tested_at < {now - int(cfg.followup_feedback_h * H)}", texts.FOLLOWUP_FEEDBACK, kb.app_kb),
        ("f_final", f"tested_at IS NOT NULL AND paid_until IS NULL AND tested_at < {now - int(cfg.followup_final_h * H)}", texts.FOLLOWUP_FINAL, kb.app_kb),
    ]
    for flag, cond, text, keyboard in steps:
        cur = await db.execute(f"SELECT id FROM users WHERE {flag}=0 AND blocked=0 AND {cond} LIMIT 200")
        for (uid,) in await cur.fetchall():
            try:
                await bot.send_message(uid, text, reply_markup=keyboard())
            except Exception as e:
                log.info("Не доставлено %s: %s", uid, e)
                await dbm.mark(db, uid, "blocked", 1)
            await dbm.mark(db, uid, flag, 1)
            await asyncio.sleep(0.05)


async def run(bot: Bot, db):
    while True:
        try:
            await tick(bot, db)
        except Exception as e:
            log.exception("Ошибка планировщика: %s", e)
        await asyncio.sleep(300)
