import os
import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from aiohttp import web  # Добавляем библиотеку для веб-сервера

# Берем токен из переменных окружения Render
BOT_TOKEN = os.environ.get('BOT_TOKEN')

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_name = message.from_user.first_name
    await message.answer(f"👋 Привет, {user_name}!\n\nЯ работаю на Render и больше не выключаюсь! 🌍")

@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer("Я помогу тебе читать больше.")

async def main():
    # 1. Запускаем бота в фоне
    asyncio.create_task(dp.start_polling(bot))
    
    # 2. Запускаем фиктивный веб-сервер, чтобы Render думал, что это сайт
    app = web.Application()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', 8080) # Открываем порт 8080
    await site.start()
    
    print("✅ Бот запущен и притворяется сайтом для Render...")
    
    # Ждем вечно, чтобы процесс не завершился
    await asyncio.Event().wait()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен.")
