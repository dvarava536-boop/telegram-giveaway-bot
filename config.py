import os
from dotenv import load_dotenv

# Загружаем переменные из .env
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
admin_ids_raw = os.getenv("ADMIN_IDS", "")

# Преобразуем строку с ID администраторов в список целых чисел
ADMIN_IDS = []
if admin_ids_raw:
    try:
        ADMIN_IDS = [int(x.strip()) for x in admin_ids_raw.split(",") if x.strip()]
    except ValueError:
        print("ВНИМАНИЕ: Не удалось корректно разобрать ADMIN_IDS в файле .env. Убедитесь, что там указаны только цифры через запятую.")

if not BOT_TOKEN or BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
    print("ВНИМАНИЕ: BOT_TOKEN не задан или содержит шаблонное значение. Пожалуйста, настройте файл .env.")
