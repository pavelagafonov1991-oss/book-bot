import os
import re
import sqlite3

DB_NAME = 'book_bot.db'
DATABASE_URL = os.environ.get('DATABASE_URL', '')
USE_POSTGRES = DATABASE_URL.startswith('postgres')


def _pg_translate(sql):
    s = sql.strip()
    if s.upper().startswith('INSERT OR REPLACE'):
        m = re.match(r'INSERT OR REPLACE INTO\s+(\w+)\s*\(([^)]*)\)\s*VALUES\s*\(([^)]*)\)', s, re.I | re.S)
        if m:
            table, cols, vals = m.group(1), m.group(2), m.group(3)
            collist = [c.strip() for c in cols.split(',')]
            pk = collist[0]
            updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in collist[1:])
            s = f'INSERT INTO {table} ({cols}) VALUES ({vals}) ON CONFLICT ({pk}) DO UPDATE SET {updates}'
    return s.replace('?', '%s')


class PGCursor:
    def __init__(self, cur):
        self._cur = cur

    def execute(self, sql, params=None):
        sql = _pg_translate(sql)
        if params is None:
            self._cur.execute(sql)
        else:
            self._cur.execute(sql, params)
        return self

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class PGConn:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self):
        return PGCursor(self._conn.cursor())

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def get_connection():
    if USE_POSTGRES:
        import psycopg
        from psycopg.rows import dict_row
        conn = psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=10)
        return PGConn(conn)
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def _init_postgres():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id BIGINT PRIMARY KEY, username TEXT, first_name TEXT,
        favorites TEXT DEFAULT '', interests TEXT DEFAULT '',
        goal_books INTEGER DEFAULT 12, reminder_days TEXT DEFAULT 'everyday',
        reminder_time TEXT DEFAULT '22:00', last_reminder_date TEXT DEFAULT '',
        nudge_enabled INTEGER DEFAULT 1, nudge_days INTEGER DEFAULT 2, last_nudge_date TEXT DEFAULT '',
        last_year_report TEXT DEFAULT '', last_weekly_digest TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS nudge_enabled INTEGER DEFAULT 1")
    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS nudge_days INTEGER DEFAULT 2")
    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_nudge_date TEXT DEFAULT ''")
    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_year_report TEXT DEFAULT ''")
    cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_weekly_digest TEXT DEFAULT ''")
    cur.execute('''CREATE TABLE IF NOT EXISTS user_books (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, title TEXT, author TEXT,
        genre TEXT DEFAULT '', total_pages INTEGER, current_page INTEGER DEFAULT 0,
        status TEXT DEFAULT 'reading',
        bookmark_file_id TEXT DEFAULT '', bookmark_page INTEGER DEFAULT 0, bookmark_note TEXT DEFAULT '',
        finished_at TEXT DEFAULT '',
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute("ALTER TABLE user_books ADD COLUMN IF NOT EXISTS bookmark_file_id TEXT DEFAULT ''")
    cur.execute("ALTER TABLE user_books ADD COLUMN IF NOT EXISTS bookmark_page INTEGER DEFAULT 0")
    cur.execute("ALTER TABLE user_books ADD COLUMN IF NOT EXISTS bookmark_note TEXT DEFAULT ''")
    cur.execute("ALTER TABLE user_books ADD COLUMN IF NOT EXISTS finished_at TEXT DEFAULT ''")
    cur.execute('''CREATE TABLE IF NOT EXISTS feedback (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, title TEXT, author TEXT,
        genre TEXT DEFAULT '', rating INTEGER DEFAULT 0, note TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS achievements (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, code TEXT,
        earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS friends (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, friend_id BIGINT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS reading_log (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, day TEXT,
        pages INTEGER DEFAULT 0, UNIQUE(user_id, day))''')
    cur.execute('''CREATE TABLE IF NOT EXISTS reports (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, username TEXT, text TEXT,
        answered INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS donations (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, username TEXT,
        amount INTEGER, currency TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit(); conn.close()
    print('✅ База данных готова (Neon PostgreSQL) — память вечная')


def _init_sqlite():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
        favorites TEXT DEFAULT '', interests TEXT DEFAULT '',
        goal_books INTEGER DEFAULT 12, reminder_days TEXT DEFAULT 'everyday',
        reminder_time TEXT DEFAULT '22:00', last_reminder_date TEXT DEFAULT '',
        nudge_enabled INTEGER DEFAULT 1, nudge_days INTEGER DEFAULT 2, last_nudge_date TEXT DEFAULT '',
        last_year_report TEXT DEFAULT '', last_weekly_digest TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('PRAGMA table_info(users)')
    ex = [r[1] for r in cur.fetchall()]
    for col, sql in {
        'favorites': "ALTER TABLE users ADD COLUMN favorites TEXT DEFAULT ''",
        'interests': "ALTER TABLE users ADD COLUMN interests TEXT DEFAULT ''",
        'reminder_days': "ALTER TABLE users ADD COLUMN reminder_days TEXT DEFAULT 'everyday'",
        'last_reminder_date': "ALTER TABLE users ADD COLUMN last_reminder_date TEXT DEFAULT ''",
        'nudge_enabled': "ALTER TABLE users ADD COLUMN nudge_enabled INTEGER DEFAULT 1",
        'nudge_days': "ALTER TABLE users ADD COLUMN nudge_days INTEGER DEFAULT 2",
        'last_nudge_date': "ALTER TABLE users ADD COLUMN last_nudge_date TEXT DEFAULT ''",
        'last_year_report': "ALTER TABLE users ADD COLUMN last_year_report TEXT DEFAULT ''",
        'last_weekly_digest': "ALTER TABLE users ADD COLUMN last_weekly_digest TEXT DEFAULT ''",
    }.items():
        if col not in ex:
            cur.execute(sql)
    cur.execute('''CREATE TABLE IF NOT EXISTS user_books (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, author TEXT,
        genre TEXT DEFAULT '', total_pages INTEGER, current_page INTEGER DEFAULT 0,
        status TEXT DEFAULT 'reading',
        bookmark_file_id TEXT DEFAULT '', bookmark_page INTEGER DEFAULT 0, bookmark_note TEXT DEFAULT '',
        finished_at TEXT DEFAULT '',
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('PRAGMA table_info(user_books)')
    ub = [r[1] for r in cur.fetchall()]
    for col, sql in {
        'genre': "ALTER TABLE user_books ADD COLUMN genre TEXT DEFAULT ''",
        'current_page': "ALTER TABLE user_books ADD COLUMN current_page INTEGER DEFAULT 0",
        'bookmark_file_id': "ALTER TABLE user_books ADD COLUMN bookmark_file_id TEXT DEFAULT ''",
        'bookmark_page': "ALTER TABLE user_books ADD COLUMN bookmark_page INTEGER DEFAULT 0",
        'bookmark_note': "ALTER TABLE user_books ADD COLUMN bookmark_note TEXT DEFAULT ''",
        'finished_at': "ALTER TABLE user_books ADD COLUMN finished_at TEXT DEFAULT ''",
    }.items():
        if col not in ub:
            cur.execute(sql)
    cur.execute('''CREATE TABLE IF NOT EXISTS feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, author TEXT,
        genre TEXT DEFAULT '', rating INTEGER DEFAULT 0, note TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS achievements (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, code TEXT,
        earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS friends (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, friend_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS reading_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, day TEXT,
        pages INTEGER DEFAULT 0, UNIQUE(user_id, day))''')
    cur.execute('''CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, text TEXT,
        answered INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS donations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT,
        amount INTEGER, currency TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit(); conn.close()
    print('✅ База данных готова (SQLite)')


def init_db():
    global USE_POSTGRES
    if USE_POSTGRES:
        try:
            _init_postgres()
            return
        except Exception as e:
            print('⚠️ Neon недоступен, переключаюсь на SQLite:', e)
            USE_POSTGRES = False
    _init_sqlite()


init_db()
