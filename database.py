import sqlite3

DB_NAME = 'book_bot.db'


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            favorites TEXT DEFAULT '',
            interests TEXT DEFAULT '',
            goal_books INTEGER DEFAULT 12,
            reminder_days TEXT DEFAULT 'everyday',
            reminder_time TEXT DEFAULT '22:00',
            last_reminder_date TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Автоматическая миграция: добавляем колонки, если база старая
    cur.execute('PRAGMA table_info(users)')
    existing = [row[1] for row in cur.fetchall()]
    migrations = {
        'favorites': "ALTER TABLE users ADD COLUMN favorites TEXT DEFAULT ''",
        'interests': "ALTER TABLE users ADD COLUMN interests TEXT DEFAULT ''",
        'reminder_days': "ALTER TABLE users ADD COLUMN reminder_days TEXT DEFAULT 'everyday'",
        'last_reminder_date': "ALTER TABLE users ADD COLUMN last_reminder_date TEXT DEFAULT ''",
    }
    for column, sql in migrations.items():
        if column not in existing:
            cur.execute(sql)

    cur.execute('''
        CREATE TABLE IF NOT EXISTS user_books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT,
            author TEXT,
            total_pages INTEGER,
            current_page INTEGER DEFAULT 0,
            status TEXT DEFAULT 'reading',
            bookmark_type TEXT,
            bookmark_data TEXT,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            achievement_code TEXT,
            earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    conn.commit()
    conn.close()
    print('✅ База данных готова (таблицы созданы/обновлены)')


init_db()
