import os
import re
import asyncio
import logging
import calendar
import random
from collections import Counter
from datetime import datetime, timedelta, timezone

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, BufferedInputFile, BotCommand, LabeledPrice, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import get_connection
try:
    from catalog import CATALOG
except ModuleNotFoundError:
    CATALOG = []

BOT_TOKEN = os.environ.get('BOT_TOKEN')
SERVICE_URL = os.environ.get('RENDER_EXTERNAL_URL', 'https://book-bot-wqfa.onrender.com')
ADMIN_ID = int(os.environ.get('ADMIN_ID') or 0)
DONATE_URL = os.environ.get('DONATE_URL', '')
MOSCOW_OFFSET = 3
PAGE_SIZE = 5
EDIT_SIZE = 5
SEP = '─' * 24

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

MAIN_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text='📚 План'), KeyboardButton(text='📖 Читаю')],
        [KeyboardButton(text='🎯 Выбрать книгу'), KeyboardButton(text='📈 Прогресс')],
        [KeyboardButton(text='📊 Статистика'), KeyboardButton(text='🔥 Серия')],
        [KeyboardButton(text='🏆 Рейтинг'), KeyboardButton(text='👥 Люди в боте')],
        [KeyboardButton(text='💡 Рекомендации'), KeyboardButton(text='➕ Добавить')],
        [KeyboardButton(text='🛠 Поддержка'), KeyboardButton(text='💛 Поддержать')],
        [KeyboardButton(text='⚙️ Ещё')],
    ],
    resize_keyboard=True,
    input_field_placeholder='Выбери действие или введи /команду')

MORE_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text='🔖 Закладка'), KeyboardButton(text='📍 Где я')],
        [KeyboardButton(text='📬 Дайджест'), KeyboardButton(text='🏁 Итоги')],
        [KeyboardButton(text='🎯 Ещё книги'), KeyboardButton(text='✏️ Править')],
        [KeyboardButton(text='📤 Экспорт'), KeyboardButton(text='🤝 Друзья')],
        [KeyboardButton(text='📬 Лента'), KeyboardButton(text='🤝+ Друг по нику')],
        [KeyboardButton(text='🆔 Мой id'), KeyboardButton(text='🔔 Напоминания')],
        [KeyboardButton(text='⭐ Оценить'), KeyboardButton(text='🔎 Подобрать')],
        [KeyboardButton(text='ℹ️ Помощь'), KeyboardButton(text='🔄 Заново')],
        [KeyboardButton(text='⬅️ Назад')],
    ],
    resize_keyboard=True,
    input_field_placeholder='Дополнительные команды')

COMMANDS = [
    ('start', 'План и главное меню'),
    ('menu', 'Показать кнопки'),
    ('plan', 'Мой план на год'),
    ('edit', 'Править список: удалить/заменить'),
    ('choose', 'Выбрать, что читать'),
    ('reading', 'Что читаю сейчас'),
    ('progress', 'Отметить прочитанные страницы'),
    ('bookmark', 'Сохранить фото страницы-закладки'),
    ('where', 'Где я остановился (фото)'),
    ('stats', 'Статистика чтения'),
    ('digest', 'Дайджест за неделю'),
    ('streak', 'Серия дней подряд'),
    ('top', 'Рейтинг: кто больше прочитал'),
    ('more', 'Добавить/догенерировать книги'),
    ('people', 'Люди в боте — добавить в друзья'),
    ('recs', 'Что рекомендуют друзья'),
    ('year', 'Годовой отчёт'),
    ('nudge', 'Напоминание «вернись к книге»'),
    ('rate', 'Оценить книгу'),
    ('suggest', 'Подобрать новое по вкусу'),
    ('add', 'Добавить книгу по названию'),
    ('export', 'Файл со списком и прогрессом'),
    ('friends', 'Мои друзья'),
    ('feed', 'Лента друзей: что читают/прочитали'),
    ('addfriend', 'Добавить друга по id/username'),
    ('report', 'Сообщить о проблеме / обратная связь'),
    ('donate', 'Поддержать проект (добровольно)'),
    ('myid', 'Мой id и username'),
    ('help', 'Список команд (закрепить)'),
    ('reset', 'Настроить заново'),
]

STATUS_ICON = {'want_to_read': '📌', 'reading': '📖', 'finished': '✅'}
STATUS_LABEL = {'want_to_read': 'хочу прочитать', 'reading': 'читаю', 'finished': 'прочитано'}

DAY_NAMES = {'mon': 'Пн', 'tue': 'Вт', 'wed': 'Ср', 'thu': 'Чт', 'fri': 'Пт', 'sat': 'Сб', 'sun': 'Вс', 'everyday': 'Каждый день'}
GENRES = {
    'fantasy': {'label': '🚀 Фантастика', 'query': 'фантастика'},
    'fantazy': {'label': '🐉 Фэнтези', 'query': 'фэнтези'},
    'detective': {'label': '🕵️ Детектив', 'query': 'детектив'},
    'psychology': {'label': '🧠 Психология', 'query': 'психология'},
    'selfdev': {'label': '🌱 Саморазвитие', 'query': 'саморазвитие'},
    'business': {'label': '💼 Бизнес', 'query': 'бизнес'},
    'history': {'label': '🏛 История', 'query': 'история'},
    'science': {'label': '🔬 Наука', 'query': 'научно-популярная'},
    'classic': {'label': '📜 Классика', 'query': 'русская классика'},
    'modern': {'label': '🆕 Современная проза', 'query': 'современная проза бестселлер'},
    'religion': {'label': '🕊 Религия/духовность', 'query': 'религия духовность'},
    'biography': {'label': '👤 Биографии', 'query': 'биография'},
    'adventure': {'label': '🗺 Приключения', 'query': 'приключения'},
    'romance': {'label': '❤️ Романтика', 'query': 'любовный роман'},
}
GENRE_VARIANTS = {c: [g['query'], g['query'] + ' роман', g['query'] + ' бестселлер', g['query'] + ' книги'] for c, g in GENRES.items()}

SUPPLEMENT = [
    {'title': 'Тревожные люди', 'author': 'Фредрик Бакман', 'pages': 416, 'genre': 'modern'},
    {'title': 'Вторая жизнь Уве', 'author': 'Фредрик Бакман', 'pages': 384, 'genre': 'modern'},
    {'title': 'Бритт-Мари была здесь', 'author': 'Фредрик Бакман', 'pages': 384, 'genre': 'modern'},
    {'title': 'Медвежий угол', 'author': 'Фредрик Бакман', 'pages': 480, 'genre': 'modern'},
    {'title': 'Песнь Ахилла', 'author': 'Мадлен Миллер', 'pages': 416, 'genre': 'modern'},
    {'title': 'Цирцея', 'author': 'Мадлен Миллер', 'pages': 448, 'genre': 'modern'},
    {'title': 'Нормальные люди', 'author': 'Салли Руни', 'pages': 320, 'genre': 'modern'},
    {'title': 'Разговоры с друзьями', 'author': 'Салли Руни', 'pages': 352, 'genre': 'modern'},
    {'title': 'Прекрасный мир, где же ты', 'author': 'Салли Руни', 'pages': 416, 'genre': 'modern'},
    {'title': 'Клара и Солнце', 'author': 'Кадзуо Исигуро', 'pages': 384, 'genre': 'modern'},
    {'title': 'Не отпускай меня', 'author': 'Кадзуо Исигуро', 'pages': 352, 'genre': 'modern'},
    {'title': 'Остаток дня', 'author': 'Кадзуо Исигуро', 'pages': 288, 'genre': 'modern'},
    {'title': 'Щегол', 'author': 'Донна Тартт', 'pages': 736, 'genre': 'modern'},
    {'title': 'Маленькая жизнь', 'author': 'Ханья Янагихара', 'pages': 864, 'genre': 'modern'},
    {'title': 'Уроки химии', 'author': 'Бонни Гармус', 'pages': 416, 'genre': 'modern'},
    {'title': 'Завтра, завтра и снова завтра', 'author': 'Габриэль Зевин', 'pages': 480, 'genre': 'modern'},
    {'title': 'Четвёртое крыло', 'author': 'Ребекка Яррос', 'pages': 640, 'genre': 'modern'},
    {'title': 'Железное пламя', 'author': 'Ребекка Яррос', 'pages': 704, 'genre': 'modern'},
    {'title': 'Дом в лазурном море', 'author': 'Ти Джей Клун', 'pages': 448, 'genre': 'modern'},
    {'title': 'Библия. Синодальный перевод', 'author': '—', 'pages': 1200, 'genre': 'religion'},
    {'title': 'Новый Завет', 'author': '—', 'pages': 400, 'genre': 'religion'},
    {'title': 'Коран', 'author': '—', 'pages': 600, 'genre': 'religion'},
    {'title': 'Дао дэ цзин', 'author': 'Лао-цзы', 'pages': 200, 'genre': 'religion'},
    {'title': 'Бхагавад-гита', 'author': '—', 'pages': 300, 'genre': 'religion'},
    {'title': 'Исповедь', 'author': 'Августин Блаженный', 'pages': 400, 'genre': 'religion'},
    {'title': 'Подражание Христу', 'author': 'Фома Кемпийский', 'pages': 300, 'genre': 'religion'},
    {'title': 'Путь дзен', 'author': 'Алан Уотс', 'pages': 250, 'genre': 'religion'},
    {'title': 'Сила настоящего', 'author': 'Экхарт Толле', 'pages': 256, 'genre': 'religion'},
    {'title': 'Новая Земля', 'author': 'Экхарт Толле', 'pages': 320, 'genre': 'religion'},
    {'title': 'Разговоры с Богом', 'author': 'Нил Доналд Уолш', 'pages': 300, 'genre': 'religion'},
    {'title': 'Дзен и искусство ухода за мотоциклом', 'author': 'Роберт Пирсиг', 'pages': 400, 'genre': 'religion'},
    {'title': 'Доставляя счастье', 'author': 'Тони Шей', 'pages': 368, 'genre': 'business'},
    {'title': 'Фиолетовая корова', 'author': 'Сет Годин', 'pages': 224, 'genre': 'business'},
]
SOURCES = CATALOG + SUPPLEMENT

OFFSETS = {}
SUGGEST_CACHE = {}
RECS_CACHE = {}
EDIT_PAGE = {}
PEOPLE_PAGE = {}

ACHIEVEMENTS = {
    'first_book': ('🎉 Первая книга!', 'Ты начал читать первую книгу из плана.'),
    'pages_100': ('📄 100 страниц!', 'Первая сотня страниц позади.'),
    'pages_500': ('📚 500 страниц!', 'Полтысячи страниц — серьёзный результат.'),
    'books_5': ('🔥 5 книг!', 'Пять книг прочитано. Темп отличный.'),
    'books_10': ('💎 10 книг!', 'Десятка! Ты на полпути к многим целям.'),
    'half_goal': ('⚡ 50% цели!', 'Половина годового плана выполнена.'),
    'goal_done': ('🏆 Цель года!', 'Ты выполнил план на 2027 год. Невероятно!'),
    'first_friend': ('🤝 Первый друг!', 'Теперь читать веселее вместе.'),
    'streak_3': ('🔥 3 дня подряд!', 'Три дня чтения подряд. Привычка зарождается.'),
    'streak_7': ('🔥 7 дней подряд!', 'Неделя чтения без пропусков. Мощно!'),
    'streak_30': ('🔥🔥 30 дней подряд!', 'Месяц чтения каждый день. Легенда!'),
}


class OnboardingState(StatesGroup):
    waiting_for_favorites = State()
    waiting_for_goal = State()
    waiting_for_specific = State()
    choosing_genres = State()
    choosing_books = State()
    choosing_reminder_days = State()
    waiting_for_reminder_time = State()


class RatingState(StatesGroup):
    choosing_book = State()
    waiting_comment = State()


class ProgressState(StatesGroup):
    waiting_pages = State()


class BookmarkState(StatesGroup):
    choosing_book = State()
    waiting_photo = State()


class ReportState(StatesGroup):
    waiting = State()


class AddState(StatesGroup):
    waiting_title = State()


class PagesState(StatesGroup):
    waiting = State()


class AddFriendState(StatesGroup):
    waiting = State()


def msk_now():
    return datetime.now(timezone.utc) + timedelta(hours=MOSCOW_OFFSET)


def msk_today():
    return msk_now().date()


def week_start():
    return (msk_today() - timedelta(days=6)).isoformat()


def progress_bar(cur, total, width=10):
    if not total or total <= 0:
        return ''
    cur = max(0, min(cur or 0, total))
    pct = int(cur * 100 / total)
    filled = int(round(width * pct / 100))
    return '█' * filled + '░' * (width - filled) + f' {pct}%'


def book_card(b):
    d = dict(b)
    g = GENRES.get(d.get('genre') or '', {}).get('label', '')
    cur = d.get('current_page') or 0
    tot = d.get('total_pages') or 0
    lines = [f"📖 «{d['title']}»", f"✍️ {d['author']}"]
    if g:
        lines.append(f'🎭 {g}')
    if tot:
        lines.append(f'📄 {cur}/{tot} стр.')
        lines.append(progress_bar(cur, tot))
        lines.append(f'⏳ Осталось: {max(0, tot - cur)} стр.')
    else:
        lines.append(f'📄 стр. {cur}')
    if d.get('bookmark_file_id'):
        lines.append(f"🔖 Закладка: стр. {d.get('bookmark_page') or '?'} (/where)")
    lines.append(f"{STATUS_ICON.get(d.get('status'), '')} {STATUS_LABEL.get(d.get('status'), d.get('status'))}")
    return '\n'.join(lines)


def get_user(uid):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT * FROM users WHERE id = ?', (uid,))
    r = cur.fetchone(); conn.close(); return r


def get_user_books(uid):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT * FROM user_books WHERE user_id = ? ORDER BY id', (uid,))
    r = cur.fetchall(); conn.close(); return r


def people_count():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT COUNT(*) AS c FROM users')
    n = cur.fetchone()['c']; conn.close(); return int(n or 0)


def days_since_reading(uid):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT MAX(day) AS d FROM reading_log WHERE user_id = ? AND pages > 0', (uid,))
    row = cur.fetchone(); conn.close()
    if not row or not row['d']:
        return 999
    last = datetime.strptime(row['d'], '%Y-%m-%d').date()
    return (msk_today() - last).days


def log_reading(uid, pages):
    if pages <= 0: return
    day = msk_today().isoformat()
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT id, pages FROM reading_log WHERE user_id = ? AND day = ?', (uid, day))
    row = cur.fetchone()
    if row:
        cur.execute('UPDATE reading_log SET pages = ? WHERE id = ?', (row['pages'] + pages, row['id']))
    else:
        cur.execute('INSERT INTO reading_log (user_id, day, pages) VALUES (?, ?, ?)', (uid, day, pages))
    conn.commit(); conn.close()


def get_streak(uid):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT day FROM reading_log WHERE user_id = ? AND pages > 0 ORDER BY day', (uid,))
    days = [r['day'] for r in cur.fetchall()]
    conn.close()
    if not days: return 0, 0
    dayset = set(days)
    today = msk_today()
    cur_day = today
    if cur_day.isoformat() not in dayset:
        cur_day = today - timedelta(days=1)
    streak = 0
    while cur_day.isoformat() in dayset:
        streak += 1
        cur_day -= timedelta(days=1)
    best = 0; run = 0; prev = None
    for s in days:
        d = datetime.strptime(s, '%Y-%m-%d').date()
        if prev is not None and (d - prev).days == 1:
            run += 1
        else:
            run = 1
        best = max(best, run)
        prev = d
    return streak, best


def save_feedback(uid, title, author, genre, rating, note=None):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT id FROM feedback WHERE user_id = ? AND lower(title) = ?', (uid, title.lower()))
    row = cur.fetchone()
    if row:
        if note is None:
            cur.execute('UPDATE feedback SET rating = ?, author = ?, genre = ? WHERE id = ?', (rating, author, genre, row['id']))
        else:
            cur.execute('UPDATE feedback SET rating = ?, author = ?, genre = ?, note = ? WHERE id = ?', (rating, author, genre, note, row['id']))
    else:
        cur.execute('INSERT INTO feedback (user_id, title, author, genre, rating, note) VALUES (?, ?, ?, ?, ?, ?)',
                    (uid, title, author, genre, rating, note or ''))
    conn.commit(); conn.close()


def get_profile(uid):
    p = {'liked_authors': set(), 'disliked_authors': set(), 'liked_genres': set(), 'disliked_genres': set(), 'disliked_titles': set()}
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT * FROM feedback WHERE user_id = ?', (uid,))
    for r in cur.fetchall():
        a = (r['author'] or '').lower(); g = (r['genre'] or '').lower(); t = (r['title'] or '').lower()
        if r['rating'] >= 4:
            if a: p['liked_authors'].add(a)
            if g: p['liked_genres'].add(g)
        elif r['rating'] <= 2:
            if t: p['disliked_titles'].add(t)
            if r['rating'] <= 1:
                if a: p['disliked_authors'].add(a)
                if g: p['disliked_genres'].add(g)
    conn.close(); return p


def score_book(b, p):
    s = 0
    a = (b.get('author') or '').lower(); g = (b.get('genre') or '').lower()
    if a in p['liked_authors']: s += 3
    if g in p['liked_genres']: s += 2
    if a in p['disliked_authors']: s -= 5
    if g in p['disliked_genres']: s -= 3
    return s


def grant_achievement(uid, code):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT id FROM achievements WHERE user_id = ? AND code = ?', (uid, code))
    if cur.fetchone():
        conn.close(); return False
    cur.execute('INSERT INTO achievements (user_id, code) VALUES (?, ?)', (uid, code))
    conn.commit(); conn.close(); return True


def check_achievements(uid):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT code FROM achievements WHERE user_id = ?', (uid,))
    earned = {r['code'] for r in cur.fetchall()}
    conn.close()
    books = get_user_books(uid)
    finished = [b for b in books if b['status'] == 'finished']
    reading = [b for b in books if b['status'] == 'reading']
    total_pages_read = sum(b['current_page'] for b in books)
    user = get_user(uid)
    goal = user['goal_books'] if user else 12
    streak, best = get_streak(uid)
    m = max(streak, best)
    new_achs = []

    def grant(code):
        if code not in earned and grant_achievement(uid, code):
            new_achs.append(code)

    if finished or reading: grant('first_book')
    if total_pages_read >= 100: grant('pages_100')
    if total_pages_read >= 500: grant('pages_500')
    if len(finished) >= 5: grant('books_5')
    if len(finished) >= 10: grant('books_10')
    if goal > 0 and len(finished) >= goal / 2: grant('half_goal')
    if goal > 0 and len(finished) >= goal: grant('goal_done')
    if m >= 3: grant('streak_3')
    if m >= 7: grant('streak_7')
    if m >= 30: grant('streak_30')
    return new_achs


def stats_text(uid):
    u = get_user(uid)
    if not u: return None
    books = get_user_books(uid)
    finished = [b for b in books if b['status'] == 'finished']
    reading = [b for b in books if b['status'] == 'reading']
    want = [b for b in books if b['status'] == 'want_to_read']
    pages = sum(b['current_page'] for b in books)
    goal = u['goal_books'] or 12
    streak, best = get_streak(uid)
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT COUNT(*) AS c FROM achievements WHERE user_id = ?', (uid,))
    ach = cur.fetchone()['c']; conn.close()
    lines = [f"📊 {u['first_name']}", SEP,
             f'🎯 Цель года: {len(finished)}/{goal} книг',
             progress_bar(len(finished), goal, 12),
             f'📄 Прочитано страниц: {pages}',
             f'🔥 Серия: {streak} дн. подряд (рекорд {best})',
             f'📖 Читаю: {len(reading)}   📌 В плане: {len(want)}',
             f'🏅 Ачивок: {ach}']
    if reading:
        lines.append(SEP)
        lines.append(book_card(reading[0]))
    return '\n'.join(lines)


def digest_text(uid):
    u = get_user(uid)
    if not u: return None
    start = week_start()
    books = get_user_books(uid)
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT COALESCE(SUM(pages),0) AS p FROM reading_log WHERE user_id = ? AND day >= ?', (uid, start))
    pages7 = int(cur.fetchone()['p'] or 0)
    cur.execute("SELECT COUNT(*) AS c FROM user_books WHERE user_id = ? AND status='finished' AND finished_at >= ?", (uid, start))
    fin7 = int(cur.fetchone()['c'] or 0)
    conn.close()
    streak, best = get_streak(uid)
    goal = u['goal_books'] or 12
    finished = [b for b in books if b['status'] == 'finished']
    reading = [b for b in books if b['status'] == 'reading']
    lines = [f'📬 Дайджест за неделю · {u["first_name"]}', SEP,
             f'📄 Страниц за 7 дней: {pages7}',
             f'✅ Дочитано книг за 7 дней: {fin7}',
             f'🔥 Серия: {streak} дн. (рекорд {best})',
             f'🎯 Цель года: {len(finished)}/{goal}',
             progress_bar(len(finished), goal, 12)]
    top = [r for r in leaderboard(uid, 7, 'friends') if r['pages'] > 0][:3]
    if top:
        lines.append(SEP)
        lines.append('🏆 Топ друзей за неделю:')
        for i, r in enumerate(top, 1):
            you = ' (ты)' if r['uid'] == uid else ''
            lines.append(f'{i}. {r["name"]}{you} — {r["pages"]} стр.')
    if reading:
        lines.append(SEP)
        lines.append('📖 Что дочитать:')
        for b in reading[:2]:
            rem = (b['total_pages'] - b['current_page']) if b['total_pages'] else None
            lines.append(f"• «{b['title']}» " + (f'осталось {rem} стр.' if rem is not None else f'стр. {b["current_page"]}'))
    else:
        lines.append(SEP)
        lines.append('📖 Сейчас ничего не читаешь. Выбери: /choose')
    lines.append(SEP)
    lines.append('Хорошей недели! /progress — отметить страницы.')
    return '\n'.join(lines)


def period_start(days):
    return (msk_today() - timedelta(days=days - 1)).isoformat()


def leaderboard(uid, days, scope):
    conn = get_connection(); cur = conn.cursor()
    if scope == 'all':
        cur.execute('SELECT id, first_name FROM users')
        users = cur.fetchall()
    else:
        cur.execute('SELECT id, first_name FROM users WHERE id = ?', (uid,))
        users = list(cur.fetchall())
        cur.execute('SELECT u.id, u.first_name FROM friends f JOIN users u ON u.id = f.friend_id WHERE f.user_id = ?', (uid,))
        users += list(cur.fetchall())
    start = period_start(days)
    rows = []
    for u in users:
        cur.execute('SELECT COALESCE(SUM(pages), 0) AS p FROM reading_log WHERE user_id = ? AND day >= ?', (u['id'], start))
        p = cur.fetchone()['p']
        cur.execute("SELECT COUNT(*) AS c FROM user_books WHERE user_id = ? AND status = 'finished' AND finished_at >= ?", (u['id'], start))
        c = cur.fetchone()['c']
        rows.append({'uid': u['id'], 'name': u['first_name'], 'pages': int(p or 0), 'books': int(c or 0)})
    conn.close()
    rows.sort(key=lambda r: (-r['pages'], -r['books']))
    return rows


PERIOD_LABEL = {7: 'неделю', 30: 'месяц', 90: 'квартал', 365: 'год'}


def top_text(uid, days, scope):
    rows = leaderboard(uid, days, scope)
    scope_label = 'все пользователи' if scope == 'all' else 'друзья + ты'
    lines = [f'🏆 Рейтинг за {PERIOD_LABEL[days]}', f'({scope_label})', SEP]
    active = [r for r in rows if r['pages'] > 0 or r['books'] > 0]
    if not active:
        lines.append('Пока никто не отмечал страницы. Будь первым: /progress')
    medals = {1: '🥇', 2: '🥈', 3: '🥉'}
    for i, r in enumerate(active[:10], 1):
        mark = medals.get(i, f'{i}.')
        you = ' (ты)' if r['uid'] == uid else ''
        lines.append(f"{mark} {r['name']}{you} — {r['pages']} стр. / {r['books']} книг")
    lines.append(SEP)
    lines.append('Считаются страницы из /progress и книги, дочитанные в периоде.')
    return '\n'.join(lines)


def top_keyboard(days, scope):
    b = InlineKeyboardBuilder()
    b.row(*[InlineKeyboardButton(text=('✅ ' if d == days else '') + lab, callback_data=f'top_{d}_{scope}')
            for d, lab in [(7, 'Нед'), (30, 'Мес'), (90, 'Кварт'), (365, 'Год')]])
    b.row(InlineKeyboardButton(text=('🌍 Все' if scope == 'friends' else '👥 Друзья'),
                               callback_data=f'top_{days}_{"all" if scope == "friends" else "friends"}'))
    return b.as_markup()


def top_preview(uid):
    rows = leaderboard(uid, 30, 'friends')
    active = [r for r in rows if r['pages'] > 0][:3]
    if not active:
        return ''
    lines = ['', '🏆 Рейтинг за месяц:']
    for i, r in enumerate(active, 1):
        you = ' (ты)' if r['uid'] == uid else ''
        lines.append(f'{i}. {r["name"]}{you} — {r["pages"]} стр.')
    lines.append('/top — полный рейтинг (нед/мес/кварт/год)')
    return '\n'.join(lines)


def admin_stats_text():
    start = week_start()
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT COUNT(*) AS c FROM users'); users = cur.fetchone()['c']
    cur.execute('SELECT COUNT(*) AS c FROM users WHERE created_at >= ?', (start,)); users_new = cur.fetchone()['c']
    cur.execute('SELECT COUNT(*) AS c FROM user_books'); books = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) AS c FROM user_books WHERE status='finished'"); fin = cur.fetchone()['c']
    cur.execute("SELECT COUNT(*) AS c FROM user_books WHERE status='reading'"); reading = cur.fetchone()['c']
    cur.execute('SELECT COALESCE(SUM(pages),0) AS p FROM reading_log WHERE day >= ?', (start,)); pages7 = int(cur.fetchone()['p'] or 0)
    cur.execute('SELECT COUNT(*) AS c, COALESCE(AVG(rating),0) AS a FROM feedback WHERE rating > 0'); fr = cur.fetchone()
    cur.execute("SELECT COUNT(*) AS c, COALESCE(SUM(amount),0) AS s FROM donations WHERE currency='XTR'"); dr = cur.fetchone()
    cur.execute('SELECT COUNT(*) AS c FROM reports WHERE answered = 0'); rep_open = cur.fetchone()['c']
    cur.execute('SELECT COUNT(*) AS c FROM reports WHERE answered = 1'); rep_done = cur.fetchone()['c']
    cur.execute('SELECT COUNT(*) AS c FROM friends'); friends = cur.fetchone()['c']
    conn.close()
    lines = ['📊 Админ-панель', SEP,
             f'👥 Пользователей: {users} (новых за 7 дн: {users_new})',
             f'📚 Книг в планах: {books} · дочитано: {fin} · читают сейчас: {reading}',
             f'📄 Страниц за 7 дней: {pages7}',
             f'⭐ Оценок: {fr["c"]} · средняя: {float(fr["a"] or 0):.1f}',
             f'💰 Донатов Stars: {dr["c"]} на {dr["s"]} ⭐',
             f'🛠 Жалоб: открытых {rep_open} / отвечено {rep_done}',
             f'🤝 Связей друзей: {friends}',
             SEP, '🏆 Топ за 7 дней (все):']
    for i, r in enumerate([x for x in leaderboard(ADMIN_ID, 7, 'all') if x['pages'] > 0][:5], 1):
        lines.append(f'{i}. {r["name"]} — {r["pages"]} стр.')
    return '\n'.join(lines)


def admin_reports_text():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT id, user_id, username, text, answered FROM reports ORDER BY id DESC LIMIT 15')
    rows = cur.fetchall(); conn.close()
    if not rows:
        return '🛠 Жалоб пока нет.'
    lines = ['🛠 Последние обращения:', SEP]
    for r in rows:
        mark = '✅' if r['answered'] else '🆕'
        lines.append(f"{mark} #{r['id']} @{r['username'] or r['user_id']}: {r['text'][:80]}")
    lines.append(SEP)
    lines.append('Ответ: /reply <id> <текст>')
    return '\n'.join(lines)


def admin_donates_text():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT username, amount, currency, created_at FROM donations ORDER BY id DESC LIMIT 15')
    rows = cur.fetchall()
    cur.execute("SELECT COUNT(*) AS c, COALESCE(SUM(amount),0) AS s FROM donations WHERE currency='XTR'"); tot = cur.fetchone()
    conn.close()
    lines = [f'💰 Донаты: всего Stars {tot["s"]} ⭐ ({tot["c"]} шт.)', SEP]
    if not rows:
        lines.append('Пока нет.')
    for r in rows:
        lines.append(f"@{r['username'] or '—'}: {r['amount']} {r['currency']} · {str(r['created_at'])[:10]}")
    return '\n'.join(lines)


def admin_users_text():
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT id, username, first_name, created_at FROM users ORDER BY created_at DESC LIMIT 40')
    rows = cur.fetchall(); conn.close()
    if not rows:
        return '👥 Пока нет пользователей.'
    lines = ['👥 Участники бота (последние 40):', SEP]
    for r in rows:
        lines.append(f"• {r['first_name']} (@{r['username'] or '—'}) · id {r['id']} · {str(r['created_at'])[:10]}")
    return '\n'.join(lines)


def admin_keyboard():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text='🔄 Обновить', callback_data='astats_refresh'))
    b.row(InlineKeyboardButton(text='🛠 Жалобы', callback_data='astats_reports'),
          InlineKeyboardButton(text='💰 Донаты', callback_data='astats_donates'))
    b.row(InlineKeyboardButton(text='🏆 Топ недели', callback_data='astats_top'),
          InlineKeyboardButton(text='👥 Участники', callback_data='astats_users'))
    return b.as_markup()


def people_view(uid, page, allow_add=True):
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT id, username, first_name FROM users WHERE id != ? ORDER BY first_name', (uid,))
    all_rows = cur.fetchall()
    cur.execute('SELECT friend_id FROM friends WHERE user_id = ?', (uid,))
    friend_ids = {r['friend_id'] for r in cur.fetchall()}
    conn.close()
    per_page = 8
    tp = max(1, (len(all_rows) + per_page - 1) // per_page)
    page = max(0, min(page, tp - 1))
    PEOPLE_PAGE[uid] = page
    chunk = all_rows[page * per_page:(page + 1) * per_page]
    lines = [f'👥 Люди в боте ({len(all_rows)}) · стр. {page + 1}/{tp}', SEP]
    if not chunk:
        lines.append('Пока больше никого нет. Будь первым!')
    for r in chunk:
        mark = '✅' if r['id'] in friend_ids else ('➕' if allow_add else '👤')
        uname = f' @{r["username"]}' if r['username'] else ''
        lines.append(f"{mark} {r['first_name']}{uname}")
    lines.append(SEP)
    lines.append('Жми 🤝 — добавить в друзья.' if allow_add else 'Чтобы добавлять друзей — пройди /start.')
    b = InlineKeyboardBuilder()
    for r in chunk:
        if not allow_add:
            b.button(text=f'👤 {r["first_name"][:16]}', callback_data='ppl_noop')
        elif r['id'] in friend_ids:
            b.button(text=f'✅ {r["first_name"][:16]}', callback_data='ppl_noop')
        else:
            b.button(text=f'🤝 {r["first_name"][:16]}', callback_data=f'ppl_add_{r["id"]}')
    b.adjust(2)
    if tp > 1:
        b.row(InlineKeyboardButton(text='⬅️', callback_data='ppl_prev'),
              InlineKeyboardButton(text=f'{page + 1}/{tp}', callback_data='ppl_noop'),
              InlineKeyboardButton(text='➡️', callback_data='ppl_next'))
    return '\n'.join(lines), b.as_markup()


def year_report(uid):
    u = get_user(uid)
    if not u: return None
    year = msk_today().year
    books = get_user_books(uid)
    fin = [b for b in books if b['status'] == 'finished']
    fin_year = [b for b in fin if str(b['finished_at'] or b['added_at'] or '')[:4] == str(year)]
    pages = sum(b['current_page'] for b in books)
    streak, best = get_streak(uid)
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT AVG(rating) AS a FROM feedback WHERE user_id = ? AND rating > 0', (uid,))
    avg = cur.fetchone()['a']
    cur.execute('SELECT code FROM achievements WHERE user_id = ? ORDER BY id', (uid,))
    achs = [r['code'] for r in cur.fetchall()]
    conn.close()
    goal = u['goal_books'] or 12
    gc = Counter(GENRES.get(b['genre'], {}).get('label', '') for b in fin_year if b['genre'])
    ac = Counter(b['author'] for b in fin_year)
    top_g = ', '.join(f'{k} ({v})' for k, v in gc.most_common(3)) or '—'
    top_a = ', '.join(f'{k} ({v})' for k, v in ac.most_common(3)) or '—'
    lines = [f'🏁 Итоги {year} года', SEP,
             f'📚 Прочитано книг: {len(fin_year)}/{goal}',
             progress_bar(len(fin_year), goal, 12),
             f'📄 Прочитано страниц: {pages}',
             f'🔥 Рекорд серии: {best} дн.',
             (f'⭐ Средняя оценка: {float(avg):.1f}/5' if avg else '⭐ Оценок пока нет'),
             f'🏅 Ачивок: {len(achs)}',
             SEP,
             f'🎭 Любимые жанры: {top_g}',
             f'✍️ Любимые авторы: {top_a}',
             SEP,
             '🏅 Ачивки: ' + (', '.join(ACHIEVEMENTS.get(c, ('?', ''))[0] for c in achs) if achs else 'пока нет')]
    return '\n'.join(lines)


def format_days(d):
    if not d or 'everyday' in d: return 'каждый день'
    return ', '.join(DAY_NAMES.get(x, x) for x in d.split(',') if x)


def build_plan_text(user, books):
    finished = [b for b in books if b['status'] == 'finished']
    goal = user['goal_books'] or 12
    lines = ['📋 План на 2027', SEP,
             f'🎯 {len(finished)}/{goal} книг',
             progress_bar(len(finished), goal, 12),
             f"⏰ {format_days(user['reminder_days'])} в {user['reminder_time']} МСК",
             SEP]
    if not books:
        lines.append('Пока пусто. Добавь: /add Название')
    else:
        show_bars = len(books) <= 20
        for i, b in enumerate(books, 1):
            d = dict(b)
            icon = STATUS_ICON.get(d.get('status'), '')
            pg = f" {d['current_page']}/{d['total_pages']}" if d.get('total_pages') else ''
            lines.append(f"{icon} {i}. {d['title']} — {d['author']}{pg}")
            if show_bars:
                bar = progress_bar(d.get('current_page'), d.get('total_pages'), 8)
                if bar:
                    lines.append('    ' + bar)
    return '\n'.join(lines)


def get_genres_keyboard(sel):
    b = InlineKeyboardBuilder()
    for c, g in GENRES.items():
        b.button(text=('✅ ' + g['label']) if c in sel else g['label'], callback_data=f'genre_{c}')
    b.adjust(2)
    b.row(InlineKeyboardButton(text='➡️ Готово, дальше', callback_data='genres_done'))
    return b.as_markup()


def get_filtered(items, code):
    return items if code == 'all' else [x for x in items if x.get('genre') == code]


def plan_page_text(filtered, page, total, goal, label):
    tp = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    chunk = filtered[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    lines = [f'📚 Полный список: {total} книг (цель {goal}).', f'🎭 {label} · стр. {page + 1}/{tp}', SEP]
    if not chunk:
        lines.append('В этом жанре пусто — выбери другой.')
    for i, b in enumerate(chunk, start=page * PAGE_SIZE):
        gl = GENRES.get(b.get('genre', ''), {}).get('label', '')
        lines.append(f"{i + 1}. {b['title']} — {b['author']}, {b['pages'] or '?'} стр. {gl}")
    lines += [SEP, 'Жми ❌ — уберу и предложу другую. Твои конкретные книги уже в списке.']
    return '\n'.join(lines)


def get_plan_keyboard(plan, page, genres, code):
    filtered = get_filtered(plan, code)
    tp = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, tp - 1)
    chunk = filtered[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    b = InlineKeyboardBuilder()
    chips = [InlineKeyboardButton(text=('🔘 Все' if code == 'all' else 'Все'), callback_data='filter_all')]
    for c in genres:
        chips.append(InlineKeyboardButton(text=('🔘 ' + GENRES[c]['label']) if code == c else GENRES[c]['label'], callback_data=f'filter_{c}'))
    for i in range(0, len(chips), 3):
        b.row(*chips[i:i + 3])
    for i, bk in enumerate(chunk, start=page * PAGE_SIZE):
        b.row(InlineKeyboardButton(text=f'❌ {i + 1}. {bk["title"][:26]} — {bk["author"][:18]}', callback_data=f'drop_{i}'))
    if tp > 1:
        b.row(InlineKeyboardButton(text='⬅️', callback_data='page_prev'),
              InlineKeyboardButton(text=f'{page + 1}/{tp}', callback_data='page_noop'),
              InlineKeyboardButton(text='➡️', callback_data='page_next'))
    b.row(InlineKeyboardButton(text='🔄 Заменить всю страницу', callback_data='swap_page'))
    b.row(InlineKeyboardButton(text=f'✅ Сохранить список ({len(plan)})', callback_data='plan_done'))
    return b.as_markup()


def get_days_keyboard(sel=None):
    sel = sel or []
    b = InlineKeyboardBuilder()
    for t, c in [('Пн', 'mon'), ('Вт', 'tue'), ('Ср', 'wed'), ('Чт', 'thu'), ('Пт', 'fri'), ('Сб', 'sat'), ('Вс', 'sun')]:
        b.button(text=f'✅ {t}' if c in sel else t, callback_data=f'day_{c}')
    b.button(text='✅ Каждый день' if 'everyday' in sel else 'Каждый день', callback_data='day_everyday')
    b.button(text='💾 Сохранить и далее', callback_data='days_done')
    b.adjust(4, 3, 1, 1)
    return b.as_markup()


def get_read_keyboard(books):
    b = InlineKeyboardBuilder()
    for x in books:
        b.button(text=f'📖 {x["title"][:30]} — {x["author"][:18]}', callback_data=f'read_{x["id"]}')
    b.button(text='⏭ Выберу позже', callback_data='read_later')
    b.adjust(1)
    return b.as_markup()


def get_rate_list_keyboard(books):
    b = InlineKeyboardBuilder()
    for x in books:
        b.button(text=f'⭐ {x["title"][:32]} — {x["author"][:16]}', callback_data=f'rate_{x["id"]}')
    b.adjust(1)
    return b.as_markup()


def get_rating_keyboard(bid):
    b = InlineKeyboardBuilder()
    b.row(*[InlineKeyboardButton(text=f'⭐{n}', callback_data=f'rating_{bid}_{n}') for n in (1, 2, 3, 4, 5)])
    b.row(InlineKeyboardButton(text='👍 Очень нравится', callback_data=f'rating_{bid}_5'),
          InlineKeyboardButton(text='👎 Не моё', callback_data=f'rating_{bid}_1'))
    return b.as_markup()


def more_keyboard():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text='📚 Добрать план до цели', callback_data='more_fill'))
    b.row(InlineKeyboardButton(text='🎯 +5 к цели и +5 книг', callback_data='more_g5'),
          InlineKeyboardButton(text='🎯 +10 к цели и +10 книг', callback_data='more_g10'))
    return b.as_markup()


def donate_keyboard():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text='⭐ 50', callback_data='donate_50'),
          InlineKeyboardButton(text='⭐ 100', callback_data='donate_100'),
          InlineKeyboardButton(text='⭐ 250', callback_data='donate_250'))
    if DONATE_URL:
        b.row(InlineKeyboardButton(text='💳 СБП / карта', url=DONATE_URL))
    return b.as_markup()


def edit_view(uid):
    page = EDIT_PAGE.get(uid, 0)
    books = get_user_books(uid)
    tp = max(1, (len(books) + EDIT_SIZE - 1) // EDIT_SIZE)
    page = max(0, min(page, tp - 1))
    EDIT_PAGE[uid] = page
    chunk = books[page * EDIT_SIZE:(page + 1) * EDIT_SIZE]
    lines = [f'✏️ Правка списка · стр. {page + 1}/{tp}', SEP]
    if not chunk:
        lines.append('Список пуст. /add или /more')
    for i, b in enumerate(chunk, start=page * EDIT_SIZE):
        d = dict(b)
        lines.append(f"{STATUS_ICON.get(d['status'], '')} {i + 1}. {d['title']} — {d['author']}")
    lines.append(SEP)
    lines.append('❌ удалить · 🔄 заменить · ✏️ страницы')
    b = InlineKeyboardBuilder()
    for bk in chunk:
        b.row(InlineKeyboardButton(text=f'❌ {bk["title"][:22]}', callback_data=f'edit_del_{bk["id"]}'),
              InlineKeyboardButton(text='🔄', callback_data=f'edit_rep_{bk["id"]}'),
              InlineKeyboardButton(text='✏️', callback_data=f'edit_pg_{bk["id"]}'))
    if tp > 1:
        b.row(InlineKeyboardButton(text='⬅️', callback_data='edit_prev'),
              InlineKeyboardButton(text=f'{page + 1}/{tp}', callback_data='edit_noop'),
              InlineKeyboardButton(text='➡️', callback_data='edit_next'))
    b.row(InlineKeyboardButton(text='✅ Готово', callback_data='edit_done'))
    return '\n'.join(lines), b.as_markup()


def nudge_view(u):
    en = u['nudge_enabled']; days = u['nudge_days'] or 2
    text = (f"🔔 «Вернись к книге»\n{SEP}\n"
            f"Сейчас: {'включено ✅' if en else 'выключено 🔕'}\n"
            f"Порог: {days} дн. без отметок.\n\n"
            f"Если не отмечаешь прогресс {days}+ дн., вечером (18–22 МСК) пришлю напоминание с текущей книгой и остатком страниц. Обычное напоминание в такие дни не дублируется.")
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text=('🔕 Выключить' if en else '🔔 Включить'), callback_data='nudge_toggle'))
    b.row(*[InlineKeyboardButton(text=(f'✅ {n} дн.' if n == days else f'{n} дн.'), callback_data=f'nudge_days_{n}') for n in (2, 3, 5, 7)])
    return text, b.as_markup()


async def notify_admin(text):
    if ADMIN_ID:
        try:
            await bot.send_message(ADMIN_ID, text)
        except Exception as e:
            logging.error(f'notify_admin: {e}')


async def search_books(query, max_results=10, start_index=0):
    url = 'https://www.googleapis.com/books/v1/volumes'
    params = {'q': query, 'maxResults': max_results, 'startIndex': start_index, 'langRestrict': 'ru'}
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as r:
                data = await r.json()
        out = []
        for it in data.get('items', []):
            v = it.get('volumeInfo', {})
            out.append({'title': v.get('title', 'Без названия'), 'author': ', '.join(v.get('authors', ['Неизвестно'])), 'pages': v.get('pageCount', 0)})
        return out
    except Exception as e:
        logging.error(f'Поиск: {e}'); return []


def favorite_hints(favorites):
    favs = [t.strip().lower() for t in favorites.split(',') if t.strip()]
    au, ge = set(), set()
    for b in SOURCES:
        tl = b['title'].lower()
        for f in favs:
            if f and (f in tl or tl in f):
                au.add(b['author']); ge.add(b['genre'])
    return au, ge


async def lookup_specific(title):
    res = await search_books(title, 1)
    if res:
        b = res[0]
    else:
        b = {'title': title, 'author': 'Неизвестно', 'pages': 0}
    b['genre'] = next((c['genre'] for c in SOURCES if c['title'].lower() == b['title'].lower()), '')
    return b


async def build_candidate_pool(genres, favorites, authors, goal, profile):
    fav_set = {t.strip().lower() for t in favorites.split(',') if t.strip()}
    author_list = [a.strip().lower() for a in authors.split(',') if a.strip()]
    fav_authors, fav_genres = favorite_hints(favorites)
    all_authors = fav_authors | {b['author'] for b in SOURCES if any(a in b['author'].lower() for a in author_list)}
    seen, pool = set(), []

    def add(b):
        k = b['title'].lower()
        if k not in seen and k not in fav_set and k not in profile['disliked_titles']:
            seen.add(k); pool.append(b)

    t0 = [b for b in SOURCES if b['author'] in all_authors]
    t1 = [b for b in SOURCES if b['genre'] in genres and b['genre'] in fav_genres]
    t2 = [b for b in SOURCES if b['genre'] in genres]
    t_classic = [b for b in SOURCES if b['genre'] == 'classic']
    t_modern = [b for b in SOURCES if b['genre'] == 'modern']
    t_religion = [b for b in SOURCES if b['genre'] == 'religion']
    t3 = [b for b in SOURCES if b['genre'] not in genres]
    for tier in (t0, t1, t2, t_classic, t_modern, t_religion, t3):
        random.shuffle(tier)
        for b in tier: add(b)
    for code in genres[:3]:
        for vi in (0, 1):
            for b in await search_books(GENRE_VARIANTS[code][vi], 10, vi * 10):
                b['genre'] = code; add(b)
            OFFSETS[(code, vi)] = vi * 10 + 10
    for a in author_list[:2]:
        for b in await search_books(f'inauthor:{a}', 10):
            b['genre'] = ''; add(b)
    pool.sort(key=lambda b: (-score_book(b, profile), random.random()))
    return pool


async def pick_new_books(uid, n, exclude=()):
    u = get_user(uid)
    if not u or n <= 0:
        return []
    profile = get_profile(uid)
    books = get_user_books(uid)
    genres = {b['genre'] for b in books if b['genre']} | profile['liked_genres'] | favorite_hints(u['favorites'] or '')[1]
    if not genres:
        genres = set(GENRES.keys())
    pool = await build_candidate_pool(list(genres), u['favorites'] or '', '', max(n * 3, 12), profile)
    taken = {b['title'].lower() for b in books} | {t.lower() for t in exclude}
    return [b for b in pool if b['title'].lower() not in taken][:n]


async def generate_extra(uid, n):
    new = await pick_new_books(uid, n)
    conn = get_connection(); cur = conn.cursor()
    for b in new:
        cur.execute('INSERT INTO user_books (user_id, title, author, genre, total_pages, status) VALUES (?, ?, ?, ?, ?, ?)',
                    (uid, b['title'], b['author'], b.get('genre', ''), b.get('pages', 0), 'want_to_read'))
    conn.commit(); conn.close()
    return len(new)


async def fetch_more(state, genre_code=None):
    data = await state.get_data()
    genres = data.get('genres', []); pool = data.get('candidates', [])
    seen = {b['title'].lower() for b in pool}
    codes = [genre_code] if genre_code in GENRES else genres[:1]
    added = 0
    for code in codes:
        for vi in range(4):
            key = (code, vi); start = OFFSETS.get(key, vi * 10)
            for b in await search_books(GENRE_VARIANTS[code][vi], 10, start):
                k = b['title'].lower()
                if k not in seen:
                    seen.add(k); b['genre'] = code; pool.append(b); added += 1
            OFFSETS[key] = start + 10
            if added >= 10: break
    await state.update_data(candidates=pool)
    return added


async def suggest_batch(uid, profile, genres):
    out, seen = [], {b['title'].lower() for b in get_user_books(uid)}
    for code in list(genres)[:3]:
        for vi in range(4):
            key = (code, vi); start = OFFSETS.get(key, vi * 10)
            for b in await search_books(GENRE_VARIANTS[code][vi], 10, start):
                k = b['title'].lower()
                if k not in seen and k not in profile['disliked_titles']:
                    seen.add(k); b['genre'] = code; out.append(b)
            OFFSETS[key] = start + 10
            if len(out) >= 8: break
        if len(out) >= 8: break
    out.sort(key=lambda b: (-score_book(b, profile), random.random()))
    SUGGEST_CACHE[uid] = out
    return out


def pick_replacement(pool, plan, rejected, genre, profile):
    taken = {b['title'].lower() for b in plan} | {t.lower() for t in rejected} | profile['disliked_titles']
    avail = [b for b in pool if b['title'].lower() not in taken and score_book(b, profile) > -4]
    avail.sort(key=lambda b: (-score_book(b, profile), random.random()))
    if genre:
        same = [b for b in avail if b.get('genre') == genre]
        if same: return same[0]
    return avail[0] if avail else None


async def start_onboarding(message, state):
    await state.clear()
    n = people_count()
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=f'👥 Кто уже в боте ({n})', callback_data='ppl_public'))
    await message.answer(
        f'👋 Привет! Нас уже {n} 📚\nЯ помогу читать осознанно в 2027.\n\n'
        f'1️⃣ Какие 3-5 книг тебе больше всего понравились? (через запятую)\n\n'
        f'Загляни, кто уже с нами 👇',
        reply_markup=kb.as_markup())
    await state.set_state(OnboardingState.waiting_for_favorites)


async def ask_genres(message, state):
    await message.answer('🎭 Какие жанры добить в список?\nОтметь несколько (есть 🆕 современная и 🕊 религия), потом «Готово»:', reply_markup=get_genres_keyboard([]))
    await state.set_state(OnboardingState.choosing_genres)


async def do_add(message: Message, query: str):
    uid = message.from_user.id
    if not get_user(uid):
        await message.answer('Сначала /start.'); return
    if not query:
        await message.answer('Напиши название книги.'); return
    await message.answer('🔍 Ищу в интернете...')
    res = await search_books(query, 1)
    book = res[0] if res else {'title': query, 'author': 'Неизвестно', 'pages': 0}
    genre = next((b['genre'] for b in SOURCES if b['title'].lower() == book['title'].lower()), '')
    conn = get_connection(); cur = conn.cursor()
    cur.execute('INSERT INTO user_books (user_id, title, author, genre, total_pages, status) VALUES (?, ?, ?, ?, ?, ?)',
                (uid, book['title'], book['author'], genre, book.get('pages', 0), 'want_to_read'))
    conn.commit(); conn.close()
    await message.answer(f"📌 Добавил: {book['title']} — {book['author']}\n\nПроверь: /plan", reply_markup=MAIN_KB)


HELP = ('\n\nКоманды (или кнопки внизу):\n/choose — что читать\n/reading — читаю сейчас\n/progress — отметить страницы\n'
        '/bookmark — фото-закладка (или просто пришли фото)\n/where — где остановился\n/edit — править список\n'
        '/stats — статистика\n/digest — дайджест за неделю\n/streak — серия дней\n/top — рейтинг\n/more — добавить книги\n'
        '/people — люди в боте (добавить в друзья)\n/recs — рекомендации друзей\n/year — годовой отчёт\n'
        '/nudge — «вернись к книге»\n/rate — оценить книгу\n/suggest — подобрать новое\n/add Название — добавить\n'
        '/plan — план\n/export — файл со списком\n/friends — мои друзья\n/feed — лента друзей\n'
        '/report — сообщить о проблеме\n/donate — поддержать проект\n/myid — мой id\n/help — список команд\n/reset — заново')


@dp.message(Command('start'))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    u = get_user(uid)
    if u:
        conn = get_connection(); cur = conn.cursor()
        cur.execute('UPDATE users SET username = ?, first_name = ? WHERE id = ?',
                    (message.from_user.username or '', message.from_user.first_name or 'Друг', uid))
        conn.commit(); conn.close()
        head = f'👥 Нас уже {people_count()} 📚 · жми «👥 Люди в боте»\n\n'
        await message.answer(head + build_plan_text(u, get_user_books(uid)) + top_preview(uid) + HELP, reply_markup=MAIN_KB)
    else:
        await start_onboarding(message, state)


@dp.message(Command('menu'))
async def cmd_menu(message: Message):
    await message.answer('⌨️ Главное меню внизу. «⚙️ Ещё» — все команды.', reply_markup=MAIN_KB)


@dp.message(Command('astats'))
async def cmd_astats(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer('Команда только для разработчика.'); return
    await message.answer(admin_stats_text(), reply_markup=admin_keyboard())


@dp.callback_query(F.data.startswith('astats_'))
async def astats_switch(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer('Только для разработчика'); return
    action = callback.data.split('_')[1]
    if action == 'reports':
        txt = admin_reports_text()
    elif action == 'donates':
        txt = admin_donates_text()
    elif action == 'top':
        txt = top_text(ADMIN_ID, 7, 'all')
    elif action == 'users':
        txt = admin_users_text()
    else:
        txt = admin_stats_text()
    await callback.message.edit_text(txt, reply_markup=admin_keyboard())
    await callback.answer()


@dp.message(Command('digest'))
async def cmd_digest(message: Message):
    txt = digest_text(message.from_user.id)
    if not txt: await message.answer('Напиши /start.'); return
    await message.answer(txt)


@dp.message(Command('people'))
async def cmd_people(message: Message):
    uid = message.from_user.id
    if not get_user(uid): await message.answer('Сначала /start.'); return
    PEOPLE_PAGE[uid] = 0
    text, kb = people_view(uid, 0)
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data == 'ppl_public')
async def ppl_public(callback: CallbackQuery):
    uid = callback.from_user.id
    text, kb = people_view(uid, 0, allow_add=False)
    await callback.message.answer(text, reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data.startswith('ppl_add_'))
async def ppl_add(callback: CallbackQuery):
    uid = callback.from_user.id
    fid = int(callback.data.split('_')[2])
    if not get_user(uid):
        await callback.answer('Сначала пройди /start'); return
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT id FROM friends WHERE user_id = ? AND friend_id = ?', (uid, fid))
    if cur.fetchone():
        conn.close()
        await callback.answer('Уже в друзьях')
    else:
        cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (uid, fid))
        conn.commit(); conn.close()
        if grant_achievement(uid, 'first_friend'):
            t, d = ACHIEVEMENTS['first_friend']
            try:
                await callback.message.answer(f'{t}\n{d}')
            except Exception:
                pass
        await callback.answer('Добавлен в друзья 🤝')
    text, kb = people_view(uid, PEOPLE_PAGE.get(uid, 0))
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass


@dp.callback_query(F.data.in_({'ppl_prev', 'ppl_next', 'ppl_noop'}))
async def ppl_nav(callback: CallbackQuery):
    uid = callback.from_user.id
    if callback.data == 'ppl_prev':
        PEOPLE_PAGE[uid] = max(0, PEOPLE_PAGE.get(uid, 0) - 1)
    elif callback.data == 'ppl_next':
        PEOPLE_PAGE[uid] = PEOPLE_PAGE.get(uid, 0) + 1
    text, kb = people_view(uid, PEOPLE_PAGE.get(uid, 0))
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await callback.answer()


@dp.message(Command('report'))
async def cmd_report(message: Message, state: FSMContext):
    await state.set_state(ReportState.waiting)
    await message.answer('🛠 Опиши, что не работает или что улучшить. Можно приложить фото/скриншот. Я передам разработчику.')


@dp.message(ReportState.waiting, F.photo)
async def report_photo(message: Message, state: FSMContext):
    text = message.caption or '(скриншот без текста)'
    conn = get_connection(); cur = conn.cursor()
    cur.execute('INSERT INTO reports (user_id, username, text) VALUES (?, ?, ?)',
                (message.from_user.id, message.from_user.username or '', text))
    conn.commit()
    cur.execute('SELECT MAX(id) AS i FROM reports WHERE user_id = ?', (message.from_user.id,))
    rid = cur.fetchone()['i']; conn.close()
    await state.clear()
    await notify_admin(f'🛠 Жалоба #{rid} от {message.from_user.first_name} (@{message.from_user.username or "—"}, id {message.from_user.id}):\n{text}')
    if ADMIN_ID:
        try:
            await bot.send_photo(ADMIN_ID, message.photo[-1].file_id, caption=f'🛠 Жалоба #{rid}')
        except Exception as e:
            logging.error(e)
    await message.answer(f'✅ Спасибо! Обращение #{rid} передано разработчику. Ответ придёт сюда.', reply_markup=MAIN_KB)


@dp.message(ReportState.waiting)
async def report_text(message: Message, state: FSMContext):
    if not message.text: return
    conn = get_connection(); cur = conn.cursor()
    cur.execute('INSERT INTO reports (user_id, username, text) VALUES (?, ?, ?)',
                (message.from_user.id, message.from_user.username or '', message.text))
    conn.commit()
    cur.execute('SELECT MAX(id) AS i FROM reports WHERE user_id = ?', (message.from_user.id,))
    rid = cur.fetchone()['i']; conn.close()
    await state.clear()
    await notify_admin(f'🛠 Жалоба #{rid} от {message.from_user.first_name} (@{message.from_user.username or "—"}, id {message.from_user.id}):\n{message.text}')
    await message.answer(f'✅ Спасибо! Обращение #{rid} передано разработчику. Ответ придёт сюда.', reply_markup=MAIN_KB)


@dp.message(Command('reports'))
async def cmd_reports(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer('Команда только для разработчика.'); return
    await message.answer(admin_reports_text())


@dp.message(Command('reply'))
async def cmd_reply(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer('Команда только для разработчика.'); return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        await message.answer('Формат: /reply <id> <текст>'); return
    rid = int(parts[1]); txt = parts[2]
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT user_id FROM reports WHERE id = ?', (rid,))
    row = cur.fetchone()
    if not row:
        conn.close(); await message.answer('Обращение не найдено.'); return
    cur.execute('UPDATE reports SET answered = 1 WHERE id = ?', (rid,))
    conn.commit(); conn.close()
    try:
        await bot.send_message(row['user_id'], f'💬 Ответ разработчика по обращению #{rid}:\n{txt}')
        await message.answer(f'✅ Ответ отправлен по #{rid}.')
    except Exception as e:
        await message.answer(f'Не удалось отправить: {e}')


@dp.message(Command('donate'))
async def cmd_donate(message: Message):
    await message.answer(
        '💛 Проект бесплатный и развивается на энтузиазме.\n'
        'Если бот помогает тебе читать больше — можно добровольно поддержать:\n'
        '⭐ Telegram Stars (оплата внутри Telegram) или по ссылке ниже.\n'
        'Спасибо, что ты с нами! 📚',
        reply_markup=donate_keyboard())


@dp.callback_query(F.data.startswith('donate_'))
async def donate_invoice(callback: CallbackQuery):
    amount = int(callback.data.split('_')[1])
    await callback.message.answer_invoice(
        title='Поддержка книжного бота',
        description='Добровольное пожертвование на развитие проекта',
        payload=f'donate_{callback.from_user.id}_{amount}',
        provider_token='',
        currency='XTR',
        prices=[LabeledPrice(label='Пожертвование', amount=amount)])
    await callback.answer()


@dp.pre_checkout_query()
async def pre_checkout(q):
    await q.answer(ok=True)


@dp.message(F.successful_payment)
async def successful_payment(message: Message):
    sp = message.successful_payment
    conn = get_connection(); cur = conn.cursor()
    cur.execute('INSERT INTO donations (user_id, username, amount, currency) VALUES (?, ?, ?, ?)',
                (message.from_user.id, message.from_user.username or '', sp.total_amount, sp.currency))
    conn.commit(); conn.close()
    await message.answer('💛 Огромное спасибо за поддержку! Ты помогаешь проекту расти. 📚', reply_markup=MAIN_KB)
    await notify_admin(f'💰 Донат: {sp.total_amount} {sp.currency} от {message.from_user.first_name} (@{message.from_user.username or "—"}, id {message.from_user.id})')


@dp.message(Command('edit'))
async def cmd_edit(message: Message):
    uid = message.from_user.id
    if not get_user(uid): await message.answer('Напиши /start.'); return
    EDIT_PAGE[uid] = 0
    text, kb = edit_view(uid)
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith('edit_del_'))
async def edit_del(callback: CallbackQuery):
    uid = callback.from_user.id
    bid = int(callback.data.split('_')[2])
    conn = get_connection(); cur = conn.cursor()
    cur.execute('DELETE FROM user_books WHERE id = ? AND user_id = ?', (bid, uid))
    conn.commit(); conn.close()
    text, kb = edit_view(uid)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer('Удалено 🗑')


@dp.callback_query(F.data.startswith('edit_rep_'))
async def edit_rep(callback: CallbackQuery):
    uid = callback.from_user.id
    bid = int(callback.data.split('_')[2])
    books = get_user_books(uid)
    new = await pick_new_books(uid, 1, exclude=[b['title'] for b in books])
    if not new:
        await callback.answer('Не нашёл замену'); return
    nb = new[0]
    conn = get_connection(); cur = conn.cursor()
    cur.execute('UPDATE user_books SET title = ?, author = ?, genre = ?, total_pages = ?, current_page = 0, status = ?, finished_at = ?, bookmark_file_id = ?, bookmark_page = 0 WHERE id = ? AND user_id = ?',
                (nb['title'], nb['author'], nb.get('genre', ''), nb.get('pages', 0), 'want_to_read', '', '', bid, uid))
    conn.commit(); conn.close()
    text, kb = edit_view(uid)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer(f'Заменил на: {nb["title"][:30]}')


@dp.callback_query(F.data.startswith('edit_pg_'))
async def edit_pg(callback: CallbackQuery, state: FSMContext):
    bid = int(callback.data.split('_')[2])
    await state.update_data(pages_id=bid)
    await state.set_state(PagesState.waiting)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('✏️ Введи количество страниц в твоём издании (число):')
    await callback.answer()


@dp.callback_query(F.data.in_({'edit_prev', 'edit_next', 'edit_noop', 'edit_done'}))
async def edit_nav(callback: CallbackQuery):
    uid = callback.from_user.id
    if callback.data == 'edit_done':
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer('Готово ✅'); return
    if callback.data == 'edit_prev':
        EDIT_PAGE[uid] = max(0, EDIT_PAGE.get(uid, 0) - 1)
    elif callback.data == 'edit_next':
        EDIT_PAGE[uid] = EDIT_PAGE.get(uid, 0) + 1
    text, kb = edit_view(uid)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@dp.message(Command('recs'))
async def cmd_recs(message: Message):
    uid = message.from_user.id
    conn = get_connection(); cur = conn.cursor()
    cur.execute('''SELECT f.title, f.author, f.genre, f.rating, f.note, u.first_name
                   FROM feedback f
                   JOIN friends fr ON fr.friend_id = f.user_id
                   JOIN users u ON u.id = f.user_id
                   WHERE fr.user_id = ? AND f.rating >= 4
                   ORDER BY f.rating DESC, f.id DESC LIMIT 10''', (uid,))
    rows = cur.fetchall(); conn.close()
    if not rows:
        await message.answer('Пока друзья ничего не рекомендовали (оценки ⭐4–5). Добавь друзей: /people'); return
    RECS_CACHE[uid] = [dict(r) for r in rows]
    lines = ['👥 Что рекомендуют друзья', SEP]
    b = InlineKeyboardBuilder()
    for i, r in enumerate(rows):
        lines.append(f"👤 {r['first_name']}: «{r['title']}» — {r['author']} ⭐{r['rating']}")
        if r['note']:
            lines.append(f"   💬 {r['note']}")
        b.row(InlineKeyboardButton(text=f'➕ {r["title"][:30]}', callback_data=f'rec_add_{i}'))
    await message.answer('\n'.join(lines), reply_markup=b.as_markup())


@dp.callback_query(F.data.startswith('rec_add_'))
async def rec_add(callback: CallbackQuery):
    uid = callback.from_user.id
    i = int(callback.data.split('_')[2])
    lst = RECS_CACHE.get(uid, [])
    if i >= len(lst): await callback.answer('Устарело'); return
    r = lst[i]
    conn = get_connection(); cur = conn.cursor()
    cur.execute('INSERT INTO user_books (user_id, title, author, genre, total_pages, status) VALUES (?, ?, ?, ?, ?, ?)',
                (uid, r['title'], r['author'], r.get('genre', ''), 0, 'want_to_read'))
    conn.commit(); conn.close()
    await callback.answer(f'Добавил: {r["title"][:30]}')


@dp.message(Command('more'))
async def cmd_more(message: Message):
    u = get_user(message.from_user.id)
    if not u: await message.answer('Напиши /start.'); return
    books = get_user_books(u['id'])
    await message.answer(
        f'📚 Сейчас в плане: {len(books)} книг, цель: {u["goal_books"]}.\n'
        'Можно добрать план до цели или увеличить цель и добавить ещё книг:',
        reply_markup=more_keyboard())


@dp.callback_query(F.data == 'more_fill')
async def more_fill(callback: CallbackQuery):
    uid = callback.from_user.id
    u = get_user(uid)
    if not u: await callback.answer('Нет профиля'); return
    need = (u['goal_books'] or 12) - len(get_user_books(uid))
    if need <= 0:
        await callback.answer('План уже не меньше цели 🙂'); return
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f'🔍 Добираю {need} книг...')
    n = await generate_extra(uid, need)
    await callback.message.answer(f'📚 Добавил {n} книг. Смотри /plan')
    await callback.answer()


@dp.callback_query(F.data.in_({'more_g5', 'more_g10'}))
async def more_goal(callback: CallbackQuery):
    uid = callback.from_user.id
    u = get_user(uid)
    if not u: await callback.answer('Нет профиля'); return
    add = 5 if callback.data == 'more_g5' else 10
    newgoal = (u['goal_books'] or 12) + add
    conn = get_connection(); cur = conn.cursor()
    cur.execute('UPDATE users SET goal_books = ? WHERE id = ?', (newgoal, uid))
    conn.commit(); conn.close()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f'🎯 Цель теперь {newgoal}. Добавляю {add} книг...')
    n = await generate_extra(uid, add)
    await callback.message.answer(f'📚 Добавил {n} книг. Смотри /plan')
    await callback.answer()


@dp.message(Command('top'))
async def cmd_top(message: Message):
    uid = message.from_user.id
    if not get_user(uid): await message.answer('Напиши /start.'); return
    await message.answer(top_text(uid, 30, 'friends'), reply_markup=top_keyboard(30, 'friends'))


@dp.callback_query(F.data.startswith('top_'))
async def top_switch(callback: CallbackQuery):
    parts = callback.data.split('_')
    days = int(parts[1]); scope = parts[2]
    uid = callback.from_user.id
    await callback.message.edit_text(top_text(uid, days, scope), reply_markup=top_keyboard(days, scope))
    await callback.answer()


@dp.message(Command('help'))
async def cmd_help(message: Message):
    lines = ['📖 Команды бота:', SEP]
    for c, d in COMMANDS:
        lines.append(f'/{c} — {d}')
    lines.append(SEP)
    lines.append('Подсказка: нажми «Меню» или введи / — список появится сам.')
    msg = await message.answer('\n'.join(lines))
    if message.chat.type == 'private':
        try:
            await bot.pin_chat_message(chat_id=message.chat.id, message_id=msg.message_id, disable_notification=True)
        except Exception as e:
            logging.warning(f'pin: {e}')


@dp.message(Command('plan'))
async def cmd_plan(message: Message):
    u = get_user(message.from_user.id)
    if not u: await message.answer('Напиши /start.'); return
    await message.answer(build_plan_text(u, get_user_books(u['id'])))


@dp.message(Command('stats'))
async def cmd_stats(message: Message):
    txt = stats_text(message.from_user.id)
    if not txt: await message.answer('Напиши /start.'); return
    await message.answer(txt)


@dp.message(Command('year'))
async def cmd_year(message: Message):
    uid = message.from_user.id
    txt = year_report(uid)
    if not txt: await message.answer('Напиши /start.'); return
    await message.answer(txt)
    doc = BufferedInputFile(txt.encode('utf-8'), filename=f'year_report_{msk_today().year}.txt')
    await message.answer_document(doc, caption='🏁 Годовой отчёт файлом — сохрани или поделись!')


@dp.message(Command('streak'))
async def cmd_streak(message: Message):
    uid = message.from_user.id
    if not get_user(uid): await message.answer('Напиши /start.'); return
    streak, best = get_streak(uid)
    m = max(streak, best)
    nxt = next((n for n in (3, 7, 30) if n > m), None)
    fires = '🔥' * min(streak, 10) if streak > 0 else '🌱'
    lines = [f'{fires} Серия: {streak} дн. подряд', SEP, f'🏆 Рекорд: {best} дн.']
    if nxt:
        lines.append(f'🎯 До ачивки «{nxt} дн.»:')
        lines.append(progress_bar(m, nxt, 10))
    lines.append('Продли сегодня: /progress' if streak > 0 else 'Начни сегодня: /choose → /progress')
    await message.answer('\n'.join(lines))


@dp.message(Command('nudge'))
async def cmd_nudge(message: Message):
    u = get_user(message.from_user.id)
    if not u: await message.answer('Напиши /start.'); return
    text, kb = nudge_view(u)
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data == 'nudge_toggle')
async def nudge_toggle(callback: CallbackQuery):
    uid = callback.from_user.id
    u = get_user(uid)
    if not u: await callback.answer('Нет профиля'); return
    new = 0 if u['nudge_enabled'] else 1
    conn = get_connection(); cur = conn.cursor()
    cur.execute('UPDATE users SET nudge_enabled = ? WHERE id = ?', (new, uid))
    conn.commit(); conn.close()
    text, kb = nudge_view(get_user(uid))
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer('Сохранено ✅')


@dp.callback_query(F.data.startswith('nudge_days_'))
async def nudge_days(callback: CallbackQuery):
    uid = callback.from_user.id
    n = int(callback.data.split('_')[2])
    conn = get_connection(); cur = conn.cursor()
    cur.execute('UPDATE users SET nudge_days = ? WHERE id = ?', (n, uid))
    conn.commit(); conn.close()
    text, kb = nudge_view(get_user(uid))
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer(f'Порог: {n} дн. ✅')


async def _save_bookmark(message: Message, bid: int):
    fid = message.photo[-1].file_id
    caption = message.caption or ''
    try:
        page = int(caption.strip())
    except ValueError:
        page = 0
    conn = get_connection(); cur = conn.cursor()
    cur.execute('UPDATE user_books SET bookmark_file_id = ?, bookmark_page = ?, bookmark_note = ? WHERE id = ? AND user_id = ?',
                (fid, page, caption, bid, message.from_user.id))
    cur.execute('SELECT * FROM user_books WHERE id = ?', (bid,))
    bk = cur.fetchone(); conn.commit(); conn.close()
    await message.answer('🔖 Закладка сохранена!\n' + book_card(bk) + '\n\nВернуться: /where')


@dp.message(Command('bookmark'))
async def cmd_bookmark(message: Message, state: FSMContext):
    uid = message.from_user.id
    books = [b for b in get_user_books(uid) if b['status'] == 'reading']
    if not books:
        await message.answer('Сначала выбери книгу: /choose'); return
    if len(books) == 1:
        await state.update_data(bm_id=books[0]['id'])
        await state.set_state(BookmarkState.waiting_photo)
        await message.answer(f"🔖 Пришли фото страницы, где остановился в «{books[0]['title']}».\nПодпись к фото = номер страницы (необязательно).")
    else:
        b = InlineKeyboardBuilder()
        for x in books:
            b.button(text=f'🔖 {x["title"][:30]}', callback_data=f'bm_pick_{x["id"]}')
        b.adjust(1)
        await state.set_state(BookmarkState.choosing_book)
        await message.answer('Для какой книги закладка?', reply_markup=b.as_markup())


@dp.callback_query(BookmarkState.choosing_book, F.data.startswith('bm_pick_'))
async def bm_pick(callback: CallbackQuery, state: FSMContext):
    bid = int(callback.data.split('_')[2])
    await state.update_data(bm_id=bid)
    await state.set_state(BookmarkState.waiting_photo)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('🔖 Пришли фото страницы, где остановился. Подпись = номер страницы (необязательно).')
    await callback.answer()


@dp.message(BookmarkState.waiting_photo, F.photo)
async def bm_save(message: Message, state: FSMContext):
    data = await state.get_data()
    bid = data.get('bm_id')
    if not bid:
        await state.clear(); return
    await state.clear()
    await _save_bookmark(message, bid)


@dp.message(BookmarkState.waiting_photo)
async def bm_notphoto(message: Message):
    await message.answer('Пришли именно фото страницы 📷 (или /choose чтобы сменить книгу).')


@dp.message(Command('where'))
async def cmd_where(message: Message):
    uid = message.from_user.id
    books = [b for b in get_user_books(uid) if b['status'] == 'reading' and b['bookmark_file_id']]
    if not books:
        await message.answer('Закладок пока нет. Сохрани: /bookmark или просто пришли фото страницы.'); return
    for b in books:
        cap = f"🔖 «{b['title']}» — {b['author']}\nСтраница: {b['bookmark_page'] or '?'}"
        if b['bookmark_note'] and not str(b['bookmark_note']).isdigit():
            cap += f"\n{b['bookmark_note']}"
        await message.answer_photo(photo=b['bookmark_file_id'], caption=cap)


@dp.message(F.photo)
async def auto_bookmark(message: Message, state: FSMContext):
    if await state.get_state():
        return
    uid = message.from_user.id
    books = [b for b in get_user_books(uid) if b['status'] == 'reading']
    if not books:
        await message.answer('📷 Фото получил, но сначала выбери книгу: /choose')
        return
    if len(books) > 1:
        b = InlineKeyboardBuilder()
        for x in books:
            b.button(text=f'🔖 {x["title"][:30]}', callback_data=f'bm_pick_{x["id"]}')
        b.adjust(1)
        await state.set_state(BookmarkState.choosing_book)
        await message.answer('📷 Для какой книги закладка?', reply_markup=b.as_markup())
        return
    await _save_bookmark(message, books[0]['id'])


@dp.message(Command('feed'))
async def cmd_feed(message: Message):
    uid = message.from_user.id
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT f.friend_id, u.first_name FROM friends f JOIN users u ON u.id = f.friend_id WHERE f.user_id = ?', (uid,))
    rows = cur.fetchall(); conn.close()
    if not rows:
        await message.answer('Пока нет друзей. Открой /people и добавь кого-нибудь из участников бота.'); return
    parts = ['👥 Лента друзей', SEP]
    for r in rows:
        fb = get_user_books(r['friend_id'])
        reading = [b for b in fb if b['status'] == 'reading']
        finished = sorted([b for b in fb if b['status'] == 'finished'], key=lambda x: str(x['finished_at'] or ''), reverse=True)
        parts.append(f"👤 {r['first_name']}")
        if reading:
            b = reading[0]
            parts.append(f"📖 читает: «{b['title']}» " + progress_bar(b['current_page'], b['total_pages'], 8))
        if finished:
            b = finished[0]
            parts.append(f"✅ прочитал: «{b['title']}» ({str(b['finished_at'] or '')[:10]})")
        if not reading and not finished:
            parts.append('пока тишина 🌱')
        parts.append(SEP)
    await message.answer('\n'.join(parts))


@dp.message(Command('export'))
async def cmd_export(message: Message):
    uid = message.from_user.id
    u = get_user(uid)
    if not u: await message.answer('Сначала /start.'); return
    books = get_user_books(uid)
    lines = ['МОЙ ПЛАН ЧТЕНИЯ НА 2027', '=' * 30, '', stats_text(uid), '', 'СПИСОК КНИГ:']
    for i, b in enumerate(books, 1):
        d = dict(b)
        bar = progress_bar(d.get('current_page'), d.get('total_pages'), 10)
        lines.append(f"{i}. {d['title']} — {d['author']} [{STATUS_LABEL.get(d.get('status'), d.get('status'))}] {d.get('current_page') or 0}/{d.get('total_pages') or '?'} стр.")
        if bar:
            lines.append('   ' + bar)
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT code FROM achievements WHERE user_id = ? ORDER BY id', (uid,))
    achs = cur.fetchall(); conn.close()
    lines += ['', 'АЧИВКИ:']
    if achs:
        for r in achs:
            lines.append('🏅 ' + ACHIEVEMENTS.get(r['code'], ('Ачивка', ''))[0])
    else:
        lines.append('пока нет')
    text = '\n'.join(lines)
    doc = BufferedInputFile(text.encode('utf-8'), filename='my_books_2027.txt')
    await message.answer_document(doc, caption='📄 Твой план и прогресс. Сохрани или поделись с друзьями!')


@dp.message(Command('myid'))
async def cmd_myid(message: Message):
    uname = message.from_user.username or ''
    await message.answer(f"🆔 Твой id: {message.from_user.id}\nUsername: {'@' + uname if uname else 'не задан'}\n"
                         f"Друг может добавить тебя: /addfriend {uname or message.from_user.id}")


@dp.message(Command('addfriend'))
async def cmd_addfriend(message: Message):
    uid = message.from_user.id
    if not get_user(uid): await message.answer('Сначала /start.'); return
    arg = message.text.partition(' ')[2].strip().lstrip('@')
    if not arg: await message.answer('Формат: /addfriend @username или /addfriend id. Или проще: /people'); return
    conn = get_connection(); cur = conn.cursor()
    if arg.isdigit():
        cur.execute('SELECT * FROM users WHERE id = ?', (int(arg),))
    else:
        cur.execute('SELECT * FROM users WHERE lower(username) = ?', (arg.lower(),))
    friend = cur.fetchone()
    if not friend:
        conn.close(); await message.answer('Не нашёл такого пользователя. Попробуй /people — там все участники бота.'); return
    fid = friend['id']
    if fid == uid:
        conn.close(); await message.answer('Это ты 🙂'); return
    cur.execute('SELECT id FROM friends WHERE user_id = ? AND friend_id = ?', (uid, fid))
    if cur.fetchone():
        conn.close(); await message.answer('Уже в друзьях.'); return
    cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (uid, fid))
    conn.commit(); conn.close()
    await message.answer(f"🤝 Добавил: {friend['first_name']}. Смотри /friends, /feed и /recs")
    if grant_achievement(uid, 'first_friend'):
        t, d = ACHIEVEMENTS['first_friend']
        await message.answer(f'{t}\n{d}')


@dp.message(Command('friends'))
async def cmd_friends(message: Message):
    uid = message.from_user.id
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT f.friend_id, u.first_name, u.username FROM friends f JOIN users u ON u.id = f.friend_id WHERE f.user_id = ?', (uid,))
    rows = cur.fetchall(); conn.close()
    if not rows:
        await message.answer('Пока нет друзей. Открой /people — там все, кто добавил бота, и добавь кого-нибудь в один тап.'); return
    b = InlineKeyboardBuilder()
    for r in rows:
        label = f"👤 {r['first_name']}" + (f" (@{r['username']})" if r['username'] else '')
        b.button(text=label[:40], callback_data=f'friend_{r["friend_id"]}')
    b.adjust(1)
    await message.answer('🤝 Друзья (нажми — прогресс; /feed — лента; /recs — рекомендации; /top — рейтинг):', reply_markup=b.as_markup())


@dp.callback_query(F.data.startswith('friend_'))
async def friend_stats(callback: CallbackQuery):
    fid = int(callback.data.split('_')[1])
    txt = stats_text(fid)
    if not txt: await callback.answer('Нет данных'); return
    await callback.message.answer(txt)
    await callback.answer()


@dp.message(Command('progress'))
async def cmd_progress(message: Message, state: FSMContext):
    uid = message.from_user.id
    books = [b for b in get_user_books(uid) if b['status'] == 'reading']
    if not books:
        await message.answer('Сейчас ты ничего не читаешь. Выбери книгу: /choose'); return
    if len(books) == 1:
        await state.update_data(prog_id=books[0]['id'])
        await message.answer(book_card(books[0]) + '\n\nСколько страниц прочитал сегодня? (например: 20)')
        await state.set_state(ProgressState.waiting_pages)
    else:
        b = InlineKeyboardBuilder()
        for x in books:
            b.button(text=f'📈 {x["title"][:30]}', callback_data=f'prog_{x["id"]}')
        b.adjust(1)
        await message.answer('Какую книгу обновим?', reply_markup=b.as_markup())
        await state.set_state(ProgressState.waiting_pages)


@dp.callback_query(ProgressState.waiting_pages, F.data.startswith('prog_'))
async def prog_pick(callback: CallbackQuery, state: FSMContext):
    bid = int(callback.data.split('_')[1])
    await state.update_data(prog_id=bid)
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT * FROM user_books WHERE id = ?', (bid,))
    bk = cur.fetchone(); conn.close()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(book_card(bk) + '\n\nСколько страниц прочитал сегодня?')
    await callback.answer()


@dp.message(ProgressState.waiting_pages)
async def prog_save(message: Message, state: FSMContext):
    if not message.text: return
    try:
        pages = int(message.text.strip())
        if pages < 0: raise ValueError
    except ValueError:
        await message.answer('Введи число страниц.'); return
    data = await state.get_data()
    bid = data.get('prog_id')
    if not bid: await state.clear(); return
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT current_page, total_pages, title, author, genre, status, finished_at FROM user_books WHERE id = ?', (bid,))
    row = cur.fetchone()
    if not row: conn.close(); await state.clear(); return
    new_page = row['current_page'] + pages
    total = row['total_pages']
    status = 'reading'
    finished_at = row['finished_at'] or ''
    if total > 0 and new_page >= total:
        new_page = total; status = 'finished'
        finished_at = msk_now().strftime('%Y-%m-%d %H:%M:%S')
    cur.execute('UPDATE user_books SET current_page = ?, status = ?, finished_at = ? WHERE id = ?', (new_page, status, finished_at, bid))
    conn.commit(); conn.close()
    await state.clear()
    uid = message.from_user.id
    log_reading(uid, pages)
    new_achs = check_achievements(uid)
    streak, _ = get_streak(uid)
    bar = progress_bar(new_page, total)
    if status == 'finished':
        head = f"🎉 Книга прочитана!\n«{row['title']}» — {row['author']}"
    else:
        head = f'📈 +{pages} стр. → {new_page}/{total or "?"}'
    lines = [head, SEP]
    if bar:
        lines.append(bar)
    lines.append(f'🔥 Серия: {streak} дн. подряд')
    await message.answer('\n'.join(lines))
    for code in new_achs:
        t, d = ACHIEVEMENTS.get(code, ('🏅 Ачивка!', ''))
        await message.answer(f'{t}\n{d}')
    if status == 'finished':
        await state.update_data(rate_id=bid, rate_title=row['title'], rate_author=row['author'], rate_genre=row['genre'])
        await state.set_state(RatingState.choosing_book)
        await message.answer('📝 Оставь отзыв о прочитанной книге — это поможет подборкам и друзьям:', reply_markup=get_rating_keyboard(bid))
        u = get_user(uid)
        allb = get_user_books(uid)
        unread = [b for b in allb if b['status'] != 'finished']
        fin_count = len([b for b in allb if b['status'] == 'finished'])
        if not unread or fin_count >= (u['goal_books'] or 12):
            await message.answer('🎉 Лимит прочитан! Добавить ещё книг?', reply_markup=more_keyboard())


@dp.message(Command('reset'))
async def cmd_reset(message: Message, state: FSMContext):
    uid = message.from_user.id
    conn = get_connection(); cur = conn.cursor()
    cur.execute('DELETE FROM user_books WHERE user_id = ?', (uid,))
    cur.execute('DELETE FROM users WHERE id = ?', (uid,))
    conn.commit(); conn.close()
    await message.answer('🔄 Настройки сброшены (оценки, ачивки и серия сохранены). Настраиваем заново!')
    await start_onboarding(message, state)


@dp.message(Command('add'))
async def cmd_add(message: Message):
    q = message.text.partition(' ')[2].strip()
    await do_add(message, q)


@dp.message(AddState.waiting_title)
async def add_title(message: Message, state: FSMContext):
    if not message.text: return
    await state.clear()
    await do_add(message, message.text.strip())


@dp.message(Command('choose'))
async def cmd_choose(message: Message):
    uid = message.from_user.id
    if not get_user(uid): await message.answer('Сначала /start.'); return
    books = [b for b in get_user_books(uid) if b['status'] != 'finished']
    if not books: await message.answer('Пусто. Добавь: /add Название или /more'); return
    await message.answer('📖 Что начнём читать?', reply_markup=get_read_keyboard(books))


@dp.message(Command('reading'))
async def cmd_reading(message: Message):
    books = [b for b in get_user_books(message.from_user.id) if b['status'] == 'reading']
    if not books: await message.answer('Ничего не читаешь. Выбери: /choose'); return
    parts = ['📖 Сейчас читаешь:', SEP]
    for b in books:
        parts.append(book_card(b))
        parts.append(SEP)
    b = InlineKeyboardBuilder()
    for bk in books:
        b.button(text=f'✏️ Страницы: {bk["title"][:24]}', callback_data=f'pg_{bk["id"]}')
    b.adjust(1)
    parts.append('Количество страниц можно поправить под своё издание 👆')
    await message.answer('\n'.join(parts), reply_markup=b.as_markup())


@dp.callback_query(F.data.startswith('pg_'))
async def pg_pick(callback: CallbackQuery, state: FSMContext):
    bid = int(callback.data.split('_')[1])
    await state.update_data(pages_id=bid)
    await state.set_state(PagesState.waiting)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('✏️ Введи количество страниц в твоём издании (число):')
    await callback.answer()


@dp.message(PagesState.waiting)
async def pages_save(message: Message, state: FSMContext):
    if not message.text: return
    try:
        n = int(message.text.strip())
        if n < 1: raise ValueError
    except ValueError:
        await message.answer('Введи положительное число страниц.'); return
    data = await state.get_data()
    bid = data.get('pages_id')
    if not bid: await state.clear(); return
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT * FROM user_books WHERE id = ? AND user_id = ?', (bid, message.from_user.id))
    bk = cur.fetchone()
    if not bk: conn.close(); await state.clear(); return
    cur_page = min(bk['current_page'] or 0, n)
    cur.execute('UPDATE user_books SET total_pages = ?, current_page = ? WHERE id = ?', (n, cur_page, bid))
    cur.execute('SELECT * FROM user_books WHERE id = ?', (bid,))
    bk2 = cur.fetchone(); conn.commit(); conn.close()
    await state.clear()
    await message.answer('✏️ Количество страниц обновлено:\n' + book_card(bk2), reply_markup=MAIN_KB)


@dp.message(Command('rate'))
async def cmd_rate(message: Message, state: FSMContext):
    uid = message.from_user.id
    books = get_user_books(uid)
    if not books: await message.answer('Пока нечего оценивать. Добавь книгу: /add'); return
    await state.set_state(RatingState.choosing_book)
    await message.answer('⭐ Какую книгу оценим? Выбери:', reply_markup=get_rate_list_keyboard(books))


@dp.callback_query(RatingState.choosing_book, F.data.startswith('rate_'))
async def rate_pick(callback: CallbackQuery, state: FSMContext):
    bid = int(callback.data.split('_')[1])
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT * FROM user_books WHERE id = ? AND user_id = ?', (bid, callback.from_user.id))
    bk = cur.fetchone(); conn.close()
    if not bk: await callback.answer('Не найдено'); return
    await state.update_data(rate_id=bid, rate_title=bk['title'], rate_author=bk['author'], rate_genre=bk['genre'])
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(book_card(bk) + '\n\nОцени:', reply_markup=get_rating_keyboard(bid))
    await callback.answer()


@dp.callback_query(F.data.startswith('rating_'))
async def rating_set(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split('_')
    bid = int(parts[1]); rating = int(parts[2])
    data = await state.get_data()
    save_feedback(callback.from_user.id, data.get('rate_title', ''), data.get('rate_author', ''), data.get('rate_genre', ''), rating)
    await callback.message.edit_reply_markup(reply_markup=None)
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text='⏭ Без комментария', callback_data='no_comment'))
    await state.set_state(RatingState.waiting_comment)
    await callback.message.answer(f'⭐ Сохранил оценку {rating}/5. Пара слов, почему? (или «Без комментария»)', reply_markup=b.as_markup())
    await callback.answer('Оценка сохранена ✅')


@dp.callback_query(RatingState.waiting_comment, F.data == 'no_comment')
async def no_comment(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('Готово! Учту вкус в подборках. /suggest — новое под твой вкус.', reply_markup=MAIN_KB)
    await callback.answer()


@dp.message(RatingState.waiting_comment)
async def rate_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT rating FROM feedback WHERE user_id = ? AND lower(title) = ?', (message.from_user.id, (data.get('rate_title') or '').lower()))
    r = cur.fetchone()
    save_feedback(message.from_user.id, data.get('rate_title', ''), data.get('rate_author', ''), data.get('rate_genre', ''), r['rating'] if r else 3, message.text)
    conn.close()
    await state.clear()
    await message.answer('Спасибо за отзыв! Друзья увидят его в /recs. /suggest — новое под твой вкус.', reply_markup=MAIN_KB)


@dp.message(Command('suggest'))
async def cmd_suggest(message: Message):
    uid = message.from_user.id
    u = get_user(uid)
    if not u: await message.answer('Сначала /start.'); return
    profile = get_profile(uid)
    genres = {b['genre'] for b in get_user_books(uid) if b['genre']} | profile['liked_genres']
    if not genres: genres = set(GENRES.keys())
    await message.answer('🔎 Ищу в интернете под твой вкус...')
    batch = await suggest_batch(uid, profile, genres)
    if not batch: await message.answer('Пока ничего нового не нашёл. Попробуй позже.'); return
    b = InlineKeyboardBuilder()
    for i, x in enumerate(batch[:5]):
        b.row(InlineKeyboardButton(text=f'➕ {x["title"][:30]} — {x["author"][:16]}', callback_data=f'sugg_{i}'))
    b.row(InlineKeyboardButton(text='🔄 Ещё варианты', callback_data='sugg_more'))
    await message.answer('Вот что подходит под твои оценки:', reply_markup=b.as_markup())


@dp.callback_query(F.data == 'sugg_more')
async def sugg_more(callback: CallbackQuery):
    uid = callback.from_user.id
    profile = get_profile(uid)
    genres = {b['genre'] for b in get_user_books(uid) if b['genre']} | profile['liked_genres'] or set(GENRES.keys())
    batch = await suggest_batch(uid, profile, genres)
    if not batch: await callback.answer('Больше не нашёл'); return
    b = InlineKeyboardBuilder()
    for i, x in enumerate(batch[:5]):
        b.row(InlineKeyboardButton(text=f'➕ {x["title"][:30]} — {x["author"][:16]}', callback_data=f'sugg_{i}'))
    b.row(InlineKeyboardButton(text='🔄 Ещё варианты', callback_data='sugg_more'))
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('Ещё варианты под твой вкус:', reply_markup=b.as_markup())
    await callback.answer()


@dp.callback_query(F.data.startswith('sugg_'))
async def sugg_add(callback: CallbackQuery):
    i = int(callback.data.split('_')[1])
    uid = callback.from_user.id
    batch = SUGGEST_CACHE.get(uid, [])
    if i >= len(batch): await callback.answer('Устарело'); return
    x = batch.pop(i)
    conn = get_connection(); cur = conn.cursor()
    cur.execute('INSERT INTO user_books (user_id, title, author, genre, total_pages, status) VALUES (?, ?, ?, ?, ?, ?)',
                (uid, x['title'], x['author'], x.get('genre', ''), x.get('pages', 0), 'want_to_read'))
    conn.commit(); conn.close()
    await callback.answer(f'Добавил: {x["title"][:40]}')


@dp.callback_query(F.data == 'read_later')
async def read_later(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('Ок! Когда решишь — /choose')
    await callback.answer()


@dp.callback_query(F.data.startswith('read_'))
async def read_book(callback: CallbackQuery):
    bid = int(callback.data.split('_')[1]); uid = callback.from_user.id
    conn = get_connection(); cur = conn.cursor()
    cur.execute('SELECT * FROM user_books WHERE id = ? AND user_id = ?', (bid, uid))
    bk = cur.fetchone()
    if not bk: conn.close(); await callback.answer('Не найдено'); return
    cur.execute("UPDATE user_books SET status = 'reading' WHERE id = ?", (bid,))
    conn.commit()
    cur.execute('SELECT * FROM user_books WHERE id = ?', (bid,))
    bk2 = cur.fetchone(); conn.close()
    await callback.message.edit_reply_markup(reply_markup=None)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text='✏️ Исправить кол-во страниц', callback_data=f'pg_{bid}'))
    await callback.message.answer(book_card(bk2) + '\n\n/progress — страницы, /bookmark — фото-закладка, /rate — оценка.', reply_markup=kb.as_markup())
    await callback.answer('Читаю ✅')


@dp.message(OnboardingState.waiting_for_favorites)
async def process_favorites(message: Message, state: FSMContext):
    if not message.text: return
    await state.update_data(favorites=message.text)
    await message.answer('2️⃣ Сколько книг хочешь прочитать за год? (число, например 12)')
    await state.set_state(OnboardingState.waiting_for_goal)


@dp.message(OnboardingState.waiting_for_goal)
async def process_goal(message: Message, state: FSMContext):
    if not message.text: return
    try:
        goal = int(message.text.strip())
        if goal < 1 or goal > 365: raise ValueError
    except ValueError:
        await message.answer('Число от 1 до 365.'); return
    await state.update_data(goal_books=goal)
    b = InlineKeyboardBuilder(); b.row(InlineKeyboardButton(text='⏭ Пропустить', callback_data='specific_skip'))
    await message.answer(
        f'🎯 Цель: {goal} книг.\n\n3️⃣ Напиши конкретные книги, которые хочешь прочитать (через запятую или с новой строки). '
        'Они сразу попадут в план. Или «Пропустить».',
        reply_markup=b.as_markup())
    await state.set_state(OnboardingState.waiting_for_specific)


@dp.callback_query(OnboardingState.waiting_for_specific, F.data == 'specific_skip')
async def specific_skip(callback: CallbackQuery, state: FSMContext):
    await state.update_data(specific=[])
    await callback.message.edit_reply_markup(reply_markup=None)
    await ask_genres(callback.message, state)
    await callback.answer()


@dp.message(OnboardingState.waiting_for_specific)
async def process_specific(message: Message, state: FSMContext):
    if not message.text: return
    titles = [t.strip() for t in re.split(r'[,\n]', message.text) if t.strip()][:30]
    await state.update_data(specific=titles)
    await ask_genres(message, state)


@dp.callback_query(OnboardingState.choosing_genres)
async def genre_sel(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data(); sel = data.get('genres', [])
    if callback.data == 'genres_done':
        if not sel: await callback.answer('Выбери жанр!', show_alert=True); return
        await state.update_data(genres=sel)
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer('🔍 Собираю полный список: твои книги + автодобор до цели (классика + современное + духовное)...')
        data = await state.get_data()
        goal = data.get('goal_books', 12)
        favorites = data.get('favorites', '')
        profile = get_profile(callback.from_user.id)
        seeds = []
        for t in data.get('specific', []):
            seeds.append(await lookup_specific(t))
        pool = await build_candidate_pool(sel, favorites, '', goal, profile)
        seed_titles = {b['title'].lower() for b in seeds}
        pool = [b for b in pool if b['title'].lower() not in seed_titles]
        need = max(0, goal - len(seeds))
        plan = seeds + pool[:need]
        await state.update_data(candidates=pool, plan=plan, rejected=[], page=0, filter='all')
        text = plan_page_text(plan, 0, len(plan), goal, 'Все жанры')
        if len(plan) < goal:
            text += f'\n\nПока {len(plan)} из {goal} — ❌/🔄 докачают ещё, или /more.'
        await callback.message.answer(text, reply_markup=get_plan_keyboard(plan, 0, sel, 'all'))
        await state.set_state(OnboardingState.choosing_books)
        await callback.answer(); return
    c = callback.data.split('_')[1]
    sel.remove(c) if c in sel else sel.append(c)
    await state.update_data(genres=sel)
    await callback.message.edit_reply_markup(reply_markup=get_genres_keyboard(sel)); await callback.answer()


@dp.message(OnboardingState.waiting_for_reminder_time)
async def process_reminder(message: Message, state: FSMContext):
    if not message.text: return
    try: rt = datetime.strptime(message.text.strip(), '%H:%M').strftime('%H:%M')
    except ValueError: await message.answer('Формат ЧЧ:ММ.'); return
    data = await state.get_data(); uid = message.from_user.id
    days = ','.join(data.get('reminder_days', ['everyday']))
    genres = data.get('genres', [])
    interests = ', '.join(GENRES[c]['label'] for c in genres if c in GENRES)
    conn = get_connection(); cur = conn.cursor()
    cur.execute('INSERT OR REPLACE INTO users (id, username, first_name, favorites, interests, goal_books, reminder_days, reminder_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (uid, message.from_user.username or '', message.from_user.first_name or 'Друг', data.get('favorites', ''), interests, data.get('goal_books', 12), days, rt))
    for bk in data.get('selected_books', []):
        cur.execute('INSERT INTO user_books (user_id, title, author, genre, total_pages, status) VALUES (?, ?, ?, ?, ?, ?)',
                    (uid, bk['title'], bk['author'], bk.get('genre', ''), bk.get('pages', 0), 'want_to_read'))
    conn.commit(); conn.close(); await state.clear()
    u = get_user(uid); books = get_user_books(uid)
    await message.answer('🎉 Записал в базу!\n\n' + build_plan_text(u, books) + HELP, reply_markup=MAIN_KB)
    if books: await message.answer('📖 С чего начнём?', reply_markup=get_read_keyboard(books))


async def refresh_plan(callback, state):
    data = await state.get_data()
    plan = data.get('plan', []); page = data.get('page', 0); goal = data.get('goal_books', 12)
    genres = data.get('genres', []); code = data.get('filter', 'all')
    filtered = get_filtered(plan, code)
    tp = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    if page > tp - 1: page = tp - 1; await state.update_data(page=page)
    label = 'Все жанры' if code == 'all' else GENRES.get(code, {}).get('label', code)
    try:
        await callback.message.edit_text(plan_page_text(filtered, page, len(plan), goal, label), reply_markup=get_plan_keyboard(plan, page, genres, code))
    except Exception: pass


@dp.callback_query(OnboardingState.choosing_books, F.data.startswith('filter_'))
async def books_filter(callback: CallbackQuery, state: FSMContext):
    await state.update_data(filter=callback.data.split('_')[1], page=0)
    await refresh_plan(callback, state); await callback.answer()


@dp.callback_query(OnboardingState.choosing_books, F.data.in_({'page_prev', 'page_next', 'page_noop'}))
async def page_nav(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    filtered = get_filtered(data.get('plan', []), data.get('filter', 'all'))
    tp = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE); page = data.get('page', 0)
    if callback.data == 'page_prev':
        if page > 0: page -= 1
        else: await callback.answer('Первая страница'); return
    elif callback.data == 'page_next':
        if page < tp - 1: page += 1
        else: await callback.answer('Последняя страница'); return
    await state.update_data(page=page)
    await refresh_plan(callback, state); await callback.answer()


@dp.callback_query(OnboardingState.choosing_books, F.data.startswith('drop_'))
async def drop_book(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    data = await state.get_data()
    plan = data.get('plan', []); pool = data.get('candidates', []); rejected = data.get('rejected', [])
    profile = get_profile(uid)
    filtered = get_filtered(plan, data.get('filter', 'all'))
    idx = int(callback.data.split('_')[1])
    if idx >= len(filtered): await callback.answer(); return
    bk = filtered[idx]
    ri = next((i for i, b in enumerate(plan) if b['title'] == bk['title']), None)
    if ri is None: await callback.answer(); return
    plan.pop(ri); rejected.append(bk['title'])
    save_feedback(uid, bk['title'], bk['author'], bk.get('genre', ''), 2)
    rep = pick_replacement(pool, plan, rejected, bk.get('genre'), profile)
    if rep is None:
        await fetch_more(state, bk.get('genre'))
        pool = (await state.get_data()).get('candidates', pool)
        rep = pick_replacement(pool, plan, rejected, bk.get('genre'), profile)
    if rep:
        plan.insert(ri, rep); note = f'Заменил на: {rep["title"][:30]} — {rep["author"][:18]}'
    else:
        note = 'Замен не осталось — список короче. /more поможет.'
    await state.update_data(plan=plan, rejected=rejected, candidates=pool)
    await refresh_plan(callback, state); await callback.answer(note)


@dp.callback_query(OnboardingState.choosing_books, F.data == 'swap_page')
async def swap_page(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    data = await state.get_data()
    plan = data.get('plan', []); pool = data.get('candidates', []); rejected = data.get('rejected', [])
    profile = get_profile(uid)
    filtered = get_filtered(plan, data.get('filter', 'all'))
    chunk = filtered[data.get('page', 0) * PAGE_SIZE:(data.get('page', 0) + 1) * PAGE_SIZE]
    n = 0
    for bk in chunk:
        ri = next((i for i, b in enumerate(plan) if b['title'] == bk['title']), None)
        if ri is None: continue
        plan.pop(ri); rejected.append(bk['title'])
        save_feedback(uid, bk['title'], bk['author'], bk.get('genre', ''), 2)
        rep = pick_replacement(pool, plan, rejected, bk.get('genre'), profile)
        if rep is None:
            await fetch_more(state, bk.get('genre'))
            pool = (await state.get_data()).get('candidates', pool)
            rep = pick_replacement(pool, plan, rejected, bk.get('genre'), profile)
        if rep: plan.insert(ri, rep); n += 1
    await state.update_data(plan=plan, rejected=rejected, candidates=pool)
    await refresh_plan(callback, state); await callback.answer(f'Заменил {n} 🔄')


@dp.callback_query(OnboardingState.choosing_books, F.data == 'plan_done')
async def plan_done(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data(); plan = data.get('plan', [])
    if not plan: await callback.answer('Пусто — жми 🔄', show_alert=True); return
    await state.update_data(selected_books=plan)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f'📚 Готово: {len(plan)} книг.\n\n📅 В какие дни напоминать?', reply_markup=get_days_keyboard())
    await state.set_state(OnboardingState.choosing_reminder_days); await callback.answer()


@dp.callback_query(OnboardingState.choosing_reminder_days)
async def day_sel(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data(); sel = data.get('reminder_days', []); a = callback.data
    if a == 'day_everyday': sel = [] if 'everyday' in sel else ['everyday']
    elif a == 'days_done':
        if not sel: await callback.answer('Выбери день!', show_alert=True); return
        await state.update_data(reminder_days=sel)
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer('⏰ Во сколько (по Москве, ЧЧ:ММ)?')
        await state.set_state(OnboardingState.waiting_for_reminder_time); await callback.answer(); return
    else:
        c = a.split('_')[1]
        if 'everyday' in sel: sel.remove('everyday')
        sel.remove(c) if c in sel else sel.append(c)
    await state.update_data(reminder_days=sel)
    await callback.message.edit_reply_markup(reply_markup=get_days_keyboard(sel)); await callback.answer()


# === ДВУХУРОВНЕВОЕ МЕНЮ: КНОПКИ ===

@dp.message(F.text == '⚙️ Ещё')
async def btn_more_menu(message: Message):
    await message.answer('⚙️ Дополнительные команды:', reply_markup=MORE_KB)


@dp.message(F.text == '⬅️ Назад')
async def btn_back_menu(message: Message):
    await message.answer('⌨️ Главное меню:', reply_markup=MAIN_KB)


@dp.message(F.text == '📚 План')
async def btn_plan(message: Message):
    await cmd_plan(message)


@dp.message(F.text == '📖 Читаю')
async def btn_reading(message: Message):
    await cmd_reading(message)


@dp.message(F.text == '🎯 Выбрать книгу')
async def btn_choose(message: Message):
    await cmd_choose(message)


@dp.message(F.text == '📈 Прогресс')
async def btn_progress(message: Message, state: FSMContext):
    await cmd_progress(message, state)


@dp.message(F.text == '📊 Статистика')
async def btn_stats(message: Message):
    await cmd_stats(message)


@dp.message(F.text == '🔥 Серия')
async def btn_streak(message: Message):
    await cmd_streak(message)


@dp.message(F.text == '🏆 Рейтинг')
async def btn_top(message: Message):
    await cmd_top(message)


@dp.message(F.text == '👥 Люди в боте')
async def btn_people(message: Message):
    await cmd_people(message)


@dp.message(F.text == '💡 Рекомендации')
async def btn_recs(message: Message):
    await cmd_recs(message)


@dp.message(F.text == '➕ Добавить')
async def btn_add(message: Message, state: FSMContext):
    await state.set_state(AddState.waiting_title)
    await message.answer('📚 Напиши название книги, которую хочешь добавить:')


@dp.message(F.text == '🛠 Поддержка')
async def btn_report(message: Message, state: FSMContext):
    await cmd_report(message, state)


@dp.message(F.text == '💛 Поддержать')
async def btn_donate(message: Message):
    await cmd_donate(message)


@dp.message(F.text == '🔖 Закладка')
async def btn_bookmark(message: Message, state: FSMContext):
    await cmd_bookmark(message, state)


@dp.message(F.text == '📍 Где я')
async def btn_where(message: Message):
    await cmd_where(message)


@dp.message(F.text == '📬 Дайджест')
async def btn_digest(message: Message):
    await cmd_digest(message)


@dp.message(F.text == '🏁 Итоги')
async def btn_year(message: Message):
    await cmd_year(message)


@dp.message(F.text == '🎯 Ещё книги')
async def btn_more(message: Message):
    await cmd_more(message)


@dp.message(F.text == '✏️ Править')
async def btn_edit(message: Message):
    await cmd_edit(message)


@dp.message(F.text == '📤 Экспорт')
async def btn_export(message: Message):
    await cmd_export(message)


@dp.message(F.text == '🤝 Друзья')
async def btn_friends(message: Message):
    await cmd_friends(message)


@dp.message(F.text == '📬 Лента')
async def btn_feed(message: Message):
    await cmd_feed(message)


@dp.message(F.text == '🤝+ Друг по нику')
async def btn_addfriend(message: Message, state: FSMContext):
    await state.set_state(AddFriendState.waiting)
    await message.answer('🤝 Напиши @username или id друга (см. /people или /myid):')


@dp.message(AddFriendState.waiting)
async def addfriend_state(message: Message, state: FSMContext):
    if not message.text: return
    await state.clear()
    uid = message.from_user.id
    arg = message.text.strip().lstrip('@')
    conn = get_connection(); cur = conn.cursor()
    if arg.isdigit():
        cur.execute('SELECT * FROM users WHERE id = ?', (int(arg),))
    else:
        cur.execute('SELECT * FROM users WHERE lower(username) = ?', (arg.lower(),))
    friend = cur.fetchone()
    if not friend:
        conn.close(); await message.answer('Не нашёл. Открой «👥 Люди в боте» — там все участники.'); return
    fid = friend['id']
    if fid == uid:
        conn.close(); await message.answer('Это ты 🙂'); return
    cur.execute('SELECT id FROM friends WHERE user_id = ? AND friend_id = ?', (uid, fid))
    if cur.fetchone():
        conn.close(); await message.answer('Уже в друзьях.'); return
    cur.execute('INSERT INTO friends (user_id, friend_id) VALUES (?, ?)', (uid, fid))
    conn.commit(); conn.close()
    await message.answer(f"🤝 Добавил: {friend['first_name']}. Смотри «🤝 Друзья» и «📬 Лента»", reply_markup=MAIN_KB)
    if grant_achievement(uid, 'first_friend'):
        t, d = ACHIEVEMENTS['first_friend']
        await message.answer(f'{t}\n{d}')


@dp.message(F.text == '🆔 Мой id')
async def btn_myid(message: Message):
    await cmd_myid(message)


@dp.message(F.text == '🔔 Напоминания')
async def btn_nudge(message: Message):
    await cmd_nudge(message)


@dp.message(F.text == '⭐ Оценить')
async def btn_rate(message: Message, state: FSMContext):
    await cmd_rate(message, state)


@dp.message(F.text == '🔎 Подобрать')
async def btn_suggest(message: Message):
    await cmd_suggest(message)


@dp.message(F.text == 'ℹ️ Помощь')
async def btn_help(message: Message):
    await cmd_help(message)


@dp.message(F.text == '🔄 Заново')
async def btn_reset(message: Message, state: FSMContext):
    await cmd_reset(message, state)


async def send_daily_reminders():
    while True:
        now = msk_now()
        ts, ds, date = now.strftime('%H:%M'), calendar.day_abbr[now.weekday()].lower(), now.strftime('%Y-%m-%d')
        conn = get_connection(); cur = conn.cursor()
        cur.execute('SELECT * FROM users WHERE reminder_time = ?', (ts,))
        for u in cur.fetchall():
            d = u['reminder_days'] or 'everyday'
            if not (('everyday' in d) or (ds in d.split(','))):
                continue
            if u['last_reminder_date'] == date:
                continue
            gap = days_since_reading(u['id'])
            if (u['nudge_enabled'] or 0) and gap >= (u['nudge_days'] or 2):
                continue
            try:
                streak, _ = get_streak(u['id'])
                extra = f'\n🔥 Твоя серия: {streak} дн. Не прерывай!' if streak > 0 else ''
                await bot.send_message(u['id'], f"🌙 Привет, {u['first_name']}! Время почитать.\nЦель: {u['goal_books']} книг. 10 страниц сегодня — шаг вперёд. 📖{extra}")
                cur.execute('UPDATE users SET last_reminder_date = ? WHERE id = ?', (date, u['id'])); conn.commit()
            except Exception as e: logging.error(e)
        conn.close(); await asyncio.sleep(30)


async def send_nudges():
    while True:
        now = msk_now()
        if 18 <= now.hour <= 22:
            today = now.strftime('%Y-%m-%d')
            conn = get_connection(); cur = conn.cursor()
            cur.execute('SELECT * FROM users WHERE nudge_enabled = 1')
            for u in cur.fetchall():
                if u['last_nudge_date'] == today:
                    continue
                gap = days_since_reading(u['id'])
                if gap < (u['nudge_days'] or 2):
                    continue
                books = [b for b in get_user_books(u['id']) if b['status'] == 'reading']
                if not books:
                    continue
                b = books[0]
                _, best = get_streak(u['id'])
                absent = 'давно не было отметок' if gap == 999 else f'тебя не было {gap} дн.'
                msg = (f"📖 Привет, {u['first_name']}! Книга скучает.\n{SEP}\n"
                       f"{book_card(b)}\n{SEP}\n"
                       f"После последней отметки {absent}. Даже 10 страниц сегодня вернут ритм.\n"
                       f"🏆 Рекорд серии: {best} дн. Побьём?\n"
                       f"Отметить: /progress")
                try:
                    await bot.send_message(u['id'], msg)
                    cur.execute('UPDATE users SET last_nudge_date = ? WHERE id = ?', (today, u['id'])); conn.commit()
                except Exception as e: logging.error(e)
            conn.close()
        await asyncio.sleep(1800)


async def send_weekly_digest():
    while True:
        now = msk_now()
        if now.weekday() == 0 and now.hour == 9:
            weekkey = now.strftime('%Y-%m-%d')
            conn = get_connection(); cur = conn.cursor()
            cur.execute('SELECT * FROM users')
            for u in cur.fetchall():
                if (u['last_weekly_digest'] or '') == weekkey:
                    continue
                txt = digest_text(u['id'])
                if not txt:
                    continue
                try:
                    await bot.send_message(u['id'], txt)
                    cur.execute('UPDATE users SET last_weekly_digest = ? WHERE id = ?', (weekkey, u['id'])); conn.commit()
                except Exception as e: logging.error(e)
            conn.close()
        await asyncio.sleep(3600)


async def send_year_reports():
    while True:
        now = msk_now()
        if now.month == 12 and now.day == 31 and now.hour == 20:
            y = str(now.year)
            conn = get_connection(); cur = conn.cursor()
            cur.execute('SELECT * FROM users')
            for u in cur.fetchall():
                if (u['last_year_report'] or '') == y:
                    continue
                txt = year_report(u['id'])
                if not txt:
                    continue
                try:
                    await bot.send_message(u['id'], txt)
                    cur.execute('UPDATE users SET last_year_report = ? WHERE id = ?', (y, u['id'])); conn.commit()
                except Exception as e: logging.error(e)
            conn.close()
        await asyncio.sleep(3600)


async def keep_alive():
    await asyncio.sleep(30)
    while True:
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(SERVICE_URL, timeout=aiohttp.ClientTimeout(total=30)) as r: logging.info(f'ping {r.status}')
        except Exception as e:
            logging.warning(f'Keep-alive error: {e}')
        await asyncio.sleep(240)


async def run_polling():
    try: await dp.start_polling(bot)
    except Exception as e: logging.error(e)


async def handle_root(request):
    return web.Response(text='alive')


async def main():
    try:
        await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in COMMANDS])
        logging.info('Меню команд зарегистрировано в Telegram')
    except Exception as e:
        logging.warning(f'set_my_commands: {e}')
    asyncio.create_task(send_daily_reminders()); asyncio.create_task(send_nudges())
    asyncio.create_task(send_weekly_digest()); asyncio.create_task(send_year_reports())
    asyncio.create_task(keep_alive()); asyncio.create_task(run_polling())
    app = web.Application(); app.router.add_get('/', handle_root)
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, '0.0.0.0', int(os.environ.get('PORT', 8080))).start()
    print(f'✅ Бот запущен. Каталог: {len(SOURCES)} книг. Двухуровневое меню кнопок.')
    await asyncio.Event().wait()


if __name__ == '__main__':
    try: asyncio.run(main())
    except KeyboardInterrupt: print('stop')
