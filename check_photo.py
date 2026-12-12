import asyncio
import os
import io
from dotenv import load_dotenv
from PIL import Image
from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession

load_dotenv()

async def check_photo():
    token = os.getenv('TELEGRAM_BOT_TOKEN_TASKS')
    if not token:
        print('No token')
        return
    session = AiohttpSession()
    bot = Bot(token=token, session=session)
    try:
        file = await bot.get_file('AgACAgIAAxkBAAIEpmscHDDiRLHyBcA3akCSSE9EdQW_AALoJmsbHaLhSITsR5J0N2XeAQADAgADeQADPQQ')
        print(f'file_path: {file.file_path}')
        print(f'file_size: {file.file_size}')
        print(f'file_unique_id: {file.file_unique_id}')
        data = await bot.download_file(file.file_path)
        raw = data.read() if hasattr(data, 'read') else data
        img = Image.open(io.BytesIO(raw))
        print(f'Image size: {img.size}')
        print(f'Image mode: {img.mode}')
    except Exception as e:
        print(f'Error: {e}')
    finally:
        await bot.session.close()

asyncio.run(check_photo())