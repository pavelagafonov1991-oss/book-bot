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


def get_filtered(items, filter_code):
    if filter_code == 'all':
        return items
    return [b for b in items if b.get('genre') == filter_code]


def plan_page_text(filtered, page, total, goal, filter_label):
    total_pages = max(1, (len(filtered) + PAGE_SIZE - 1) // PAGE_SIZE)
    start = page * PAGE_SIZE
    chunk = filtered[start:start + PAGE_SIZE]
    lines = [
        f'📚 Твой список на год: {total} книг (цель {goal}).',
        f'Жанр: {filter_label} · страница {page + 1}/{total_pages}',
        '',
    ]
    if not chunk:
        lines.append('В этом жанре пусто — выбери другой кнопкой выше.')
    for i, b in enumerate(chunk, start=start):
        pages = b['pages'] if b['pages'] else '?'
        genre_label = GENRES.get(b.get('genre', ''), {}).get('label', '')
        lines.append(f"{i + 1}. {b['title']} — {b['author']}, {pages} стр. {genre_label}")
    lines.append('')
    lines.append('Жми ❌ на книге — уберу её и сразу предложу другую взамен.')
    return '\n'.join(lines)


def get_plan_keyboard(plan, page, genres, filter_code):
    filtered = get_filtered(plan, filter_code)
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
        builder.row(InlineKeyboardButton(
            text=f'❌ {i + 1}. {book["title"][:35]}',
            callback_data=f'drop_{i}'
        ))
    if total_pages > 1:
        builder.row(
            InlineKeyboardButton(text='⬅️', callback_data='page_prev'),
            InlineKeyboardButton(text=f'{page + 1}/{total_pages}', callback_data='page_noop'),
            InlineKeyboardButton(text='➡️', callback_data='page_next'),
        )
    builder.row(InlineKeyboardButton(text='🔄 Заменить всю страницу', callback_data='swap_page'))
    builder.row(InlineKeyboardButton(text=f'✅ Сохранить список ({len(plan)})', callback_data='plan_done'))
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

async def search_books(query, max_results=10, start_index=0):
    url = 'https://www.googleapis.com/books/v1/volumes'
    params = {'q': query, 'maxResults': max_results, 'startIndex': start_index, 'langRestrict': 'ru'}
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
    target = min(max(goal * 3, 30), 100)

    # Google Books: листаем вглубь по каждому жанру
    for code in genres[:4]:
        for start in (0, 10, 20):
            found = await search_books(GENRES[code]['query'], max_results=10, start_index=start)
            for b in found:
                key = b['title'].lower()
                if key not in seen and key not in fav_set:
                    seen.add(key)
                    b['genre'] = code
                    pool.append(b)
            if len(pool) >= target:
                break
        if len(pool) >= target:
            break

    # Кураторский запас по выбранным жанрам
    for code in genres:
        for b in GENRES[code]['books']:
            key = b['title'].lower()
            if key not in seen and key not in fav_set:
                seen.add(key)
                bb = dict(b)
                bb['genre'] = code
                pool.append(bb)

    # Если меньше цели — добор из остальных жанров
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

    random.shuffle(pool)
    return pool


async def fetch_more(state: FSMContext, genre_code=None):
    """Докачивает новые варианты из Google, когда запас иссяк."""
    data = await state.get_data()
    genres = data.get('genres', [])
    offsets = data.get('offsets', {})
    pool = data.get('candidates', [])
    seen = {b['title'].lower() for b in pool}
    codes = [genre_code] if genre_code and genre_code in GENRES else genres[:1]
    added = 0
    for code in codes:
        start = offsets.get(code, 30)
        found = await search_books(GENRES[code]['query'], max_results=10, start_index=start)
        offsets[code] = start + 10
        for b in found:
            key = b['title'].lower()
            if key not in seen:
                seen.add(key)
                b['genre'] = code
                pool.append(b)
                added += 1
    await state.update_data(candidates=pool, offsets=offsets)
    return added


def pick_replacement(pool, plan, rejected, genre=None):
    taken = {b['title'].lower() for b in plan} | {t.lower() for t in rejected}
    available = [b for b in pool if b['title'].lower() not in taken]
    if genre:
        same = [b for b in available if b.get('genre') == genre]
        if same:
            return random.choice(same)
    if available:
        return random.choice(available)
    return None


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
            'Напиши число (например: 12). Я сразу соберу список из этого количества.'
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
    await message.answer('🔍 Собираю большой список по твоим жанрам, подожди немного...')

    data = await state.get_data()
    genres = data.get('genres', [])
    pool = await build_candidate_pool(genres, data.get('favorites', ''), goal)
    plan = pool[:goal]

    await state.update_data(candidates=pool, plan=plan, rejected=[], page=0, filter='all', offsets={})
    text = plan_page_text(plan, 0, len(plan), goal, 'Все жанры')
    kb = get_plan_keyboard(plan, 0, genres, 'all')
    if len(plan) < goal:
        text += f'\n
