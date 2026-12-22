import os
import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from aiohttp import web
from database import get_connection  # Импортируем работу с БД

BOT_TOKEN = os.environ.get('BOT_TOKEN')
logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username or ""
    first_name = message.from_user.first_name or "Друг"
    
    # 1. Проверяем, есть ли пользователь в базе
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    
    if not user:
        # 2. Если нет - добавляем нового пользователя
        cursor.execute(
            "INSERT INTO users (id, username, first_name) VALUES (?, ?, ?)",
            (user_id, username, first_name)
        )
        conn.commit()
        welcome_text = f"👋 Привет, {first_name}!\n\nЯ добавил тебя в базу данных. Теперь я буду помнить твои книги и прогресс!"
    else:
        welcome_text = f"👋 С возвращением, {first_name}!\n\nЯ всё помню. Твой прогресс сохранен."
        
    conn.close()
    await message.answer(welcome_text)

@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer("Я помогу тебе читать больше. Скоро здесь будет меню!")

async def main():
    # Запускаем бота
    asyncio.create_task(dp.start_polling(bot))
    
    # Запускаем фиктивный веб-сервер для Render
    app = web.Application()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', 8080)
    await site.start()
    
    print("✅ Бот запущен с базой данных SQLite!")
    await asyncio.Event().wait()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен.")
