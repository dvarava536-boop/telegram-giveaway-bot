import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

import config
import database as db
from handlers import admin, user

# Настраиваем логирование
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

async def main():
    # Проверяем конфигурацию
    if not config.BOT_TOKEN or config.BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        logger.error("КРИТИЧЕСКАЯ ОШИБКА: BOT_TOKEN не настроен в файле .env! Запуск невозможен.")
        sys.exit(1)
        
    # Инициализируем базу данных
    logger.info("Инициализация базы данных...")
    await db.init_db()
    logger.info("База данных успешно инициализирована.")

    # Инициализируем бота и диспетчер
    bot = Bot(token=config.BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Регистрируем роутеры
    # ВАЖНО: роутер администратора регистрируем первым, чтобы его фильтры срабатывали раньше!
    dp.include_router(admin.router)
    dp.include_router(user.router)

    logger.info("Бот запускается и начинает опрос серверов (polling)...")
    
    # Удаляем вебхуки перед запуском polling, чтобы избежать конфликтов
    await bot.delete_webhook(drop_pending_updates=True)
    
    # Запуск бота
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен.")
