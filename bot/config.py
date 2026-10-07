import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    token: str = os.getenv("BOT_TOKEN", "")
    admins: tuple = tuple(int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x)
    channel: str = os.getenv("CHANNEL", "").strip()
    lead_file: str = os.getenv("LEAD_MAGNET_FILE", "").strip()
    lead_url: str = os.getenv("LEAD_MAGNET_URL", "").strip()
    app_url: str = os.getenv("APP_URL", "").strip()
    price_stars: int = int(os.getenv("PRICE_STARS", "250"))
    sub_title: str = os.getenv("SUBSCRIPTION_TITLE", "Orsofey Assistant · подписка")
    external_pay_url: str = os.getenv("EXTERNAL_PAY_URL", "").strip()
    followup_test_h: float = float(os.getenv("FOLLOWUP_TEST_H", "24"))
    followup_feedback_h: float = float(os.getenv("FOLLOWUP_FEEDBACK_H", "48"))
    followup_final_h: float = float(os.getenv("FOLLOWUP_FINAL_H", "120"))
    # на Amvera (и любом сервере с папкой /data) база сама ложится в постоянное хранилище
    db_path: str = os.getenv("DB_PATH") or ("/data/bot.db" if os.path.isdir("/data") else "data/bot.db")


cfg = Config()
SUBSCRIPTION_PERIOD = 30 * 24 * 60 * 60  # Telegram принимает только 30 дней (2592000 с)
