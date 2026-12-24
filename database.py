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
    cur.execute('PRAGMA table_info(users)')
    ex = [r[1] for r in cur.fetchall()]
    for col, sql in {
        'favorites': "ALTER TABLE users ADD COLUMN favorites TEXT DEFAULT ''",
        'interests': "ALTER TABLE users ADD COLUMN interests TEXT DEFAULT ''",
        'reminder_days': "ALTER TABLE users ADD COLUMN reminder_days TEXT DEFAULT 'everyday'",
        'last_reminder_date': "ALTER TABLE users ADD COLUMN last_reminder_date TEXT DEFAULT ''",
    }.items():
        if col not in ex:
            cur.execute(sql)

    cur.execute('''
        CREATE TABLE IF NOT EXISTS user_books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT,
            author TEXT,
            genre TEXT DEFAULT '',
            total_pages INTEGER,
            current_page INTEGER DEFAULT 0,
            status TEXT DEFAULT 'reading',
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cur.execute('PRAGMA table_info(user_books)')
    ub_ex = [r[1] for r in cur.fetchall()]
    if 'genre' not in ub_ex:
        cur.execute("ALTER TABLE user_books ADD COLUMN genre TEXT DEFAULT ''")
    if 'current_page' not in ub_ex:
        cur.execute("ALTER TABLE user_books ADD COLUMN current_page INTEGER DEFAULT 0")

    cur.execute('''
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT,
            author TEXT,
            genre TEXT DEFAULT '',
            rating INTEGER DEFAULT 0,
            note TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            code TEXT,
            earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    conn.commit()
    conn.close()
    print('✅ База данных готова')


init_db()
