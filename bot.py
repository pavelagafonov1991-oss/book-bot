import os
import asyncio
import logging
import calendar
import random
from datetime import datetime, timedelta, timezone

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import get_connection

# === НАСТРОЙКИ ===
BOT_TOKEN = os.environ.get('BOT_TOKEN')
SERVICE_URL = os.environ.get('RENDER_EXTERNAL_URL', 'https://book-bot-wqfa.onrender.com')
MOSCOW_OFFSET = 3
PAGE_SIZE = 5

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DAY_NAMES = {
    'mon': 'Пн', 'tue': 'Вт', 'wed': 'Ср', 'thu': 'Чт',
    'fri': 'Пт', 'sat': 'Сб', 'sun': 'Вс', 'everyday': 'Каждый день'
}

# === ЖАНРЫ: кнопка, запрос для Google, кураторская подборка ===
GENRES = {
    'fantasy': {'label': '🚀 Фантастика', 'query': 'фантастика', 'books': [
        {'title': 'Марсианин', 'author': 'Энди Вейер', 'pages': 384},
        {'title': 'Солярис', 'author': 'Станислав Лем', 'pages': 288},
        {'title': '1984', 'author': 'Джордж Оруэлл', 'pages': 320},
        {'title': 'Дюна', 'author': 'Фрэнк Герберт', 'pages': 704},
    ]},
    'fantazy': {'label': '🐉 Фэнтези', 'query': 'фэнтези', 'books': [
        {'title': 'Гарри Поттер и философский камень', 'author': 'Дж. К. Роулинг', 'pages': 432},
        {'title': 'Властелин колец', 'author': 'Дж. Р. Р. Толкин', 'pages': 1120},
        {'title': 'Ведьмак. Последнее желание', 'author': 'Анджей Сапковский', 'pages': 384},
        {'title': 'Хоббит', 'author': 'Дж. Р. Р. Толкин', 'pages': 320},
    ]},
    'detective': {'label': '🕵️ Детектив', 'query': 'детектив', 'books': [
        {'title': 'Десять негритят', 'author': 'Агата Кристи', 'pages': 288},
        {'title': 'Убийство в Восточном экспрессе', 'author': 'Агата Кристи', 'pages': 320},
        {'title': 'Собака Баскервилей', 'author': 'Артур Конан Дойл', 'pages': 256},
        {'title': 'Девушка с татуировкой дракона', 'author': 'Стиг Ларссон', 'pages': 608},
    ]},
    'psychology': {'label': '🧠 Психология', 'query': 'психология', 'books': [
        {'title': 'Думай медленно... решай быстро', 'author': 'Даниэль Канеман', 'pages': 656},
        {'title': 'Тонкое искусство пофигизма', 'author': 'Марк Мэнсон', 'pages': 224},
        {'title': 'Эмоциональный интеллект', 'author': 'Дэниел Гоулман', 'pages': 480},
        {'title': 'Человек в поисках смысла', 'author': 'Виктор Франкл', 'pages': 224},
    ]},
    'selfdev': {'label': '🌱 Саморазвитие', 'query': 'саморазвитие', 'books': [
        {'title': '4000 недель. Тайм-менеджмент для смертных', 'author': 'Оливер Беркман', 'pages': 304},
        {'title': 'Атомные привычки', 'author': 'Джеймс Клир', 'pages': 320},
        {'title': 'Семь навыков высокоэффективных людей', 'author': 'Стивен Кови', 'pages': 432},
        {'title': 'Магия утра', 'author': 'Хэл Элрод', 'pages': 288},
    ]},
    'business': {'label': '💼 Бизнес', 'query': 'бизнес', 'books': [
        {'title': 'Богатый папа, бедный папа', 'author': 'Роберт Кийосаки', 'pages': 336},
        {'title': 'От хорошего к великому', 'author': 'Джим Коллинз', 'pages': 416},
        {'title': 'Пиши, сокращай', 'author': 'Ильяхов, Сарычева', 'pages': 440},
        {'title': 'Самый богатый человек в Вавилоне', 'author': 'Джордж Клейсон', 'pages': 224},
    ]},
    'history': {'label': '🏛 История', 'query': 'история', 'books': [
        {'title': 'Sapiens. Краткая история человечества', 'author': 'Юваль Ной Харари', 'pages': 520},
        {'title': 'Ружья, микробы и сталь', 'author': 'Джаред Даймонд', 'pages': 640},
        {'title': 'Homo Deus', 'author': 'Юваль Ной Харари', 'pages': 496},
        {'title': 'Пётр I', 'author': 'Алексей Толстой', 'pages': 720},
    ]},
    'science': {'label': '🔬 Наука', 'query': 'научно-популярная', 'books': [
        {'title': 'Краткая история времени', 'author': 'Стивен Хокинг', 'pages': 256},
        {'title': 'Краткая история почти всего на свете', 'author': 'Билл Брайсон', 'pages': 544},
        {'title': 'Эгоистичный ген', 'author': 'Ричард Докинз', 'pages': 512},
        {'title': 'Космос', 'author': 'Карл Саган', 'pages': 432},
    ]},
    'classic': {'label': '📜 Классика', 'query': 'русская классика', 'books': [
        {'title': 'Мастер и Маргарита', 'author': 'Михаил Булгаков', 'pages': 480},
        {'title': 'Преступление и наказание', 'author': 'Фёдор Достоевский', 'pages': 672},
        {'title': 'Евгений Онегин', 'author': 'Александр Пушкин', 'pages': 224},
        {'title': 'Маленький принц', 'author': 'Антуан де Сент-Экзюпери', 'pages': 96},
    ]},
    'biography': {'label': '👤 Биографии', 'query': 'биография', 'books': [
        {'title': 'Стив Джобс', 'author': 'Уолтер Айзексон', 'pages': 704},
        {'title': 'Илон Маск', 'author': 'Уолтер Айзексон', 'pages': 688},
        {'title': 'Дневник Анны Франк', 'author': 'Анна Франк', 'pages': 352},
        {'title': 'Моя жизнь. Мои достижения', 'author': 'Генри Форд', 'pages': 384},
    ]},
    'adventure': {'label': '🗺 Приключения', 'query': 'приключения', 'books': [
        {'title': 'Остров сокровищ', 'author': 'Р. Л. Стивенсон', 'pages': 320},
        {'title': 'Таинственный остров', 'author': 'Жюль Верн', 'pages': 640},
        {'title': 'Робинзон Крузо', 'author': 'Даниель Дефо', 'pages': 352},
        {'title': 'Шантарам', 'author': 'Грегори Дэвид Робертс', 'pages': 1104},
    ]},
    'romance': {'label': '❤️ Романтика', 'query': 'любовный роман', 'books': [
        {'title': 'Гордость и предубеждение', 'author': 'Джейн Остин', 'pages': 416},
        {'title': 'Джейн Эйр', 'author': 'Шарлотта Бронте', 'pages': 512},
        {'title': 'Три товарища', 'author': 'Эрих Мария Ремарк', 'pages': 480},
        {'title': 'Унесённые ветром', 'author': 'Маргарет Митчелл', 'pages': 1056},
    ]},
}


class OnboardingState(StatesGroup):
    waiting_for_favorites = State()
    choosing_genres = State()
    waiting_for_goal = State()
    choosing_books = State()
    choosing_reminder_days = State()
    waiting_for_reminder_time = State()


# === РАБОТА С БАЗОЙ ===

def get_user(user_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('SELECT * FROM users WHERE id = ?', (user_id,))
    row = cur.fetchone()
    conn.close()
    return row


def get_user_books(user_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('SELECT * FROM user_books WHERE user_id = ? ORDER BY id', (user_id,))
    rows = cur.fetchall()
    conn.close()
    return rows


# === ТЕКСТЫ И КЛАВИАТУРЫ ===

def format_days(days_str):
    if not days_str or 'everyday' in days_str:
        return 'каждый день'
    parts = [DAY_NAMES.get(d, d) for d in days_str.split(',') if d]
    return ', '.join(parts)


def build_plan_text(user, books):
    lines = [
        '📋 Твой план на 2027 год:',
        '',
        f"🎯 Цель: {user['goal_books']} книг",
        f"⏰ Напоминания: {format_days(user['reminder_days'])} в {user['reminder_time']} (по Москве)",
        '',
        '📚 Книги в плане:',
    ]
    if not books:
        lines.append('Пока пусто. Добавь книгу: /add Название книги')
    else:
        status_map = {'want_to_read': '📌 хочу прочитать', 'reading': '📖 читаю', 'finished': '✅ прочитано'}
        for i, b in enumerate(books, 1):
            status = status_map.get(b['status'], b['status'])
            pages = f" ({b['total_pages']} стр.)" if b['total_pages'] else ''
            lines.append(f"{i}. {b['title']} — {b['author']}{pages} [{status}]")
    return '\n'.join(lines)


def get_genres_keyboard(selected):
    builder = InlineKeyboardBuilder()
    for code, g in GENRES.items():
        text = ('✅ ' + g['label']) if code in selected else g['label']
        builder.button(text=text, callback_data=f'genre_{code}')
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text='➡️ Готово, дальше', callback_data='genres_done'))
    return builder.as_markup()


def get_filtered(candidates, filter_code):
    if filter_code == 'all':
        return candidates
    return [b for b in candidates if b.get('genre') == filter_code]


def books_page_text(filtered, page, selected_count, goal, filter_label):
    total_pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    start = page * PAGE_SIZE
    chunk = filtered[start:start + PAGE_SIZE]
    lines = [
        f'📚 Подборка под цель {goal} книг. Выбрано: {selected_count}/{goal}',
        f'Жанр: {filter_label} · страница {page + 1}/{total_pages}',
        '',
    ]
    if not chunk:
        lines.append('В этом жанре пока пусто — выбери другой жанр кнопкой выше.')
    for i, b in enumerate(chunk, start=start):
        pages = b['pages'] if b['pages'] else '?'
        lines.append(f"{i + 1}. {b['title']} — {b['author']}, {pages} стр.")
    lines.append('')
    lines.append('Отмечай книги ✅, листай ⬅️➡️, 🎲 доберёт остаток.')
    return '\n'.join(lines)


def get_books_keyboard(candidates, selected_titles, page, goal, genres, filter_code):
    filtered = get_filtered(candidates, filter_code)
    total_pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, total_pages - 1)
    start = page * PAGE_SIZE
    chunk = filtered[start:start + PAGE_SIZE]
    builder = InlineKeyboardBuilder()
    chips = [InlineKeyboardButton(
        text=('🔘 Все' if filter_code == 'all' else 'Все'),
        callback_data='filter_all'
    )]
    for code in genres:
        label = GENRES[code]['label']
        text = ('🔘 ' + label) if filter_code == code else label
        chips.append(InlineKeyboardButton(text=text, callback_data=f'filter_{code}'))
    for i in range(0, len(chips), 3):
        builder.row(*chips[i:i + 3])
    for i, book in enumerate(chunk, start=start):
        mark = '✅ ' if book['title'] in selected_titles else ''
        builder.row(InlineKeyboardButton(
            text=f"{mark}{i + 1}. {book['title'][:38]}",
            callback_data=f'book_{i}'
        ))
    if total_pages > 1:
        builder.row(
            InlineKeyboardButton(text='⬅️', callback_data='page_prev'),
            InlineKeyboardButton(text=f'{page + 1}/{total_pages}', callback_data='page_noop'),
            InlineKeyboardButton(text='➡️', callback_data='page_next'),
        )
    builder.row(InlineKeyboardButton(text=f'🎲 Добрать до {goal}', callback_data='books_autofill'))
    builder.row(InlineKeyboardButton(text=f'✅ Готово ({len(selected_titles)}/{goal})', callback_data='books_done'))
    return builder.as_markup()


def get_days_keyboard(selected_days=None):
    if selected_days is None:
        selected_days = []
    days = [('Пн', 'mon'), ('Вт', 'tue'), ('Ср', 'wed'), ('Чт', 'thu'),
            ('Пт', 'fri'), ('Сб', 'sat'), ('Вс', 'sun')]
    builder = InlineKeyboardBuilder()
    for text, code in days:
        btn_text = f'✅ {text}' if code in selected_days else text
        builder.button(text=btn_text, callback_data=f'day_{code}')
    everyday_text = '✅ Каждый день' if 'everyday' in selected_days else 'Каждый день'
    builder.button(text=everyday_text, callback_data='day_everyday')
    builder.button(text='💾 Сохранить и далее', callback_data='days_done')
    builder.adjust(4, 3, 1, 1)
    return builder.as_markup()


def get_read_keyboard(books):
    builder = InlineKeyboardBuilder()
    for b in books:
        builder.button(text=f'📖 {b["title"][:40]}', callback_data=f'read_{b["id"]}')
    builder.button(text='⏭ Выберу позже', callback_data='read_later')
    builder.adjust(1)
    return builder.as_markup()


# === ПОИСК И ПОДБОРКА ===

async def search_books(query, max_results=10):
    url = 'https://www.googleapis.com/books/v1/volumes'
    params = {'q': query, 'maxResults': max_results, 'langRestrict': 'ru'}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                data = await resp.json()
        books = []
        for item in data.get('items', []):
            info = item.get('volumeInfo', {})
            books.append({
                'title': info.get('title', 'Без названия'),
                'author': ', '.join(info.get('authors', ['Неизвестно'])),
                'pages': info.get('pageCount', 0),
            })
        return books
    except Exception as e:
        logging.error(f'Ошибка поиска книг: {e}')
        return []


async def build_candidate_pool(genres, favorites, goal):
    fav_set = {t.strip().lower() for t in favorites.split(',') if t.strip()}
    pool = []
    seen = set()
    target = min(max(goal * 2, 12), 60)

    # 1) Google Books по выбранным жанрам (не больше 4 запросов)
    for code in genres[:4]:
        found = await search_books(GENRES[code]['query'], max_results=10)
        for b in found:
            key = b['title'].lower()
            if key not in seen and key not in fav_set:
                seen.add(key)
                b['genre'] = code
                pool.append(b)
        if len(pool) >= target:
            break

    # 2) Кураторская подборка по выбранным жанрам
    for code in genres:
        for b in GENRES[code]['books']:
            if len(pool) >= target:
                break
            key = b['title'].lower()
            if key not in seen and key not in fav_set:
                seen.add(key)
                bb = dict(b)
                bb['genre'] = code
                pool.append(bb)

    # 3) Если всё ещё меньше цели — добор из остальных жанров
    if len(pool) < goal:
        for code, g in GENRES.items():
            for b in g['books']:
                if len(pool) >= goal:
                    break
                key = b['title'].lower()
                if key not in seen and key not in fav_set:
                    seen.add(key)
                    bb = dict(b)
                    bb['genre'] = code
                    pool.append(bb)
            if len(pool) >= goal:
                break
    return pool


async def start_onboarding(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        '👋 Привет! Я помогу тебе читать осознанно в 2027 году.\n\n'
        'Для начала расскажи: какие 3-5 книг тебе больше всего понравились? '
        '(Напиши названия через запятую)'
    )
    await state.set_state(OnboardingState.waiting_for_favorites)


# === КОМАНДЫ ===

@dp.message(Command('start'))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = get_user(message.from_user.id)
    if user:
        books = get_user_books(message.from_user.id)
        await message.answer(
            build_plan_text(user, books) +
            '\n\nКоманды:\n/choose — выбрать, что читать\n/reading — что читаю сейчас\n'
            '/add Название — добавить книгу\n/plan — показать план\n/reset — настроить заново'
        )
    else:
        await start_onboarding(message, state)


@dp.message(Command('plan'))
async def cmd_plan(message: Message):
    user = get_user(message.from_user.id)
    if not user:
        await message.answer('Я тебя ещё не знаю. Напиши /start, чтобы настроить план.')
        return
    books = get_user_books(message.from_user.id)
    await message.answer(build_plan_text(user, books))


@dp.message(Command('reset'))
async def cmd_reset(message: Message, state: FSMContext):
    user_id = message.from_user.id
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('DELETE FROM user_books WHERE user_id = ?', (user_id,))
    cur.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    await message.answer('🔄 Старые настройки удалены. Настраиваем заново!')
    await start_onboarding(message, state)


@dp.message(Command('add'))
async def cmd_add(message: Message):
    user = get_user(message.from_user.id)
    if not user:
        await message.answer('Сначала напиши /start, чтобы я тебя запомнил.')
        return
    query = message.text.partition(' ')[2].strip()
    if not query:
        await message.answer('Напиши так: /add Название книги')
        return
    await message.answer('🔍 Ищу книгу...')
    results = await search_books(query, max_results=1)
    if results:
        book = results[0]
    else:
        book = {'title': query, 'author': 'Неизвестно', 'pages': 0}
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        'INSERT INTO user_books (user_id, title, author, total_pages, status) VALUES (?, ?, ?, ?, ?)',
        (message.from_user.id, book['title'], book['author'], book.get('pages', 0), 'want_to_read')
    )
    conn.commit()
    conn.close()
    pages = f", {book['pages']} стр." if book.get('pages') else ''
    await message.answer(f"📌 Добавил в план: {book['title']} — {book['author']}{pages}\n\nПроверь список: /plan")


@dp.message(Command('choose'))
async def cmd_choose(message: Message):
    user = get_user(message.from_user.id)
    if not user:
        await message.answer('Сначала напиши /start.')
        return
    books = [b for b in get_user_books(message.from_user.id) if b['status'] != 'finished']
    if not books:
        await message.answer('В плане нет книг. Добавь: /add Название книги')
        return
    await message.answer('📖 Что начнём читать?', reply_markup=get_read_keyboard(books))


@dp.message(Command('reading'))
async def cmd_reading(message: Message):
    books = [b for b in get_user_books(message.from_user.id) if b['status'] == 'reading']
    if not books:
        await message.answer('Сейчас ты ничего не читаешь. Выбери книгу: /choose')
        return
    lines = ['📖 Сейчас читаешь:']
    for b in books:
        pages = f" — стр. {b['current_page']} из {b['total_pages']}" if b['total_pages'] else ''
        lines.append(f"• {b['title']} — {b['author']}{pages}")
    await message.answer('\n'.join(lines))


# === ВЫБОР "ЧТО ЧИТАТЬ" ===

@dp.callback_query(F.data == 'read_later')
async def read_later(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('Хорошо! Когда решишь — напиши /choose')
    await callback.answer()


@dp.callback_query(F.data.startswith('read_'))
async def read_book(callback: CallbackQuery):
    book_id = int(callback.data.split('_')[1])
    user_id = callback.from_user.id
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('SELECT * FROM user_books WHERE id = ? AND user_id = ?', (book_id, user_id))
    book = cur.fetchone()
    if not book:
        conn.close()
        await callback.answer('Книга не найдена', show_alert=True)
        return
    cur.execute("UPDATE user_books SET status = 'reading' WHERE id = ?", (book_id,))
    conn.commit()
    conn.close()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"📖 Отлично! Читаем: {book['title']} — {book['author']}.\n\n"
        'В любой момент: /reading — что читаю, /choose — сменить книгу.'
    )
    await callback.answer('Записал: читаю ✅')


# === ОНБОРДИНГ ===

@dp.message(OnboardingState.waiting_for_favorites)
async def process_favorites(message: Message, state: FSMContext):
    if not message.text:
        return
    await state.update_data(favorites=message.text)
    await message.answer(
        'Отличный выбор! 📚\n\n'
        '🎭 Какие жанры хочешь читать в 2027 году?\n'
        'Отметь один или несколько, потом жми «Готово»:',
        reply_markup=get_genres_keyboard([])
    )
    await state.set_state(OnboardingState.choosing_genres)


@dp.callback_query(OnboardingState.choosing_genres)
async def process_genre_selection(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get('genres', [])
    action = callback.data

    if action == 'genres_done':
        if not selected:
            await callback.answer('Выбери хотя бы один жанр!', show_alert=True)
            return
        await state.update_data(genres=selected)
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            '🎯 Сколько книг хочешь прочитать за 2027 год?\n'
            'Напиши число (например: 12). Я соберу список под цель и твои жанры.'
        )
        await state.set_state(OnboardingState.waiting_for_goal)
        await callback.answer()
        return

    code = action.split('_')[1]
    if code in selected:
        selected.remove(code)
    else:
        selected.append(code)
    await state.update_data(genres=selected)
    await callback.message.edit_reply_markup(reply_markup=get_genres_keyboard(selected))
    await callback.answer()


@dp.message(OnboardingState.waiting_for_goal)
async def process_goal(message: Message, state: FSMContext):
    if not message.text:
        return
    try:
        goal = int(message.text.strip())
        if goal < 1 or goal > 365:
            raise ValueError
    except ValueError:
        await message.answer('Введи число от 1 до 365. Сколько книг за год?')
        return
    await state.update_data(goal_books=goal)
    await message.answer('🔍 Собираю подборку по твоим жанрам, подожди немного...')

    data = await state.get_data()
    genres = data.get('genres', [])
    pool = await build_candidate_pool(genres, data.get('favorites', ''), goal)

    await state.update_data(candidates=pool, selected_books=[], page=0, filter='all')
    text = books_page_text(pool, 0, 0, goal, 'Все жанры')
    kb = get_books_keyboard(pool, [], 0, goal, genres, 'all')
    await message.answer(text, reply_markup=kb)
    await state.set_state(OnboardingState.choosing_books)


async def refresh_books_message(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    candidates = data.get('candidates', [])
    selected = data.get('selected_books', [])
    page = data.get('page', 0)
    goal = data.get('goal_books', 12)
    genres = data.get('genres', [])
    filter_code = data.get('filter', 'all')
    filtered = get_filtered(candidates, filter_code)
    total_pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    if page > total_pages - 1:
        page = total_pages - 1
        await state.update_data(page=page)
    label = 'Все жанры' if filter_code == 'all' else GENRES.get(filter_code, {}).get('label', filter_code)
    titles = [b['title'] for b in selected]
    text = books_page_text(filtered, page, len(selected), goal, label)
    kb = get_books_keyboard(candidates, titles, page, goal, genres, filter_code)
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass


@dp.callback_query(OnboardingState.choosing_books, F.data.startswith('filter_'))
async def books_filter(callback: CallbackQuery, state: FSMContext):
    code = callback.data.split('_')[1]
    await state.update_data(filter=code, page=0)
    await refresh_books_message(callback, state)
    await callback.answer()


@dp.callback_query(OnboardingState.choosing_books, F.data.startswith('book_'))
async def select_book(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    candidates = data.get('candidates', [])
    filter_code = data.get('filter', 'all')
    filtered = get_filtered(candidates, filter_code)
    idx = int(callback.data.split('_')[1])
    if idx >= len(filtered):
        await callback.answer()
        return
    book = filtered[idx]
    selected = data.get('selected_books', [])
    titles = [b['title'] for b in selected]
    if book['title'] in titles:
        selected = [b for b in selected if b['title'] != book['title']]
        await callback.answer('Убрал из плана')
    else:
        selected.append(book)
        await callback.answer('Добавлено ✅')
    await state.update_data(selected_books=selected)
    await refresh_books_message(callback, state)


@dp.callback_query(OnboardingState.choosing_books, F.data.in_({'page_prev', 'page_next', 'page_noop'}))
async def books_page_nav(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    candidates = data.get('candidates', [])
    filter_code = data.get('filter', 'all')
    filtered = get_filtered(candidates, filter_code)
    total_pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = data.get('page', 0)
    if callback.data == 'page_prev':
        if page > 0:
            page -= 1
        else:
            await callback.answer('Это первая страница')
            return
    elif callback.data == 'page_next':
        if page < total_pages - 1:
            page += 1
        else:
            await callback.answer('Это последняя страница')
            return
    await state.update_data(page=page)
    await refresh_books_message(callback, state)
    await callback.answer()


@dp.callback_query(OnboardingState.choosing_books, F.data == 'books_autofill')
async def books_autofill(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    candidates = data.get('candidates', [])
    filter_code = data.get('filter', 'all')
    filtered = get_filtered(candidates, filter_code)
    selected = data.get('selected_books', [])
    goal = data.get('goal_books', 12)
    need = goal - len(selected)
    if need <= 0:
        await callback.answer('Уже набрано достаточно книг ✅')
        return
    titles = [b['title'] for b in selected]
    remaining = [b for b in filtered if b['title'] not in titles]
    if not remaining:
        await callback.answer('В этом жанре больше нечего добавлять', show_alert=True)
        return
    add = random.sample(remaining, min(need, len(remaining)))
    selected = selected + add
    await state.update_data(selected_books=selected)
    await refresh_books_message(callback, state)
    await callback.answer(f'Добрал {len(add)} книг 🎲')


@dp.callback_query(OnboardingState.choosing_books, F.data == 'books_done')
async def books_done(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get('selected_books', [])
    goal = data.get('goal_books', 12)
    if not selected:
        await callback.answer('Выбери хотя бы одну книгу или нажми 🎲!', show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    note = ''
    if len(selected) < goal:
        note = f'\n(Пока {len(selected)} из {goal} — остальные добавишь через /add)'
    await callback.message.answer(
        f'📚 В плане {len(selected)} книг.{note}\n\n'
        '📅 В какие дни получать напоминания?\n'
        'Выбери дни или «Каждый день», потом жми «Сохранить».',
        reply_markup=get_days_keyboard()
    )
    await state.set_state(OnboardingState.choosing_reminder_days)
    await callback.answer()


@dp.callback_query(OnboardingState.choosing_reminder_days)
async def process_day_selection(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected_days = data.get('reminder_days', [])
    action = callback.data

    if action == 'day_everyday':
        if 'everyday' in selected_days:
            selected_days = []
        else:
            selected_days = ['everyday']
    elif action == 'days_done':
        if not selected_days:
            await callback.answer('Выбери хотя бы один день!', show_alert=True)
            return
        await state.update_data(reminder_days=selected_days)
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            '⏰ Во сколько отправлять напоминание в эти дни? Время по Москве.\n'
            'Напиши в формате ЧЧ:ММ (например: 21:30)'
        )
        await state.set_state(OnboardingState.waiting_for_reminder_time)
        await callback.answer()
        return
    else:
        day_code = action.split('_')[1]
        if 'everyday' in selected_days:
            selected_days.remove('everyday')
        if day_code in selected_days:
            selected_days.remove(day_code)
        else:
            selected_days.append(day_code)

    await state.update_data(reminder_days=selected_days)
    await callback.message.edit_reply_markup(reply_markup=get_days_keyboard(selected_days))
    await callback.answer()


@dp.message(OnboardingState.waiting_for_reminder_time)
async def process_reminder(message: Message, state: FSMContext):
    if not message.text:
        return
    try:
        parsed = datetime.strptime(message.text.strip(), '%H:%M')
    except ValueError:
        await message.answer('Формат времени: ЧЧ:ММ, например 21:30. Попробуй ещё раз.')
        return
    reminder_time = parsed.strftime('%H:%M')

    data = await state.get_data()
    user_id = message.from_user.id
    username = message.from_user.username or ''
    first_name = message.from_user.first_name or 'Друг'
    days_str = ','.join(data.get('reminder_days', ['everyday']))
    goal = data.get('goal_books', 12)
    favorites = data.get('favorites', '')
    genres = data.get('genres', [])
    interests = ', '.join(GENRES[c]['label'] for c in genres if c in GENRES)

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        'INSERT OR REPLACE INTO users (id, username, first_name, favorites, interests, goal_books, reminder_days, reminder_time) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (user_id, username, first_name, favorites, interests, goal, days_str, reminder_time)
    )
    for book in data.get('selected_books', []):
        cur.execute(
            'INSERT INTO user_books (user_id, title, author, total_pages, status) VALUES (?, ?, ?, ?, ?)',
            (user_id, book['title'], book['author'], book.get('pages', 0), 'want_to_read')
        )
    conn.commit()
    conn.close()
    await state.clear()

    user = get_user(user_id)
    books = get_user_books(user_id)
    await message.answer(
        f'🎉 Готово, {first_name}! Я записал всё в базу.\n\n' +
        build_plan_text(user, books) +
        '\n\nПроверить память: /plan\nДобавить книгу: /add Название'
    )
    if books:
        await message.answer('📖 С чего начнём читать прямо сейчас?', reply_markup=get_read_keyboard(books))


# === НАПОМИНАНИЯ (по Москве, 1 раз в день) ===

async def send_daily_reminders():
    while True:
        now_msk = datetime.now(timezone.utc) + timedelta(hours=MOSCOW_OFFSET)
        time_str = now_msk.strftime('%H:%M')
        day_str = calendar.day_abbr[now_msk.weekday()].lower()
        date_str = now_msk.strftime('%Y-%m-%d')

        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM users WHERE reminder_time = ?', (time_str,))
        users = cur.fetchall()
        for u in users:
            days = u['reminder_days'] or 'everyday'
            ok_day = ('everyday' in days) or (day_str in days.split(','))
            already_sent = u['last_reminder_date'] == date_str
            if ok_day and not already_sent:
                try:
                    await bot.send_message(
                        u['id'],
                        f"🌙 Привет, {u['first_name']}! Время почитать.\n"
                        f"Твоя цель на год: {u['goal_books']} книг. Даже 10 страниц сегодня — это шаг вперёд. 📖"
                    )
                    cur.execute('UPDATE users SET last_reminder_date = ? WHERE id = ?', (date_str, u['id']))
                    conn.commit()
                except Exception as e:
                    logging.error(f'Ошибка напоминания для {u["id"]}: {e}')
        conn.close()
        await asyncio.sleep(30)


# === KEEP-ALIVE ===

async def keep_alive():
    await asyncio.sleep(60)
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(SERVICE_URL, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    logging.info(f'Keep-alive ping: {resp.status}')
        except Exception as e:
            logging.warning(f'Keep-alive error: {e}')
        await asyncio.sleep(600)


async def run_polling():
    try:
        await dp.start_polling(bot)
    except Exception as e:
        logging.error(f'Polling упал: {e}')


async def handle_root(request):
    return web.Response(text='Book bot is alive!')


# === ЗАПУСК ===

async def main():
    asyncio.create_task(send_daily_reminders())
    asyncio.create_task(keep_alive())
    asyncio.create_task(run_polling())

    app = web.Application()
    app.router.add_get('/', handle_root)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get('PORT', 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()

    print('✅ Бот запущен: жанры, список под цель, фильтр по жанрам, выбор что читать')
    await asyncio.Event().wait()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('Бот остановлен.')
