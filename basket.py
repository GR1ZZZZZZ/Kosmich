
import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message
import time
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.client.session.aiohttp import AiohttpSession
# Настройка прокси
PROXY_URL = "socks5://127.0.0.1:10808"

# Создаем специальную сессию с прокси
session = AiohttpSession(proxy=PROXY_URL)

TOKEN = "8979815689:AAFaW5LG4ucO5J0SQkrhjQjvJVm3ak-4a6Q"

bot = Bot(TOKEN, session=session)
dp = Dispatcher()


@dp.message(Command("play"))
async def play(message: Message):
    # Дартс
    dart = await bot.send_dice(
        chat_id=message.chat.id,
        emoji="🎯"
    )

    await asyncio.sleep(4)

    await message.answer(
        f"🎯 Value: {dart.dice.value}"
    )

    # Баскетбол
    basketball = await bot.send_dice(
        chat_id=message.chat.id,
        emoji="🏀"
    )

    await asyncio.sleep(5)

    await message.answer(
        f"🏀 Value: {basketball.dice.value}"
    )


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

