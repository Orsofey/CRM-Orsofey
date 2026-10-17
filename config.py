import asyncio, logging, os
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from .config import cfg
from . import db as dbm, scheduler
from .handlers import funnel, admin


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not cfg.token:
        raise SystemExit("Нет BOT_TOKEN — скопируй .env.example в .env и заполни.")
    bot = Bot(cfg.token, default=DefaultBotProperties(parse_mode=None))
    db = await dbm.connect()
    dp = Dispatcher(db=db)                      # db попадает в хендлеры аргументом `db`
    if cfg.lead_file and not os.path.isfile(cfg.lead_file):
        logging.warning("Файл лид-магнита не найден: %s — будет отправлен только текст GIFT", cfg.lead_file)
    dp.include_routers(admin.router, funnel.router)   # funnel последним: в нём «любой текст = отзыв»
    asyncio.create_task(scheduler.run(bot, db))
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
