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
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS user_books (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, title TEXT, author TEXT,
        genre TEXT DEFAULT '', total_pages INTEGER, current_page INTEGER DEFAULT 0,
        status TEXT DEFAULT 'reading', added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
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
    conn.commit(); conn.close()
    print('✅ База данных готова (Neon PostgreSQL) — память вечная')


def _init_sqlite():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
        favorites TEXT DEFAULT '', interests TEXT DEFAULT '',
        goal_books INTEGER DEFAULT 12, reminder_days TEXT DEFAULT 'everyday',
        reminder_time TEXT DEFAULT '22:00', last_reminder_date TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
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
    cur.execute('''CREATE TABLE IF NOT EXISTS user_books (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, author TEXT,
        genre TEXT DEFAULT '', total_pages INTEGER, current_page INTEGER DEFAULT 0,
        status TEXT DEFAULT 'reading', added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('PRAGMA table_info(user_books)')
    ub = [r[1] for r in cur.fetchall()]
    if 'genre' not in ub:
        cur.execute("ALTER TABLE user_books ADD COLUMN genre TEXT DEFAULT ''")
    if 'current_page' not in ub:
        cur.execute("ALTER TABLE user_books ADD COLUMN current_page INTEGER DEFAULT 0")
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


init_db()import os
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
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS user_books (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, title TEXT, author TEXT,
        genre TEXT DEFAULT '', total_pages INTEGER, current_page INTEGER DEFAULT 0,
        status TEXT DEFAULT 'reading', added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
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
    conn.commit(); conn.close()
    print('✅ База данных готова (Neon PostgreSQL) — память вечная')


def _init_sqlite():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
        favorites TEXT DEFAULT '', interests TEXT DEFAULT '',
        goal_books INTEGER DEFAULT 12, reminder_days TEXT DEFAULT 'everyday',
        reminder_time TEXT DEFAULT '22:00', last_reminder_date TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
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
    cur.execute('''CREATE TABLE IF NOT EXISTS user_books (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, author TEXT,
        genre TEXT DEFAULT '', total_pages INTEGER, current_page INTEGER DEFAULT 0,
        status TEXT DEFAULT 'reading', added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('PRAGMA table_info(user_books)')
    ub = [r[1] for r in cur.fetchall()]
    if 'genre' not in ub:
        cur.execute("ALTER TABLE user_books ADD COLUMN genre TEXT DEFAULT ''")
    if 'current_page' not in ub:
        cur.execute("ALTER TABLE user_books ADD COLUMN current_page INTEGER DEFAULT 0")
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
