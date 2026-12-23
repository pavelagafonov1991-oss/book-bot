import sqlite3
import os

DB_NAME = "book_bot.db"

def get_connection():
    """Подключается к базе данных."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row  # Чтобы обращаться к колонкам по имени
    return conn

def init_db():
    """Создает или обновляет таблицы."""
    conn = get_connection()
    cursor = conn.cursor()
    
    # Таблица пользователей (ОБНОВЛЕННАЯ)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            goal_books INTEGER DEFAULT 12,
            reminder_days TEXT DEFAULT 'everyday', -- Дни недели: "mon,wed" или "everyday"
            reminder_time TEXT DEFAULT '22:00',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Таблица книг пользователя
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT,
            author TEXT,
            total_pages INTEGER,
            current_page INTEGER DEFAULT 0,
            status TEXT DEFAULT 'reading', -- reading, want_to_read, finished
            bookmark_type TEXT,
            bookmark_data TEXT,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Таблица ачивок
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            achievement_code TEXT,
            earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ База данных инициализирована/обновлена!")

# Запускаем создание таблиц сразу при импорте
init_db()
