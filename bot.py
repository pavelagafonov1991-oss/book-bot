import os
import asyncio
import logging
import calendar
from datetime import datetime, timedelta, timezone

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import get_connection

# === НАСТРОЙКИ ===
BOT_TOKEN = os.environ.get('BOT_TOKEN')
SERVICE_URL = os.environ.get('RENDER_EXTERNAL_URL', 'https://book-bot-wqfa.onrender.com')
MOSCOW_OFFSET = 3  # Москва = UTC+3

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DAY_NAMES = {
    'mon': 'Пн', 'tue': 'Вт', 'wed': 'Ср', 'thu': 'Чт',
    'fri': 'Пт', 'sat': 'Сб', 'sun': 'Вс', 'everyday': 'Каждый день'
}

# Резервная подборка, если Google Books ничего не найдёт
FALLBACK_BOOKS = [
    {'title': '4000 недель. Тайм-менеджмент для смертных', 'author': 'Оливер Беркман', 'pages': 304},
    {'title': 'Мастер и Маргарита', 'author': 'Михаил Булгаков', 'pages': 480},
    {'title': 'Думай медленно... решай быстро', 'author': 'Даниэль Канеман', 'pages': 656},
    {'title': 'Пиши, сокращай', 'author': 'Максим Ильяхов, Людмила Сарычева', 'pages': 440},
    {'title': 'Марсианин', 'author': 'Энди Вейер', 'pages': 384},
]


class OnboardingState(StatesGroup):
    waiting_for_favorites = State()
    waiting_for_interests = State()
    choosing_books = State()
    waiting_for_goal = State()
    choosing_reminder_days = State()
    waiting_for_reminder_time = State()


# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===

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


def get_books_keyboard(books, selected_titles):
    builder = InlineKeyboardBuilder()
    for i, book in enumerate(books):
        mark = '✅ ' if book['title'] in selected_titles else '📖 '
        builder.button(text=mark + book['title'][:40], callback_data=f'book_{i}')
    builder.button(text='➡️ Готово, дальше', callback_data='books_done')
    builder.adjust(1)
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


async def search_books(query, max_results=5):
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
            '\n\nКоманды:\n/add Название — добавить книгу\n/reset — настроить заново\n/plan — показать план'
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


# === ОНБОРДИНГ ===

@dp.message(OnboardingState.waiting_for_favorites)
async def process_favorites(message: Message, state: FSMContext):
    if not message.text:
        return
    await state.update_data(favorites=message.text)
    await message.answer(
        'Отличный выбор! 📚\n\n'
        'А что хочешь почитать в ближайшее время? '
        'Напиши жанры или темы (например: фантастика, психология).'
    )
    await state.set_state(OnboardingState.waiting_for_interests)


@dp.message(OnboardingState.waiting_for_interests)
async def process_interests(message: Message, state: FSMContext):
    if not message.text:
        return
    interests = message.text
    await state.update_data(interests=interests)
    await message.answer('🔍 Подбираю книги...')
    books = await search_books(interests, max_results=5)
    note = f"Вот что нашёл по запросу «{interests}»."
    if not books:
        books = list(FALLBACK_BOOKS)
        note = 'Google Books ничего не нашёл, поэтому вот проверенная подборка. Свои книги добавишь позже через /add.'
    await state.update_data(recommendations=books, selected_books=[])
    await message.answer(
        note + '\n\nОтметь нужные книги (нажми ещё раз, чтобы убрать) и жми «Готово»:',
        reply_markup=get_books_keyboard(books, [])
    )
    await state.set_state(OnboardingState.choosing_books)


@dp.callback_query(OnboardingState.choosing_books, F.data.startswith('book_'))
async def select_book(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    books = data.get('recommendations', [])
    idx = int(callback.data.split('_')[1])
    if idx >= len(books):
        await callback.answer()
        return
    book = books[idx]
    selected = data.get('selected_books', [])
    titles = [b['title'] for b in selected]
    if book['title'] in titles:
        selected = [b for b in selected if b['title'] != book['title']]
        await callback.answer('Убрал из плана')
    else:
        selected.append(book)
        await callback.answer('Добавлено ✅')
    await state.update_data(selected_books=selected)
    new_titles = [b['title'] for b in selected]
    await callback.message.edit_reply_markup(reply_markup=get_books_keyboard(books, new_titles))


@dp.callback_query(OnboardingState.choosing_books, F.data == 'books_done')
async def books_done(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get('selected_books', [])
    if not selected:
        await callback.answer('Выбери хотя бы одну книгу!', show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f'📚 В плане {len(selected)} книг.\n\n'
        'Сколько книг хочешь прочитать за 2027 год? Напиши число (например: 12).'
    )
    await state.set_state(OnboardingState.waiting_for_goal)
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
    await message.answer(
        '📅 В какие дни получать напоминания?\n\n'
        'Выбери дни или «Каждый день», потом жми «Сохранить».',
        reply_markup=get_days_keyboard()
    )
    await state.set_state(OnboardingState.choosing_reminder_days)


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
    interests = data.get('interests', '')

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

    # Читаем ИЗ БАЗЫ, чтобы показать, что реально сохранено
    user = get_user(user_id)
    books = get_user_books(user_id)
    await message.answer(
        f'🎉 Готово, {first_name}! Я записал всё в базу.\n\n' +
        build_plan_text(user, books) +
        '\n\nПроверить память в любой момент: /plan\nДобавить книгу: /add Название'
    )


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


# === KEEP-ALIVE: не даём Render усыпить сервис ===

async def keep_alive():
    await asyncio.sleep(60)
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(SERVICE_URL, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    logging.info(f'Keep-alive ping: {resp.status}')
        except Exception as e:
            logging.warning(f'Keep-alive error: {e}')
        await asyncio.sleep(600)  # каждые 10 минут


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

    print('✅ Бот запущен: онбординг, /plan, /add, напоминания по МСК, keep-alive')
    await asyncio.Event().wait()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('Бот остановлен.')
