"""
Настройки из переменных окружения: токен бота и путь к SQLite.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Загружаем .env из корня проекта (папка выше пакета bot).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Токен Telegram-бота (обязателен).
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("Задайте BOT_TOKEN в файле .env (см. .env.example)")

# Файл базы: рядом с проектом в data/salon.db.
_DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "salon.db"
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(_DEFAULT_DB))).resolve()

# Сколько дней вперёд показывать в выборе даты.
DAYS_AHEAD = int(os.getenv("DAYS_AHEAD", "14"))

# Рабочие часы и шаг слота (минуты) для генерации свободных окон.
WORK_START_HOUR = int(os.getenv("WORK_START_HOUR", "10"))
WORK_END_HOUR = int(os.getenv("WORK_END_HOUR", "18"))
SLOT_MINUTES = int(os.getenv("SLOT_MINUTES", "60"))

# Минимальный запас от «сейчас» для записи на сегодня (минуты).
TODAY_BUFFER_MINUTES = int(os.getenv("TODAY_BUFFER_MINUTES", "60"))
