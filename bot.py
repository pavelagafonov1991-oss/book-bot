import os
import asyncio
import logging
import aiohttp
from datetime import datetime, time
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web
from database import get_connection

# === НАСТРОЙКИ ===
BOT_TOKEN = os.environ.get('BOT_TOKEN')
GOOGLE_BOOKS_API_KEY = "" # Можно получить бесплатно в Google Cloud Console, но работает и без ключа (с лимитами)
logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# === МАШИНА СОСТОЯНИЙ ДЛЯ ОНБОРДИНГА ===
class OnboardingState(StatesGroup):
    waiting_for_favorites = State()
    waiting_for_interests = State()
    waiting_for_goal = State()
    waiting_for_reminder_time = State()

# === ФУНКЦИЯ ПОИСКА КНИГ (Google Books API) ===
async def search_books(query: str, max_results: int = 5):
    url = f"https://www.googleapis.com/books/v1/volumes?q={query}&maxResults={max_results}"
    if GOOGLE_BOOKS_API_KEY:
        url += f"&key={GOOGLE_BOOKS_API_KEY}"
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                data = await response.json()
                books = []
                for item in data.get('items', []):
                    info = item.get('volumeInfo', {})
                    books.append({
                        'title': info.get('title', 'Без названия'),
                        'author': ', '.join(info.get('authors', ['Неизвестно'])),
                        'pages': info.get('pageCount', 0),
                        'description': info.get('description', '')[:100] + '...'
                    })
                return books
    except Exception as e:
        logging.error(f"Ошибка поиска книг: {e}")
        return []

# === ОБРАБОТЧИКИ ===

@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    user_id = message.from_user.id
    conn = get_connection()
    cursor = conn.cursor()
    
    # Проверяем, проходил ли пользователь онбординг
    cursor.execute("SELECT id FROM users WHERE id = ? AND goal_books IS NOT NULL", (user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        await message.answer(f"👋 С возвращением! Твой план на год активен.")
        # Здесь можно показать меню или прогресс
    else:
        await message.answer(
            "👋 Привет! Я помогу тебе читать осознанно в 2027 году.\n\n"
            "Для начала расскажи: какие 3-5 книг тебе больше всего понравились? "
            "(Напиши их названия через запятую или с новой строки)"
        )
        await state.set_state(OnboardingState.waiting_for_favorites)

# --- ЭТАП 1: Любимые книги ---
@dp.message(OnboardingState.waiting_for_favorites)
async def process_favorites(message: Message, state: FSMContext):
    await state.update_data(favorites=message.text)
    await message.answer(
        "Отличный выбор! 📚\n\n"
        "А что бы ты хотел почитать в ближайшее время? "
        "Можешь написать жанры (например: 'фантастика, психология') или конкретные темы."
    )
    await state.set_state(OnboardingState.waiting_for_interests)

# --- ЭТАП 2: Интересы и генерация рекомендаций ---
@dp.message(OnboardingState.waiting_for_interests)
async def process_interests(message: Message, state: FSMContext):
    interests = message.text
    await state.update_data(interests=interests)
    
    # Ищем книги по интересам
    await message.answer("🔍 Ищу интересные книги для тебя... Подожди минуту!")
    books = await search_books(interests, max_results=5)
    
    if not books:
        await message.answer("Не удалось найти книги по запросу. Давай попробуем позже. А пока скажи, сколько книг хочешь прочитать в 2027 году? (например: 12)")
        await state.set_state(OnboardingState.waiting_for_goal)
        return

    # Формируем список для выбора
    builder = InlineKeyboardBuilder()
    for i, book in enumerate(books):
        builder.button(text=f"📖 {book['title']}", callback_data=f"rec_book_{i}")
    builder.adjust(1)
    
    # Сохраняем найденные книги во временное состояние
    await state.update_data(recommendations=books)
    
    await message.answer(
        f"Вот что я нашел по твоему запросу '{interests}':\n\n"
        "Выбери книги, которые хочешь добавить в свой план на год:",
        reply_markup=builder.as_markup()
    )
    # После выбора книг перейдем к цели, но пока ждем колбэки

# Обработка выбора книги из рекомендаций
@dp.callback_query(F.data.startswith("rec_book_"))
async def select_recommendation(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.split("_")[-1])
    data = await state.get_data()
    books = data.get('recommendations', [])
    
    if idx < len(books):
        book = books[idx]
        # Добавляем книгу в список "хочу прочитать" (пока в состоянии)
        selected = data.get('selected_books', [])
        selected.append(book)
        await state.update_data(selected_books=selected)
        await callback.answer(f"Добавлено: {book['title']}")
        
        # Можно сделать кнопку "Готово" или просто ждать, пока пользователь напишет цель
        # Для простоты: после выбора хотя бы одной книги просим цель
        if len(selected) >= 1: 
             await callback.message.answer(
                 "Отлично! Теперь скажи, сколько книг ты хочешь прочитать в 2027 году? "
                 "(Например: 12, 24, 52 или свое число)"
             )
             await state.set_state(OnboardingState.waiting_for_goal)

# --- ЭТАП 3: Цель на год ---
@dp.message(OnboardingState.waiting_for_goal)
async def process_goal(message: Message, state: FSMContext):
    try:
        goal = int(message.text)
    except ValueError:
        await message.answer("Пожалуйста, введи число. Сколько книг хочешь прочитать?")
        return
        
    await state.update_data(goal_books=goal)
    await message.answer(
        f"Цель принята: {goal} книг в год! 🎯\n\n"
        "Во сколько тебе удобно получать мягкое напоминание о чтении? "
        "(Например: 21:00, 22:00, 08:00)"
    )
    await state.set_state(OnboardingState.waiting_for_reminder_time)

# --- ЭТАП 4: Время напоминания и финализация ---
@dp.message(OnboardingState.waiting_for_reminder_time)
async def process_reminder(message: Message, state: FSMContext, fsm_data: dict):
    reminder_time = message.text
    user_id = message.from_user.id
    username = message.from_user.username or ""
    first_name = message.from_user.first_name or "Друг"
    
    # Сохраняем пользователя в БД
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO users (id, username, first_name, goal_books, reminder_time) VALUES (?, ?, ?, ?, ?)",
        (user_id, username, first_name, fsm_data.get('goal_books', 12), reminder_time)
    )
    
    # Сохраняем выбранные книги в БД
    selected_books = fsm_data.get('selected_books', [])
    for book in selected_books:
        cursor.execute(
            "INSERT INTO user_books (user_id, title, author, total_pages, status) VALUES (?, ?, ?, ?, 'want_to_read')",
            (user_id, book['title'], book['author'], book['pages'])
        )
        
    conn.commit()
    conn.close()
    await state.clear()
    
    await message.answer(
        f"🎉 Всё готово, {first_name}!\n\n"
        f"✅ Цель: {fsm_data.get('goal_books')} книг\n"
        f"⏰ Напоминания: каждый день в {reminder_time}\n"
        f"📚 В плане уже {len(selected_books)} книг\n\n"
        "Я буду мягко напоминать тебе о чтении. Если пропустишь день — ничего страшного, просто продолжай!"
    )

# === НАПОМИНАНИЯ (ФОНОВАЯ ЗАДАЧА) ===
async def send_daily_reminders():
    """Проверяет пользователей и отправляет напоминания в нужное время."""
    while True:
        now = datetime.now().strftime("%H:%M")
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, first_name, goal_books FROM users WHERE reminder_time = ?", (now,))
        users = cursor.fetchall()
        conn.close()
        
        for user in users:
            try:
                await bot.send_message(
                    user['id'],
                    f"🌙 Привет, {user['first_name']}! Время почитать.\n\n"
                    f"Твоя цель на год: {user['goal_books']} книг. "
                    f"Сегодняшний вечер — отличный шанс приблизиться к ней. 📖"
                )
            except Exception as e:
                logging.error(f"Не удалось отправить напоминание пользователю {user['id']}: {e}")
                
        # Ждем 60 секунд до следующей проверки
        await asyncio.sleep(60)

# === ГЛАВНАЯ ФУНКЦИЯ ЗАПУСКА ===
async def main():
    # Запускаем задачу напоминаний в фоне
    asyncio.create_task(send_daily_reminders())
    
    # Запускаем поллинг бота
    asyncio.create_task(dp.start_polling(bot))
    
    # Фиктивный веб-сервер для Render
    app = web.Application()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', 8080)
    await site.start()
    
    print("✅ Бот запущен с онбордингом, поиском книг и напоминаниями!")
    await asyncio.Event().wait()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен.")
