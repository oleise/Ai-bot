import asyncio
import os
import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiogram.client.session.aiohttp import AiohttpSession
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
XAI_API_KEY = os.getenv("XAI_API_KEY")
PROXY = os.getenv("PROXY")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

# Сессия Telegram с прокси
session = AiohttpSession(proxy=PROXY) if PROXY else AiohttpSession()
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher()

# Клиент Grok через прокси
http_client = httpx.AsyncClient(proxy=PROXY) if PROXY else None
client = AsyncOpenAI(
    api_key=XAI_API_KEY,
    base_url="https://api.x.ai/v1",
    http_client=http_client,
)

SYSTEM_PROMPT = (
    "Ты полезный AI-ассистент в Telegram-боте. "
    "Отвечай кратко, по делу и на русском языке. "
    "Помни контекст предыдущих сообщений в диалоге. "
    "Если вопрос слишком сложный или требует человека — скажи, что передашь администратору."
)

# Память диалогов: user_id -> список сообщений
user_histories = {}

@dp.message(CommandStart())
async def cmd_start(message: Message):
    user_id = message.from_user.id
    # Сбрасываем историю при /start
    user_histories[user_id] = [{"role": "system", "content": SYSTEM_PROMPT}]
    await message.answer(
        "Привет! Я AI-бот на Grok.\n"
        "Просто напиши вопрос — я отвечу и буду помнить контекст диалога.\n"
        "Если нужно живого человека — напиши /admin"
    )

@dp.message(F.text == "/admin")
async def call_admin(message: Message):
    await message.answer("Передал администратору. Он скоро ответит.")
    if ADMIN_ID:
        await bot.send_message(
            ADMIN_ID,
            f"Пользователь @{message.from_user.username or message.from_user.id} "
            f"вызвал администратора."
        )

@dp.message(F.text)
async def ai_reply(message: Message):
    user_id = message.from_user.id
    history = user_histories.setdefault(user_id, [
        {"role": "system", "content": SYSTEM_PROMPT}
    ])

    history.append({"role": "user", "content": message.text})

    # Ограничиваем историю (системный + последние 10 сообщений)
    if len(history) > 11:
        history[:] = [history[0]] + history[-10:]

    thinking = await message.answer("Думаю...")
    try:
        response = await client.chat.completions.create(
            model="grok-4.3",
            messages=history,
            max_tokens=500,
        )
        answer = response.choices[0].message.content
        history.append({"role": "assistant", "content": answer})
        await thinking.edit_text(answer)
    except Exception as e:
        await thinking.edit_text("Ошибка при обращении к AI. Попробуй позже.")
        if ADMIN_ID:
            await bot.send_message(ADMIN_ID, f"Ошибка AI: {e}")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
