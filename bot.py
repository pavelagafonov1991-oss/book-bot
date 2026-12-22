import os
import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message

# Берем токен из переменных окружения Render (безопасно!)
BOT_TOKEN = os.environ.get('BOT_TOKEN')

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_name = message.from_user.first_name
    await message.answer(f"👋 Привет, {user_name}!\n\nЯ работаю на сервере Render! 🌍")

@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer("Я помогу тебе читать больше.")

async def main():
    print("✅ Бот запущен на Render...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
