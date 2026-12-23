import os
import asyncio
import logging
import calendar
import aiohttp
from datetime import datetime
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
GOOGLE_BOOKS_API_KEY = "" # Можно оставить пустым, работает с лимитами
logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# === МАШИНА СОСТОЯНИЙ ===
class OnboardingState(StatesGroup):
    waiting_for_favorites = State()
    waiting_for_interests = State()
    waiting_for_goal = State()
    choosing_reminder_days = State()
    waiting_for_reminder_time = State()

# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===

def get_days_keyboard(selected_days=None):
    """Генерирует клавиатуру для выбора дней."""
    if selected_days is None:
        selected_days = []
        
    days = [
        ("Пн", "mon"), ("Вт", "tue"), ("Ср", "wed"), 
        ("Чт", "thu"), ("Пт", "fri"), ("Сб", "sat"), ("Вс", "sun")
    ]
    
    builder = InlineKeyboardBuilder()
    for text, day_code in days:
        btn_text = f"✅ {text}" if day_code in selected_days else text
        builder.button(text=btn_text, callback_data=f"day_{day_code}")
    
    builder.adjust(4) 
    
    everyday_text = "✅ Каждый день" if "everyday" in selected_days else "Каждый день"
    builder.button(text=everyday_text, callback_data="day_everyday")
    
    builder.button(text="💾 Сохранить и далее", callback_data="days_done")
    builder.adjust(4, 1) 
    
    return builder.as_markup()

async def search_books(query: str, max_results: int = 5):
    """Ищет книги через Google Books API."""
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
                    })
                return books
    except Exception as e:
        logging.error(f"Ошибка поиска книг: {e}")
        return []

# === ОБРАБОТЧИКИ ОНБОРДИНГА ===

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
        await message.answer(f"👋 С возвращением! Твой план на год активен. Используй меню для управления.")
    else:
        await message.answer(
            "👋 Привет! Я помогу тебе читать осознанно в 2027 году.\n\n"
            "Для начала расскажи: какие 3-5 книг тебе больше всего понравились? "
            "(Напиши их названия через запятую)"
        )
        await state.set_state(OnboardingState.waiting_for_favorites)

@dp.message(OnboardingState.waiting_for_favorites)
async def process_favorites(message: Message, state: FSMContext):
    await state.update_data(favorites=message.text)
    await message.answer(
        "Отличный выбор! 📚\n\n"
        "А что бы ты хотел почитать в ближайшее время? "
        "Напиши жанры (например: 'фантастика, психология') или темы."
    )
    await state.set_state(OnboardingState.waiting_for_interests)

@dp.message(OnboardingState.waiting_for_interests)
async def process_interests(message: Message, state: FSMContext):
    interests = message.text
    await state.update_data(interests=interests)
    
    await message.answer("🔍 Ищу интересные книги для тебя... Подожди минуту!")
    books = await search_books(interests, max_results=5)
    
    if not books:
        await message.answer("Не удалось найти книги. Давай просто укажем цель. Сколько книг хочешь прочитать в 2027 году?")
        await state.set_state(OnboardingState.waiting_for_goal)
        return

    builder = InlineKeyboardBuilder()
    for i, book in enumerate(books):
        builder.button(text=f"📖 {book['title']}", callback_data=f"rec_book_{i}")
    builder.adjust(1)
    
    await state.update_data(recommendations=books)
    
    await message.answer(
        f"Вот что я нашел по запросу '{interests}':\nВыбери книги для плана:",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(F.data.startswith("rec_book_"))
async def select_recommendation(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.split("_")[-1])
    data = await state.get_data()
    books = data.get('recommendations', [])
    
    if idx < len(books):
        book = books[idx]
        selected = data.get('selected_books', [])
        # Проверка на дубликаты
        if not any(b['title'] == book['title'] for b in selected):
            selected.append(book)
            await state.update_data(selected_books=selected)
            await callback.answer(f"Добавлено: {book['title']}")
            
            # После выбора хотя бы одной книги предлагаем перейти к цели
            # (для простоты интерфейса)
            await callback.message.answer(
                 "Книги добавлены! Теперь скажи, сколько книг ты хочешь прочитать в 2027 году? (число)"
             )
             await state.set_state(OnboardingState.waiting_for_goal)
        else:
            await callback.answer("Эта книга уже в списке!")

@dp.message(OnboardingState.waiting_for_goal)
async def process_goal(message: Message, state: FSMContext):
    try:
        goal = int(message.text)
    except ValueError:
        await message.answer("Пожалуйста, введи число.")
        return
        
    await state.update_data(goal_books=goal)
    
    await message.answer(
        "📅 В какие дни получать напоминания?\n\n"
        "Выбери дни или 'Каждый день'. Когда закончишь — жми 'Сохранить'.",
        reply_markup=get_days_keyboard()
    )
    await state.set_state(OnboardingState.choosing_reminder_days)

@dp.callback_query(OnboardingState.choosing_reminder_days)
async def process_day_selection(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected_days = data.get('reminder_days', [])
    action = callback.data
    
    if action == "day_everyday":
        if "everyday" in selected_days:
            selected_days = []
        else:
            selected_days = ["everyday"]
    elif action == "days_done":
        if not selected_days:
            await callback.answer("Выбери хотя бы один день!", show_alert=True)
            return
            
        await state.update_data(reminder_days=selected_days)
        await callback.message.delete()
        await callback.message.answer("Во сколько отправлять напоминание в эти дни? (например: 21:00)")
        await state.set_state(OnboardingState.waiting_for_reminder_time)
        return
    else:
        day_code = action.split("_")[1]
        if "everyday" in selected_days:
            selected_days.remove("everyday")
            
        if day_code in selected_days:
            selected_days.remove(day_code)
        else:
            selected_days.append(day_code)
            
    await state.update_data(reminder_days=selected_days)
    await callback.message.edit_reply_markup(reply_markup=get_days_keyboard(selected_days))
    await callback.answer()

@dp.message(OnboardingState.waiting_for_reminder_time)
async def process_reminder(message: Message, state: FSMContext, fsm_data: dict):
    reminder_time = message.text
    user_id = message.from_user.id
    username = message.from_user.username or ""
    first_name = message.from_user.first_name or "Друг"
    
    # Преобразуем список дней в строку для БД
    days_str = ",".join(fsm_data.get('reminder_days', ['everyday']))
    
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO users (id, username, first_name, goal_books, reminder_days, reminder_time) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, username, first_name, fsm_data.get('goal_books', 12), days_str, reminder_time)
    )
    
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
        f"⏰ Напоминания: {days_str.replace(',', ', ')} в {reminder_time}\n"
        f"📚 В плане: {len(selected_books)} книг"
    )

# === ФОНОВАЯ ЗАДАЧА НАПОМИНАНИЙ ===
async def send_daily_reminders():
    while True:
        now = datetime.now()
        current_time_str = now.strftime("%H:%M")
        current_day_str = calendar.day_abbr[now.weekday()].lower() 
        
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, first_name, goal_books, reminder_days, reminder_time FROM users WHERE reminder_time = ?", (current_time_str,))
        users = cursor.fetchall()
        conn.close()
        
        for user in users:
            days_setting = user['reminder_days']
            should_send = ("everyday" in days_setting) or (current_day_str in days_setting)
                
            if should_send:
                try:
                    await bot.send_message(
                        user['id'],
                        f"🌙 Привет, {user['first_name']}! Время почитать.\nЦель на год: {user['goal_books']} книг. 📖"
                    )
                except Exception as e:
                    logging.error(f"Ошибка напоминания: {e}")
                    
        await asyncio.sleep(60)

# === ЗАПУСК ===
async def main():
    asyncio.create_task(send_daily_reminders())
    asyncio.create_task(dp.start_polling(bot))
    
    app = web.Application()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', 8080)
    await site.start()
    
    print("✅ Бот запущен с полным онбордингом и умными напоминаниями!")
    await asyncio.Event().wait()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен.")
