
import asyncio
import aiohttp
from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession

async def download_help_bg():
    # Read token from .env
    import os
    from dotenv import load_dotenv
    load_dotenv()
    
    TOKEN = os.getenv("TELEGRAM_BOT_TOKEN_TASKS")
    HELP_PHOTO_FID = os.getenv("HELP_PHOTO_FID")
    
    if not TOKEN or not HELP_PHOTO_FID:
        print("Missing TELEGRAM_BOT_TOKEN_TASKS or HELP_PHOTO_FID in .env")
        return
    
    session = AiohttpSession()
    bot = Bot(token=TOKEN, session=session)
    
    try:
        file = await bot.get_file(HELP_PHOTO_FID)
        data = await bot.download_file(file.file_path)
        raw = data.read() if hasattr(data, "read") else data
        
        # Save to assets
        os.makedirs("bots/assets", exist_ok=True)
        with open("bots/assets/help_bg.jpg", "wb") as f:
            f.write(raw)
        
        print(f"Saved help_bg.jpg ({len(raw)} bytes)")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        await bot.session.close()

asyncio.run(download_help_bg())
