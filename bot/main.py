import asyncio, logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from .config import cfg
from . import db as dbm, scheduler
from .handlers import funnel, payments, admin


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not cfg.token:
        raise SystemExit("Нет BOT_TOKEN — скопируй .env.example в .env и заполни.")
    bot = Bot(cfg.token, default=DefaultBotProperties(parse_mode=None))
    db = await dbm.connect()
    dp = Dispatcher(db=db)                      # db попадает в хендлеры аргументом `db`
    dp.include_routers(admin.router, payments.router, funnel.router)   # funnel последним: в нём «любой текст = отзыв»
    asyncio.create_task(scheduler.run(bot, db))
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
