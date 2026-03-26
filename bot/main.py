"""
Точка входа: инициализация БД, бот, диспетчер, polling.
"""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from bot import config
from bot import db
from bot.handlers.booking import router as booking_router


async def main() -> None:
    """Запуск приложения: таблицы SQLite и long polling Telegram."""
    logging.basicConfig(level=logging.INFO)

    # Создаём файл БД, таблицы и тестовый справочник (услуги/мастера).
    await db.init_db()

    # Клиент Telegram и диспетчер апдейтов.
    bot = Bot(token=config.BOT_TOKEN)
    # Хранение шагов FSM в памяти (после перезапуска бота незавершённые диалоги сбрасываются).
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(booking_router)

    # Блокирующий цикл: получаем апдейты от Telegram.
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
