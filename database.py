import aiosqlite
from datetime import datetime

DB_PATH = "giveaways.db"

async def init_db():
    """Инициализация базы данных и создание таблиц."""
    async with aiosqlite.connect(DB_PATH) as db:
        # Таблица розыгрышей
        await db.execute("""
            CREATE TABLE IF NOT EXISTS giveaways (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id TEXT NOT NULL,
                message_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                image_id TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Добавляем колонку image_id для поддержки обновления существующей БД
        try:
            await db.execute("ALTER TABLE giveaways ADD COLUMN image_id TEXT")
        except aiosqlite.OperationalError:
            pass # Колонка уже существует
        
        # Таблица участников
        await db.execute("""
            CREATE TABLE IF NOT EXISTS participants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                giveaway_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (giveaway_id) REFERENCES giveaways (id) ON DELETE CASCADE,
                UNIQUE(giveaway_id, user_id)
            )
        """)
        
        # Таблица победителей
        await db.execute("""
            CREATE TABLE IF NOT EXISTS winners (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                giveaway_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                username TEXT,
                chosen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (giveaway_id) REFERENCES giveaways (id) ON DELETE CASCADE,
                UNIQUE(giveaway_id, user_id)
            )
        """)
        
        await db.commit()

async def create_giveaway(channel_id: str, message_id: int, title: str, image_id: str = None) -> int:
    """Создает новый розыгрыш и возвращает его ID."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO giveaways (channel_id, message_id, title, status, image_id) VALUES (?, ?, ?, 'active', ?)",
            (channel_id, message_id, title, image_id)
        )
        await db.commit()
        return cursor.lastrowid

async def get_active_giveaways():
    """Возвращает список активных розыгрышей."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM giveaways WHERE status = 'active' ORDER BY created_at DESC") as cursor:
            return await cursor.fetchall()

async def get_giveaway(giveaway_id: int):
    """Возвращает розыгрыш по ID."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM giveaways WHERE id = ?", (giveaway_id,)) as cursor:
            return await cursor.fetchone()

async def add_participant(giveaway_id: int, user_id: int, username: str, first_name: str, last_name: str) -> bool:
    """
    Добавляет участника в розыгрыш. 
    Возвращает True, если добавлен успешно, и False, если уже участвует.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                "INSERT INTO participants (giveaway_id, user_id, username, first_name, last_name) VALUES (?, ?, ?, ?, ?)",
                (giveaway_id, user_id, username, first_name, last_name)
            )
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            # Уникальный индекс (giveaway_id, user_id) не позволил добавить дубликат
            return False

async def get_participant_count(giveaway_id: int) -> int:
    """Возвращает количество участников розыгрыша."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM participants WHERE giveaway_id = ?", (giveaway_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0

async def get_participants(giveaway_id: int):
    """Возвращает список всех участников розыгрыша."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM participants WHERE giveaway_id = ? ORDER BY joined_at ASC", (giveaway_id,)) as cursor:
            return await cursor.fetchall()

async def add_winners(giveaway_id: int, winners_list: list[dict]):
    """
    Добавляет победителей в базу данных.
    winners_list: список словарей с ключами 'user_id', 'username'.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        for w in winners_list:
            await db.execute(
                "INSERT OR IGNORE INTO winners (giveaway_id, user_id, username) VALUES (?, ?, ?)",
                (giveaway_id, w['user_id'], w.get('username'))
            )
        await db.commit()

async def complete_giveaway(giveaway_id: int):
    """Отмечает розыгрыш как завершенный."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE giveaways SET status = 'completed' WHERE id = ?", (giveaway_id,))
        await db.commit()

async def get_winners(giveaway_id: int):
    """Возвращает победителей розыгрыша."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM winners WHERE giveaway_id = ?", (giveaway_id,)) as cursor:
            return await cursor.fetchall()
