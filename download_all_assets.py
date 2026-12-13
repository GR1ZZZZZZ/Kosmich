import asyncio, os, aiohttp
from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from dotenv import load_dotenv
load_dotenv()

TOKEN = os.getenv('TELEGRAM_BOT_TOKEN_TASKS')
print(f"DEBUG: TOKEN = {TOKEN[:20] if TOKEN else 'NOT FOUND'}")

fids = {
    'help_bg': 'AgACAgIAAxkBAAIEpmscHDDiRLHyBcA3akCSSE9EdQW_AALoJmsbHaLhSITsR5J0N2XeAQADAgADeQADPQQ',
    'top_refs_usdt': os.getenv('TASKS_TOP_FID_REFS_USDT'),
    'top_refs_stars': os.getenv('TASKS_TOP_FID_REFS_STARS'),
    'top_tasks_usdt': os.getenv('TASKS_TOP_FID_TASKS_USDT'),
    'top_tasks_stars': os.getenv('TASKS_TOP_FID_TASKS_STARS'),
    'wd_cryptobot': 'AgACAgIAAxkBAAICgGsaeXLNiMRj7nqCoeoMyBSMt_guAAIjHmsbMAPQSCt5Ev9GsUriAQADAgADeQADPQQ',
    'wd_xrocket': 'AgACAgIAAxkBAAICM2saYtYD_vXjEkks2zsK-8E7jIsfAAKeHWsbMAPQSAoHeonrLVawAQADAgADeQADPQQ',
    'wd_stars': 'AgACAgIAAxkBAAICN2saY6tRDl4mZoqzBbX4R5XdOtibAAKiHWsbMAPQSCx7PGUHVqlTAQADAgADeQADPQQ',
    'wd_gifts': 'AgACAgIAAxkBAAIClWsafBm12bktLC6MxRmlAThZNmJ1AAJMHmsbMAPQSNbs3Tm7bjRqAQADAgADeQADPQQ',
    'piggy_stars': os.getenv('TASKS_PIGGY_FID_STARS'),
    'piggy_usdt': os.getenv('TASKS_PIGGY_FID_USDT'),
    'piggy_results': 'AgACAgIAAxkBAAIEB2sbwCBM-K4vGkJdn3tuU3vxReMaAAK4I2sbMAPYSB6L3yNDaomJAQADAgADeQADPQQ',
}

async def download_all():
    session = AiohttpSession()
    bot = Bot(token=TOKEN, session=session)
    os.makedirs('bots/assets', exist_ok=True)
    for name, fid in fids.items():
        if not fid:
            print(f'Skip {name}: no fid')
            continue
        try:
            file = await bot.get_file(fid)
            data = await bot.download_file(file.file_path)
            raw = data.read() if hasattr(data, 'read') else data
            with open(f'bots/assets/{name}.jpg', 'wb') as f:
                f.write(raw)
            print(f'OK: {name}.jpg ({len(raw)} bytes)')
        except Exception as e:
            print(f'FAIL {name}: {e}')
    await bot.session.close()

asyncio.run(download_all())