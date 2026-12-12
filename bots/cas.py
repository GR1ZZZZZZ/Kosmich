import asyncio
import math
from ast import parse
from collections import Counter
import aiosqlite
import datetime
from datetime import datetime
from aiogram import Router, F, types
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import StateFilter
from aiogram.filters.command import Command
from aiogram.types import ContentType
from aiogram.types import InputFile, InputMediaPhoto
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, BotCommand, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.state import State, StatesGroup
import random
from aiogram.fsm.context import FSMContext
from random import randrange
from random import choice
from aiogram.types.input_file import FSInputFile
from aiogram.types import InputMediaAnimation
from pyrogram.filters import reply_keyboard, reply
from aiocryptopay import AioCryptoPay, Networks
import aiohttp
from datetime import datetime
import decimal
import time
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.client.session.aiohttp import AiohttpSession
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from typing import Optional
from aiogram.exceptions import TelegramRetryAfter

scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
TWIST_COOLDOWN = {}


TWIST_MULTIPLIERS = {
    5: 50,
    4: 6,
    3: 3.4,
    2: 0.1,
}

SPECIAL_MULTIPLIERS = {
    "3+2": 5.0,
    "2+2": 2.2,
}

import os
PROXY_URL = os.getenv("PROXY_URL", "")

if PROXY_URL:
    session = AiohttpSession(proxy=PROXY_URL)
else:
    session = AiohttpSession()

TELEGRAM_BOT_TOKEN = '8802875092:AAG5mG2PTvRiXuLAkzaZH-TcwJvXTGv8pKM'
CRYPTO_TOKEN = "570524:AAThYZvJ1ROAYvZZKMgekbWfpmKdSt3CcIj"
XROCKET_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhcHBJZCI6IjMxMDA4NSIsImp0aSI6ImFwcDozMTAwODU6YzJiYTY3NzEtZDI1Mi00ZGU4LTgyZjctY2FhMzY5MDhjZWUyIiwiaWF0IjoxNzk0OTY4NjY1fQ.wVsYAYgP8vVkPF0Egntc1QKsvZbNlztl2JIVGVpilwU"
crypto = AioCryptoPay(token=CRYPTO_TOKEN, network=Networks.MAIN_NET)




class XRocketClient:
    BASE = "https://pay.xrocket.exchange/api"

    def __init__(self, token: str):
        self.token = token

    async def _request(self, method: str, path: str, json: dict = None):
        headers = {"Rocket-Pay-Key": self.token, "Content-Type": "application/json"}
        async with aiohttp.ClientSession() as s:
            async with s.request(method, f"{self.BASE}{path}", headers=headers, json=json) as r:
                return await r.json()

    async def create_invoice(self, amount: float, currency: str = "USDT",
                             description: str = "Пополнение баланса", num_payments: int = 1):
        return await self._request("POST", "/tg-invoices", {
            "amount": str(amount), "currency": currency,
            "description": description, "numPayments": num_payments
        })

    async def get_invoice(self, invoice_id: str):
        return await self._request("GET", f"/tg-invoices/{invoice_id}")

    async def get_withdrawal_fees(self):
        return await self._request("GET", "/app/withdrawal/fees")

    async def create_withdrawal(self, network: str, address: str, currency: str, amount: float):
        return await self._request("POST", "/app/withdrawal", {
            "network": network, "address": address, "currency": currency, "amount": str(amount)
        })

    async def get_balance(self):
        return await self._request("GET", "/app/info")


xrocket = XRocketClient(XROCKET_TOKEN)

MAX_SHELLS = 8
MAX_STARS = 6
MAX_ANCHORS = 4
SHELL_MULTS = [2, 4, 8, 16, 32, 64, 128, 256]
STAR_MULTS = [1.5, 3, 6, 12, 24, 48]
ANCHOR_MULTS = [1.2, 2.4, 4.8, 9.6]
COLLECTOR_SYMBOLS = ["shell", "star", "anchor", "cherepon", "kosti"]
COLLECTOR_WEIGHTS = [30, 25, 20, 15, 10]

# Rate cache for USDT-RUB from CryptoBot
USDT_RUB_RATE_CACHE = {"rate": None, "ts": 0}

async def get_usdt_rub_rate():
    """Get live USDT-RUB rate from CryptoBot API, cached for 5 minutes"""
    global USDT_RUB_RATE_CACHE
    now = time.time()
    if USDT_RUB_RATE_CACHE["rate"] and now - USDT_RUB_RATE_CACHE["ts"] < 300:
        return USDT_RUB_RATE_CACHE["rate"]
    
    async with aiohttp.ClientSession() as s:
        async with s.get(
            "https://pay.crypt.bot/api/getExchangeRates",
            headers={"Crypto-Pay-API-Token": CRYPTO_TOKEN},
        ) as resp:
            data = await resp.json()
    
    if not data.get("ok"):
        raise RuntimeError("Failed to get exchange rates from CryptoBot")
    
    for r in data["result"]:
        if r["source"] == "USDT" and r["target"] == "RUB" and r.get("is_valid"):
            rate = float(r["rate"])
            USDT_RUB_RATE_CACHE["rate"] = rate
            USDT_RUB_RATE_CACHE["ts"] = time.time()
            return rate
    
    raise RuntimeError("USDT/RUB rate not found in CryptoBot response")


async def create_xrocket_invoice(amount: float, description: str, payload: str):
    """Create xRocket invoice with USDT (like in cas_host.py)"""
    XROCKET_API_URL = "https://pay.api.xrocket.exchange"
    async with aiohttp.ClientSession() as s:
        async with s.post(
            f"{XROCKET_API_URL}/api/v1/invoices",
            headers={"Authorization": f"Bearer {XROCKET_TOKEN}", "Content-Type": "application/json"},
            json={
                "priceAmount": f"{amount:.2f}",
                "priceCurrency": "USDT",
                "description": description,
                "payload": payload,
                "expiresIn": 900000,
            },
        ) as resp:
            data = await resp.json()
    if resp.status != 201:
        error_msg = data.get("message", str(data))
        raise RuntimeError(f"xRocket API error ({resp.status}): {error_msg}")
    return data


def render_line(on_count, max_count, on_emoji, off_emoji, mults):
    line = ""
    mult_line = []
    for i in range(max_count):
        if i < on_count:
            line += on_emoji
            mult_line.append(f"<b>x{mults[i]}</b>")
        else:
            line += off_emoji
            mult_line.append(f"<code>x{mults[i]}</code>")
    return line, " ".join(mult_line)


def render_collector_text(collector, balances, dropped_symbol=None, current_bank=None, earned_xp=None, user_id=None,
                          winning=None, cur_emoji=None, cur_sfx=None, cur_balance=None, ucur="usdt"):
    if cur_sfx is None:
        cur_sfx = "$"
    _conv = ucur == "stars" and cur_sfx == EMOJI["stars"]
    _ca = lambda v: fmt_amount(v / USD_PER_STAR, False) if _conv else _fa(v)
    shell_count = max(0, collector["shells"])
    star_count = max(0, collector["stars"])
    anchor_count = max(0, collector["anchors"])

    display_shell_count = min(shell_count, MAX_SHELLS - 1)
    display_star_count = min(star_count, MAX_STARS - 1)
    display_anchor_count = min(anchor_count, MAX_ANCHORS - 1)

    shell_line, shell_mults = render_line(display_shell_count, MAX_SHELLS - 1, EMOJI["rakushkaon"],
                                          EMOJI["rakushkaoff"], SHELL_MULTS)
    star_line, star_mults = render_line(display_star_count, MAX_STARS - 1, EMOJI["zvezdaon"], EMOJI["zvezdaoff"],
                                        STAR_MULTS)
    anchor_line, anchor_mults = render_line(display_anchor_count, MAX_ANCHORS - 1, EMOJI["yakoron"], EMOJI["yakoroff"],
                                            ANCHOR_MULTS)

    shell_line += EMOJI['moneyoff']
    star_line += EMOJI['moneyoff']
    anchor_line += EMOJI['moneyoff']

    bank = current_bank if current_bank is not None else 0.0

    def random_off_symbol():
        symbols = ["rakushkaoff", "zvezdaoff", "yakoroff", "kostioff", "cherepoff"]
        return EMOJI[random.choice(symbols)]

    symbol_emoji_map = {
        "shell": EMOJI["rakushkaon"],
        "star": EMOJI["zvezdaon"],
        "anchor": EMOJI["yakoron"],
        "kostion": EMOJI["kostion"],
        "cherepon": EMOJI["cherepon"],
    }

    middle_row = (
        f"{random_off_symbol()}{random_off_symbol()}"
        f"{symbol_emoji_map[dropped_symbol] if dropped_symbol else random_off_symbol()}"
        f"{random_off_symbol()}{random_off_symbol()}"
    )

    l_row = f"{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}"
    r_row = f"{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}"

    lines = []

    if winning is not None and winning > 0:
        lines.append(f"<b>{EMOJI['galka']} Победа! (+{_ca(winning)}{cur_sfx})</b>")

    if earned_xp is not None:
        lines.append(f"<b>{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</b>")

    top_block = "\n".join(lines)

    if cur_emoji is None:
        cur_emoji = EMOJI["dollar"]
        balance_line = f"<b>{EMOJI['money']} Баланс: {balances['balance']:.2f} {EMOJI['dollar']}</b>"
    else:
        balance_line = f"<b>{EMOJI['money']} Баланс: {cur_balance} {cur_emoji}</b>"

    text = (
        f"<b>{EMOJI['collector']} Коллектор</b>\n\n"
        f"<b>{EMOJI['earn']} Ставка: {_ca(collector['amount'])}{cur_sfx} {cur_emoji}</b>\n"
        f"<b>{EMOJI['bank']} Банк: {_ca(bank)}{cur_sfx} {cur_emoji}</b>\n\n"
        f"{top_block}\n\n"
        f"<b>Прогресс</b>\n"
        f"{shell_line}\n{shell_mults} · <code>x256</code>\n\n"
        f"{star_line}\n{star_mults} · <code>x48</code>\n\n"
        f"{anchor_line}\n{anchor_mults} · <code>x9.6</code>\n\n"
        f"<b>{l_row}</b>\n"
        f"<b>{EMOJI['lineleft']}{middle_row}{EMOJI['lineright']}</b>\n"
        f"<b>{r_row}</b>\n\n"
        f"{balance_line}"
    )

    return text

def calculate_collector_bank(amount, shells, stars, anchors):
    bank = 0.0
    if shells > 0:
        bank += amount * SHELL_MULTS[shells - 1]
    if stars > 0:
        bank += amount * STAR_MULTS[stars - 1]
    if anchors > 0:
        bank += amount * ANCHOR_MULTS[anchors - 1]
    return round(bank, 2)

DEFAULT_ASSET = "USDT"
CRYPTO_ASSETS = ["USDT", "TON", "BTC", "ETH", "BNB", "TRX", "USDC"]

COMMISSION = 0.030
CHECK_INTERVAL = 7  

from datetime import datetime
from zoneinfo import ZoneInfo
import time

user_cooldowns = {}
BONUS_START_HOUR = 23  
BONUS_END_HOUR = 0  
MOSCOW_TZ = ZoneInfo("Europe/Moscow")

bonus_stats = {
    "sent_success": 0,
    "sent_failed": 0,
    "total_bonus_amount": 0,

    "claimed_users": 0,
    "claimed_amount": 0,

    "expired_users": 0,
    "expired_amount": 0,
}


def time_until_bonus():
    now = datetime.now(MOSCOW_TZ)

    next_bonus = now.replace(
        hour=23,
        minute=0,
        second=0,
        microsecond=0
    )

    if now >= next_bonus:
        next_bonus += timedelta(days=1)

    delta = next_bonus - now

    hours, remainder = divmod(int(delta.total_seconds()), 3600)
    minutes, _ = divmod(remainder, 60)

    return hours, minutes


def is_bonus_claim_time() -> bool:
    now = datetime.now(MOSCOW_TZ)


    return now.hour == BONUS_START_HOUR


def check_cooldown(user_id: int, seconds: int = 2):
    now = time.time()
    last = user_cooldowns.get(user_id)

    if last and now - last < seconds:
        return False, round(seconds - (now - last), 1)

    user_cooldowns[user_id] = now
    return True, 0


MIN_BET = 0.1
MAX_BET = 200


async def check_text_cooldown(message, user_id, seconds: int = 4) -> bool:
    """Кулдаун текстовой ставки. True — можно продолжать, False — выйти из хендлера."""
    current_time = time.time()
    last_time = user_cooldowns.get(user_id, 0)

    if current_time - last_time < seconds:
        await message.reply("⏳ Подождите результат прошлой иры")
        return False

    user_cooldowns[user_id] = current_time
    return True


async def check_bet_range(message, amount: float, *, word: str = "корректную",
                          use_answer: bool = False) -> bool:
    """Проверка диапазона ставки. True — сумма допустима, False — выйти из хендлера."""
    if MIN_BET <= amount <= MAX_BET:
        return True

    text = f"<b>{EMOJI['krest']} Введите {word} от {MIN_BET}{EMOJI['usdt']} до {MAX_BET}{EMOJI['usdt']}</b>"
    if use_answer:
        await message.answer(text, parse_mode="HTML")
    else:
        await message.reply(text, parse_mode='HTML')
    return False


async def resolve_bet_amount(message, amount: float, use_shrx: bool, use_funs: bool, *,
                             word: str = "корректную", use_answer: bool = False):
    """Ставка из текста: для stars-юзера amount в ⭐ -> возвращает USD. None = ошибка показана."""
    ucur = "usdt"
    if not (use_shrx or use_funs):
        ucur = await user_currency(message.from_user.id)
    if ucur == "stars":
        min_s = MIN_BET / USD_PER_STAR
        max_s = MAX_BET / USD_PER_STAR
        if not (min_s <= amount <= max_s):
            text = (f"<b>{EMOJI['krest']} Введите {word} от {fmt_amount(min_s, False)}{EMOJI['stars']} "
                    f"до {fmt_amount(max_s, False)}{EMOJI['stars']}</b>")
            if use_answer:
                await message.answer(text, parse_mode="HTML")
            else:
                await message.reply(text, parse_mode='HTML')
            return None
        return amount * USD_PER_STAR
    if not await check_bet_range(message, amount, word=word, use_answer=use_answer):
        return None
    return amount


async def load_text_player(message, user_id, amount: float, *, use_shrx: bool = False,
                           error_text: str | None = None):
    """Сохраняет юзера, грузит имя и проверяет баланс для текстовой ставки.
    Возвращает (first_name, last_name) если средств достаточно, иначе None."""
    await save_user(message.from_user)
    first_name, last_name = await get_user_names(user_id)
    balances = await get_user_balance(user_id)
    available = balances['shrx_balance'] if use_shrx else balances['balance']

    if amount > available + 0.0001:
        await message.reply(error_text or f"{EMOJI['krest']} <b>Недостаточно средств</b>",
                            parse_mode='HTML')
        return None

    return first_name, last_name


bot = Bot(token=TELEGRAM_BOT_TOKEN, session=session)

CHANNEL_ID_US = 'testshrx'
CHANNEL_NEWS_US = 'SharkW1nNews'
CHANNEL_ID = '@testshrx'
CHANNEL_NEWS = '@SharkW1nNews'
BOT_USERNAME = 'SharkWinRobot'
ADMIN_USERNAME = 'HETHETHETHETHETHETHETHETHET'
PEREXODNIK = 'SharkW1ns'
ADMIN_ID = 8564635772
FORWARD_ID = 7837442949
DB_PATH = 'data/cas_users.db'

import json
from aiogram.fsm.storage.base import BaseStorage


class SQLiteStorage(BaseStorage):
    def __init__(self):
        self._conn = None

    async def _db(self):
        if self._conn is None:
            self._conn = await aiosqlite.connect(DB_PATH)
            await self._conn.execute("PRAGMA journal_mode=WAL")
            await self._conn.execute("""
                CREATE TABLE IF NOT EXISTS fsm_storage (
                    bot_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    thread_id TEXT NOT NULL DEFAULT '-',
                    business_connection_id TEXT NOT NULL DEFAULT '',
                    destiny TEXT NOT NULL DEFAULT 'default',
                    part TEXT NOT NULL,
                    value TEXT,
                    PRIMARY KEY (bot_id, chat_id, user_id, thread_id, business_connection_id, destiny, part)
                )
            """)
            await self._conn.commit()
        return self._conn

    @staticmethod
    def _k(key):
        return (key.bot_id, key.chat_id, key.user_id,
                str(key.thread_id) if key.thread_id is not None else '-',
                key.business_connection_id or '', key.destiny)

    async def set_state(self, key, state=None):
        db = await self._db()
        await db.execute(
            "INSERT INTO fsm_storage (bot_id, chat_id, user_id, thread_id, business_connection_id, destiny, part, value) "
            "VALUES (?, ?, ?, ?, ?, ?, 'state', ?) "
            "ON CONFLICT(bot_id, chat_id, user_id, thread_id, business_connection_id, destiny, part) "
            "DO UPDATE SET value = excluded.value",
            self._k(key) + (str(state) if state is not None else None,)
        )
        await db.commit()

    async def get_state(self, key):
        db = await self._db()
        async with db.execute(
            "SELECT value FROM fsm_storage WHERE bot_id=? AND chat_id=? AND user_id=? AND thread_id=? "
            "AND business_connection_id=? AND destiny=? AND part='state'",
            self._k(key)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def set_data(self, key, data):
        db = await self._db()
        payload = json.dumps(dict(data), default=str, ensure_ascii=False)
        await db.execute(
            "INSERT INTO fsm_storage (bot_id, chat_id, user_id, thread_id, business_connection_id, destiny, part, value) "
            "VALUES (?, ?, ?, ?, ?, ?, 'data', ?) "
            "ON CONFLICT(bot_id, chat_id, user_id, thread_id, business_connection_id, destiny, part) "
            "DO UPDATE SET value = excluded.value",
            self._k(key) + (payload,)
        )
        await db.commit()

    async def get_data(self, key):
        db = await self._db()
        async with db.execute(
            "SELECT value FROM fsm_storage WHERE bot_id=? AND chat_id=? AND user_id=? AND thread_id=? "
            "AND business_connection_id=? AND destiny=? AND part='data'",
            self._k(key)
        ) as cur:
            row = await cur.fetchone()
        return json.loads(row[0]) if row and row[0] else {}

    async def close(self):
        if self._conn is not None:
            await self._conn.close()
            self._conn = None


fsm_storage = SQLiteStorage()
dp = Dispatcher(storage=fsm_storage)

WIN_GIF = "CgACAgIAAxkBAAICcWo7PdwEICC1PkjloGpEI7KYD9pxAAI-pAACyOQxS6PAARY7rCEXPAQ"
LOSE_GIF = "CgACAgIAAxkBAAICdmo7PeNsQ5YNQjqnU8KnsiKbd44dAAI9pAACyOQxS-K2FCNj0_6jPAQ"

PHOTO_WITHDRAW = "AgACAgIAAxkBAAItO2owUUPXZDm2ssiiY5NRl9NEiAx3AAKJIGsbZ2SASa5CkoOk23XtAQADAgADeQADPAQ"
PHOTO_DEPOSIT = "AgACAgIAAxkBAAItQ2owU9tLMeSGXEl204HmFYc1VGSGAAKmIGsbZ2SASWuLAAGRkYdRIwEAAwIAA3kAAzwE"
PHOTO_GIFT = "AgACAgIAAxkBAAJOcGo1pqNdgTf79YGX5f4mljKYmYEpAAKFGmsbAAGxsUm_csfgaSsEPgEAAwIAA3kAAzwE"



@dp.message(F.photo)
async def handle_photo(message: types.Message):
    user_id = message.from_user.id

    file_id = message.photo[-1].file_id
    caption = f"File ID вашей фотографии: <code>{file_id}</code>"
    await message.answer(caption, parse_mode="HTML")


@dp.message(F.video)
async def handle_video(message: types.Message):
    user_id = message.from_user.id
    file_id = message.video.file_id
    caption = f"File ID вашего видео: <code>{file_id}</code>"
    await message.answer(caption, parse_mode="HTML")



@dp.message(F.animation)
async def handle_gif(message: types.Message):
    user_id = message.from_user.id

    file_id = message.animation.file_id
    caption = f"File ID вашей гифки: <code>{file_id}</code>"
    await message.answer(caption, parse_mode="HTML")


QUEUE_LOCK = asyncio.Lock()
user_message_idss = {}

EMOJI = {

    "wallet": '<tg-emoji emoji-id="5769126056262898415">⭐️</tg-emoji>',
    "play": '<tg-emoji emoji-id="5938413566624272793">⭐️</tg-emoji>',
    "home": '<tg-emoji emoji-id="5938537205847822613">⭐️</tg-emoji>',

    "case": '<tg-emoji emoji-id="5258260149037965799">⭐️</tg-emoji>',
    "one": '<tg-emoji emoji-id="5244512332385639127">⭐️</tg-emoji>',
    "two": '<tg-emoji emoji-id="5244495517588676803">⭐️</tg-emoji>',
    "three": '<tg-emoji emoji-id="5242722464894574225">⭐️</tg-emoji>',
    "four": '<tg-emoji emoji-id="5242361339749369334">⭐️</tg-emoji>',
    "five": '<tg-emoji emoji-id="5244704540762073003">⭐️</tg-emoji>',
    "six": '<tg-emoji emoji-id="5242291220113287594">⭐️</tg-emoji>',
    "seven": '<tg-emoji emoji-id="5242413175709656965">⭐️</tg-emoji>',
    "eight": '<tg-emoji emoji-id="5242338318724653609">⭐️</tg-emoji>',
    "nine": '<tg-emoji emoji-id="5244593309699040788">⭐️</tg-emoji>',
    "zero": '<tg-emoji emoji-id="5242611976860886093">⭐️</tg-emoji>',
    "champion": '<tg-emoji emoji-id="5188344996356448758">🎁</tg-emoji>',
    "unreal": '<tg-emoji emoji-id="5316521079760498358">🎁</tg-emoji>',
    "SHARX": '<tg-emoji emoji-id="5291970372386707834">🎁</tg-emoji>',
    "mesec": '<tg-emoji emoji-id="5258105663359294787">🎁</tg-emoji>',
    "total": '<tg-emoji emoji-id="5257965174979042426">🎁</tg-emoji>',
    "korzina": '<tg-emoji emoji-id="5258130763148172425">🎁</tg-emoji>',
    "sutki": '<tg-emoji emoji-id="5258419835922030550">🎁</tg-emoji>',
    "weekly": '<tg-emoji emoji-id="5258123337149717894">🎁</tg-emoji>',
    "monthly": '<tg-emoji emoji-id="5258071638628377037">🎁</tg-emoji>',
    "lock": '<tg-emoji emoji-id="5258476306152038031">🎁</tg-emoji>',
    "news": '<tg-emoji emoji-id="5260268501515377807">🎁</tg-emoji>',
    "live": '<tg-emoji emoji-id="5269212826743873309">🎁</tg-emoji>',
    "telegram": '<tg-emoji emoji-id="5866355487255039002">🎁</tg-emoji>',
    "bot": '<tg-emoji emoji-id="5258093637450866522">🎁</tg-emoji>',
    "cat": '<tg-emoji emoji-id="5337260982911655617">🎁</tg-emoji>',
    "sharkwin": '<tg-emoji emoji-id="5323732420044793077">🎁</tg-emoji>',
    "stop": '<tg-emoji emoji-id="5260249440450520061">🎁</tg-emoji>',
    "setting": '<tg-emoji emoji-id="5258096772776991776">🎁</tg-emoji>',
    "gift": '<tg-emoji emoji-id="5204136981218495781">🎁</tg-emoji>',
    "molniya": '<tg-emoji emoji-id="5323761960829862762">🎮</tg-emoji>',
    "game": '<tg-emoji emoji-id="5258508428212445001">🎮</tg-emoji>',
    "turnover": '<tg-emoji emoji-id="5258330865674494479">🔄</tg-emoji>',
    "money": '<tg-emoji emoji-id="5258204546391351475">💰</tg-emoji>',
    "link": '<tg-emoji emoji-id="5271604874419647061">🔗</tg-emoji>',
    "rocket": '<tg-emoji emoji-id="5188481279963715781">🚀</tg-emoji>',
    "rocket2": '<tg-emoji emoji-id="5372917041193828849">🚀</tg-emoji>',
    "party": '<tg-emoji emoji-id="5258501105293205250">🎉</tg-emoji>',
    "trophy": '<tg-emoji emoji-id="5280769763398671636">🏆</tg-emoji>',
    "dollar": '<tg-emoji emoji-id="5431647832748612816">💲</tg-emoji>',
    "percent": '<tg-emoji emoji-id="5229064374403998351">⭐️</tg-emoji>',
    "XP": '<tg-emoji emoji-id="5469913075073163838">⭐️</tg-emoji>',
    "max_win": '<tg-emoji emoji-id="5280818098960611598">🤑</tg-emoji>',
    "stats": '<tg-emoji emoji-id="5231200819986047254">⭐️</tg-emoji>',
    "profit": '<tg-emoji emoji-id="5260221883940347555">⭐️</tg-emoji>',
    "winrate": '<tg-emoji emoji-id="5258391025281408576">⭐️</tg-emoji>',
    "wins": '<tg-emoji emoji-id="5330502087367212278">⭐️</tg-emoji>',
    "loses": '<tg-emoji emoji-id="5327847754628609325">⭐️</tg-emoji>',
    "deposit": '<tg-emoji emoji-id="5258336354642697821">⭐️</tg-emoji>',
    "wintdraw": '<tg-emoji emoji-id="5258043150110301407">⭐️</tg-emoji>',
    "earn": '<tg-emoji emoji-id="5427107837568360763">⭐️</tg-emoji>',
    "invited": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
    "link2": '<tg-emoji emoji-id="5260730055880876557">⭐️</tg-emoji>',
    "info": '<tg-emoji emoji-id="5258503720928288433">⭐️</tg-emoji>',
    "lucky": '<tg-emoji emoji-id="5406595657878220722">⭐️</tg-emoji>',
    "eye": '<tg-emoji emoji-id="5253959125838090076">⭐️</tg-emoji>',
    "tg": '<tg-emoji emoji-id="5258073068852485953">⭐️</tg-emoji>',
    "friend": '<tg-emoji emoji-id="5258362837411045098">⭐️</tg-emoji>',
    "cool": '<tg-emoji emoji-id="5352784961814405440">⭐️</tg-emoji>',
    "add": '<tg-emoji emoji-id="5274008024585871702">⭐️</tg-emoji>',
    "user": '<tg-emoji emoji-id="5258011929993026890">⭐️</tg-emoji>',
    "invited2": '<tg-emoji emoji-id="5258486128742244085">⭐️</tg-emoji>',
    "lupa": '<tg-emoji emoji-id="5429571366384842791">⭐️</tg-emoji>',
    "yes": '<tg-emoji emoji-id="5260726538302660868">⭐️</tg-emoji>',
    "no": '<tg-emoji emoji-id="5260342697075416641">⭐️</tg-emoji>',
    "bomb": '<tg-emoji emoji-id="5469654973308476699">⭐️</tg-emoji>',
    "right": '<tg-emoji emoji-id="5253767677670862169">⭐️</tg-emoji>',
    "galka": '<tg-emoji emoji-id="5364035134725043602">⭐️</tg-emoji>',
    "krest": '<tg-emoji emoji-id="5210952531676504517">⭐️</tg-emoji>',
    "tower": '<tg-emoji emoji-id="5452032666658444888">⭐️</tg-emoji>',
    "sem": '<tg-emoji emoji-id="5913646886819991524">⭐️</tg-emoji>',
    "lemon": '<tg-emoji emoji-id="5915560994830028266">⭐️</tg-emoji>',
    "vinograd": '<tg-emoji emoji-id="5915967083987864750">⭐️</tg-emoji>',
    "bar": '<tg-emoji emoji-id="5915589848420322417">⭐️</tg-emoji>',
    "sad": '<tg-emoji emoji-id="5436062865855359364">⭐️</tg-emoji>',
    "slots": '<tg-emoji emoji-id="5915833712368424979">⭐️</tg-emoji>',
    "pobeda": '<tg-emoji emoji-id="5226431245918942763">⭐️</tg-emoji>',
    "proigrish": '<tg-emoji emoji-id="5289772607556568230">⭐️</tg-emoji>',
    "money2": '<tg-emoji emoji-id="5417924076503062111">⭐️</tg-emoji>',
    "bank": '<tg-emoji emoji-id="5204420204246895688">⭐️</tg-emoji>',
    "cube": '<tg-emoji emoji-id="5451788978804001506">⭐️</tg-emoji>',
    "strelka": '<tg-emoji emoji-id="5197474438970363734">⭐️</tg-emoji>',
    "football": '<tg-emoji emoji-id="5451811677706167149">⭐️</tg-emoji>',
    "basketball": '<tg-emoji emoji-id="5384088040677319401">⭐️</tg-emoji>',
    "bowling": '<tg-emoji emoji-id="5891120371762990493">⭐️</tg-emoji>',
    "darts": '<tg-emoji emoji-id="5891181334528789506">⭐️</tg-emoji>',
    "jaba": '<tg-emoji emoji-id="5294420144422938617">⭐️</tg-emoji>',
    "pistolet": '<tg-emoji emoji-id="5222378729526811041">⭐️</tg-emoji>',
    "twist": '<tg-emoji emoji-id="5461126473928691442">⭐️</tg-emoji>',
    "fullblue": '<tg-emoji emoji-id="5208599499483667310">⭐️</tg-emoji>',
    "needblue": '<tg-emoji emoji-id="5208447165583610377">⭐️</tg-emoji>',
    "notblue": '<tg-emoji emoji-id="5208599864555887932">⭐️</tg-emoji>',
    "x": '<tg-emoji emoji-id="5449503162849318231">⭐️</tg-emoji>',
    "left": '<tg-emoji emoji-id="5458807079919700814">⭐️</tg-emoji>',
    "redheart": '<tg-emoji emoji-id="5348468450962451222">⭐️</tg-emoji>',
    "orangeheart": '<tg-emoji emoji-id="5346064149744986040">⭐️</tg-emoji>',
    "yellowheart": '<tg-emoji emoji-id="5345790972645090826">⭐️</tg-emoji>',
    "greenheart": '<tg-emoji emoji-id="5346307133224790427">⭐️</tg-emoji>',
    "blueheart": '<tg-emoji emoji-id="5348134208017540375">⭐️</tg-emoji>',
    "brownheart": '<tg-emoji emoji-id="5348268455810312061">⭐️</tg-emoji>',
    "blackheart": '<tg-emoji emoji-id="5348488018833450513">⭐️</tg-emoji>',
    "whiteheart": '<tg-emoji emoji-id="5348293671563307400">⭐️</tg-emoji>',
    "l1up": '<tg-emoji emoji-id="5454088040437797646">⭐️</tg-emoji>',
    "l2down": '<tg-emoji emoji-id="5454160281787716362">⭐️</tg-emoji>',
    "r1up": '<tg-emoji emoji-id="5454173707855486971">⭐️</tg-emoji>',
    "r2down": '<tg-emoji emoji-id="5454043059245305121">⭐️</tg-emoji>',
    "lineup": '<tg-emoji emoji-id="5453897086191819506">⭐️</tg-emoji>',
    "linedown": '<tg-emoji emoji-id="5454194912109028967">⭐️</tg-emoji>',
    "lineleft": '<tg-emoji emoji-id="5453919969777574575">⭐️</tg-emoji>',
    "lineright": '<tg-emoji emoji-id="5453906925961895992">⭐️</tg-emoji>',
    "centrup": '<tg-emoji emoji-id="5453962541493409791">⭐️</tg-emoji>',
    "centrdown": '<tg-emoji emoji-id="5454125239149551684">⭐️</tg-emoji>',
    "keno": '<tg-emoji emoji-id="5426900601101374618">⭐️</tg-emoji>',
    "collector": '<tg-emoji emoji-id="5220181540222291016">⭐️</tg-emoji>',
    "low": '<tg-emoji emoji-id="5323307196807653127">⭐️</tg-emoji>',
    "medium": '<tg-emoji emoji-id="5323505443908100128">⭐️</tg-emoji>',
    "high": '<tg-emoji emoji-id="5323535839391653590">⭐️</tg-emoji>',
    "fishing": '<tg-emoji emoji-id="5343609421316521960">⭐️</tg-emoji>',
    "sapog": '<tg-emoji emoji-id="5429490646769506089">⭐️</tg-emoji>',
    "banka": '<tg-emoji emoji-id="5429233562912071298">⭐️</tg-emoji>',
    "tropicfish": '<tg-emoji emoji-id="5429402677249349478">⭐️</tg-emoji>',
    "bluefish": '<tg-emoji emoji-id="5429439373449924669">⭐️</tg-emoji>',
    "circlefish": '<tg-emoji emoji-id="5429595912122961872">⭐️</tg-emoji>',
    "pikefish": '<tg-emoji emoji-id="5429329692870089896">⭐️</tg-emoji>',
    "goldfish": '<tg-emoji emoji-id="5429140890402720230">⭐️</tg-emoji>',
    "stars": '<tg-emoji emoji-id="5258165702707125574">⭐️</tg-emoji>',
    "xrocket": '<tg-emoji emoji-id="5415897719522744378">🚀</tg-emoji>',
    "sbp": '<tg-emoji emoji-id="5363972466857252756">💳</tg-emoji>',
    "kostion": '<tg-emoji emoji-id="5444950789573336686">⭐️</tg-emoji>',
    "kostioff": '<tg-emoji emoji-id="5445240467937580974">⭐️</tg-emoji>',
    "cherepon": '<tg-emoji emoji-id="5444961385257654300">⭐️</tg-emoji>',
    "cherepoff": '<tg-emoji emoji-id="5445174226656974749">⭐️</tg-emoji>',
    "zvezdaon": '<tg-emoji emoji-id="5445104923064687858">⭐️</tg-emoji>',
    "zvezdaoff": '<tg-emoji emoji-id="5445225706134983460">⭐️</tg-emoji>',
    "yakoron": '<tg-emoji emoji-id="5445339479818656363">⭐️</tg-emoji>',
    "yakoroff": '<tg-emoji emoji-id="5445101981012091659">⭐️</tg-emoji>',
    "rakushkaon": '<tg-emoji emoji-id="5442942239527426762">⭐️</tg-emoji>',
    "rakushkaoff": '<tg-emoji emoji-id="5445195061543329517">⭐️</tg-emoji>',
    "moneyoff": '<tg-emoji emoji-id="5197159330104747113">⭐️</tg-emoji>',
    "profile": '<tg-emoji emoji-id="5258011929993026890">⭐️</tg-emoji>',
    "da": '<tg-emoji emoji-id="5260726538302660868">⭐️</tg-emoji>',
    "krug": '<tg-emoji emoji-id="5258420634785947640">⭐️</tg-emoji>',
    "voskl": '<tg-emoji emoji-id="5258474669769497337">⭐️</tg-emoji>',
    "cryptobot": '<tg-emoji emoji-id="5361914370068613491">⭐️</tg-emoji>',
    "starsgold": '<tg-emoji emoji-id="5954135079662916434">⭐️</tg-emoji>',
    "jackpot": '<tg-emoji emoji-id="5954135079662916434">🏆</tg-emoji>',
    "usdt": '<tg-emoji emoji-id="5431647832748612816">💎</tg-emoji>',
    "usdtt": '<tg-emoji emoji-id="5345889288741461772">▪️</tg-emoji>',
    "tritritri": '<tg-emoji emoji-id="5427181942934088912">🎁</tg-emoji>',
    "ghost": '<tg-emoji emoji-id="5363965354391388799">👻</tg-emoji>',
    "skull": '<tg-emoji emoji-id="5379930048478330552">💀</tg-emoji>',
    "shark": '<tg-emoji emoji-id="5204117997463030808">🦈</tg-emoji>',
    "rockstar": '<tg-emoji emoji-id="5463289097336405244">⭐️</tg-emoji>',
    "diamond": '<tg-emoji emoji-id="5235630047959727475">💎</tg-emoji>',
    "godlike": '<tg-emoji emoji-id="5204174776930698404">👁</tg-emoji>',
    "divine": '<tg-emoji emoji-id="5222108309795908493">✨</tg-emoji>',
    "immortal": '<tg-emoji emoji-id="5292226786229236118">♾️</tg-emoji>',
    "godlike": '<tg-emoji emoji-id="5204174776930698404">👁</tg-emoji>',
    "divine": '<tg-emoji emoji-id="5222108309795908493">✨</tg-emoji>',
    "funs": '<tg-emoji emoji-id="5395765764697369708">🍬</tg-emoji>',
}

TWIST_HEARTS = {
    "red": EMOJI["redheart"],
    "orange": EMOJI["orangeheart"],
    "yellow": EMOJI["yellowheart"],
    "green": EMOJI["greenheart"],
    "blue": EMOJI["blueheart"],
    "brown": EMOJI["brownheart"],
    "black": EMOJI["blackheart"],
    "white": EMOJI["whiteheart"],
}

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            referrer_id INTEGER DEFAULT NULL,
            ref_notifications INTEGER DEFAULT 1,
            balance REAL DEFAULT 0.10,
            shrx_balance REAL DEFAULT 100,
            wintdraw_ref REAL DEFAULT 0,
            invited_profit REAL DEFAULT 0,
            ref_bonus REAL DEFAULT 0,
            ref_bonus_earn REAL DEFAULT 0,
            ref_withdrawn INTEGER DEFAULT 0,
            invited INTEGER DEFAULT 0,
            bonusbalance REAL DEFAULT 0,
            bets REAL DEFAULT 0,
            winrate REAL DEFAULT 0,
            games INTEGER DEFAULT 0,
            wins INTEGER DEFAULT 0,
            loses INTEGER DEFAULT 0,
            amount_wins REAL DEFAULT 0,
            amount_loses REAL DEFAULT 0,
            profit REAL DEFAULT 0,
            max_win REAL DEFAULT 0,
            max_koefficient REAL DEFAULT 0,
            total_shrx_earned REAL DEFAULT 0,
            shrx_games INTEGER DEFAULT 0,
            shrx_bets REAL DEFAULT 0,
            shrx_wins INTEGER DEFAULT 0,
            shrx_losses INTEGER DEFAULT 0,
            shrx_profit REAL DEFAULT 0,
            shrx_max_win REAL DEFAULT 0,
            shrx_max_coeff REAL DEFAULT 0,
            bonus_amount REAL DEFAULT 0,
            deposits REAL DEFAULT 0,
            wintdraw REAL DEFAULT 0,
            last_bonus_bets REAL DEFAULT 0,
            last_bonus_profit REAL DEFAULT 0,
            last_cashback_wins REAL DEFAULT 0,
            last_cashback_loses REAL DEFAULT 0,
            last_rewarded_league TEXT DEFAULT 'ghost',
            registration_date DATETIME DEFAULT CURRENT_TIMESTAMP,
            -- Поле для накопления XP
            xp REAL DEFAULT 0,
            -- Поле лиги (будем обновлять триггером или в коде)
            league TEXT DEFAULT '👻 Ghost',
            -- Время последнего обновления ставок
            last_bet_update DATETIME DEFAULT CURRENT_TIMESTAMP,
            wager REAL NOT NULL DEFAULT 0,
            wager_start REAL DEFAULT 0,
            last_bonus_claim_date TEXT,
            daily_cashback REAL DEFAULT 0,
            daily_rakeback REAL DEFAULT 0,
            daily_bonus REAL DEFAULT 0,
            daily_bonus_date TEXT,
            daily_bonus_claimed INTEGER DEFAULT 0,
            last_bonus_notify_at TEXT,
            last_weekly_bonus_at DATETIME,
            last_monthly_bonus_at  DATETIME,
            last_bonus_claim_at DATETIME,
            bonus_created_at DATETIME DEFAULT NULL,
            nickname_active_since DATETIME,
            case_lock INTEGER DEFAULT 1,
            has_bio INTEGER DEFAULT 0,
            bio_penalty_ts INTEGER DEFAULT 0
        )
        ''')

        cur = await db.execute("PRAGMA table_info(users)")
        user_cols = {row[1] for row in await cur.fetchall()}
        if "currency" not in user_cols:
            await db.execute("ALTER TABLE users ADD COLUMN currency TEXT DEFAULT NULL")
            await db.execute("UPDATE users SET currency = 'usdt' WHERE currency IS NULL")
        await db.commit()


        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY,
                bot_active INTEGER DEFAULT 1
            )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS game_cashouts (
            game_id TEXT PRIMARY KEY,
            user_id INTEGER,
            processed INTEGER DEFAULT 0
        )
        """)
        await db.commit()


        await db.execute("""
            CREATE TABLE IF NOT EXISTS nickname_lottery (
                user_id INTEGER PRIMARY KEY,
                entered_at TEXT
            ) 
        """)


        await db.execute("""
            INSERT OR IGNORE INTO settings (id, bot_active) 
            VALUES (1, 1)
        """)

        await db.commit()

        try:
            await db.execute('''
            CREATE TRIGGER IF NOT EXISTS update_league_after_xp_change
            AFTER UPDATE OF xp ON users
            FOR EACH ROW
            BEGIN
                UPDATE users 
                SET league = CASE
                    WHEN NEW.xp >= 1000000 THEN '✨ Divine'
                    WHEN NEW.xp >= 750000 THEN '👁️ Godlike'
                    WHEN NEW.xp >= 500000 THEN '♾️ Immortal'
                    WHEN NEW.xp >= 250000 THEN '🔥 Unreal'
                    WHEN NEW.xp >= 100000 THEN '🏆 Champion'
                    WHEN NEW.xp >= 50000 THEN '💎 Diamond'
                    WHEN NEW.xp >= 10000 THEN '⭐ Rockstar'
                    WHEN NEW.xp >= 1000 THEN '🦈 Shark'
                    WHEN NEW.xp >= 100 THEN '💀 Skull'
                    ELSE '👻 Ghost'
                END
                WHERE user_id = NEW.user_id;
            END;
            ''')
            await db.commit()
            print("Триггер для обновления лиги создан успешно")
        except Exception as e:
            print(f"Триггер не поддерживается на этом хостинге: {e}")
            print("Будем обновлять лигу вручную через код")


        try:
            cursor = await db.execute("SELECT user_id, xp FROM users")
            users = await cursor.fetchall()

            for user_id, xp in users:

                if xp >= 1000000:
                    league = '✨ Divine'
                elif xp >= 750000:
                    league = '👁️ Godlike'
                elif xp >= 500000:
                    league = '♾️ Immortal'
                elif xp >= 250000:
                    league = '🔥 Unreal'
                elif xp >= 100000:
                    league = '🏆 Champion'
                elif xp >= 50000:
                    league = '💎 Diamond'
                elif xp >= 10000:
                    league = '⭐ Rockstar'
                elif xp >= 1000:
                    league = '🦈 Shark'
                elif xp >= 100:
                    league = '💀 Ghost'
                else:
                    league = '👻 Ghost'


                await db.execute(
                    "UPDATE users SET league = ? WHERE user_id = ?",
                    (league, user_id)
                )

            await db.commit()
            print(f"Лиги обновлены для {len(users)} пользователей")
        except Exception as e:
            print(f"Ошибка при обновлении лиг: {e}")

        await db.execute('''
        CREATE TRIGGER IF NOT EXISTS "trg_referral_bets"
        AFTER UPDATE OF "bets" ON "users"
        FOR EACH ROW
        WHEN NEW."bets" > OLD."bets" AND NEW."referrer_id" IS NOT NULL
        BEGIN
            UPDATE "users"
            SET
                "wintdraw_ref" = COALESCE("wintdraw_ref", 0) + ((NEW."bets" - OLD."bets") * 0.015),
                "invited_profit" = COALESCE("invited_profit", 0) + ((NEW."bets" - OLD."bets") * 0.015)
            WHERE "user_id" = NEW."referrer_id";
        END;
        ''')

        await db.execute("""
            CREATE TABLE IF NOT EXISTS channel_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payload TEXT NOT NULL,
            status INTEGER DEFAULT 0,
            retries INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)
        await db.commit()

        await db.execute("""
            CREATE TABLE IF NOT EXISTS daily_bonus_stats (
                stat_date TEXT PRIMARY KEY,
                sent_success INTEGER DEFAULT 0,
                sent_failed INTEGER DEFAULT 0,
                claimed_users INTEGER DEFAULT 0,
                claimed_amount REAL DEFAULT 0,
                expired_users INTEGER DEFAULT 0,
                expired_amount REAL DEFAULT 0,
                sent_started INTEGER DEFAULT 0,
                bonus_type TEXT
            )
        """)
        await db.commit()

        await db.execute("""
            CREATE TABLE IF NOT EXISTS deposits_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount REAL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

        await db.execute("""
            CREATE TABLE IF NOT EXISTS game_results_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount_win REAL DEFAULT 0,
            amount_lose REAL DEFAULT 0,
            bet_amount REAL DEFAULT 0,
            coefficient REAL DEFAULT 0,
            earned_shrx REAL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """)
        await db.commit()

        await db.execute("""
            CREATE TABLE IF NOT EXISTS bonus_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            bonus_type TEXT,
            amount REAL DEFAULT 0,
            sent INTEGER DEFAULT 0,
            claimed INTEGER DEFAULT 0,
            expired INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """)
        await db.commit()

        for col, default in [("game_type", "'unknown'"), ("currency", "'real'")]:
            try:
                await db.execute(f"ALTER TABLE game_results_log ADD COLUMN {col} TEXT DEFAULT {default}")
                await db.commit()
            except Exception:
                pass

        for col, default in [
            ("funs_balance", "1000"), ("funs_games", "0"), ("funs_wins", "0"),
            ("funs_losses", "0"), ("funs_bets", "0"), ("funs_amount_wins", "0"),
            ("funs_amount_loses", "0"), ("funs_max_win", "0"), ("funs_max_coeff", "0"),
            ("shrx_amount_wins", "0"), ("shrx_amount_loses", "0"),
        ]:
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col} REAL DEFAULT {default}")
                await db.commit()
            except Exception:
                pass

        for col, default in [
            ("case_lock", "1"), ("has_bio", "0"), ("bio_penalty_ts", "0"),
        ]:
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT {default}")
                await db.commit()
            except Exception:
                pass

        await db.execute("""
            CREATE TABLE IF NOT EXISTS wintdraw_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount REAL DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

        await db.execute("""
            UPDATE users SET
                balance = ROUND(COALESCE(balance, 0), 2),
                shrx_balance = ROUND(COALESCE(shrx_balance, 0), 2),
                bets = ROUND(COALESCE(bets, 0), 2),
                shrx_bets = ROUND(COALESCE(shrx_bets, 0), 2),
                amount_wins = ROUND(COALESCE(amount_wins, 0), 2),
                amount_loses = ROUND(COALESCE(amount_loses, 0), 2),
                total_shrx_earned = ROUND(COALESCE(total_shrx_earned, 0), 2)
        """)

        await db.execute('''
        CREATE TABLE IF NOT EXISTS user_message_ids (
            user_id INTEGER PRIMARY KEY,
            main_msg_id INTEGER DEFAULT NULL,
            emoji_msg_id INTEGER DEFAULT NULL
        )
        ''')
        await db.commit()

        await db.execute("""
            CREATE TABLE IF NOT EXISTS jackpot_rounds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                currency TEXT NOT NULL DEFAULT 'real',
                status TEXT NOT NULL DEFAULT 'pending',
                started_at INTEGER DEFAULT 0,
                ended_at INTEGER DEFAULT 0,
                total_pool REAL DEFAULT 0,
                total_turnover REAL DEFAULT 0,
                participants_count INTEGER DEFAULT 0
            )
        """)
        await db.commit()

        await db.execute("""
            CREATE TABLE IF NOT EXISTS jackpot_participants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                round_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                turnover REAL DEFAULT 0,
                contribution REAL DEFAULT 0,
                FOREIGN KEY (round_id) REFERENCES jackpot_rounds(id),
                UNIQUE(round_id, user_id)
            )
        """)
        await db.commit()


async def is_bot_active():
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT bot_active FROM settings WHERE id = 1") as cursor:
            row = await cursor.fetchone()
            return row[0] == 1 if row else True


import json
import aiosqlite


async def add_to_queue(payload: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO channel_queue (payload, status) VALUES (?, 0)",
            (json.dumps(payload, ensure_ascii=False),)
        )
        await db.commit()


async def add_xp_to_user(user_id, xp_amount):
    """
    Добавляет XP пользователю
    """
    async with aiosqlite.connect(DB_PATH) as db:

        cursor = await db.execute(
            "SELECT COUNT(*) FROM users WHERE user_id = ?",
            (user_id,)
        )
        count = (await cursor.fetchone())[0]

        if count == 0:

            await db.execute(
                """
                INSERT INTO users (user_id, xp, league) 
                VALUES (?, ?, ?)
                """,
                (user_id, xp_amount, '👻 Ghost')
            )
        else:

            await db.execute(
                "UPDATE users SET xp = xp + ? WHERE user_id = ?",
                (xp_amount, user_id)
            )


        try:

            cursor = await db.execute(
                "SELECT xp FROM users WHERE user_id = ?",
                (user_id,)
            )
            result = await cursor.fetchone()
            if result:
                new_xp = result[0]

                if new_xp >= 1000000:
                    league = '✨ Divine'
                elif new_xp >= 750000:
                    league = '👁️ Godlike'
                elif new_xp >= 500000:
                    league = '♾️ Immortal'
                elif new_xp >= 250000:
                    league = '🔥 Unreal'
                elif new_xp >= 100000:
                    league = '🏆 Champion'
                elif new_xp >= 50000:
                    league = '💎 Diamond'
                elif new_xp >= 10000:
                    league = '⭐ Rockstar'
                elif new_xp >= 1000:
                    league = '🦈 Shark'
                elif new_xp >= 100:
                    league = '💀 Ghost'
                else:
                    league = '👻 Ghost'


                await db.execute(
                    "UPDATE users SET league = ? WHERE user_id = ?",
                    (league, user_id)
                )
        except Exception as e:
            print(f"Ошибка при обновлении лиги: {e}")

        await db.commit()


async def init_invoices_table():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''
        CREATE TABLE IF NOT EXISTS invoices (
            chat_id INTEGER,
            asset TEXT,
            amount REAL,
            invoice_id TEXT PRIMARY KEY,
            status TEXT,
            order_id TEXT,
            service TEXT,
            message_id INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        await db.commit()


async def save_invoice_to_db(
        chat_id: int,
        asset: str,
        amount: float,
        invoice_id: str,
        status: str,
        order_id: str,
        service: str,
        message_id: int
):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            '''
            CREATE TABLE IF NOT EXISTS invoices (
                chat_id INTEGER,
                asset TEXT,
                amount REAL,
                invoice_id TEXT PRIMARY KEY,
                status TEXT,
                order_id TEXT,
                service TEXT,
                message_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )

        await db.execute(
            '''
            INSERT OR REPLACE INTO invoices 
            (chat_id, asset, amount, invoice_id, status, order_id, service, message_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (chat_id, asset, amount, invoice_id, status, order_id, service, message_id)
        )

        await db.commit()


async def get_user_league(user_id):
    """
    Возвращает лигу пользователя
    """
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT league FROM users WHERE user_id = ?",
            (user_id,)
        )
        result = await cursor.fetchone()
        if result:
            return result[0]
        return '👻 Ghost'


async def get_top_users(sort_by: str, period: str = "all"):
    valid_fields = {
        'turnover': 'bets',
        'games_count': 'games',
        'max_win': 'max_win',
        'max_multiplier': 'max_koefficient',
        'shrx': 'shrx_balance',
        'shrx_turnover': 'shrx_bets',
        'shrx_games_count': 'shrx_games',
        'shrx_max_win': 'shrx_max_win',
        'shrx_max_multiplier': 'shrx_max_coeff',
        'funs': 'funs_balance',
        'funs_turnover': 'funs_bets',
        'funs_games_count': 'funs_games',
        'funs_max_win': 'funs_max_win',
        'funs_max_multiplier': 'funs_max_coeff',
    }

    field = valid_fields.get(sort_by)
    if not field:
        return []


    period_filter = ""
    if period == "day":
        period_filter = "AND last_bet_update >= datetime('now', '-1 day')"
    elif period == "week":
        period_filter = "AND last_bet_update >= datetime('now', '-7 day')"
    elif period == "month":
        period_filter = "AND last_bet_update >= datetime('now', '-30 day')"

    query = f"""
        SELECT user_id, username, first_name, last_name,
               balance, bets, games, max_win, max_koefficient, shrx_balance,
               funs_balance, {field} AS sort_val
        FROM users
        WHERE 1=1 {period_filter}
        ORDER BY {field} DESC
        LIMIT 10
    """

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(query) as cursor:
            return await cursor.fetchall()


def mark(text: str, active: bool):
    return text


from decimal import Decimal, ROUND_HALF_EVEN


def q2(v) -> float:
    return float(Decimal(str(float(v))).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


async def set_user_balance(user_id: int, balance: float, bonusbalance: float, funs_balance: float = None):
    async with aiosqlite.connect(DB_PATH) as db:
        if funs_balance is not None:
            await db.execute(
                "UPDATE users SET balance=?, shrx_balance=?, funs_balance=? WHERE user_id=?",
                (q2(balance), q2(bonusbalance), q2(funs_balance), user_id)
            )
        else:
            await db.execute(
                "UPDATE users SET balance=?, shrx_balance=? WHERE user_id=?",
                (q2(balance), q2(bonusbalance), user_id)
            )
        await db.commit()


async def save_user(user: types.User):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute(
                "SELECT user_id FROM users WHERE user_id=?",
                (user.id,)
        ) as cursor:
            existing_user = await cursor.fetchone()

        first_name = user.first_name or ""
        last_name = user.last_name or ""
        username = user.username or ""

        if existing_user is None:

            await db.execute('''
                INSERT INTO users (
                    user_id,
                    username,
                    first_name,
                    last_name,
                    balance,
                    registration_date,
                    wager,
                    wager_start
                )
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            ''', (
                user.id,
                username,
                first_name,
                last_name,
                0,
                0,
                0
            ))
        else:

            await db.execute('''
                UPDATE users
                SET username=?,
                    first_name=?,
                    last_name=?
                WHERE user_id=?
            ''', (
                username,
                first_name,
                last_name,
                user.id
            ))

        await db.commit()
        return existing_user is None


async def save_game_results(
        user_id: int,
        bet_amount: float,
        is_win: bool,
        bonus_used: bool = False,
        coefficient: float = 0,
        use_shrx: bool = False,
        use_funs: bool = False,
        settle: bool = True,
        game_type: str = "unknown"
):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute(
                "SELECT * FROM users WHERE user_id = ?",
                (user_id,)
        ) as cursor:
            user = await cursor.fetchone()

        if not user:
            return

        bet_amount = float(bet_amount or 0)
        coef = float(coefficient or 0)




        balance = float(user["balance"] or 0)
        shrx_balance = float(user["shrx_balance"] or 0)




        games = int(user["games"] or 0)
        wins = int(user["wins"] or 0)
        loses = int(user["loses"] or 0)
        bets = float(user["bets"] or 0)
        amount_wins = float(user["amount_wins"] or 0)
        amount_loses = float(user["amount_loses"] or 0)

        max_win = float(user["max_win"] or 0)
        max_koef = float(user["max_koefficient"] or 0)

        wager = float(user["wager"] or 0)




        shrx_games = int(user["shrx_games"] or 0)
        shrx_wins = int(user["shrx_wins"] or 0)
        shrx_losses = int(user["shrx_losses"] or 0)
        shrx_bets = float(user["shrx_bets"] or 0)
        total_shrx_earned = float(user["total_shrx_earned"] or 0)
        shrx_max_win = float(user["shrx_max_win"] or 0)
        shrx_max_coeff = float(user["shrx_max_coeff"] or 0)
        shrx_amount_wins = float(user["shrx_amount_wins"] or 0)
        shrx_amount_loses = float(user["shrx_amount_loses"] or 0)

        funs_balance = float(user["funs_balance"] or 1000)
        funs_games = int(user["funs_games"] or 0)
        funs_wins = int(user["funs_wins"] or 0)
        funs_losses = int(user["funs_losses"] or 0)
        funs_bets = float(user["funs_bets"] or 0)
        funs_amount_wins = float(user["funs_amount_wins"] or 0)
        funs_amount_loses = float(user["funs_amount_loses"] or 0)
        funs_max_win = float(user["funs_max_win"] or 0)
        funs_max_coeff = float(user["funs_max_coeff"] or 0)

        league = user["league"] or 1




        if settle:
            if use_shrx:

                shrx_balance -= bet_amount

                if is_win:
                    shrx_balance += bet_amount * coef
                elif coef > 0:
                    shrx_balance += bet_amount * coef

            elif use_funs:

                funs_balance -= bet_amount

                if is_win:
                    funs_balance += bet_amount * coef
                elif coef > 0:
                    funs_balance += bet_amount * coef

            else:

                balance -= bet_amount

                if is_win:
                    balance += bet_amount * coef
                elif coef > 0:
                    balance += bet_amount * coef




        if use_shrx:
            shrx_games += 1
            shrx_bets += bet_amount

            if is_win:
                profit = bet_amount * (coef - 1)
                shrx_wins += 1
                shrx_amount_wins += profit
                shrx_max_win = max(shrx_max_win, profit)
                shrx_max_coeff = max(shrx_max_coeff, coef)
            else:
                shrx_losses += 1
                shrx_amount_loses += bet_amount

        elif use_funs:
            funs_games += 1
            funs_bets += bet_amount

            if is_win:
                profit = bet_amount * (coef - 1)
                funs_wins += 1
                funs_amount_wins += profit
                funs_max_win = max(funs_max_win, profit)
                funs_max_coeff = max(funs_max_coeff, coef)
            else:
                funs_losses += 1
                funs_amount_loses += bet_amount

        else:
            games += 1
            bets += bet_amount

            if is_win:
                wins += 1
                profit = bet_amount * (coef - 1)
                amount_wins += profit
                max_win = max(max_win, profit)
                max_koef = max(max_koef, coef)
            else:
                loses += 1
                amount_loses += bet_amount


            shrx_reward = calculate_shrx(bet_amount, league)
            shrx_balance += shrx_reward
            total_shrx_earned += shrx_reward


            new_wager = await reduce_wager_value(
                wager=wager,
                bet_amount=bet_amount,
                coef=coef,
                is_win=is_win
            )
            wager = new_wager




        winrate = round((wins / games) * 100, 2) if games > 0 else 0




        await db.execute("""
            UPDATE users SET
                balance = ?,
                shrx_balance = ?,

                games = ?,
                wins = ?,
                loses = ?,
                bets = ?,
                amount_wins = ?,
                amount_loses = ?,
                winrate = ?,
                max_win = ?,
                max_koefficient = ?,
                wager = ?,

                shrx_games = ?,
                shrx_wins = ?,
                shrx_losses = ?,
                shrx_bets = ?,
                total_shrx_earned = ?,
                shrx_max_win = ?,
                shrx_max_coeff = ?,
                shrx_amount_wins = ?,
                shrx_amount_loses = ?,

                funs_balance = ?,
                funs_games = ?,
                funs_wins = ?,
                funs_losses = ?,
                funs_bets = ?,
                funs_amount_wins = ?,
                funs_amount_loses = ?,
                funs_max_win = ?,
                funs_max_coeff = ?,

                last_bet_update = CURRENT_TIMESTAMP
            WHERE user_id = ?
        """, (
            q2(balance),
            q2(shrx_balance),

            games,
            wins,
            loses,
            q2(bets),
            q2(amount_wins),
            q2(amount_loses),
            winrate,
            q2(max_win),
            max_koef,
            q2(wager),

            shrx_games,
            shrx_wins,
            shrx_losses,
            q2(shrx_bets),
            q2(total_shrx_earned),
            q2(shrx_max_win),
            shrx_max_coeff,
            q2(shrx_amount_wins),
            q2(shrx_amount_loses),
            q2(funs_balance),
            funs_games,
            funs_wins,
            funs_losses,
            q2(funs_bets),
            q2(funs_amount_wins),
            q2(funs_amount_loses),
            q2(funs_max_win),
            funs_max_coeff,

            user_id
        ))

        await db.commit()

        currency = "funs" if use_funs else ("shrx" if use_shrx else "real")
        await db.execute(
            "INSERT INTO game_results_log (user_id, game_type, bet_amount, amount_win, amount_lose, coefficient, currency) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, game_type, q2(bet_amount),
             q2(bet_amount * (coefficient - 1)) if is_win else 0,
             0 if is_win else q2(bet_amount),
             coefficient, currency)
        )
        await db.commit()

    # Джекпот: записываем взнос
    try:
        jp_currency = "funs" if use_funs else ("shrx" if use_shrx else "real")
        await record_jackpot_contribution(user_id, bet_amount, not is_win, coefficient, jp_currency)
    except Exception:
        pass

    # P9a: reset wager to 0 if balance < 0.10 and no active games
    async with aiosqlite.connect(DB_PATH) as db2:
        async with db2.execute("""
            SELECT u.balance,
                   EXISTS(SELECT 1 FROM fsm_storage f
                          WHERE f.user_id = u.user_id AND f.part = 'data'
                          AND f.value LIKE '%"game_active": true%') as has_active
            FROM users u WHERE u.user_id = ?
        """, (user_id,)) as cur:
            row = await cur.fetchone()
        if row and row[0] is not None and float(row[0]) < 0.10 and not row[1]:
            await db2.execute(
                "UPDATE users SET wager = 0, wager_start = 0 WHERE user_id = ?",
                (user_id,)
            )
            await db2.commit()


def create_start_keyboard():
    keyboard = [
        [InlineKeyboardButton(text="Играть", callback_data="play", style="success",
                              icon_custom_emoji_id="5258508428212445001")],
        [InlineKeyboardButton(text="Пополнить", callback_data="deposit", icon_custom_emoji_id="5258336354642697821"),
         InlineKeyboardButton(text="Вывод", callback_data="withdrawal", icon_custom_emoji_id="5258043150110301407")],
        [InlineKeyboardButton(text="Бонусы", callback_data="bonuses", icon_custom_emoji_id="5258179403652801593"),
         InlineKeyboardButton(text="Пригласить", callback_data="ref_program",
                              icon_custom_emoji_id="5258513401784573443")],
        [InlineKeyboardButton(text="Топ игроков", callback_data="top", icon_custom_emoji_id="5323761960829862762"),
         InlineKeyboardButton(text="Помощь", callback_data="helps", icon_custom_emoji_id="5258337316715373336")],
        [InlineKeyboardButton(text="Еженедельный джекпот", callback_data="jackpot", icon_custom_emoji_id="5954135079662916434")],
        [InlineKeyboardButton(text="Добавить бота в чат", url=f"https://t.me/{BOT_USERNAME}?startgroup=True",
                              icon_custom_emoji_id="5274008024585871702")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def create_profile_keyboard():
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💳 Пополнение", callback_data="deposit"),
                InlineKeyboardButton(text="💸 Вывод", callback_data="withdrawal")
            ],
            [
                InlineKeyboardButton(text="🎁 Бонус", callback_data="bonus"),
                InlineKeyboardButton(text="🍀 Приписка", callback_data="promocode")
            ],
            [
                InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings"),
                InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
            ]
        ]
    )
    return keyboard


def create_setting_keyboard(cur="usdt"):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Скрыть имя", callback_data="hidename")
            ],
            [
                InlineKeyboardButton(text="Валюта", callback_data="toggle_currency",
                                     icon_custom_emoji_id=CUR_ICON.get(cur, CUR_ICON["usdt"]))
            ],
            [
                InlineKeyboardButton(text="Назад", callback_data="back_profile",
                                     icon_custom_emoji_id="5258236805890710909")
            ]
        ]
    )
    return keyboard



@dp.callback_query(lambda call: call.data == "close")
async def handle_close(callback_query: types.CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    """
    Удаляет сообщение, в котором находится кнопка "Закрыть"
    """
    try:
        await callback_query.message.delete()
    except Exception as e:

        await callback_query.answer("Сообщение уже удалено", show_alert=False)



def create_close_keyboard():
    """
    Создает клавиатуру с одной кнопкой "Закрыть"
    """
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Закрыть", callback_data="close", icon_custom_emoji_id="5210952531676504517")
            ]
        ]
    )
    return keyboard


def create_bonus_keyboard(bets_bonus, cashback, ucur="usdt"):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"Забрать {fmt_cash(bets_bonus + cashback, ucur)}", callback_data="takebonus",
                                  style="success", icon_custom_emoji_id="5274008024585871702")],
            [
                InlineKeyboardButton(text="Лига", callback_data="league", icon_custom_emoji_id="5188344996356448758"),
                InlineKeyboardButton(text="Приписка", callback_data="promocode",
                                     icon_custom_emoji_id="5406595657878220722"),
            ],
            [InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909"),
             InlineKeyboardButton(text="Подробнее", callback_data="bonus_info",
                                  icon_custom_emoji_id="5258328383183396223")],
        ]
    )
    return keyboard


@dp.message(lambda message: message.text and message.text.lower() in {"бонус", "бонусы", "bonus", "bonuses"})
async def bonus_command(message: types.Message):
    if not await is_bot_active():
        return
    user_id = message.from_user.id
    ucur = await user_currency(user_id)

    await save_user(message.from_user)

    caption, bets_bonus, cashback = await render_bonuses_text(user_id)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Забрать {fmt_cash(bets_bonus + cashback, ucur)}",
                    callback_data=f"takebonus_text:{user_id}", icon_custom_emoji_id="5274008024585871702",
                    style="success"
                )
            ]
        ]
    )

    sent_message = await message.answer(
        text=caption,
        reply_markup=keyboard,
        parse_mode="HTML",
        reply_to_message_id=message.message_id
    )


@dp.callback_query(lambda c: c.data.startswith("takebonus_text:"))
async def take_bonus_text(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    owner_id = int(callback.data.split(":")[1])
    user_id = callback.from_user.id


    if user_id != owner_id:
        await callback.answer(
            "❌ Этот бонус не для вас",
            show_alert=True
        )
        return

    await take_bonus(callback)


def create_ref_keyboard(user_id, wintdraw_ref, ref_notifications, ucur="usdt"):

    if ref_notifications == 1:
        notif_text = "Уведомления"
        emoji_id = "5260325873688518261"
    else:
        notif_text = "Уведомления"
        emoji_id = "5258267368877989660"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Вывести {fmt_cash(wintdraw_ref, ucur)}",
                    callback_data="wintdraw_ref", style="success",
                    icon_custom_emoji_id="5258043150110301407"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Реф. бонус",
                    callback_data="ref_bonuss",
                    icon_custom_emoji_id="5204136981218495781"
                ),
                InlineKeyboardButton(
                    text=notif_text,
                    callback_data="notifications",
                    icon_custom_emoji_id=emoji_id
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="back",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ],
        ]
    )
    return keyboard


def create_ref_keyboard123(ref_bonus: float, ucur="usdt"):
    buttons = []
    buttons.append(
        [InlineKeyboardButton(
            text=f"Запросить {fmt_cash(ref_bonus, ucur)}",
            callback_data="wintdraw_ref_bonus", icon_custom_emoji_id="5258043150110301407", style="success"
        )]
    )

    buttons.append(
        [InlineKeyboardButton(text="Назад", callback_data="ref_program_back",
                              icon_custom_emoji_id="5258236805890710909")]
    )

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def create_stats_keyboard():
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
            ]
        ]
    )
    return keyboard


def create_leagues_keyboard():
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
            ]
        ]
    )
    return keyboard


def create_pulsewins_keyboard():
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Проверить приписку", callback_data="check_name",
                                     icon_custom_emoji_id="5260687119092817530")
            ],
            [
                InlineKeyboardButton(text="Назад", callback_data="back_bonuses",
                                     icon_custom_emoji_id="5258236805890710909")
            ]
        ]
    )
    return keyboard


commands = {
    '/start': '♻️ Перезапустить бота',
    '/help': '⚡️ Быстрые команды',
}


async def set_commands():
    bot_commands = [BotCommand(command=cmd.lstrip('/'), description=desc) for cmd, desc in commands.items()]
    await bot.set_my_commands(bot_commands)


user_message_ids = {}


@dp.callback_query(F.data == "notifications")
async def toggle_ref_notifications(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback.from_user.id

    async with aiosqlite.connect(DB_PATH) as db:

        async with db.execute(
                "SELECT ref_notifications, wintdraw_ref FROM users WHERE user_id = ?",
                (user_id,)
        ) as cursor:
            result = await cursor.fetchone()
            if result:
                current_notif, wintdraw_ref = result
            else:
                current_notif, wintdraw_ref = 0, 0.0


        new_value = 0 if current_notif == 1 else 1


        await db.execute(
            "UPDATE users SET ref_notifications = ? WHERE user_id = ?",
            (new_value, user_id)
        )
        await db.commit()


    status_text = "включены" if new_value == 1 else "выключены"


    await callback.answer(
        f"Уведомления о новых рефералах {status_text}",
        show_alert=True
    )


    keyboard = create_ref_keyboard(user_id, wintdraw_ref, new_value, await user_currency(user_id))
    await callback.message.edit_reply_markup(reply_markup=keyboard)


from aiogram.types import ReplyKeyboardRemove, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

import aiosqlite
from aiogram import Bot


async def check_league_promotions(user_id: int, bot: Bot):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT
                xp,
                balance,
                first_name,
                last_rewarded_league,
                wager,
                wager_start
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

        if not user:
            return

        xp = user["xp"]
        balance = user["balance"]
        first_name = user["first_name"] or "Игрок"
        last_rewarded = user["last_rewarded_league"]

        current_wager = user["wager"] or 0
        current_wager_start = user["wager_start"] or 0

        sorted_leagues = sorted(
            LEAGUES.items(),
            key=lambda x: x[1]
        )

        league_order = [
            k for k, _ in sorted_leagues
        ]

        try:
            last_index = league_order.index(
                last_rewarded
            )
        except ValueError:
            last_index = -1

        new_leagues = [
            key
            for key, req_xp in sorted_leagues
            if xp >= req_xp
               and league_order.index(key) > last_index
        ]

        if not new_leagues:
            return

        current_balance = balance

        total_wager_bonus = 0

        for key in new_leagues:
            if key == "ghost":
                continue

            reward = LEAGUE_REWARDS.get(key, 0)

            current_balance += reward

            wager_bonus = reward * 5

            total_wager_bonus += wager_bonus

            text = (
                f"<b>{EMOJI['party']} Поздравляем, {first_name}!\n\n"
                f"{EMOJI['cool']} <i>Вы перешли в новую лигу: "
                f"{get_league_emoji(key)} "
                f"{LEAGUE_DISPLAY_NAMES[key]}</i>\n\n"

                f"{EMOJI['money']} Кешбек: "
                f"{LEAGUE_CASHBACK[key]}%\n"

                f"{EMOJI['turnover']} Рейкбек: "
                f"{LEAGUE_BETS[key]}%\n\n"

                f"{EMOJI['gift']} Награда: "
                f"{reward} {EMOJI['usdt']}</b>"
            )

            await bot.send_message(
                user_id,
                text,
                parse_mode="HTML",
                reply_markup=create_close_keyboard()
            )

        final_league = new_leagues[-1]

        await db.execute("""
            UPDATE users
            SET
                balance = ?,
                wager = ?,
                wager_start = ?,
                last_rewarded_league = ?
            WHERE user_id = ?
        """, (
            q2(current_balance),
            q2(current_wager + total_wager_bonus),
            q2(current_wager_start + total_wager_bonus),
            final_league,
            user_id
        ))

        await db.commit()



LEAGUES = {
    "ghost": 0,
    "skull": 100,
    "shark": 1000,
    "rockstar": 10000,
    "diamond": 50000,
    "champion": 100000,
    "unreal": 250000,
    "immortal": 500000,
    "godlike": 750000,
    "divine": 1000000
}

LEAGUE_REWARDS = {
    "ghost": 0,
    "skull": 0.50,
    "shark": 1,
    "rockstar": 3,
    "diamond": 5,
    "champion": 10,
    "unreal": 25,
    "immortal": 50,
    "godlike": 75,
    "divine": 100
}

LEAGUE_CASHBACK = {
    "ghost": 1,
    "skull": 2,
    "shark": 3,
    "rockstar": 4,
    "diamond": 5,
    "champion": 6,
    "unreal": 7,
    "immortal": 8,
    "godlike": 9,
    "divine": 10
}

LEAGUE_BETS = {
    "ghost": 0.25,
    "skull": 0.5,
    "shark": 0.75,
    "rockstar": 1,
    "diamond": 1.25,
    "champion": 1.5,
    "unreal": 1.75,
    "immortal": 2,
    "godlike": 2.5,
    "divine": 3
}

LEAGUE_WEEKLY = {
    "ghost": 0,
    "skull": 0,
    "shark": 1,
    "rockstar": 2,
    "diamond": 3,
    "champion": 4,
    "unreal": 5,
    "immortal": 6,
    "godlike": 8,
    "divine": 10
}

LEAGUE_MONTHLY = {
    "ghost": 0,
    "skull": 0,
    "shark": 0,
    "rockstar": 1,
    "diamond": 5,
    "champion": 10,
    "unreal": 15,
    "immortal": 25,
    "godlike": 50,
    "divine": 100
}


LEAGUE_DISPLAY_NAMES = {
    "ghost": "Ghost",
    "skull": "Skull",
    "shark": "Shark",
    "rockstar": "Rockstar",
    "diamond": "Diamond",
    "champion": "Champion",
    "unreal": "Unreal",
    "immortal": "Immortal",
    "godlike": "Godlike",
    "divine": "Divine"
}


LEAGUE_EMOJI_KEYS = {
    "ghost": "ghost",
    "skull": "skull",
    "shark": "shark",
    "rockstar": "rockstar",
    "diamond": "diamond",
    "champion": "champion",
    "unreal": "unreal",
    "immortal": "immortal",
    "godlike": "godlike",
    "divine": "divine"
}


def get_league_emoji(league_key: str) -> str:
    """Получает эмодзи для лиги из словаря EMOJI."""
    emoji_key = LEAGUE_EMOJI_KEYS.get(league_key, "trophy")
    return EMOJI.get(emoji_key, EMOJI["trophy"])


def get_xp_to_next_league(xp: float) -> tuple:
    """
    Возвращает кортеж: (текущая лига, следующая лига, XP до следующей лиги,
    XP текущей лиги, XP следующей лиги)

    Возвращает ключи лиг, а не отображаемые имена.
    """
    sorted_leagues = sorted(LEAGUES.items(), key=lambda x: x[1])

    current_league_key = "ghost"
    next_league_key = None
    xp_to_next = 0
    current_league_xp = 0
    next_league_xp = None

    for i, (league_key, league_xp) in enumerate(sorted_leagues):
        if xp >= league_xp:
            current_league_key = league_key
            current_league_xp = league_xp

            if i + 1 < len(sorted_leagues):
                next_league_key, next_league_xp_value = sorted_leagues[i + 1]
                xp_to_next = next_league_xp_value - xp
                next_league_xp = next_league_xp_value
            else:

                next_league_key = None
                xp_to_next = 0
                next_league_xp = None
        else:
            break

    return current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp


def has_duckwin_name(about: str | None = None) -> bool:
    """
    Проверяет наличие приписки @PEREXODNIK ТОЛЬКО В БИО.

    - Ищем точный текст "@PEREXODNIK — твоя любимая игровая зона!"
      (регистр не важен)
    """
    exact_about = f"@{PEREXODNIK} — free case every day!".lower()

    if about is None or not isinstance(about, str):
        return False

    # Сравниваем без учёта регистра
    return about.lower() == exact_about


BIO_REQUIRED_TEXT = f"@{PEREXODNIK} — free case every day!"
BIO_CHECK_INTERVAL = 300  # 5 минут
BIO_PENALTY_GRACE = 900  # 15 минут на восстановление
DAILY_BONUS_NOTIFY_MIN = 0.10  # не спамим уведомлением, если бонус меньше этой суммы


async def check_all_bio():
    """Проверяет био у всех пользователей с has_bio=1. Запускается каждые 5 минут."""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT user_id FROM users WHERE has_bio = 1"
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return

        now = int(time.time())

        for row in rows:
            uid = row["user_id"]
            try:
                chat = await bot.get_chat(uid)
                about = chat.bio
                bio_ok = has_duckwin_name(about)
            except Exception:
                bio_ok = False

            if bio_ok:
                continue

            # Био снято — применяем штраф
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "UPDATE users SET has_bio = 0, case_lock = 0, bio_penalty_ts = ? WHERE user_id = ?",
                    (now, uid)
                )
                await db.commit()

            try:
                penalty_msg = (
                    f"<b>{EMOJI['krest']} Приписка удалена!\n\n"
                    f"{EMOJI['info']} У вас есть 15 минут чтобы вернуть приписку.\n"
                    f"После этого кейс и джекпот будут заблокированы.</b>"
                )
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Проверить приписку", callback_data=f"bio_check:{uid}",
                                          icon_custom_emoji_id="5258508428212445001")],
                    [InlineKeyboardButton(text="Закрыть", callback_data=f"bio_close:{uid}")]
                ])
                await bot.send_message(uid, penalty_msg, parse_mode="HTML", reply_markup=kb)
            except Exception:
                pass

    except Exception as e:
        print(f"check_all_bio error: {e}")


async def bio_penalty_check_loop():
    """Фоновая задача — проверка био каждые 5 минут."""
    while True:
        await asyncio.sleep(BIO_CHECK_INTERVAL)
        await check_all_bio()


JACKPOT_CONTRIBUTION_PCT = 0.015  # 1.5% от ставки
JACKPOT_MIN_POOL = 0.10
JACKPOT_MIN_PARTICIPANTS = 5
JACKPOT_DURATION = 604800  # 7 дней
JACKPOT_PRIZES = [0.50, 0.25, 0.15, 0.07, 0.03]  # % от банка для топ-5
JACKPOT_WAGER_MULT = 5

JACKPOT_CURRENCIES = {"real": "USDT", "shrx": "SHARX", "funs": "FUNS"}


async def get_active_jackpot_round(currency: str):
    """Возвращает активный (pending/running) раунд джекпота для валюты."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM jackpot_rounds WHERE currency = ? AND status IN ('pending', 'running') ORDER BY id DESC LIMIT 1",
            (currency,)
        ) as cur:
            return await cur.fetchone()


async def record_jackpot_contribution(user_id: int, bet_amount: float, is_loss: bool, koeff: float, currency: str = "real"):
    """Записывает взнос в джекпот. Вызывается после settlement."""
    if not is_loss and koeff < 1.35:
        return

    if currency not in ("real", "shrx", "funs"):
        return

    contribution = round(bet_amount * JACKPOT_CONTRIBUTION_PCT, 4)
    if contribution <= 0:
        return

    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        rnd = await get_active_jackpot_round(currency)

        if rnd is None:
            await db.execute(
                "INSERT INTO jackpot_rounds (currency, status, total_pool, total_turnover, participants_count) VALUES (?, 'pending', ?, ?, 0)",
                (currency, contribution, bet_amount)
            )
            await db.commit()
            rnd_id = db.total_changes
            async with db.execute("SELECT last_insert_rowid()") as cur:
                row = await cur.fetchone()
                rnd_id = row[0]
        else:
            rnd_id = rnd["id"]
            await db.execute(
                "UPDATE jackpot_rounds SET total_pool = ROUND(total_pool + ?, 4), total_turnover = ROUND(total_turnover + ?, 4) WHERE id = ?",
                (contribution, bet_amount, rnd_id)
            )
            await db.commit()

        existing = await db.execute(
            "SELECT id FROM jackpot_participants WHERE round_id = ? AND user_id = ?",
            (rnd_id, user_id)
        )
        existing_row = await existing.fetchone()

        if existing_row:
            await db.execute(
                "UPDATE jackpot_participants SET turnover = ROUND(turnover + ?, 4), contribution = ROUND(contribution + ?, 4) WHERE round_id = ? AND user_id = ?",
                (bet_amount, contribution, rnd_id, user_id)
            )
        else:
            await db.execute(
                "INSERT INTO jackpot_participants (round_id, user_id, turnover, contribution) VALUES (?, ?, ?, ?)",
                (rnd_id, user_id, bet_amount, contribution)
            )

        pcnt = await db.execute(
            "SELECT COUNT(*) FROM jackpot_participants WHERE round_id = ?", (rnd_id,)
        )
        pcnt_row = await pcnt.fetchone()
        participants = pcnt_row[0]

        await db.execute(
            "UPDATE jackpot_rounds SET participants_count = ? WHERE id = ?",
            (participants, rnd_id)
        )
        await db.commit()

    if rnd and rnd["status"] == "pending":
        pool_check = await get_active_jackpot_round(currency)
        if pool_check and (pool_check["participants_count"] >= JACKPOT_MIN_PARTICIPANTS or pool_check["total_pool"] >= JACKPOT_MIN_POOL):
            await start_jackpot_round(rnd_id)


async def start_jackpot_round(round_id: int):
    """Запускает раунд джекпота — ставим status='running', started_at, ended_at."""
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE jackpot_rounds SET status = 'running', started_at = ?, ended_at = ? WHERE id = ?",
            (now, now + JACKPOT_DURATION, round_id)
        )
        await db.commit()


async def finish_jackpot_round(round_id: int, bot_instance):
    """Завершает раунд: random.draw + отправка результатов."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rnd = await db.execute("SELECT * FROM jackpot_rounds WHERE id = ?", (round_id,))
        rnd_row = await rnd.fetchone()
        if not rnd_row or rnd_row["status"] != "running":
            return

        currency = rnd_row["currency"]
        pool = rnd_row["total_pool"]

        participants = await db.execute(
            "SELECT user_id, turnover, contribution FROM jackpot_participants WHERE round_id = ?",
            (round_id,)
        )
        parts = await participants.fetchall()

        if not parts:
            await db.execute("UPDATE jackpot_rounds SET status = 'empty' WHERE id = ?", (round_id,))
            await db.commit()
            return

        total_turnover = sum(p["turnover"] for p in parts)
        if total_turnover <= 0:
            await db.execute("UPDATE jackpot_rounds SET status = 'empty' WHERE id = ?", (round_id,))
            await db.commit()
            return

        weights = [p["turnover"] / total_turnover for p in parts]
        num_winners = min(5, len(parts))
        prize_pcts = JACKPOT_PRIZES[:num_winners]
        remainder_pct = 1.0 - sum(prize_pcts)

        winners = []
        available = list(range(len(parts)))
        for i in range(num_winners):
            if not available:
                break
            w = [weights[j] for j in available]
            total_w = sum(w)
            if total_w <= 0:
                break
            norm_w = [x / total_w for x in w]
            chosen_idx = random.choices(range(len(available)), weights=norm_w, k=1)[0]
            real_idx = available[chosen_idx]
            prize = round(pool * prize_pcts[i], 4)
            user_id = parts[real_idx]["user_id"]
            winners.append((user_id, prize, parts[real_idx]["turnover"]))
            available.pop(chosen_idx)
            weights[real_idx] = 0

        for user_id, prize, turnover in winners:
            if prize <= 0:
                continue
            wager_add = prize * JACKPOT_WAGER_MULT
            if currency == "real":
                await db.execute(
                    "UPDATE users SET balance = ROUND(balance + ?, 4), wager = ROUND(wager + ?, 4), wager_start = ROUND(wager_start + ?, 4) WHERE user_id = ?",
                    (prize, wager_add, wager_add, user_id)
                )
            elif currency == "shrx":
                await db.execute(
                    "UPDATE users SET shrx_balance = ROUND(shrx_balance + ?, 4) WHERE user_id = ?",
                    (prize, user_id)
                )
            elif currency == "funs":
                await db.execute(
                    "UPDATE users SET funs_balance = ROUND(funs_balance + ?, 4) WHERE user_id = ?",
                    (prize, user_id)
                )

        await db.execute(
            "UPDATE jackpot_rounds SET status = 'finished', ended_at = ? WHERE id = ?",
            (int(time.time()), round_id)
        )
        await db.commit()

    for user_id, prize, turnover in winners:
        if prize <= 0:
            continue
        try:
            chance_pct = (turnover / total_turnover * 100)
            label = JACKPOT_CURRENCIES.get(currency, currency)
            await bot_instance.send_message(
                user_id,
                f"<b>{EMOJI['gift']} Джекпот разыгран!\n\n"
                f"{EMOJI['money']} Ваша доля: {prize:.2f} {label}\n"
                f"{EMOJI['rocket2']} Ваш оборот: {turnover:.2f} {label}\n"
                f"{EMOJI['lucky']} Шанс: {chance_pct:.1f}%\n\n"
                f"{EMOJI['info']} Начислено на баланс. Вейджер x{JACKPOT_WAGER_MULT}.</b>",
                parse_mode="HTML"
            )
        except Exception:
            pass

    try:
        label = JACKPOT_CURRENCIES.get(currency, currency)
        winners_text = "\n".join(
            f"{'🥇🥈🥉'[i] if i < 3 else f'{i+1}.'} ID {uid} — {prize:.2f} {label} (оборот {to:.2f}$)"
            for i, (uid, prize, to) in enumerate(winners) if prize > 0
        )
        await bot_instance.send_message(
            CHANNEL_ID,
            f"<b>{EMOJI['gift']} 🎰 Джекпот {label} разыгран!\n\n"
            f"💰 Банк: {pool:.2f} {label}\n"
            f"👥 Участники: {len(parts)}\n"
            f"📊 Общий оборот: {total_turnover:.2f} {label}\n\n"
            f"🏆 Победители:\n{winners_text}</b>",
            parse_mode="HTML"
        )
    except Exception:
        pass


async def check_jackpot_rounds(bot_instance):
    """Проверяет раунды — завершает истёкшие."""
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT id FROM jackpot_rounds WHERE status = 'running' AND ended_at <= ?", (now,)
        ) as cur:
            expired = await cur.fetchall()

    for row in expired:
        await finish_jackpot_round(row["id"], bot_instance)


async def jackpot_check_loop():
    """Фоновая задача — проверка раундов каждую минуту."""
    while True:
        await asyncio.sleep(60)
        await check_jackpot_rounds(bot)


async def add_user_xp(user_id: int, bet_amount: float, first_name: str = None, last_name: str = None) -> float:
    base_xp = bet_amount
    total_xp = base_xp


    async with aiosqlite.connect(DB_PATH) as db:

        async with db.execute('SELECT xp FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            current_xp = row[0] if row else 0


        new_xp = current_xp + total_xp
        await db.execute('UPDATE users SET xp = ? WHERE user_id = ?', (new_xp, user_id))
        await db.commit()

    return total_xp


async def get_user_names(user_id: int) -> tuple:
    """Получает first_name и last_name пользователя из базы данных"""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT first_name, last_name FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            return (row[0], row[1]) if row else (None, None)



async def migrate_xp_data():
    """Переносит существующие данные XP из bets в поле xp"""
    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute('UPDATE users SET xp = bets * 1 WHERE xp IS NULL OR xp = 0')
        await db.commit()
        print("Миграция данных XP завершена")



def get_current_league(xp: float) -> str:
    """Возвращает название лиги на основе количества XP"""

    sorted_leagues = sorted(LEAGUES.items(), key=lambda x: x[1])


    current_league = "ghost"
    for league_name, league_xp in sorted_leagues:
        if xp >= league_xp:
            current_league = league_name
        else:
            break
    return current_league


SHRX_MULTIPLIERS = {
    1: 1,
    2: 2,
    3: 3,
    4: 4,
    5: 5,
    6: 6,
    7: 7,
    8: 8,
    9: 9,
    10: 10
}

import re


def clean_league_name(league: str) -> str:

    return re.sub(r"[^a-zA-Z]", "", str(league)).lower()


def calculate_shrx(loss_amount: float, league) -> float:
    print("\n===== SHARX DEBUG =====")
    print("RAW league:", league)


    if isinstance(league, str):
        cleaned = clean_league_name(league)
        print("CLEANED league:", cleaned)

        league_index = LEAGUE_RANK.get(cleaned, 0)
    else:
        league_index = int(league)
        print("INT league_index:", league_index)

    print("FINAL league_index:", league_index)

    multiplier = SHRX_MULTIPLIERS.get(league_index, 1)

    print("MULTIPLIER:", multiplier)
    print("===== END DEBUG =====\n")

    return round(loss_amount * multiplier * 10, 2)



def calculate_xp_from_bets(total_bets: float) -> int:
    """
    Рассчитывает XP на основе общей суммы ставок

    Формула: 1$ = 2 XP
    Возвращает целое число (отбрасываем дробную часть)
    """
    return int(total_bets)


def calculate_progress_percentage(current_xp, current_league_xp, next_league_xp):

    if next_league_xp is None or next_league_xp == 0 or current_league_xp >= next_league_xp:
        return 100.0

    progress = (current_xp - current_league_xp) / (next_league_xp - current_league_xp) * 100


    return max(0.0, min(progress, 100.0))


from aiogram.types import MessageEntity


def create_progress_bar(
        current_xp: int,
        current_league_xp: int,
        next_league_xp: int | None,
        max_xp: int = 150_000,
        segments: int = 10
) -> str:
    """
    XP-прогресс-бар:
    - START всегда
    - segments-2 сегментов середины (по 10% каждый, с половиной)
    - END с отдельной логикой
    Всего segments элементов
    """

    START = '<tg-emoji emoji-id="5204180686805700616">🔹</tg-emoji>'
    MID_EMPTY = '<tg-emoji emoji-id="5204187734847030429">⬜</tg-emoji>'
    MID_HALF = '<tg-emoji emoji-id="5204242465615283272">🌓</tg-emoji>'
    MID_FULL = '<tg-emoji emoji-id="5204274106639356239">🟩</tg-emoji>'
    END_EMPTY = '<tg-emoji emoji-id="5204094160394554517">⚪</tg-emoji>'
    END_HALF = '<tg-emoji emoji-id="5204161191949144493">🌓</tg-emoji>'
    END_FULL = '<tg-emoji emoji-id="5204039236352775137">🏆</tg-emoji>'


    if next_league_xp is None or current_xp >= max_xp:

        return START + (MID_FULL * (segments - 2)) + END_FULL


    xp_in_league = current_xp - current_league_xp
    league_range = next_league_xp - current_league_xp

    if league_range <= 0:
        progress_percent = 100.0
    else:
        progress_percent = (xp_in_league / league_range) * 100

    progress_percent = max(0.0, min(progress_percent, 100.0))
    segment_percent = 100 / segments


    bar = START


    for i in range(segments - 2):
        filled = progress_percent - (i * segment_percent)
        if filled >= segment_percent:
            bar += MID_FULL
        elif filled >= segment_percent / 2:
            bar += MID_HALF
        else:
            bar += MID_EMPTY


    end_filled = progress_percent - ((segments - 2) * segment_percent)
    if end_filled >= segment_percent:
        bar += END_EMPTY  
    elif end_filled >= segment_percent / 2:
        bar += END_HALF
    else:
        bar += END_EMPTY

    return bar


def create_wager_progress_bar(
        wager: float,
        wager_start: float,
        segments: int = 10
) -> str:
    """
    Прогресс-бар отыгрыша вейджера
    """


    START = '<tg-emoji emoji-id="5204180686805700616">🔹</tg-emoji>'
    MID_EMPTY = '<tg-emoji emoji-id="5204187734847030429">⬜</tg-emoji>'
    MID_HALF = '<tg-emoji emoji-id="5204242465615283272">🌓</tg-emoji>'
    MID_FULL = '<tg-emoji emoji-id="5204274106639356239">🟩</tg-emoji>'
    END_EMPTY = '<tg-emoji emoji-id="5204094160394554517">⚪</tg-emoji>'
    END_HALF = '<tg-emoji emoji-id="5204161191949144493">🌓</tg-emoji>'
    END_FULL = '<tg-emoji emoji-id="5204039236352775137">🏆</tg-emoji>'


    if wager_start <= 0:
        return START + (MID_FULL * (segments - 2)) + END_FULL


    progress = (wager_start - wager) / wager_start
    progress = max(0.0, min(progress, 1.0))
    progress_percent = progress * 100

    segment_percent = 100 / segments

    bar = START


    for i in range(segments - 2):
        filled = progress_percent - (i * segment_percent)

        if filled >= segment_percent:
            bar += MID_FULL
        elif filled >= segment_percent / 2:
            bar += MID_HALF
        else:
            bar += MID_EMPTY


    end_filled = progress_percent - ((segments - 2) * segment_percent)

    if end_filled >= segment_percent:
        bar += END_FULL
    elif end_filled >= segment_percent / 2:
        bar += END_HALF
    else:
        bar += END_EMPTY

    return bar


def format_progress_text(
        current_xp: int,
        current_league_xp: int,
        next_league_xp: int | None
) -> str:

    if next_league_xp is None:
        progress_bar = create_progress_bar(
            current_xp=current_xp,
            current_league_xp=current_league_xp,
            next_league_xp=None
        )
        return f"{progress_bar} 100%\n{current_xp}/♾️ XP"


    progress_bar, percent = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    return (
        f"{progress_bar} {percent:.2f}%\n"
        f"{current_xp}/{next_league_xp} XP"
    )


def fmt_xp(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return f"{value:.2f}"


@dp.callback_query(F.data == "toggle_funs")
async def toggle_funs(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    current = data.get("use_funs", False)
    new_val = not current

    await state.update_data(use_funs=new_val, use_shrx=False if new_val else data.get("use_shrx", False))

    mode = data.get("current_mode", "dice")
    user_id = callback.from_user.id

    text, markup = await build_bet_menu(mode, user_id, state)

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=markup
    )

    await callback.answer()


@dp.callback_query(F.data == "toggle_shrx")
async def toggle_shrx(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    current = data.get("use_shrx", False)
    new_val = not current

    await state.update_data(use_shrx=new_val, use_funs=False if new_val else data.get("use_funs", False))

    mode = data.get("current_mode", "dice")
    user_id = callback.from_user.id

    text, markup = await build_bet_menu(mode, user_id, state)

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=markup
    )

    await callback.answer()


_BET_MENU = {
    "dice": {"emoji": EMOJI["cube"], "title": "Кубики", "desc": "угадайте исход подброса кубика!"},
    "football": {"emoji": EMOJI["football"], "title": "Футбол", "desc": "угадайте куда попадёт мяч!"},
    "basketball": {"emoji": EMOJI["basketball"], "title": "Баскетбол", "desc": "угадайте куда попадет мяч!"},
    "bowling": {"emoji": EMOJI["bowling"], "title": "Боулинг", "desc": "угадайте куда попадет мяч!"},
    "darts": {"emoji": EMOJI["darts"], "title": "Дартс", "desc": "угадайте исход броска дротика!"},
    "slots": {"emoji": EMOJI["slots"], "title": "Cлоты", "desc": "испытай удачу в классических слотах!", "slot": True},
    "mines": {"emoji": EMOJI["bomb"], "title": "Мины", "desc": "Открывай клетки избегая бомб!"},
    "tower": {"emoji": EMOJI["tower"], "title": "Башня", "desc": "Поднимайся по башне, не ошибись!"},
    "twist": {"emoji": EMOJI["twist"], "title": "Твист", "desc": "Собери как можно больше сердец!"},
    "collector": {"emoji": EMOJI["collector"], "title": "Коллектор", "desc": "Собери топовую комбинацию, не проиграв!"},
    "keno": {"emoji": EMOJI["keno"], "title": "Кено", "desc": "Угадай как можно больше чисел!"},
    "russianroulete": {"emoji": EMOJI["pistolet"], "title": "Русская Рулетка", "desc": "Проверь свою удачу в опасной игре!"},
    "fishing": {"emoji": EMOJI["fishing"], "title": "Рыбалка", "desc": "Удастся ли тебе наловить дорогой рыбки?"},
}


async def build_bet_menu(game: str, user_id: int, state: FSMContext):
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    cfg = _BET_MENU.get(game, _BET_MENU["dice"])

    use_funs = data.get("use_funs", False)

    if use_funs:
        balances = await get_user_balance(user_id)
        balance = balances.get("funs_balance", 0) or 0
        min_bet = 100
        max_bet = 50000
        buttons = [100, 250, 500, 1000, 2500, 5000]
        currency = EMOJI["funs"]
        balance_text = fmt_amount(balance, True)
        min_text = fmt_amount(min_bet, True)
        max_text = fmt_amount(max_bet, True)
        balance_label = f"{EMOJI['funs']} FUNS"
        btn_suffix = ""
        disp = lambda b: fmt_amount(b, True)
    elif use_shrx:
        row = await get_shrx_balance(user_id)
        balance = row if row is not None else 0
        min_bet = 10
        max_bet = 50000
        buttons = [10, 25, 50, 100, 250, 500]
        currency = EMOJI["SHARX"]
        balance_text = fmt_amount(balance, True)
        min_text = fmt_amount(min_bet, True)
        max_text = fmt_amount(max_bet, True)
        balance_label = f"{EMOJI['SHARX']} SHARX"
        btn_suffix = ""
        disp = lambda b: fmt_amount(b, True)
    else:
        balances = await get_user_balance(user_id)
        balance = balances.get("balance", 0)
        min_bet = 0.10
        max_bet = 200
        buttons = [0.10, 0.25, 0.5, 1, 2.5, 5]
        ucur = await user_currency(user_id)
        if ucur == "stars":
            currency = EMOJI["stars"]
            balance_text = fmt_amount(balance / USD_PER_STAR, False)
            min_text = fmt_amount(min_bet / USD_PER_STAR, False)
            max_text = fmt_amount(max_bet / USD_PER_STAR, False)
            btn_suffix = ""
            disp = lambda b: fmt_amount(b / USD_PER_STAR, False)
        else:
            currency = EMOJI["usdt"]
            balance_text = fmt_amount(balance, False)
            min_text = fmt_amount(min_bet, False)
            max_text = fmt_amount(max_bet, False)
            btn_suffix = EMOJI["usdt"]
            disp = lambda b: fmt_amount(b, False)
        balance_label = f"{EMOJI['money']} Баланс"

    is_slot = cfg.get("slot", False)
    if is_slot:
        cb = lambda b: f"slot_amount_{b}"
        intro = "Выберите сумму для игры"
    else:
        cb = lambda b: f"set_amount_to_game:{b}"
        intro = "Введите сумму ставки, чтобы сыграть!"

    text = (
        f"<b>{cfg['emoji']} {cfg['title']} — {cfg['desc']}\n\n"
        f"{intro}\n"
        f"<blockquote>{EMOJI['info']} Мин: {min_text} {currency} "
        f"Макс: {max_text} {currency}</blockquote>\n\n"
        f"{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
    )

    keyboard = [
        [
            InlineKeyboardButton(text=f"{disp(b)}{btn_suffix}", callback_data=cb(b))
            for b in buttons
        ],
        [
            InlineKeyboardButton(
                text="SHARX",
                callback_data="toggle_shrx",
                style="primary" if use_shrx else None,
                icon_custom_emoji_id="5291970372386707834"
            ),
            InlineKeyboardButton(
                text="FUNS",
                callback_data="toggle_funs",
                style="primary" if use_funs else None,
                icon_custom_emoji_id="5395765764697369708"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back4",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ]

    return text, InlineKeyboardMarkup(inline_keyboard=keyboard)


async def _cur_for(user_id, state):
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    if use_funs:
        return use_funs, EMOJI["funs"], balances.get("funs_balance", 0) or 0, f"{EMOJI['funs']} FUNS", True
    elif use_shrx:
        return use_funs, EMOJI["SHARX"], balances.get("shrx_balance", 0) or 0, f"{EMOJI['SHARX']} SHARX", True
    else:
        ucur = await user_currency(user_id)
        if ucur == "stars":
            return use_funs, EMOJI["stars"], (balances.get("balance", 0) or 0) / USD_PER_STAR, f"{EMOJI['money']} Баланс", False
        return use_funs, EMOJI["dollar"], balances.get("balance", 0), f"{EMOJI['money']} Баланс", False


@dp.callback_query(F.data == "wager_close")
async def wager_close(callback_query: CallbackQuery):
    await callback_query.message.delete()
    await callback_query.answer()


async def get_refbonus_text(user_id: int):
    row = await get_ref_stats(user_id)

    if not row:
        return None

    ref_bonus, ref_bonus_earn, invited = row
    ucur = await user_currency(user_id)

    return (
        f"<b>{EMOJI['gift']} Реферальный бонус\n\n"
        f"{EMOJI['info']} Пригласите 10 рефералов и получите {fmt_cash(0.70, ucur)} на ваш баланс!\n\n"
        f"<blockquote><i>{EMOJI['eye']} Однако перед выплатой мы проверим рефералов на накрутку</i>\n\n"
        f"<i>{EMOJI['tg']} Если все в порядке — бонус придет в виде рассылки</i></blockquote>\n\n"
        f"{EMOJI['money']} Реф. баланс: {fmt_cash(ref_bonus, ucur)}\n"
        f"{EMOJI['max_win']} Всего заработано: {fmt_cash(ref_bonus_earn, ucur)}\n"
        f"{EMOJI['invited']} Всего приглашено: {invited} чел.</b>"
    )


@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    if message.chat.type != "private":
        return  

    if not await is_bot_active():
        return

    user_id = message.from_user.id
    chat_id = message.chat.id

    is_new_user = await save_user(message.from_user)


    data = await state.get_data()

    game_active = data.get("game_active", False)
    game_type = data.get("game_type")
    game_message_id = data.get("game_message_id")

    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else tower_bet

    collector = data.get("collector")
    if collector and collector.get("active"):
        bank = calculate_collector_bank(
            collector["amount"],
            collector["shells"],
            collector["stars"],
            collector["anchors"]
        )
        if bank > 0:
            await message.answer(
                "<b>❗ У вас есть активная игра в Коллекторе\n\n"
                "Сначала завершите её</b>",
                parse_mode="HTML"
            )
            return

    if game_active and game_message_id and bet_amount > 0:
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )
        _, cur_sfx = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
        await message.bot.send_message(
            chat_id=chat_id,
            text=(
                f"<b>{EMOJI['game']} Игра уже запущена\n\n"
                f"{EMOJI['eye']} Режим: {f'{EMOJI['bomb']} Мины' if game_type == 'mines' else f'{EMOJI['tower']} Башня'}\n\n"
                f"{EMOJI['money']} Ставка: {_amt_disp(bet_amount, data)}{cur_sfx}\n\n"
                f"{EMOJI['voskl']} Хотите отменить игру и вернуть ставку?</b>"
            ),
            reply_to_message_id=game_message_id,
            reply_markup=cancel_keyboard,
            parse_mode='HTML'
        )

        try:
            await message.delete()
        except Exception:
            pass

        return


    await _cleanup_user_msgs(chat_id, user_id, delete_emoji=True)

    parts = message.text.split(maxsplit=1)
    payload = parts[1] if len(parts) > 1 else None


    referrer_id = None
    if payload and payload.isdigit():
        referrer_id = int(payload)
        payload = None


    if payload == "deposit":
        from types import SimpleNamespace
        callback_query = SimpleNamespace(
            from_user=message.from_user,
            message=SimpleNamespace(chat=SimpleNamespace(id=chat_id))
        )
        await deposit(callback_query)
        return

    if payload == "withdrawal":
        from types import SimpleNamespace
        callback_query = SimpleNamespace(
            from_user=message.from_user,
            message=SimpleNamespace(chat=SimpleNamespace(id=chat_id))
        )
        await withdrawal(callback_query, state)
        return

    if len(parts) > 1 and parts[1] == "details":
        await message.answer(
            "<b>Что такое вейджер?\n\n"
            "Вейджер — это сумма отыгрыша перед выводом, стандартная практика для всех казино\n\n"
            "Он начисляется на различные бонусы, чеки, промокоды и акции\n\n"
            f"Каждая ставка уменьшает вейджер, если на балансе менее {fmt_cash(0.10, await user_currency(message.from_user.id))} — вейджер автоматически обнуляется</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="Закрыть", callback_data="wager_close",
                                          icon_custom_emoji_id="5260342697075416641")]
                ]
            )
        )

        try:
            await message.delete()  
        except Exception:
            pass

        return

    row = await get_ref_stats(user_id)

    if not row:
        await message.answer("❌ Пользователь не найден")
        return

    ref_bonus, ref_bonus_earn, invited = row

    if payload == "refbonus":
        text = await get_refbonus_text(message.from_user.id)

        if not text:
            await message.answer("❌ Пользователь не найден")
            return

        await message.answer(
            text,
            parse_mode="HTML",
            reply_markup=create_ref_keyboard123(ref_bonus, await user_currency(user_id)))
        return


    parts = message.text.split(maxsplit=1)
    payload = parts[1] if len(parts) > 1 else None


    referrer_id = None
    if payload and payload.isdigit():
        referrer_id = int(payload)
        payload = None


    if payload == "deposit":
        from types import SimpleNamespace
        callback_query = SimpleNamespace(
            from_user=message.from_user,
            message=SimpleNamespace(chat=SimpleNamespace(id=chat_id))
        )
        await deposit(callback_query)
        return

    if payload == "withdrawal":
        from types import SimpleNamespace
        callback_query = SimpleNamespace(
            from_user=message.from_user,
            message=SimpleNamespace(chat=SimpleNamespace(id=chat_id))
        )
        await withdrawal(callback_query, state)
        return


    previous_message_id = user_message_ids.get(user_id)
    if previous_message_id:
        try:
            await message.bot.delete_message(chat_id=chat_id, message_id=previous_message_id)
        except Exception:
            pass  


    try:
        await message.delete()
    except Exception:
        pass  


    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                "SELECT referrer_id FROM users WHERE user_id = ?",
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

    current_referrer = row[0] if row else None


    if referrer_id and referrer_id != user_id:

        async with aiosqlite.connect(DB_PATH) as db:


            async with db.execute(
                    "SELECT user_id FROM users WHERE user_id = ?",
                    (referrer_id,)
            ) as cur:
                ref_exists = await cur.fetchone()

            if is_new_user and ref_exists:


                await db.execute(
                    "UPDATE users SET referrer_id = ? WHERE user_id = ?",
                    (referrer_id, user_id)
                )


                await db.execute(
                    """
                    UPDATE users
                    SET invited = invited + 1,
                        ref_bonus = ref_bonus + 0.07,
                        ref_bonus_earn = ref_bonus_earn + 0.07
                    WHERE user_id = ?
                    """,
                    (referrer_id,)
                )

                await db.commit()


                async with db.execute(
                        "SELECT ref_notifications FROM users WHERE user_id = ?",
                        (referrer_id,)
                ) as cursor:
                    notify_row = await cursor.fetchone()

                notify = notify_row[0] if notify_row else 0

                if notify:
                    full_name = (
                            message.from_user.first_name
                            or message.from_user.username
                            or "пользователь"
                    )

                    await bot.send_message(
                        referrer_id,
                        f"<b>{EMOJI['friend']} Ваш друг <code>{full_name}</code> присоединился по реферальной ссылке!</b>",
                        parse_mode="HTML",
                        reply_markup=create_close_keyboard()
                    )


    row = await get_user_full(user_id)

    if row:
        balance, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name, last_name = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0




    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""


    progress_percentage = calculate_progress_percentage(current_xp, current_league_xp, next_league_xp)
    progress_bar = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    if next_league_key:
        xp_text = f"{fmt_xp(current_xp)}/{fmt_xp(next_league_xp)} "
        progress_display = f"{current_league_emoji} {current_league_display} {EMOJI['right']} {next_league_emoji} {next_league_display}"
    else:
        xp_text = f"{fmt_xp(current_xp)}/♾️ "
        progress_display = f"{current_league_display} (Максимальная лига)"

    ucur = await get_user_currency(user_id)
    if ucur is None:
        try:
            await message.delete()
        except Exception:
            pass
        await message.answer(CURRENCY_PICKER_TEXT, parse_mode="HTML",
                             reply_markup=create_currency_keyboard())
        return
    ucur = ucur if ucur in ("stars", "usdt") else "usdt"

    start_keyboard = create_start_keyboard()

    video_url = "AgACAgIAAxkBAAPOajp-lwJ1_nPN8owy3Wjez9-xvskAAscZaxswpdlJ-jNI9zQ7BHABAAMCAAN5AAM8BA"
    balances = await get_user_balance(user_id)
    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0

    caption = (
        f"<b>{EMOJI['party']} Добро пожаловать в "
        f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n\n"

        f"{EMOJI['money']} Баланс: {fmt_cash(balance, ucur)} • {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} • {funs_balance:.0f} {EMOJI['funs']}\n"
        f"{EMOJI['trophy']} Лига: {current_league_emoji} {current_league_display} [<i>{xp_text}XP</i>]\n\n"

        f"<blockquote>"
        f"Ваш VIP прогресс — {progress_percentage:.2f}{EMOJI['percent']}\n"
        f"{progress_bar} {EMOJI['gift']}\n"
        f"{progress_display}"
        f"</blockquote>\n\n"

        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {fmt_cash(bets, ucur)}\n"
        f"\n"
        f"{EMOJI['news']} <a href='https://t.me/SharkW1nNews'>Новости</a>  | {EMOJI['live']} <a href='https://t.me/SharkW1nLive'>Live-Ставки</a>"
        f"</b>"
    )

    try:
        sent_message = await message.answer_photo(
            photo=video_url,
            caption=caption,
            reply_markup=start_keyboard,
            parse_mode="HTML"
        )
    except Exception:

        sent_message = await message.answer(
            caption,
            reply_markup=start_keyboard,
            parse_mode="HTML"
        )

    await _register_main_msg(user_id, sent_message.message_id)
    await state.update_data(main_msg_id=sent_message.message_id)
    data = await state.get_data()
    level = data.get("keno_level", "low")
    await state.clear()
    await state.update_data(keno_level=level)


@dp.message(Command("help"))
async def help_command(message: Message):
    if not await is_bot_active():
        return
    await _cleanup_user_msgs(message.chat.id, message.from_user.id)
    help_text = (
        f"<b>{EMOJI['molniya']} Быстрые команды</b>\n\n"

        f"<b>{EMOJI['money']} <code>б</code>, <code>b</code>, — баланс\n{EMOJI['stars']}<code> бонус</code>, <code>bonus</code> — бонусы\n{EMOJI['invited']}<code> реф</code>, <code>ref</code> — рефка\n{EMOJI['winrate']}<code> статс</code>, <code>stats</code> — статистика\n{EMOJI['rocket2']}<code> топ</code>, <code>top</code> — топ игроков</b>\n\n"

        f"{EMOJI['bomb']} <b>Мины:</b>\n"
        "<code>мины/mines [сумма] [мины]</code>\n"
        "пример: мины 0.15 3\n\n"

        f"{EMOJI['tower']} <b>Башня:</b>\n"
        "<code>башня/tower [сумма] [мины]</code>\n"
        "пример: башня 0.15 2\n\n"

        f"{EMOJI['slots']} <b>Слоты:</b>\n"
        "<code>слот/Slot [сумма]</code>\n"
        "пример: слот 0.15\n\n"

        f"{EMOJI['cube']} <b>Кубики:</b>\n"
        "<code>куб/dice [сумма] [исход]</code>\n"
        "исходы: Больше, меньше, чет, нечет\n"
        "пример: куб 0.15 меньше\n\n"

        f"{EMOJI['football']} <b>Футбол:</b>\n"
        "<code>фут/футбол [сумма] [исход]</code>\n"
        "исходы: гол, промах, штанга\n"
        "пример: футбол 0.15 гол\n\n"

        f"{EMOJI['basketball']} <b>Баскетбол:</b>\n"
        "<code>баскет/баскетбол [сумма] [исход]</code>\n"
        "исходы: гол, промах, застрянет\n"
        "пример: баскет 0.15 промах\n\n"

        f"{EMOJI['bowling']} <b>Боулинг:</b>\n"
        "<code>боулинг/боул [сумма] [исход]</code>\n"
        "исходы: страйк, промах, 1, 3, 4, 5\n"
        "пример: боулинг 0.15 1-3\n\n"

        f"{EMOJI['darts']} <b>Дартс:</b>\n"
        "<code>дартс/darts [сумма] [исход]</code>\n"
        "исходы: центр, промах, с1, с2, с3, с4\n"
        "пример: дартс 0.15 центр\n\n"

        f"{EMOJI['keno']} <b>Кено:</b>\n"
        "<code>кено/keno [сумма] [числа] [сложность]</code>\n"
        "пример: кено 0.15 10 1\n\n"

        f"{EMOJI['pistolet']} <b>Русская рулетка:</b>\n"
        "<code>рус/рев [сумма] [пуля]</code>\n"
        "пули: 1, 2, 3, 4, 5\n"
        "мример: рус 0.15 3\n\n"

        f"{EMOJI['fishing']} <b>Рыбалка:</b>\n"
        "<code>фиш/fish [сумма]</code>\n"
        "пример: фиш 0.15\n\n"


        f"{EMOJI['twist']} <b>Твист:</b>\n"
        "<code>твист/twist [сумма]</code>\n"
        "пример: твист 0.15\n\n"

        f"{EMOJI['collector']} <b>Коллектор:</b>\n"
        "<code>кол/col [сумма]</code>\n"
        "пример: кол 0.15\n\n"

        f"{EMOJI['info']} <b><i>Команды можно использовать в чате бота и в любых группах, если бот состоит в списке администраторов</i></b>"

    )

    msg = await message.reply(help_text, parse_mode="HTML")


async def add_bonus(user_id: int, bonus_amount: float, wager_multiplier: float):
    """
    Начисляет бонус + увеличивает вейджер (wager + wager_start)
    """

    wager_add = bonus_amount * wager_multiplier

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE users
            SET
                balance = balance + ?,
                wager = wager + ?,
                wager_start = wager_start + ?
            WHERE user_id = ?
        """, (
            bonus_amount,
            wager_add,
            wager_add,
            user_id
        ))

        await db.commit()


async def reduce_wager_value(wager: float, bet_amount: float, coef: float, is_win: bool):

    if not is_win:
        return max(0.0, wager - bet_amount)


    if coef >= 1.35:
        return max(0.0, wager - bet_amount)


    return wager


@dp.message(lambda message: message.text and message.text.lower() in {"б", "b", "balance", "баланс", "балик"})
async def cmd_balance(message: types.Message):
    user_id = message.from_user.id
    if not await is_bot_active():
        return

    await save_user(message.from_user)


    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                """
                SELECT balance, shrx_balance, funs_balance, league, games, bets, xp, first_name, last_name
                FROM users WHERE user_id = ?
                """,
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

    if not row:
        await message.answer("<b>❌ Профиль не найден</b>", parse_mode="HTML")
        return

    balance, shrx, funs, league, games, bets, xp, first_name, last_name = row
    ucur = await user_currency(user_id)


    player_name = first_name if first_name else "Аноним"


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(xp)

    current_league_name = get_league_display_name(current_league_key)
    current_league_emoji = get_league_emoji(current_league_key)

    xp_text = f"{fmt_xp(xp)} XP"


    text = (
        f"<b>"
        f"{EMOJI['profile']} Игрок: {player_name}\n"
        f"⤷ Лига: {current_league_emoji} {current_league_name} [{xp_text}]\n\n"
        f"{EMOJI['money']} Баланс: <code>{fmt_cash(balance, ucur)}</code> • <code>{shrx:.2f}</code> {EMOJI.get('SHARX','💎')} • <code>{funs:.0f}</code> {EMOJI['funs']}\n\n"
        f"{EMOJI['game']} Сыграно игр: <code>{games}</code>\n"
        f"{EMOJI['turnover']} Оборот: <code>{fmt_cash(bets, ucur)}</code>"
        f"</b>"
    )


    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Пополнить",
                    url="https://t.me/SharkWinRobot?start=deposit", icon_custom_emoji_id="5258336354642697821"
                ),
                InlineKeyboardButton(
                    text="Вывести",
                    url="https://t.me/SharkWinRobot?start=withdrawal", icon_custom_emoji_id="5258043150110301407"
                )
            ]
        ]
    )

    await message.answer(
        text,
        reply_markup=keyboard,
        parse_mode="HTML",
        reply_to_message_id=message.message_id
    )





# ===== Reply Keyboard =====
async def _cleanup_game_msg(user_id, chat_id, state=None):
    """Удаляет все старые сообщения: user_message_ids, game_message_id, main_msg_id (DB)."""
    old_id = user_message_ids.get(user_id)
    if old_id:
        try:
            await bot.delete_message(chat_id, old_id)
        except Exception:
            pass
        user_message_ids.pop(user_id, None)
    if state is not None:
        data = await state.get_data()
        gm_id = data.get("game_message_id")
        gc_id = data.get("game_chat_id") or chat_id
        if gm_id:
            try:
                await bot.delete_message(gc_id, gm_id)
            except Exception:
                pass
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT main_msg_id FROM user_message_ids WHERE user_id=?", (user_id,)
            ) as cur:
                row = await cur.fetchone()
            if row and row[0]:
                try:
                    await bot.delete_message(chat_id, row[0])
                except Exception:
                    pass
                await db.execute("UPDATE user_message_ids SET main_msg_id=NULL WHERE user_id=?", (user_id,))
                await db.commit()
    except Exception:
        pass


async def _game_entry_msg(callback_query, user_id, chat_id, state, text, keyboard):
    """Единый вход в игру: удаляет все старые сообщения и отправляет меню ставки,
    которое сохраняется как основное (main_msg_id)."""
    await _cleanup_game_msg(user_id, chat_id, state)
    msg = await callback_query.message.answer(text, reply_markup=keyboard, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)
    return msg





async def _save_user_msgs(user_id, main_msg_id=None, emoji_msg_id=None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO user_message_ids(user_id, main_msg_id, emoji_msg_id) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET "
            "main_msg_id=COALESCE(excluded.main_msg_id, user_message_ids.main_msg_id), "
            "emoji_msg_id=COALESCE(excluded.emoji_msg_id, user_message_ids.emoji_msg_id)",
            (user_id, main_msg_id, emoji_msg_id)
        )
        await db.commit()


def _amt_row(use_shrx, use_funs, ucur="usdt"):
    if use_funs:
        buttons = [100, 250, 500, 1000, 2500, 5000]
        cur = ""
    elif use_shrx:
        buttons = [10, 25, 50, 100, 250, 500]
        cur = ""
    else:
        buttons = [0.1, 0.25, 0.5, 1, 2.5, 5]
        cur = EMOJI["stars"] if ucur == "stars" else "$"
    if not use_shrx and not use_funs and ucur == "stars":
        labels = [fmt_amount(b / USD_PER_STAR, False) for b in buttons]
    else:
        labels = [str(b) for b in buttons]
    return [
        InlineKeyboardButton(text=f"{labels[i]}{cur}", callback_data=f"set_amount_to_game:{b}")
        for i, b in enumerate(buttons)
    ]


def _amt_ctx(use_shrx, use_funs, balances, ucur="usdt"):
    if use_funs:
        bal = balances.get("funs_balance", 0) or 0
        return fmt_amount(bal, True), EMOJI["funs"], fmt_amount(100, True), fmt_amount(50000, True)
    if use_shrx:
        bal = balances.get("shrx_balance", 0) or 0
        return fmt_amount(bal, True), EMOJI["SHARX"], fmt_amount(10, True), fmt_amount(50000, True)
    bal = balances.get("balance", 0) or 0
    if ucur == "stars":
        return fmt_amount(bal / USD_PER_STAR, False), EMOJI["dollar"], "0.1" + EMOJI["usdt"], "200" + EMOJI["usdt"]
    return f"{bal:.2f}", EMOJI["dollar"], "0.1" + EMOJI["usdt"], "200" + EMOJI["usdt"]


def _cur_emoji_sfx(use_shrx, use_funs):
    if use_funs:
        return EMOJI["funs"], ""
    if use_shrx:
        return EMOJI["SHARX"], ""
    return EMOJI["dollar"], EMOJI["usdt"]


def _cur_emoji_sfx_ucur(use_shrx, use_funs, ucur="usdt"):
    if not use_shrx and not use_funs and ucur == "stars":
        return EMOJI["stars"], EMOJI["stars"]
    return _cur_emoji_sfx(use_shrx, use_funs)


def _amt_disp(v, state_data):
    """Сумма USD -> отображение с учётом валюты юзера (real-usd путь)."""
    if (not state_data.get("use_shrx")) and (not state_data.get("use_funs")) and state_data.get("ucur") == "stars":
        return fmt_amount(v / USD_PER_STAR, False)
    return _fa(v)


def _cur_limits(use_shrx, use_funs):
    if use_funs:
        return 100, 50000
    if use_shrx:
        return 10, 50000
    return 0.1, 200


def parse_text_prefix(word):
    if word.startswith("ш"):
        return word[1:], True, False
    if word.startswith("ф"):
        return word[1:], False, True
    return word, False, False


def _fa(v):
    """Сумма без лишних нулей: 25 вместо 25.00, 25.5 для дробных."""
    v = float(v or 0)
    return str(int(v)) if v.is_integer() else f"{v:.2f}"


USD_PER_STAR = float(os.getenv("USD_PER_STAR", "0.015"))
CUR_ICON = {"stars": "5463289097336405244", "usdt": "5406841020769936275"}


def _cur3(amount, balance_value, use_shrx, use_funs, ucur):
    """(currency, amount_text, balance_text) для экранов выбора исхода."""
    if not use_shrx and not use_funs and ucur == "stars":
        return (EMOJI["stars"], fmt_amount(amount / USD_PER_STAR, False),
                fmt_amount(balance_value / USD_PER_STAR, False))
    cur = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["usdt"])
    return cur, fmt_amount(amount, use_shrx or use_funs), fmt_amount(balance_value, use_shrx or use_funs)


def _amt3(v, use_shrx, use_funs, ucur):
    if not use_shrx and not use_funs and ucur == "stars":
        return fmt_amount(v / USD_PER_STAR, False)
    return fmt_amount(v, use_shrx or use_funs)


def fmt_cash(v, cur: str) -> str:
    """Сумма в USD -> строка в валюте отображения юзера."""
    v = float(v or 0)
    if cur == "stars":
        s = v / USD_PER_STAR
        return f"{s:,.2f}".rstrip("0").rstrip(".").replace(",", " ") + EMOJI["stars"]
    return f"{v:,.2f}".replace(",", " ") + EMOJI["usdt"]


async def get_user_currency(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT currency FROM users WHERE user_id=?", (user_id,)) as cur:
            row = await cur.fetchone()
    return row[0] if row else None


async def user_currency(user_id: int) -> str:
    cur = await get_user_currency(user_id)
    return cur if cur in ("stars", "usdt") else "usdt"


async def currency_gate(callback_query, need: str) -> bool:
    cur = await user_currency(callback_query.from_user.id)
    if cur == need:
        return True
    want = "USDT" if need == "usdt" else "Звёзды"
    await callback_query.answer(f"Смените валюту на {want} в настройках", show_alert=True)
    return False


def create_currency_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Звёзды", callback_data="set_currency_stars",
                             icon_custom_emoji_id=CUR_ICON["stars"]),
        InlineKeyboardButton(text="USDT", callback_data="set_currency_usdt",
                             icon_custom_emoji_id=CUR_ICON["usdt"]),
    ]])


CURRENCY_PICKER_TEXT = (
    '<tg-emoji emoji-id="4981394750272701660">⭐️</tg-emoji> <b>Выберите желаемую валюту</b>\n\n'
    '<tg-emoji emoji-id="5258503720928288433">🛈</tg-emoji> <code>Позже можно сменить в настройках</code>'
)


@dp.callback_query(F.data.in_({"set_currency_stars", "set_currency_usdt"}))
async def set_currency_callback(callback_query: CallbackQuery, state: FSMContext):
    new_cur = "stars" if callback_query.data == "set_currency_stars" else "usdt"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET currency=? WHERE user_id=?",
                         (new_cur, callback_query.from_user.id))
        await db.commit()
    await callback_query.answer(f"Валюта: {'Звёзды' if new_cur == 'stars' else 'USDT'}")
    try:
        await callback_query.message.delete()
    except Exception:
        pass
    await back(callback_query, state)


async def _register_main_msg(user_id, msg_id):
    """Регистрирует сообщение как основное: in-memory + БД (для /start и кнопок)."""
    user_message_ids[user_id] = msg_id
    try:
        await _save_user_msgs(user_id, main_msg_id=msg_id)
    except Exception:
        pass


async def _cleanup_user_msgs(chat_id, user_id, delete_emoji=False):
    mids = []
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT main_msg_id, emoji_msg_id FROM user_message_ids WHERE user_id=?",
            (user_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return
        if row[0]:
            mids.append(row[0])
        if delete_emoji and row[1]:
            mids.append(row[1])
            await db.execute("DELETE FROM user_message_ids WHERE user_id=?", (user_id,))
        else:
            await db.execute("UPDATE user_message_ids SET main_msg_id=NULL WHERE user_id=?", (user_id,))
        await db.commit()
    for mid in mids:
        try:
            await bot.delete_message(chat_id, mid)
        except Exception:
            pass
    user_message_ids.pop(user_id, None)


async def _cleanup_msgs(message, state, uid):
    data = await state.get_data()
    for key in ("main_msg_id", "reply_kb_msg_id", "emoji_msg_id"):
        mid = data.get(key)
        if mid:
            try:
                await message.bot.delete_message(uid, mid)
            except Exception:
                pass
    chat_id = getattr(message, "chat", None)
    chat_id = chat_id.id if chat_id else uid
    await _cleanup_user_msgs(chat_id, uid)

async def _check_active_game(uid):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT value FROM fsm_storage WHERE user_id=? AND part='data'", (uid,)) as cur:
            row = await cur.fetchone()
    if not row: return False, None
    try:
        d = json.loads(row[0])
    except Exception:
        return False, None
    if d.get("game_active"): return True, d.get("game_type")
    collector = d.get("collector")
    if collector and isinstance(collector, dict) and collector.get("active"): return True, "collector"
    return False, None

@dp.message(F.text.in_({"\U0001f4b0 \u041a\u043e\u0448\u0435\u043b\u0435\u043a", "\u041a\u043e\u0448\u0435\u043b\u0435\u043a"}))
async def reply_wallet(message: Message, state: FSMContext):
    uid = message.from_user.id
    chat_id = message.chat.id
    if not await is_bot_active(): return
    await save_user(message.from_user)
    await _cleanup_msgs(message, state, uid)
    active, gt = await _check_active_game(uid)
    if active:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game", icon_custom_emoji_id="5260342697075416641")]])
        gl = "Мины" if gt=="mines" else ("Башня" if gt=="tower" else "Коллектор")
        try: await message.delete()
        except: pass
        await message.answer(f"<b>Игра уже запущена\n\nРежим: {gl}\n\nЗавершите её или отмените</b>", parse_mode="HTML", reply_markup=kb)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT balance, shrx_balance, funs_balance FROM users WHERE user_id=?", (uid,)) as cur:
            row = await cur.fetchone()
    if not row: return
    bal,shrx,funs = row[0] or 0, row[1] or 0, row[2] or 0
    try: await message.delete()
    except: pass
    msg = await message.answer(
        f"<b>{fmt_cash(bal, await user_currency(uid))} • <code>{shrx:.2f}</code> {EMOJI['SHARX']} • <code>{funs:.0f}</code> {EMOJI['funs']}</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Пополнить", callback_data="deposit", icon_custom_emoji_id="5258336354642697821"),
             InlineKeyboardButton(text="Вывести", callback_data="withdrawal", icon_custom_emoji_id="5258043150110301407")],
            [InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")]
        ])
    )
    await state.update_data(main_msg_id=msg.message_id)
    await _register_main_msg(uid, msg.message_id)


@dp.message(F.text.in_({"\U0001f3ae \u0418\u0433\u0440\u0430\u0442\u044c", "\u0418\u0433\u0440\u0430\u0442\u044c"}))
async def reply_play(message: Message, state: FSMContext):
    uid = message.from_user.id
    chat_id = message.chat.id
    if not await is_bot_active(): return
    await save_user(message.from_user)
    await _cleanup_msgs(message, state, uid)
    active, gt = await _check_active_game(uid)
    if active:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game", icon_custom_emoji_id="5260342697075416641")]])
        gl = "Мины" if gt=="mines" else ("Башня" if gt=="tower" else "Коллектор")
        try: await message.delete()
        except: pass
        await message.answer(f"<b>Игра уже запущена\n\nРежим: {gl}\n\nЗавершите её или отмените</b>", parse_mode="HTML", reply_markup=kb)
        return
    balances = await get_user_balance(uid)
    bal = balances.get("balance", 0) or 0
    shrx = balances.get("shrx_balance", 0) or 0
    funs = balances.get("funs_balance", 0) or 0
    caption = (
        f"<b>{EMOJI.get('money', '')} Баланс: {fmt_cash(bal, await user_currency(uid))} \u2022 "
        f"<code>{shrx:.2f}</code> {EMOJI['SHARX']} \u2022 "
        f"<code>{funs:.0f}</code> {EMOJI['funs']}</b>"
    )
    photo_file_id = "AgACAgIAAxkBAAPOajp-lwJ1_nPN8owy3Wjez9-xvskAAscZaxswpdlJ-jNI9zQ7BHABAAMCAAN5AAM8BA"
    try: await message.delete()
    except: pass
    try:
        msg = await message.answer_photo(photo=photo_file_id, caption=caption, parse_mode="HTML", reply_markup=MAIN_KEYBOARD)
    except Exception:
        msg = await message.answer(text=caption, parse_mode="HTML", reply_markup=MAIN_KEYBOARD)
    await state.update_data(main_msg_id=msg.message_id)
    await _register_main_msg(uid, msg.message_id)


@dp.message(F.text.in_({"\U0001f3e0 \u041c\u0435\u043d\u0435\u044e", "\u041c\u0435\u043d\u0435\u044e"}))
async def reply_menu(message: Message, state: FSMContext):
    uid = message.from_user.id
    chat_id = message.chat.id
    if not await is_bot_active(): return
    await save_user(message.from_user)
    await _cleanup_msgs(message, state, uid)
    active, gt = await _check_active_game(uid)
    if active:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game", icon_custom_emoji_id="5260342697075416641")]])
        gl = "Мины" if gt=="mines" else ("Башня" if gt=="tower" else "Коллектор")
        try: await message.delete()
        except: pass
        await message.answer(f"<b>Игра уже запущена\n\nРежим: {gl}\n\nЗавершите её или отмените</b>", parse_mode="HTML", reply_markup=kb)
        return

    ucur = await get_user_currency(uid)
    if ucur is None:
        await message.answer(CURRENCY_PICKER_TEXT, parse_mode="HTML",
                             reply_markup=create_currency_keyboard())
        return
    ucur = ucur if ucur in ("stars", "usdt") else "usdt"

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                "SELECT balance, shrx_balance, funs_balance, league, games, bets, xp, first_name, last_name FROM users WHERE user_id = ?",
                (uid,)
        ) as cursor:
            row = await cursor.fetchone()

    balance, shrx, funs, league, games, bets, xp, first_name, last_name = row if row else (0, 0, 0, 1, 0, 0, 0, None, None)
    player_name = first_name if first_name else "Аноним"

    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(xp)
    current_league_name = get_league_display_name(current_league_key)
    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

    if next_league_key:
        xp_text = f"{fmt_xp(xp)}/{fmt_xp(next_league_xp)} "
        progress_display = f"{current_league_emoji} {current_league_name} {EMOJI['right']} {next_league_emoji} {get_league_display_name(next_league_key)}"
    else:
        xp_text = f"{fmt_xp(xp)}/♾️ "
        progress_display = f"{current_league_name} (Максимальная лига)"

    progress_percentage = calculate_progress_percentage(xp, current_league_xp, next_league_xp)
    progress_bar = create_progress_bar(current_xp=xp, current_league_xp=current_league_xp, next_league_xp=next_league_xp)

    caption = (
        f"<b>{EMOJI['party']} Добро пожаловать в "
        f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n\n"

        f"{EMOJI['money']} Баланс: {fmt_cash(balance, ucur)} • {fmt_amount(shrx, True)} {EMOJI['SHARX']} • {funs:.0f} {EMOJI['funs']}\n"
        f"{EMOJI['trophy']} Лига: {current_league_emoji} {current_league_name} [<i>{xp_text}XP</i>]\n\n"

        f"<blockquote>"
        f"Ваш VIP прогресс — {progress_percentage:.2f}{EMOJI['percent']}\n"
        f"{progress_bar} {EMOJI['gift']}\n"
        f"{progress_display}"
        f"</blockquote>\n\n"

        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {fmt_cash(bets, ucur)}\n"
        f"\n"
        f"{EMOJI['news']} <a href='https://t.me/SharkW1nNews'>Новости</a>  | {EMOJI['live']} <a href='https://t.me/SharkW1nLive'>Live-Ставки</a>"
        f"</b>"
    )

    photo_file_id = "AgACAgIAAxkBAAPOajp-lwJ1_nPN8owy3Wjez9-xvskAAscZaxswpdlJ-jNI9zQ7BHABAAMCAAN5AAM8BA"
    try: await message.delete()
    except: pass
    try:
        msg = await message.answer_photo(photo=photo_file_id, caption=caption, parse_mode="HTML", reply_markup=create_start_keyboard())
    except Exception:
        msg = await message.answer(text=caption, parse_mode="HTML", reply_markup=create_start_keyboard())
    await state.update_data(main_msg_id=msg.message_id)
    await _register_main_msg(uid, msg.message_id)


COEFFICIENTS = {
    "low": [
        ["x0.675", "x1.435"],
        ["x0", "x1.925", "x3.26"],
        ["x0", "x1.071", "x1.266", "x21.3"],
        ["x0", "x0", "x2.15", "x7.33", "x83"],
        ["x0", "x0", "x1.462", "x3.9", "x12.18", "x282"],
        ["x0", "x0", "x1.066", "x1.94", "x5.62", "x92", "x659"],
        ["x0", "x0", "x1.065", "x1.501", "x3.292", "x14.52", "x203", "x658"],
        ["x0", "x0", "x1.063", "x1.401", "x1.932", "x5", "x36.23", "x91", "x800"],
        ["x0", "x0", "x1.057", "x1.25", "x1.538", "x2.4", "x6.7", "x48", "x225", "x900"],
        ["x0", "x0", "x1.052", "x1.148", "x1.243", "x1.526", "x3.348", "x11.47", "x47.8", "x224", "x1000"]
    ],
    "medium": [
        ["x0.39", "x2.29"],
        ["x0", "x1.685", "x5.06"],
        ["x0", "x0", "x2.666", "x47.4"],
        ["x0", "x0", "x1.676", "x9.86", "x84"],
        ["x0", "x0", "x1.358", "x3.88", "x13.1", "x339"],
        ["x0", "x0", "x0", "x2.915", "x8.744", "x165", "x670"],
        ["x0", "x0", "x0", "x1.98", "x6.435", "x29.7", "x346", "x742"],
        ["x0", "x0", "x0", "x1.946", "x3.892", "x9.7", "x58.3", "x359", "x850"],
        ["x0", "x0", "x0", "x1.932", "x2.415", "x4.347", "x14", "x86", "x434", "x900"],
        ["x0", "x0", "x0", "x1.506", "x1.944", "x2.9", "x5.83", "x23", "x92", "x466", "x1000"]
    ],
    "high": [
        ["x0", "x3.36"],
        ["x0", "x0", "x16.3"],
        ["x0", "x0", "x0", "x77.4"],
        ["x0", "x0", "x0", "x9.53", "x245.7"],
        ["x0", "x0", "x0", "x4.26", "x45.61", "x431"],
        ["x0", "x0", "x0", "x0", "x10.42", "x332.5", "x675"],
        ["x0", "x0", "x0", "x0", "x6.65", "x85.35", "x382", "x764"],
        ["x0", "x0", "x0", "x0", "x4.75", "x19.8", "x247", "x574", "x850"],
        ["x0", "x0", "x0", "x0", "x3.94", "x9.85", "x53.2", "x472", "x758", "x950"],
        ["x0", "x0", "x0", "x0", "x3.415", "x6.32", "x12.2", "x58.55", "x468", "x751", "x1000"]
    ]
}


def get_keno_coeffs(level: str, numbers_count: int):
    """
    level: "low", "medium", "high"
    numbers_count: сколько чисел выбрал игрок (1..10)
    """
    if numbers_count < 1:  
        return []


    full_list = COEFFICIENTS[level][numbers_count - 1]  
    return full_list



async def update_user_league(user_id: int, bets: float):
    """Обновляет лигу пользователя на основе суммы ставок"""
    xp = calculate_xp_from_bets(bets)  
    current_league = get_current_league(xp)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            'UPDATE users SET league = ? WHERE user_id = ?',
            (current_league, user_id)
        )
        await db.commit()



async def update_user_bets(user_id: int, bet_amount: float):
    """Обновляет сумму ставок пользователя и пересчитывает лигу"""
    async with aiosqlite.connect(DB_PATH) as db:

        async with db.execute(
                'SELECT bets FROM users WHERE user_id = ?',
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

        if row:
            current_bets = row[0]
            new_bets = current_bets + bet_amount


            await db.execute(
                'UPDATE users SET bets = ? WHERE user_id = ?',
                (new_bets, user_id)
            )


            await update_user_league(user_id, new_bets)

            await db.commit()


@dp.callback_query(lambda call: call.data == "cancel_game")
async def handle_cancel_game(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback_query.from_user.id
    chat_type = callback_query.message.chat.type
    data = await state.get_data()

    raw_amount = (
            data.get("tower_bet_amount")
            or data.get("bet_amount")
            or data.get("mine_bet_amount")
            or data.get("jaba_bet_amount")
            or 0
    )

    try:
        amount = float(str(raw_amount).replace(",", "."))
    except (TypeError, ValueError):
        amount = 0.0

    game_active = bool(data.get("game_active", False))


    if not game_active:
        group_keyboard = InlineKeyboardMarkup(inline_keyboard=[])

        private_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Закрыть", callback_data="back",
                                      icon_custom_emoji_id="5258236805890710909")]
            ]
        )

        keyboard_to_use = private_keyboard if chat_type == "private" else group_keyboard

        await callback_query.message.edit_text(
            "<b>Игра завершена</b>",
            reply_markup=keyboard_to_use,
            parse_mode="HTML"
        )
        await callback_query.answer()
        return


    if amount <= 0:
        await callback_query.answer("Сумма ставки не обнаружена.", show_alert=True)
        return


    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT balance, shrx_balance, funs_balance FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            balance = float(row[0]) if row and row[0] is not None else 0.0
            shrx = float(row[1]) if row and row[1] is not None else 0.0
            funs = float(row[2]) if row and row[2] is not None else 0.0

    use_funs_c = data.get("use_funs", False)
    use_shrx_c = data.get("use_shrx", False)
    if use_funs_c:
        await set_user_balance(user_id, balance, shrx, funs + amount)
    elif use_shrx_c:
        await set_user_balance(user_id, balance, shrx + amount, funs)
    else:
        new_balance = balance + amount
        await set_user_balance(user_id, new_balance, shrx, funs)

    game_id_c = data.get("game_id")
    if game_id_c:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE game_cashouts SET processed=1 WHERE game_id=? AND processed=0", (game_id_c,))
            await db.commit()




    game_message_id = data.get("game_message_id")
    game_chat_id = data.get("game_chat_id")
    if game_message_id and game_chat_id:
        try:
            await callback_query.bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)
        except Exception:
            pass


    try:
        await callback_query.message.delete()
    except Exception:
        pass



    final_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Главное меню", callback_data="back",
                                  icon_custom_emoji_id="5257963315258204021")]
        ]
    ) if chat_type == "private" else InlineKeyboardMarkup(inline_keyboard=[])

    await callback_query.bot.send_message(
        chat_id=callback_query.message.chat.id,
        text=f"<b>{EMOJI['galka']} Сумма ставки {_amt_disp(amount, data)}{_cur_emoji_sfx_ucur(use_shrx_c, use_funs_c, data.get("ucur", "usdt"))[1]} возвращена на баланс!</b>",
        reply_markup=final_keyboard,
        parse_mode='HTML'
    )

    await callback_query.answer()
    await state.clear()



@dp.callback_query(F.data == 'back')
async def back(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    await save_user(callback_query.from_user)
    ucur = await user_currency(user_id)

    await state.clear()
    user_selections.pop(user_id, None)

    bals = await get_user_balance(user_id)
    shrx_balance = bals.get("shrx_balance", 0) or 0
    funs_balance = bals.get("funs_balance", 0) or 0

    row = await get_user_full(user_id)

    if row:
        (
            balance, bonusbalance, league, wins, games, bets,
            reg_date, winrate, xp, first_name, last_name
        ) = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0




    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""


    progress_percentage = calculate_progress_percentage(current_xp, current_league_xp, next_league_xp)
    progress_bar = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    if next_league_key:

        xp_text = f"{fmt_xp(current_xp)}\u200B/\u200B{fmt_xp(next_league_xp)}\u200B "
        progress_display = f"{current_league_emoji} {current_league_display} {EMOJI['right']} {next_league_emoji} {next_league_display}"
    else:
        xp_text = f"{fmt_xp(current_xp)}\u200B/\u200B♾️\u200B "
        progress_display = f"{current_league_display} (Максимальная лига)"

    start_keyboard = create_start_keyboard()


    photo_file_id = "AgACAgIAAxkBAAPOajp-lwJ1_nPN8owy3Wjez9-xvskAAscZaxswpdlJ-jNI9zQ7BHABAAMCAAN5AAM8BA"
    balances = await get_user_balance(user_id)

    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0  

    new_caption = (
        f"<b>{EMOJI['party']} Добро пожаловать в "
        f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n\n"
        f"{EMOJI['money']} Баланс: {fmt_cash(balance, ucur)} • {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} • {funs_balance:.0f} {EMOJI['funs']}\n"
        f"{EMOJI['trophy']} Лига: {current_league_emoji} {current_league_display} [<i>{xp_text}XP</i>]\n\n"
        f"<blockquote>"
        f"Ваш VIP прогресс — {progress_percentage:.2f}{EMOJI['percent']}\n"
        f"{progress_bar} {EMOJI['gift']}\n"
        f"{progress_display}"
        f"</blockquote>\n\n"
        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {fmt_cash(bets, ucur)}\n\n"
        f"{EMOJI['news']} <a href='https://t.me/SharkW1nNews'>Новости</a>  | {EMOJI['live']} <a href='https://t.me/SharkW1nLive'>Live-Ставки</a>"
        f"</b>"
    )

    try:
        await callback_query.message.edit_media(
            media=InputMediaPhoto(media=photo_file_id, caption=new_caption, parse_mode="HTML"),
            reply_markup=start_keyboard
        )
        reset_button_states(user_id)
        return
    except Exception:
        try:
            await callback_query.message.delete()
        except Exception:
            pass
        msg = await callback_query.message.answer_photo(
            photo=photo_file_id,
            caption=new_caption,
            parse_mode="HTML",
            reply_markup=start_keyboard
        )

    reset_button_states(user_id)
    await _register_main_msg(user_id, msg.message_id)


@dp.callback_query(F.data == 'backk')
async def backk(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    state_data = await state.get_data()
    user_id = callback_query.from_user.id
    invoice_message_id = state_data.get("invoice_message_id")
    user_input_message_id = state_data.get("user_input_message_id")
    original_message_id = state_data.get("original_message_id")

    chat_id = callback_query.message.chat.id


    try:
        await bot.delete_message(chat_id, callback_query.message.message_id)
    except Exception as e:
        print(f"callback delete error: {e}")


    if user_input_message_id:
        try:
            await bot.delete_message(chat_id, user_input_message_id)
        except Exception as e:
            print(f"user msg delete error: {e}")


    if invoice_message_id:
        try:
            await bot.delete_message(chat_id, invoice_message_id)
        except Exception as e:
            print(f"invoice delete error: {e}")


    if original_message_id:
        try:
            await bot.delete_message(chat_id, original_message_id)
        except Exception as e:
            print(f"original msg delete error: {e}")

    insufficient_message_id = state_data.get("insufficient_message_id")


    if insufficient_message_id:
        try:
            await bot.delete_message(chat_id, insufficient_message_id)
        except Exception as e:
            print(f"insufficient msg delete error: {e}")

    withdrawal_message_id = state_data.get("withdrawal_message_id")

    if (
            withdrawal_message_id
            and withdrawal_message_id != callback_query.message.message_id
    ):
        try:
            await bot.delete_message(chat_id, withdrawal_message_id)
        except Exception as e:
            print(f"withdrawal delete error: {e}")


    await state.clear()

    await save_user(callback_query.from_user)


    row = await get_user_full(user_id)

    if row:
        (
            balance, bonusbalance, league, wins, games, bets,
            reg_date, winrate, xp, first_name, last_name
        ) = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0




    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""


    progress_percentage = calculate_progress_percentage(current_xp, current_league_xp, next_league_xp)
    progress_bar = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    if next_league_key:
        xp_text = f"{fmt_xp(current_xp)}/{fmt_xp(next_league_xp)} "
        progress_display = f"{current_league_emoji} {current_league_display} {EMOJI['right']} {next_league_emoji} {next_league_display}"
    else:
        xp_text = f"{fmt_xp(current_xp)}/♾️ "
        progress_display = f"{current_league_display} (Максимальная лига)"

    start_keyboard = create_start_keyboard()


    photo_file_id = "AgACAgIAAxkBAAPOajp-lwJ1_nPN8owy3Wjez9-xvskAAscZaxswpdlJ-jNI9zQ7BHABAAMCAAN5AAM8BA"
    balances = await get_user_balance(user_id)
    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0
    ucur = await user_currency(user_id)


    try:
        msg = await callback_query.message.answer_photo(
            photo=photo_file_id,
            caption=(
                f"<b>{EMOJI['party']} Добро пожаловать в "
                f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n\n"
                f"{EMOJI['money']} Баланс: {fmt_cash(balance, ucur)} • {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} • {funs_balance:.0f} {EMOJI['funs']}\n"
                f"{EMOJI['trophy']} Лига: {current_league_emoji} {current_league_display} [<i>{xp_text}XP</i>]\n\n"
                f"<blockquote>"
                f"Ваш VIP прогресс — {progress_percentage:.2f}{EMOJI['percent']}\n"
                f"{progress_bar} {EMOJI['gift']}\n"
                f"{progress_display}"
                f"</blockquote>\n\n"
                f"{EMOJI['game']} Сыграно игр: {games}\n"
                f"{EMOJI['turnover']} Оборот: {fmt_cash(bets, ucur)}\n\n"
                f"{EMOJI['news']} <a href='https://t.me/SharkW1nNews'>Новости</a>  | {EMOJI['live']} <a href='https://t.me/SharkW1nLive'>Live-Ставки</a>"
                f"</b>"
            ),
            parse_mode="HTML",
            reply_markup=start_keyboard
        )
    except Exception as e:

        print(f"Ошибка при отправке фото: {e}")
        msg = await callback_query.message.answer(
            text=(
                f"<b>{EMOJI['party']} Добро пожаловать в "
                f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n\n"
                f"{EMOJI['money']} Баланс: {fmt_cash(balance, ucur)} • {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} • {funs_balance:.0f} {EMOJI['funs']}\n"
                f"{EMOJI['trophy']} Лига: {current_league_emoji} {current_league_display} [<i>{xp_text}XP</i>]\n\n"
                f"<blockquote>"
                f"Ваш VIP прогресс — {progress_percentage:.2f}{EMOJI['percent']}\n"
                f"{progress_bar} {EMOJI['gift']}\n"
                f"{progress_display}"
                f"</blockquote>\n\n"
                f"{EMOJI['game']} Сыграно игр: {games}\n"
                f"{EMOJI['turnover']} Оборот: {fmt_cash(bets, ucur)}\n\n"
                f"{EMOJI['news']} <a href='https://t.me/SharkW1nNews'>Новости</a>  | {EMOJI['live']} <a href='https://t.me/SharkW1nLive'>Live-Ставки</a>"
                f"</b>"
            ),
            parse_mode="HTML",
            reply_markup=start_keyboard
        )


    reset_button_states(user_id)

    await _register_main_msg(user_id, msg.message_id)

    await callback_query.answer()



EXCHANGE_RATE = USD_PER_STAR



class PaymentStates(StatesGroup):
    waiting_for_amount = State()
    stars_for_amount = State()



class WithdrawStates(StatesGroup):
    waiting_for_amount = State()
    stars_for_amount = State()
    waiting_for_admin_link = State()
    waiting_for_ref_link = State()



withdraw_requests = {}  



@dp.callback_query(lambda c: c.data == 'stars')
async def request_payment_amount(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if not await currency_gate(callback_query, "stars"):
        return
    user_id = callback_query.from_user.id


    balance = await get_user_balance(user_id)


    sent_message = await callback_query.message.edit_text(
        f"<b>{EMOJI['deposit']} Пополнение баланса — {EMOJI['starsgold']} Stars\n\n"
        f"<blockquote><b>{EMOJI['winrate']} Курс: 1 {EMOJI['stars']} = {EXCHANGE_RATE} {EMOJI['usdt']}</b></blockquote>\n\n"
        f"{EMOJI['info']} Введите сумму пополнения в {EMOJI['stars']}:</b>",
        parse_mode="HTML",
        reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Отмена", callback_data="backk",
                                            icon_custom_emoji_id="5260342697075416641")]
            ]
        )
    )


    user_message_idss[user_id] = sent_message.message_id
    await state.set_state(PaymentStates.stars_for_amount)
    await state.update_data(message_id=callback_query.message.message_id)

    await state.update_data(
        original_message_id=callback_query.message.message_id,
        user_id=user_id
    )


async def update_user_balance(chat_id: int, amount: float):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE users SET balance = ROUND(balance + ?, 2) WHERE user_id = ?', (q2(amount), chat_id))
        await db.commit()



BUTTONS_DATA = {}


def reset_button_states(user_id):
    global BUTTONS_DATA
    for key in BUTTONS_DATA:
        BUTTONS_DATA[key]['state'] = False


from datetime import datetime, timedelta
import logging  

logging.basicConfig(level=logging.INFO)

from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR
import asyncio
import aiosqlite


async def check_invoices():
    while True:
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                        'SELECT chat_id, invoice_id, amount, message_id, service FROM invoices WHERE status = "pending" AND service IN ("CryptoBot", "xRocket")'
                ) as cursor:
                    pending_invoices = await cursor.fetchall()

            for chat_id, invoice_id, amount, message_id, service in pending_invoices:
                try:

                    amount_decimal = Decimal(str(amount))

                    if service == "xRocket":
                        async with aiohttp.ClientSession() as s:
                            async with s.get(
                                "https://pay.api.xrocket.exchange/api/v1/invoice",
                                params={"invoiceId": invoice_id},
                                headers={"Authorization": f"Bearer {XROCKET_TOKEN}"},
                            ) as resp:
                                data = await resp.json()
                        if resp.status != 200:
                            print(f"xRocket invoice {invoice_id} check failed: {resp.status} {data}")
                            continue
                        status = str(data.get("status", "")).lower()
                    else:
                        invoices_list = await crypto.get_invoices(invoice_ids=str(invoice_id))
                        invoice = next((inv for inv in invoices_list if str(inv.invoice_id) == str(invoice_id)), None)

                        if not invoice:
                            print(f"Invoice {invoice_id} not found")
                            continue

                        status = invoice.status

                    if status == "paid":

                        final_amount = amount_decimal * (Decimal('1') - Decimal(str(COMMISSION)))

                        final_amount = final_amount.quantize(Decimal('0.01'), rounding=ROUND_FLOOR)


                        await update_user_balance(chat_id, float(final_amount))


                        balances = await get_user_balance(chat_id)
                        current_balance = Decimal(str(balances['balance']))


                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                "UPDATE users SET deposits = deposits + ? WHERE user_id = ?",
                                (float(amount_decimal), chat_id)
                            )

                            wager_amount = float(amount_decimal) * 3
                            await db.execute(
                                "UPDATE users SET wager = ?, wager_start = ? WHERE user_id = ?",
                                (q2(wager_amount), q2(wager_amount), chat_id)
                            )


                            await db.execute(
                                "INSERT INTO deposits_log (user_id, amount) VALUES (?, ?)",
                                (chat_id, float(amount_decimal))
                            )

                            await db.commit()


                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                'UPDATE invoices SET status = ? WHERE invoice_id = ?',
                                (status, invoice_id)
                            )
                            await db.commit()

                        success_text = (
                            f"<b>{EMOJI['eye']} ID платежа: {invoice_id}\n\n"
                            f"{EMOJI['money']} Пополнение на {fmt_cash(amount_decimal, 'usdt')}{EMOJI['strelka']}\n"
                            f"<blockquote><b>{EMOJI['galka']}<i>Счёт успешно оплачен!</i></b></blockquote></b>"
                        )


                        u = await get_user_profile(user_id)

                        profit = round(u["amount_wins"] - u["amount_loses"], 2)

                        user_info = " ".join(
                            part for part in [u["first_name"] or "", u["last_name"] or ""]
                            if part
                        )

                        if u["username"]:
                            user_info += f" (@{u['username']})"


                        row = await get_user_full(chat_id)

                        if row:
                            (
                                balance, bonusbalance, league, wins, games, bets,
                                reg_date, winrate, xp, first_name, last_name
                            ) = row
                            if reg_date:
                                registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                                days = (datetime.now() - registration_date).days
                            else:
                                days = 0
                        else:
                            balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
                            first_name = last_name = None
                            days = 0


                        current_xp = xp  


                        current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
                            current_xp)


                        current_league_display = get_league_display_name(current_league_key)
                        next_league_display = get_league_display_name(next_league_key) if next_league_key else None


                        current_league_emoji = get_league_emoji(current_league_key)
                        next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

                        admin_msg = await bot.send_photo(
                            chat_id=FORWARD_ID,
                            photo=PHOTO_DEPOSIT,  
                            caption=(
                                f"<b>{EMOJI['gift']} <b>Успешное пополнение!\n\n"
                                f"{EMOJI['user']} Игрок: {user_info}\n"
                                f"⤷ {EMOJI['trophy']} Лига: {current_league_emoji} {current_league_display} [<i>{current_xp:.2f}XP</i>]\n\n"
                                f"{EMOJI['money']} Депозит {amount:.2f} {EMOJI['usdt']} зачислен на счёт {EMOJI['sharkwin']} SharkWin</b>\n<blockquote><b>{EMOJI['cat']} Желаем приятной игры!</b></blockquote></b>"
                            ),
                            parse_mode="HTML"
                        )

                        try:
                            await bot.forward_message(
                                chat_id=CHANNEL_ID,
                                from_chat_id=FORWARD_ID,
                                message_id=admin_msg.message_id
                            )
                        except Exception as e:
                            print(f"Forward to channel error: {e}")

                        try:
                            await bot.edit_message_text(
                                chat_id=chat_id,
                                message_id=message_id,
                                text=success_text,
                                parse_mode="HTML",
                                reply_markup=back_keyboard()
                            )
                        except Exception as e:
                            print(f"Ошибка редактирования сообщения: {e}")

                    elif status in ['expired', 'cancelled']:

                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                'UPDATE invoices SET status = ? WHERE invoice_id = ?',
                                (status, invoice_id)
                            )
                            await db.commit()

                except Exception as e:
                    print(f"Ошибка при проверке инвойса {invoice_id}: {e}")

        except Exception as e:
            print(f"Ошибка при чтении базы данных: {e}")

        await asyncio.sleep(CHECK_INTERVAL)


@dp.callback_query(F.data == 'cryptobot')
async def cryptobot_deposit(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if not await currency_gate(callback_query, "usdt"):
        return
    user_id = callback_query.from_user.id
    await save_user(callback_query.from_user)
    balance = await get_user_balance(user_id)

    sent_message = await callback_query.message.edit_text(
        f"<b>{EMOJI['deposit']} Пополнение баланса — {EMOJI['cryptobot']} CryptoBot</b>\n\n"
        f"<blockquote>{EMOJI['info']}Введите сумму пополнения в  {EMOJI['usdt']}:</blockquote>\n<blockquote>{EMOJI['winrate']} Комиссия платёжной системы — (3%)</blockquote>\n\n{EMOJI['money']} Баланс: {fmt_cash(balance, 'usdt')}</b>",
        parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[[types.InlineKeyboardButton(text="Отмена", callback_data="backk",
                                                          icon_custom_emoji_id="5260342697075416641")]]
        )
    )
    user_message_idss[user_id] = sent_message.message_id
    await state.set_state(PaymentStates.waiting_for_amount)
    await state.update_data(
        payment_provider="cryptobot",
        message_id=sent_message.message_id,
        original_message_id=callback_query.message.message_id,
        user_id=user_id
    )


import asyncio
import logging

from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext


@dp.message(PaymentStates.waiting_for_amount)
async def process_multicurrency_invoice(message: Message, state: FSMContext):
    if not await is_bot_active():
        return

    data = await state.get_data()
    payment_provider = data.get("payment_provider", "cryptobot")
    user = message.from_user.id
    text = message.text.strip().replace(',', '.')

    await state.update_data(user_input_message_id=message.message_id)

    if not text:
        await message.reply(
            f"{EMOJI['info']} <b><i>Введите сумму</i></b>",
            parse_mode="HTML"
        )
        return

    try:
        amount = float(text)
    except ValueError:
        await message.reply(
            f"{EMOJI['info']} <b><i>Введите корректное число</i></b>",
            parse_mode="HTML"
        )
        return

    amount = round(amount, 2)
    MIN_AMOUNT = 0.1
    MAX_AMOUNT = 10_000

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="backk")]
        ]
    )

    if amount < MIN_AMOUNT:
        await message.reply(
            f"{EMOJI['info']} <b><i>Минимальная сумма — {MIN_AMOUNT} {EMOJI['usdt']}</i></b>",
            parse_mode="HTML", reply_markup=back_keyboard
        )
        return

    if amount > MAX_AMOUNT:
        await message.reply(
            f"{EMOJI['info']} <b><i>Максимальная сумма — {MAX_AMOUNT} {EMOJI['usdt']}</i></b>",
            parse_mode="HTML", reply_markup=back_keyboard
        )
        return

    if payment_provider == "xrocket":
        try:
            # xRocket: USDT with live rate from CryptoBot
            # USD ≈ USDT 1:1, so amount in USD = amount in USDT
            usdt_amount = round(amount, 2)
            result = await create_xrocket_invoice(
                amount=usdt_amount,
                description="Пополнение баланса",
                payload=f"xrocket:{message.chat.id}",
            )
        except Exception as e:
            logging.exception("xRocket invoice error")
            await message.reply(f"{EMOJI['krest']} <b><i>Ошибка создания платежа: {str(e)}</i></b>", parse_mode="HTML")
            return

        invoice_id = str(result.get("id", ""))
        links = result.get("links") or {}
        invoice_link = links.get("telegramBotLink") or links.get("webAppLink") or links.get("hostedLink") or ""

        if not invoice_id or not invoice_link:
            await message.reply(f"{EMOJI['krest']} <b><i>Ошибка: {result.get('message', 'no pay link')}</i></b>", parse_mode="HTML")
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=f"🚀 Пополнить • {amount:.2f}{EMOJI['usdt']}", url=invoice_link)
        ]])

        sent_msg = await message.reply(
            f"<b>{EMOJI['eye']} ID платежа: {invoice_id}\n\n"
            f"{EMOJI['money']} Сумма: {fmt_cash(amount, 'usdt')}\n\n"
            f"Нажмите кнопку ниже для оплаты</b>",
            parse_mode="HTML", reply_markup=keyboard
        )
        await save_invoice_to_db(
            chat_id=message.chat.id,
            asset=DEFAULT_ASSET,
            amount=amount,
            invoice_id=invoice_id,
            status="pending",
            order_id="",
            service="xRocket",
            message_id=sent_msg.message_id
        )
        await state.update_data(xrocket_invoice_id=invoice_id, xrocket_amount=amount)
        await asyncio.sleep(1)
        try:
            await message.delete()
        except Exception:
            pass
        return

    # CryptoBot: USD fiat (user enters USD)
    try:
        invoice = await crypto.create_invoice(
            currency_type="fiat",
            fiat="USD",
            amount=amount,
            description="Оплата услуги"
        )
        pay_url = invoice.mini_app_invoice_url
    except Exception as e:
        logging.exception("Ошибка при создании инвойса")
        await message.reply(
            f"{EMOJI['krest']} <b><i>Ошибка создания платежа: {str(e)}</i></b>",
            parse_mode="HTML"
        )
        return

    # =========================
    # 🔘 КНОПКА
    # =========================
    if payment_provider == "xrocket":
        btn_text = f"Оплатить"
        btn_emoji_id = "5890925363067886150"
    else:
        btn_text = f"Оплатить"
        btn_emoji_id = "5890925363067886150"
    
    payment_button = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(
                text=f"Оплатить",
                url=pay_url,
                icon_custom_emoji_id=btn_emoji_id,
                style="primary"
            )
        ]]
    )

    # =========================
    # 📩 СООБЩЕНИЕ (СНАЧАЛА!)
    # =========================
    # Handle both CryptoBot (object) and xRocket (dict) invoice responses
    if payment_provider == "xrocket":
        invoice_id = invoice.get("invoice_id") or invoice.get("id")
    else:
        invoice_id = invoice.invoice_id
    
    sent_msg = await message.reply(
        f"<b>{EMOJI['eye']} ID платежа: {invoice_id}\n\n"
        f"{EMOJI['money']} Пополнение на {fmt_cash(amount, 'usdt')}{EMOJI['strelka']}\n"
        f"<blockquote>{EMOJI['info']}<i>Платёж действителен 15 минут</i></blockquote></b>",
        parse_mode="HTML",
        reply_markup=payment_button
    )

    # =========================
    # 💾 СОХРАНЕНИЕ (ПОСЛЕ!)
    # =========================
    await save_invoice_to_db(
        chat_id=message.chat.id,
        asset=DEFAULT_ASSET,
        amount=amount,
        invoice_id=invoice_id,
        status="pending",
        order_id="",
        service="CryptoBot" if payment_provider == "cryptobot" else "xRocket",
        message_id=sent_msg.message_id
    )

    await state.update_data(
        invoice_message_id=sent_msg.message_id,
        user_id=user
    )




    async def expire_payment_message(chat_id: int, message_id: int, invoice_id: str):
        await asyncio.sleep(15 * 60)

        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=(
                    f"<b>{EMOJI['eye']} ID платежа: {invoice_id}\n\n"
                    f"{EMOJI['money']} Пополнение на {fmt_cash(amount, 'usdt')}{EMOJI['strelka']}\n"
                    f"<blockquote><b>{EMOJI['krest']}<i>Срок действия платежа истёк</i></b></blockquote></b>"
                ),
                parse_mode="HTML"
            )
        except Exception as e:
            print(f"expire edit error: {e}")

    asyncio.create_task(
        expire_payment_message(
            message.chat.id,
            sent_msg.message_id,
            invoice_id
        )
    )



@dp.callback_query(lambda c: c.data == 'cancel_payment')
async def cancel_payment(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await state.clear()

    try:
        await callback_query.message.delete()
    except Exception as e:
        print(f"Ошибка при удалении сообщения: {e}")

        await callback_query.answer()


@dp.message(PaymentStates.stars_for_amount)
async def process_payment_amount(message: types.Message, state: FSMContext):
    if not await is_bot_active():
        return
    user_id = message.from_user.id
    data = await state.get_data()
    original_message_id = data.get("message_id")

    MIN_AMOUNT = 1
    MAX_AMOUNT = 100_000

    text = message.text.strip()

    await state.update_data(user_input_message_id=message.message_id)

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="backk", icon_custom_emoji_id="5260342697075416641")]
        ]
    )


    try:
        if "." in text or "," in text:
            raise ValueError

        amount = int(text)

    except ValueError:
        await message.reply(
            f"{EMOJI['info']} <b><i>Введите целое число {EMOJI['stars']} (например: 10)</i></b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return


    if amount < MIN_AMOUNT:
        await message.reply(
            f"{EMOJI['info']} <b><i>Минимальная сумма — {MIN_AMOUNT} {EMOJI['stars']}</i></b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return

    if amount > MAX_AMOUNT:
        await message.reply(
            f"{EMOJI['info']} <b><i>Максимальная сумма — {MAX_AMOUNT} {EMOJI['stars']}</i></b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return

    amount_usd = amount * EXCHANGE_RATE

    from aiogram.types import LabeledPrice

    await state.update_data(
        original_message_id=original_message_id,
        user_id=user_id,
        amount=amount
    )

    prices = [
        LabeledPrice(
            label=f"{amount} ⭐",
            amount=amount
        )
    ]


    invoice = await bot.create_invoice_link(
        title="Пополнение баланса",
        description=f"Вы получите {amount}⭐ на ваш баланс",
        payload=f"stars_{amount}",
        currency="XTR",
        prices=prices,
    )

    # Edit message with payment button
    kb = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(
                text=f"Пополнить",
                url=invoice,
                icon_custom_emoji_id="5890925363067886150",
                style="primary"
            )],
            [types.InlineKeyboardButton(text="Назад", callback_data="deposit",
                                        icon_custom_emoji_id="5258236805890710909")]
        ]
    )

    await callback_query.message.edit_text(
        f"<b>{EMOJI['deposit']} Пополнение {amount} {EMOJI['stars']}</b>\n\n"
        f"<blockquote><b>{EMOJI['money']} Вы получите {fmt_cash(amount_usd, 'stars')}</b></blockquote>\n\n"
        f"<b>{EMOJI['info']} Нажмите кнопку ниже для оплаты</b>",
        reply_markup=kb,
        parse_mode="HTML"
    )
    await state.clear()


def back_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="backk", icon_custom_emoji_id="5258236805890710909")]
        ]
    )


@dp.message(F.content_type == ContentType.SUCCESSFUL_PAYMENT)
async def successful_payment(message: types.Message):
    if not await is_bot_active():
        return

    user_id = message.from_user.id
    payment = message.successful_payment
    payload = payment.invoice_payload

    if not payload.startswith("stars_"):
        return

    amount = int(payload.split("_")[1])  
    amount_usd = amount * EXCHANGE_RATE  

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users
            SET balance = ROUND(balance + ?, 2),
                deposits = deposits + ?,
                wager = ?,
                wager_start = ?
            WHERE user_id = ?
            """,
            (amount_usd, amount_usd, q2(amount_usd * 3), q2(amount_usd * 3), user_id)
        )


        await db.execute(
            """
            INSERT INTO deposits_log (user_id, amount)
            VALUES (?, ?)
            """,
            (user_id, amount_usd)
        )

        await db.commit()

    user = await get_user_balance(user_id)
    balance = user["balance"]


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"


    row = await get_user_full(user_id)

    if row:
        (
            balance, bonusbalance, league, wins, games, bets,
            reg_date, winrate, xp, first_name, last_name
        ) = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0


    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

    admin_msg = await message.bot.send_photo(
        chat_id=FORWARD_ID,
        photo=PHOTO_DEPOSIT,  
        caption=(
            f"{EMOJI['gift']} <b>Успешное пополнение!\n\n"
            f"{EMOJI['user']} Игрок: {user_info}\n"
            f"⤷ {EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]\n\n"
            f"{EMOJI['money']} {amount_usd:.2f} {EMOJI['usdt']} зачислены на счёт {EMOJI['sharkwin']} SharkWin\n<blockquote><b>{EMOJI['cat']} Желаем приятной игры!</b></blockquote></b>"
        ),
        parse_mode="HTML"
    )

    try:
        await message.bot.forward_message(
            chat_id=CHANNEL_ID,
            from_chat_id=FORWARD_ID,
            message_id=admin_msg.message_id
        )
    except Exception as e:
        print(f"Forward to channel error: {e}")

    await bot.send_message(
        user_id,
        f"<b>{EMOJI['galka']} Успешное пополнение!\n\n"
        f"{EMOJI['deposit']} На ваш баланс зачислено {fmt_cash(amount_usd, 'stars')}\n\n"
        f"{EMOJI['money']} Баланс: {fmt_cash(balance, 'stars')}</b>",
        parse_mode="HTML",
        reply_markup=back_keyboard()
    )



@dp.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: types.PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)



@dp.callback_query(lambda c: c.data == 'backdelete')
async def delete_message_callback(callback_query: types.CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    """
    Удаляет сообщение, в котором находится кнопка с callback_data='backdelete'
    """
    try:

        await callback_query.message.delete()


        await callback_query.answer()

    except Exception as e:
        pass



def create_deposit_keyboard():
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="СБП", callback_data="sbp",
                                        icon_custom_emoji_id="5363972466857252756", style="primary")],
            [types.InlineKeyboardButton(text="CryptoBot", callback_data="cryptobot",
                                        icon_custom_emoji_id="5361914370068613491", style="success"),
             types.InlineKeyboardButton(text="xRocket", callback_data="xrocket",
                                        icon_custom_emoji_id="5415897719522744378", style="success")],
            [types.InlineKeyboardButton(text="Прямой перевод по адресу", callback_data="direct_deposit",
                                        icon_custom_emoji_id="5312014881677934423", style="success")],
            [types.InlineKeyboardButton(text="Stars", callback_data="stars",
                                        icon_custom_emoji_id="5954135079662916434", style="primary")],
            [types.InlineKeyboardButton(text="Назад", callback_data="backk",
                                        icon_custom_emoji_id="5258236805890710909")],
        ]
    )



def create_withdraw_keyboard():
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="СБП", callback_data="sbp_withdraw",
                                        icon_custom_emoji_id="5363972466857252756", style="primary")],
            [types.InlineKeyboardButton(text="CryptoBot", callback_data="cryptobot_withdraw",
                                        icon_custom_emoji_id="5361914370068613491", style="success"),
             types.InlineKeyboardButton(text="xRocket", callback_data="xrocket_withdraw",
                                        icon_custom_emoji_id="5415897719522744378", style="success")],
            [types.InlineKeyboardButton(text="Прямой перевод по адресу", callback_data="direct_withdraw",
                                        icon_custom_emoji_id="5312014881677934423", style="success")],
            [types.InlineKeyboardButton(text="Stars", callback_data="stars_withdraw",
                                        icon_custom_emoji_id="5954135079662916434", style="primary")],
            [types.InlineKeyboardButton(text="Назад", callback_data="backk",
                                        icon_custom_emoji_id="5258236805890710909")],
        ]
    )


@dp.callback_query(F.data == 'deposit')
async def deposit(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await save_user(callback_query.from_user)
    user_id = callback_query.from_user.id

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT balance FROM users WHERE user_id = ? """, (user_id,)) as cursor:
            user = await cursor.fetchone()

    if not user:
        await callback_query.answer("❌ Зарегистрируйтесь [/start]", show_alert=True)
        return

    try:
        # Удаляем сообщение
        await callback_query.message.delete()

        # Отвечаем на callback, чтобы убрать "часики" на кнопке
        await callback_query.answer()

    except Exception as e:
        pass

    balance = user["balance"]

    caption = (
        f"<b>{EMOJI['deposit']} Выберите способ пополнения</b>\n\n"
        f"<b>{EMOJI['money']} Баланс: {fmt_cash(balance, await user_currency(user_id))}</b>"
    )

    # отправляем новое
    sent_message = await bot.send_message(
        chat_id=callback_query.message.chat.id,
        text=caption,
        reply_markup=create_deposit_keyboard(),
        parse_mode='HTML'
    )
    user_message_idss[user_id] = sent_message.message_id
    await _register_main_msg(user_id, sent_message.message_id)


@dp.callback_query(F.data == 'xrocket')
async def xrocket_deposit(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if not await currency_gate(callback_query, "usdt"):
        return
    user_id = callback_query.from_user.id
    await save_user(callback_query.from_user)
    balance = await get_user_balance(user_id)

    sent_message = await callback_query.message.edit_text(
        f"<b>{EMOJI['deposit']} Пополнение баланса — {EMOJI['xrocket']} xRocket</b>\n\n"
        f"<blockquote>{EMOJI['info']}Введите сумму пополнения в  {EMOJI['usdt']}:</blockquote>\n<blockquote>{EMOJI['winrate']} Комиссия платёжной системы — (1.5%)</blockquote>\n\n{EMOJI['money']} Баланс: {fmt_cash(balance, 'usdt')}</b>",
        parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[[types.InlineKeyboardButton(text="Отмена", callback_data="backk",
                                                          icon_custom_emoji_id="5260342697075416641")]]
        )
    )
    user_message_idss[user_id] = sent_message.message_id
    await state.set_state(PaymentStates.waiting_for_amount)
    await state.update_data(
        payment_provider="xrocket",
        message_id=sent_message.message_id,
        original_message_id=callback_query.message.message_id,
        user_id=user_id
    )


@dp.callback_query(F.data == 'sbp')
async def sbp_deposit(callback_query: types.CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await callback_query.answer("СБП временно недоступно", show_alert=True)

@dp.callback_query(F.data == 'direct_deposit')
async def direct_deposit(callback_query: types.CallbackQuery):
    await callback_query.answer("Временно недоступно", show_alert=True)

@dp.callback_query(F.data == 'sbp_withdraw')
async def sbp_withdraw(callback_query: types.CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await callback_query.answer("СБП временно недоступно", show_alert=True)

@dp.callback_query(F.data == 'direct_withdraw')
async def direct_withdraw(callback_query: types.CallbackQuery):
    await callback_query.answer("Временно недоступно", show_alert=True)

@dp.callback_query(F.data == 'xrocket_withdraw')
async def xrocket_withdraw_handler(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if not await currency_gate(callback_query, "usdt"):
        return
    """Начало процесса вывода - запрос суммы"""
    user_id = callback_query.from_user.id


    await state.update_data(message_id=callback_query.message.message_id)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT balance FROM users WHERE user_id = ? """, (user_id,)) as cursor:
            user = await cursor.fetchone()

    balance = user["balance"]


    sent_message = await callback_query.message.edit_text(
        text=f"<b>{EMOJI['wintdraw']} Вывод средств — {EMOJI['xrocket']} xRocket\n\n"
             f"<blockquote><b>{EMOJI['info']}Введите сумму вывода в  {EMOJI['usdt']}:</b></blockquote>\n<blockquote><b>{EMOJI['winrate']} Комиссия платёжной системы — (1.5%)</b></blockquote>\n\n{EMOJI['money']} Баланс: {fmt_cash(balance, 'usdt')}</b>",
        parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Отмена", callback_data="backk",
                                            icon_custom_emoji_id="5260342697075416641")]
            ]
        )
    )
    user_message_idss[user_id] = sent_message.message_id

    await state.set_state(WithdrawStates.waiting_for_amount)
    await callback_query.answer()

    await state.update_data(
        original_message_id=callback_query.message.message_id,
        user_id=user_id,
        withdrawal_method="xrocket"
    )


MIN_WITHDRAW = 0.5  


@dp.callback_query(F.data == 'cryptobot_withdraw')
async def cryptobot_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if not await currency_gate(callback_query, "usdt"):
        return
    """Начало процесса вывода - запрос суммы"""
    user_id = callback_query.from_user.id


    await state.update_data(message_id=callback_query.message.message_id)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT balance FROM users WHERE user_id = ? """, (user_id,)) as cursor:
            user = await cursor.fetchone()

    balance = user["balance"]


    sent_message = await callback_query.message.edit_text(
        text=f"<b>{EMOJI['wintdraw']} Вывод средств — {EMOJI['cryptobot']} CryptoBot / xRocket\n\n"
             f"<blockquote><b>{EMOJI['info']}Введите сумму вывода в  {EMOJI['usdt']}:</b></blockquote>\n<blockquote><b>{EMOJI['winrate']} Комиссия платёжной системы — (3%)</b></blockquote>\n\n{EMOJI['money']} Баланс: {fmt_cash(balance, 'usdt')}</b>",
        parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Отмена", callback_data="backk",
                                            icon_custom_emoji_id="5260342697075416641")]
            ]
        )
    )
    user_message_idss[user_id] = sent_message.message_id

    await state.set_state(WithdrawStates.waiting_for_amount)
    await callback_query.answer()

    await state.update_data(
        original_message_id=callback_query.message.message_id,
        user_id=user_id
    )


MIN_WITHDRAW_STARS = 50  
STARS_TO_USD_RATE = USD_PER_STAR  
MIN_WITHDRAW_USD = MIN_WITHDRAW_STARS * STARS_TO_USD_RATE  


@dp.callback_query(F.data == 'stars_withdraw')
async def stars_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if not await currency_gate(callback_query, "stars"):
        return
    """Начало процесса вывода - запрос суммы"""
    user_id = callback_query.from_user.id

    if not callback_query.from_user.username:
        await callback_query.answer(
            text=f"❌ Для вывода Stars необходимо установить @username в настройках Telegram",
            show_alert=True
        )
        return


    await state.update_data(message_id=callback_query.message.message_id)


    balance = await get_user_balance(user_id)

    sent_message = await callback_query.message.edit_text(
        text=(
            f"<b>{EMOJI['wintdraw']} Вывод средств — {EMOJI['starsgold']} Stars</b>\n\n"
            f"<blockquote><b>{EMOJI['info']} Введите сумму вывода в {EMOJI['stars']}:</b></blockquote>\n"
            f"<b>{EMOJI['info']} Сумма в долларах будет рассчитана автоматически</b>"
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отмена", callback_data="backk", icon_custom_emoji_id="5260342697075416641")]
            ]
        )
    )

    user_message_idss[user_id] = sent_message.message_id
    await state.set_state(WithdrawStates.stars_for_amount)
    await callback_query.answer()


    user_message_idss[user_id] = sent_message.message_id
    await state.set_state(WithdrawStates.stars_for_amount)
    await callback_query.answer()

    await state.update_data(
        original_message_id=callback_query.message.message_id,
        user_id=user_id
    )


@dp.message(WithdrawStates.stars_for_amount)
async def process_stars_withdraw_amount(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    """Обработка введенной суммы вывода в долларах (с отображением звезд)"""
    user_id = message.from_user.id
    data = await state.get_data()
    original_message_id = data.get("message_id")
    await state.update_data(user_input_message_id=message.message_id)

    if not message.from_user.username:
        await message.reply(
            f"{EMOJI['voskl']} <b>Для вывода средств необходимо установить @username в настройках Telegram</b>",
            parse_mode="HTML"
        )
        await state.clear()
        return

    try:

        amount_text = message.text.strip().replace(',', '.')
        amount_stars_in = float(amount_text)
        amount_stars = int(amount_stars_in)
        amount_usd = amount_stars * STARS_TO_USD_RATE


        back_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить", callback_data="backk",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )


        if amount_usd < MIN_WITHDRAW_USD:
            min_stars = MIN_WITHDRAW_USD / STARS_TO_USD_RATE
            await message.reply(
                f"{EMOJI['voskl']} <b>Минимальная сумма вывода: {min_stars:.0f} {EMOJI['stars']}</b>",
                parse_mode="HTML", reply_markup=back_keyboard
            )
            return


        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,)) as cursor:
                user = await cursor.fetchone()

        if not user:
            await message.reply(
                f"{EMOJI['voskl']} <b>Пользователь не найден</b>",
                parse_mode="HTML"
            )
            await state.clear()
            return

        balance_usd = user["balance"]
        balance_stars = balance_usd / STARS_TO_USD_RATE


        if balance_usd < amount_usd:
            msggg = await message.reply(
                f"{EMOJI['voskl']} <b>Недостаточно средств</b>",
                parse_mode="HTML"
            )

            await state.update_data(insufficient_message_id=msggg.message_id)
            return


        amount_stars = int(amount_usd / STARS_TO_USD_RATE)


        try:
            await message.delete()
            if original_message_id:
                await message.bot.delete_message(user_id, original_message_id)
        except:
            pass


        withdraw_requests[user_id] = {
            'amount_usd': amount_usd,
            'amount_stars': amount_stars,
            'user_message_id': message.message_id,
            'original_message_id': original_message_id,
            'username': message.from_user.username
        }


        confirm_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Подтвердить",
                        callback_data=f"confirm_stars_withdraw_{amount_usd:.2f}",
                        icon_custom_emoji_id="5260416304224936047"
                    ),
                    InlineKeyboardButton(
                        text="Отклонить",
                        callback_data="cancel_stars_withdraw", icon_custom_emoji_id="5260342697075416641"
                    )
                ]
            ]
        )


        msg = await message.answer(
            text=(
                f"{EMOJI['da']} <b>Подтверждение вывода</b>\n\n"
                f"{EMOJI['wintdraw']} <b>Сумма:</b> {fmt_cash(amount_usd, 'stars')}\n\n"
                f"{EMOJI['money']} <b>Ваш баланс:</b> {fmt_cash(balance_usd, 'stars')}\n"
                f"{EMOJI['krug']} <b>После вывода:</b> {fmt_cash(balance_usd - amount_usd, 'stars')}\n\n"
                f"{EMOJI['info']} <b>{int(amount_stars):,} {EMOJI['stars']} будут отправлены по вашему username через fragment.com</b>\n\n"
                f"{EMOJI['voskl']} <b><i>Вы действительно подтверждаете вывод?</i></b>"
            ),
            parse_mode="HTML",
            reply_markup=confirm_keyboard
        )


        await state.update_data(confirm_message_id=msg.message_id)
        await state.clear()

    except ValueError:
        await message.reply(
            f"{EMOJI['voskl']} <b>Введите корректную сумму в звёздах (например: 100)</b>",
            parse_mode="HTML"
        )




@dp.callback_query(F.data.startswith('confirm_stars_withdraw_'))
async def confirm_stars_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    """Пользователь подтверждает вывод (в долларах)"""
    user_id = callback_query.from_user.id
    ucur = await user_currency(user_id)


    amount_usd_str = callback_query.data.replace('confirm_stars_withdraw_', '')
    amount_usd = float(amount_usd_str)


    amount_stars = int(amount_usd / STARS_TO_USD_RATE)


    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT wager, wager_start FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

    wager_left = row[0] if row else 0
    wager_start = row[1] if row else 0

    if wager_left > 0:

        back_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                      icon_custom_emoji_id="5257963315258204021")]
            ]
        )

        if wager_start > 0:
            completed = max(0.0, wager_start - wager_left)
            percent = max(
                0.0,
                min((completed / wager_start) * 100, 100.0)
            )
        else:
            completed = 0.0
            percent = 0.0

        progress_bar = create_wager_progress_bar(
            wager_left,
            wager_start
        )

        await callback_query.message.edit_text(
            text=(
                f"<b>{EMOJI['stop']} Вейджер ограничение\n ⤷"
                f"<a href='https://t.me/{BOT_USERNAME}?start=details'>Подробнее</a>\n\n"

                f"<blockquote>"
                f"Прогресс отыгрыша — {percent:.2f}%\n"
                f"{progress_bar}\n"
                f"{fmt_cash(completed, ucur)} {EMOJI['right']} {fmt_cash(wager_start, ucur)}"
                f"</blockquote>\n\n"

                f"{EMOJI['info']} Осталось отыграть: "
                f"{fmt_cash(wager_left, ucur)}</b>"
            ),
            parse_mode="HTML",
            reply_markup=back_keyboard
        )

        await callback_query.answer()
        return


    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute(
                "SELECT balance FROM users WHERE user_id = ?",
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

        if not row or row["balance"] < amount_usd:
            await callback_query.answer(
                f"Недостаточно средств",
                show_alert=True
            )
            return


        await db.execute(
            "UPDATE users SET balance = ROUND(balance - ?, 2) WHERE user_id = ?",
            (q2(amount_usd), user_id)
        )
        await db.commit()


    await callback_query.message.edit_text(
        text=(
            f"<b>{EMOJI['wintdraw']} Заявка на вывод {int(amount_stars):,} {EMOJI['stars']} передана в обработку\n\n"
            f"{EMOJI['info']}Администратор рассмотрит вашу заявку в ближайшее время</b>"
        ),
        parse_mode="HTML"
    )


    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                  icon_custom_emoji_id="5257963315258204021")]
        ]
    )
    await callback_query.message.edit_reply_markup(reply_markup=back_keyboard)


    await notify_admin_about_stars_withdraw(
        bot=callback_query.bot,
        user_id=user_id,
        amount_usd=amount_usd,
        user=callback_query.from_user
    )

    await state.clear()
    await callback_query.answer()


@dp.callback_query(F.data == 'cancel_stars_withdraw')
async def cancel_stars_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    """Пользователь отменяет вывод Stars"""

    await callback_query.message.edit_text(
        text=f"<b>{EMOJI['krest']} Вывод отменен</b>",
        parse_mode="HTML"
    )


    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                  icon_custom_emoji_id="5257963315258204021")]
        ]
    )

    await callback_query.message.edit_reply_markup(reply_markup=back_keyboard)


    await state.clear()
    await callback_query.answer()


async def notify_admin_about_stars_withdraw(
        bot: Bot,
        user_id: int,
        amount_usd: float,
        user: types.User
):
    admin_id = ADMIN_ID
    """Отправляет уведомление админу о новом выводе Stars (USD → ⭐)"""


    row = await get_user_profile(user_id)

    if row:
        balance_usd = row["balance"]
        first_name = row["first_name"] or user.first_name
        last_name = row["last_name"] or user.last_name
        username = row["username"] or user.username
        bets = row["bets"]
        games = row["games"]
        winrate = row["winrate"]
        max_win = row["max_win"]
        coefficient = row["max_koefficient"]
        wintdraw = row["wintdraw"]
        deposits = row["deposits"]
        amount_wins = row["amount_wins"]
        amount_loses = row["amount_loses"]
        invited = row["invited"] or 0
        invited_profit = row["invited_profit"] or 0
        wintdraw_ref = row["wintdraw_ref"] or 0
    else:
        balance_usd = 0.0
        first_name = user.first_name
        last_name = user.last_name
        username = user.username
        bets = games = winrate = max_win = coefficient = wintdraw = deposits = amount_wins = amount_loses = 0
        invited = invited_profit = wintdraw_ref = 0

    profit = round(amount_wins - amount_loses, 2)


    amount_stars = int(amount_usd / STARS_TO_USD_RATE)
    balance_stars = int(balance_usd / STARS_TO_USD_RATE)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"


    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Одобрить",
                    callback_data=f"admin_approve_stars_{user_id}_{amount_usd:.2f}",
                    icon_custom_emoji_id="5260416304224936047"
                ),
                InlineKeyboardButton(
                    text="Отклонить",
                    callback_data=f"admin_reject_stars_{user_id}_{amount_usd:.2f}",
                    icon_custom_emoji_id="5260342697075416641"
                )
            ]
        ]
    )


    text = (
        f"<b>{EMOJI['add']} Новая заявка на вывод Stars\n\n"
        f"{EMOJI['profile']} Пользователь: {user_info}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['wintdraw']} Сумма запроса: {amount_usd:.2f} {EMOJI['dollar']} ({amount_stars:,}{EMOJI['stars']})\n"
        f"{EMOJI['money']} Баланс: {balance_usd:.2f} {EMOJI['dollar']}"
        f"({balance_stars:,}{EMOJI['stars']})\n\n"
        f"{EMOJI['stats']} Статистика пользователя\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {deposits:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['wintdraw']} Выводов: {wintdraw:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {_fa(bets)}{EMOJI['usdt']}\n"
        f"{EMOJI['winrate']} Винрейт: {winrate:.2f}%\n"
        f"{EMOJI['wins']} Выиграно: {amount_wins:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['loses']} Проиграно: {amount_loses:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['profit']} Профит: {profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{coefficient:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {max_win:.2f}{EMOJI["usdt"]}\n\n"
        f"{EMOJI['money']} Реф. баланс: {wintdraw_ref:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['max_win']} Реф. доход: {invited_profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['invited']} Рефералы: {invited} чел.\n"
        f"</blockquote></b>"
    )


    admin_message = await bot.send_message(
        chat_id=admin_id,
        text=text,
        parse_mode="HTML",
        reply_markup=admin_keyboard
    )


    if user_id in withdraw_requests:
        withdraw_requests[user_id]["admin_message_id"] = admin_message.message_id




@dp.callback_query(F.data.startswith('admin_approve_stars_'))
async def admin_approve_stars_withdraw(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    parts = callback_query.data.split('_')
    user_id = int(parts[3])
    amount_usd = float(parts[4])
    amount_stars = int(amount_usd / STARS_TO_USD_RATE)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"

    balance_usd = u["balance"]
    balance_stars = int(balance_usd / STARS_TO_USD_RATE)


    text = (
        f"<b>{EMOJI['add']} Новая заявка на вывод Stars\n\n"
        f"{EMOJI['profile']} Пользователь: {user_info}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['wintdraw']} Сумма запроса: {amount_usd:.2f} {EMOJI['dollar']} ({amount_stars:,}{EMOJI['stars']})\n"
        f"{EMOJI['money']} Баланс: {balance_usd:.2f} {EMOJI['dollar']} ({balance_stars:,}{EMOJI['stars']})\n\n"
        f"{EMOJI['stats']} Статистика пользователя\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {u['deposits']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['wintdraw']} Выводов: {u['wintdraw']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['game']} Сыграно игр: {u['games']}\n"
        f"{EMOJI['turnover']} Оборот: {u['bets']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['winrate']} Винрейт: {u['winrate']:.2f}%\n"
        f"{EMOJI['wins']} Выиграно: {u['amount_wins']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['loses']} Проиграно: {u['amount_loses']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['profit']} Профит: {profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{u['max_koefficient']:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {u['max_win']:.2f}{EMOJI["usdt"]}\n\n"
        f"{EMOJI['money']} Реф. баланс: {u['wintdraw_ref']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['max_win']} Реф. доход: {u['invited_profit']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['invited']} Рефералы: {u['invited']} чел.\n"
        f"</blockquote>\n"
        f"{EMOJI['galka']} <b>Вывод одобрен</b></b>"
    )

    await callback_query.message.edit_text(text, parse_mode="HTML")


    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute("""
            UPDATE users 
            SET wintdraw = wintdraw + ? 
            WHERE user_id = ?
        """, (amount_usd, user_id))
        await db.commit()


    await callback_query.bot.send_message(
        chat_id=user_id,
        text=(
            f"<b>{EMOJI['galka']} Ваша заявка на вывод {amount_stars:,} {EMOJI['stars']} одобрена!\n\n"
            f"{EMOJI['info']} Можете проверять ваши звёзды</b>"
        ),
        parse_mode="HTML",
        reply_markup=types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Закрыть", callback_data="cancel_payment",
                                            icon_custom_emoji_id="5260342697075416641")]
            ]
        )
    )


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"


    row = await get_user_full(user_id)

    if row:
        (
            balance, bonusbalance, league, wins, games, bets,
            reg_date, winrate, xp, first_name, last_name
        ) = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0


    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

    admin_msg = await callback_query.bot.send_photo(
        chat_id=FORWARD_ID,
        photo=PHOTO_WITHDRAW,  
        caption=(
            f"{EMOJI['gift']} <b>Успешный вывод средств!\n\n"
            f"{EMOJI['user']} Игрок: {user_info}\n"
            f"⤷ {EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]\n\n"
            f"{EMOJI['money']} Сумма {amount_stars} {EMOJI['stars']} отправлена на ваш аккаунт {EMOJI['telegram']} Telegram\n<blockquote><b>{EMOJI['cat']} Хорошо поиграли!</b></blockquote></b>"
        ),
        parse_mode="HTML"
    )

    try:
        await callback_query.bot.forward_message(
            chat_id=CHANNEL_ID,
            from_chat_id=FORWARD_ID,
            message_id=admin_msg.message_id
        )
    except Exception as e:
        print(f"Forward to channel error: {e}")


    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET wintdraw = wintdraw + ? WHERE user_id = ?",
            (amount_usd, user_id)
        )
        await db.commit()
    withdraw_requests.pop(user_id, None)


@dp.callback_query(F.data.startswith('admin_reject_stars_'))
async def admin_reject_stars_withdraw(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    parts = callback_query.data.split('_')
    user_id = int(parts[3])
    amount_usd = float(parts[4])
    amount_stars = int(amount_usd / STARS_TO_USD_RATE)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"

    balance_usd = u["balance"]
    balance_stars = int(balance_usd / STARS_TO_USD_RATE)


    text = (
        f"<b>{EMOJI['add']} Новая заявка на вывод Stars\n\n"
        f"{EMOJI['profile']} Пользователь: {user_info}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['wintdraw']} Сумма запроса: {amount_usd:.2f} {EMOJI['dollar']} ({amount_stars:,}{EMOJI['stars']})\n"
        f"{EMOJI['money']} Баланс: {balance_usd:.2f} {EMOJI['dollar']} ({balance_stars:,}{EMOJI['stars']})\n\n"
        f"{EMOJI['stats']} Статистика пользователя\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {u['deposits']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['wintdraw']} Выводов: {u['wintdraw']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['game']} Сыграно игр: {u['games']}\n"
        f"{EMOJI['turnover']} Оборот: {u['bets']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['winrate']} Винрейт: {u['winrate']:.2f}%\n"
        f"{EMOJI['wins']} Выиграно: {u['amount_wins']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['loses']} Проиграно: {u['amount_loses']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['profit']} Профит: {profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{u['max_koefficient']:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {u['max_win']:.2f}{EMOJI["usdt"]}\n\n"
        f"{EMOJI['money']} Реф. баланс: {u['wintdraw_ref']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['max_win']} Реф. доход: {u['invited_profit']:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['invited']} Рефералы: {u['invited']} чел.\n"
        f"</blockquote></b>"
    )


    await callback_query.message.edit_text(text=text + f"\n\n{EMOJI['krest']} <b>Вывод отменён</b>",
                                           parse_mode="HTML"
                                           )

    withdraw_requests.pop(user_id, None)


@dp.message(WithdrawStates.waiting_for_amount)
async def process_withdraw_amount(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    """Обработка введенной суммы вывода"""
    user_id = message.from_user.id
    data = await state.get_data()
    original_message_id = data.get("message_id")
    withdrawal_method = data.get("withdrawal_method", "cryptobot")
    await state.update_data(user_input_message_id=message.message_id)

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="backk", icon_custom_emoji_id="5260342697075416641")]
        ]
    )

    await state.update_data(
        original_message_id=message.message_id,
        user_id=user_id,
        withdrawal_method=withdrawal_method
    )

    try:

        amount_text = message.text.strip().replace(',', '.')
        amount = float(amount_text)


        if amount < MIN_WITHDRAW:
            await message.answer(
                f"<b>❌ Минимальная сумма вывода: {MIN_WITHDRAW}{EMOJI["usdt"]}</b>",
                parse_mode="HTML", reply_markup=back_keyboard
            )
            return


        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                    "SELECT balance FROM users WHERE user_id = ?",
                    (user_id,)
            ) as cursor:
                row = await cursor.fetchone()

        if not row:
            await message.answer("<b>❌ Пользователь не найден</b>", parse_mode="HTML")
            await state.clear()
            return

        balance = row[0]


        if balance < amount:
            msggg = await message.answer(
                f"<b>{EMOJI['voskl']} Недостаточно средств</b>",
                parse_mode="HTML"
            )

            await state.update_data(insufficient_message_id=msggg.message_id)
            return


        try:
            await message.delete()
            if original_message_id:
                await message.bot.delete_message(user_id, original_message_id)
        except:
            pass


        withdraw_requests[user_id] = {
            'amount': amount,
            'user_message_id': message.message_id,
            'original_message_id': original_message_id
        }


        confirm_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="Подтвердить", callback_data=f"confirm_withdraw_{amount}",
                                         icon_custom_emoji_id="5260416304224936047"),
                    InlineKeyboardButton(text="Отклонить", callback_data="cancel_withdraw",
                                         icon_custom_emoji_id="5260342697075416641")
                ]
            ]
        )

        await state.clear()


        msg = await message.answer(
            text=f"<b>{EMOJI['da']} Подтверждение вывода\n\n"
                 f"{EMOJI['wintdraw']} Сумма: {fmt_cash(amount, 'usdt')}\n\n"
                 f"{EMOJI['money']} Ваш баланс: {fmt_cash(balance, 'usdt')}\n"
                 f"{EMOJI['krug']} После вывода: {fmt_cash(balance - amount, 'usdt')}\n\n"
                 f"{EMOJI['voskl']} <i>Вы действительно подтверждаете вывод?</i></b>",
            parse_mode="HTML",
            reply_markup=confirm_keyboard
        )


        await state.update_data(confirm_message_id=msg.message_id)

    except ValueError:
        await message.answer(
            "<b>❌ Введите корректное число (например: 10.5 или 10,5)</b>",
            parse_mode="HTML"
        )




@dp.callback_query(F.data.startswith('confirm_withdraw_'))
async def confirm_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    """Пользователь подтверждает вывод"""
    user_id = callback_query.from_user.id
    ucur = await user_currency(user_id)


    amount_str = callback_query.data.replace('confirm_withdraw_', '')
    amount = float(amount_str)


    data = await state.get_data()
    confirm_message_id = data.get("confirm_message_id")
    withdrawal_method = data.get("withdrawal_method", "cryptobot")




    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT deposits, wager, wager_start, balance FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

    total_deposits = row[0] if row else 0
    wager_left = row[1] if row else 0
    wager_start = row[2] if row else 0
    balance = row[3] if row else 0

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                  icon_custom_emoji_id="5257963315258204021")]
        ]
    )




    if wager_left > 0:

        if wager_start > 0:
            completed = max(0.0, wager_start - wager_left)
            percent = (completed / wager_start) * 100
            percent = max(0.0, min(percent, 100.0))
        else:
            completed = 0.0
            percent = 0.0

        progress_bar = create_wager_progress_bar(wager_left, wager_start)

        await callback_query.message.edit_text(
            text=(
                f"<b>{EMOJI['stop']} Вейджер ограничение\n ⤷"
                f"<a href='https://t.me/{BOT_USERNAME}?start=details'>Подробнее</a>\n\n"

                f"<blockquote>"
                f"Прогресс отыгрыша — {percent:.2f}%\n"
                f"{progress_bar}\n"
                f"{fmt_cash(completed, ucur)} {EMOJI['right']} {fmt_cash(wager_start, ucur)}"
                f"</blockquote>\n\n"

                f"{EMOJI['info']} Осталось отыграть: "
                f"{fmt_cash(wager_left, ucur)}</b>"
            ),
            parse_mode="HTML",
            reply_markup=back_keyboard
        )

        await callback_query.answer()
        return  





    if balance < amount:
        await callback_query.answer("❌ На балансе недостаточно средств", show_alert=True)
        return

    new_balance = balance - amount

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET balance = ? WHERE user_id = ?",
            (q2(new_balance), user_id)
        )
        await db.commit()

    # Use appropriate emoji based on withdrawal method
    if withdrawal_method == "xrocket":
        method_emoji = EMOJI['xrocket']
        method_name = "xRocket"
    else:
        method_emoji = EMOJI['cryptobot']
        method_name = "CryptoBot / xRocket"

    await callback_query.message.edit_text(
        text=(
            f"{EMOJI['wintdraw']} <b>Заявка на вывод {amount:.2f} {method_emoji} {method_name} передана в обработку\n\n"
            f"{EMOJI['info']} <i>Администратор рассмотрит вашу заявку в ближайшее время</i></b>"
        ),
        parse_mode="HTML",
        reply_markup=back_keyboard
    )

    await notify_admin_about_withdraw(callback_query.bot, user_id, amount, callback_query.from_user, withdrawal_method)

    await state.clear()
    await callback_query.answer()


@dp.callback_query(F.data == 'cancel_withdraw')
async def cancel_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer(
            "Тех. Работы\n\nПопробуйте немного позже",
            show_alert=True
        )
        return

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Главное меню",
                    callback_data="backk"
                )
            ]
        ]
    )

    await callback_query.message.edit_text(
        text=f"{EMOJI['no']} <b>Вывод отменен</b>",
        parse_mode="HTML",
        reply_markup=back_keyboard
    )

    await state.clear()
    await callback_query.answer()


async def notify_admin_about_withdraw(bot: Bot, user_id: int, amount: float, user: types.User, withdrawal_method: str = "cryptobot"):
    admin_id = ADMIN_ID
    """Отправляет уведомление админу о новом выводе с подробной статистикой, включая рефов"""


    row = await get_user_profile(user_id)

    if row:
        balance = row["balance"]
        first_name = row["first_name"] or user.first_name
        last_name = row["last_name"] or user.last_name
        username = row["username"] or user.username
        bets = row["bets"]
        games = row["games"]
        winrate = row["winrate"]
        max_win = row["max_win"]
        coefficient = row["max_koefficient"]
        wintdraw = row["wintdraw"]
        deposits = row["deposits"]
        amount_wins = row["amount_wins"]
        amount_loses = row["amount_loses"]
        invited = row["invited"] or 0
        invited_profit = row["invited_profit"] or 0
        wintdraw_ref = row["wintdraw_ref"] or 0
    else:
        balance = 0
        first_name = user.first_name
        last_name = user.last_name
        username = user.username
        bets = games = winrate = max_win = coefficient = wintdraw = deposits = amount_wins = amount_loses = 0
        invited = invited_profit = wintdraw_ref = 0

    profit = round(amount_wins - amount_loses, 2)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"


    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Одобрить", callback_data=f"admin_approve_{user_id}_{amount}",
                                     icon_custom_emoji_id="5260416304224936047"),
                InlineKeyboardButton(text="Отклонить", callback_data=f"admin_reject_{user_id}_{amount}",
                                     icon_custom_emoji_id="5260342697075416641")
            ]
        ]
    )

    # Calculate fee based on withdrawal method
    if withdrawal_method == "xrocket":
        fee_pct = 1.5
        fee_amount = amount * 0.015
        method_emoji = EMOJI['xrocket']
        method_name = "xRocket"
    else:
        fee_pct = 3.0
        fee_amount = amount * 0.03
        method_emoji = EMOJI['cryptobot']
        method_name = "CryptoBot / xRocket"

    net_amount = amount - fee_amount

    text = (
        f"<b>{EMOJI['add']} Новая заявка на вывод\n\n"
        f"{EMOJI['profile']} Пользователь: {user_info}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['wintdraw']} Сумма запроса: <code>{amount:.2f}$ ({net_amount:.2f}$ после комиссии {fee_pct}%)</code>\n"
        f"{EMOJI['money']} Баланс: <code>{balance:.2f}</code> {EMOJI["dollar"]}\n\n"
        f"{EMOJI['stats']} Статистика пользователя\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {deposits:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['wintdraw']} Выводов: {wintdraw:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {_fa(bets)}{EMOJI['usdt']}\n"
        f"{EMOJI['winrate']} Винрейт: {winrate:.2f}%\n"
        f"{EMOJI['wins']} Выиграно: {amount_wins:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['loses']} Проиграно: {amount_loses:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['profit']} Профит: {profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{coefficient:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {max_win:.2f}{EMOJI["usdt"]}\n\n"
        f"{EMOJI['money']} Реф. баланс: {wintdraw_ref:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['max_win']} Реф. доход: {invited_profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['invited']} Рефералы: {invited} чел.\n"
        f"</blockquote></b>"
    )


    admin_message = await bot.send_message(
        chat_id=admin_id,
        text=text,
        parse_mode="HTML",
        reply_markup=admin_keyboard
    )


    if user_id in withdraw_requests:
        withdraw_requests[user_id]['admin_message_id'] = admin_message.message_id
        withdraw_requests[user_id]['withdrawal_method'] = withdrawal_method




@dp.callback_query(F.data.startswith('admin_approve_'))
async def admin_approve_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    """Админ одобряет вывод"""

    parts = callback_query.data.split('_')
    user_id = int(parts[2])
    amount = float(parts[3])

    # Get withdrawal method from withdraw_requests
    withdrawal_method = "cryptobot"
    if user_id in withdraw_requests:
        withdrawal_method = withdraw_requests[user_id].get('withdrawal_method', 'cryptobot')


    row = await get_user_profile(user_id)

    if row:
        balance = row["balance"]
        first_name = row["first_name"] or ""
        last_name = row["last_name"] or ""
        username = row["username"] or ""
        bets = row["bets"]
        games = row["games"]
        winrate = row["winrate"]
        max_win = row["max_win"]
        coefficient = row["max_koefficient"]
        wintdraw = row["wintdraw"]
        deposits = row["deposits"]
        amount_wins = row["amount_wins"]
        amount_loses = row["amount_loses"]
        invited = row["invited"] or 0
        invited_profit = row["invited_profit"] or 0
        wintdraw_ref = row["wintdraw_ref"] or 0
    else:
        balance = bets = games = winrate = max_win = coefficient = wintdraw = deposits = amount_wins = amount_loses = 0
        invited = invited_profit = wintdraw_ref = 0
        first_name = last_name = username = ""

    profit = round(amount_wins - amount_loses, 2)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"

    # Calculate fee based on withdrawal method
    if withdrawal_method == "xrocket":
        fee_pct = 1.5
        fee_amount = amount * 0.015
        method_emoji = EMOJI['xrocket']
        method_name = "xRocket"
    else:
        fee_pct = 3.0
        fee_amount = amount * 0.03
        method_emoji = EMOJI['cryptobot']
        method_name = "CryptoBot / xRocket"

    net_amount = amount - fee_amount


    text = (
        f"<b>{EMOJI['add']} Новая заявка на вывод\n\n"
        f"{EMOJI['profile']} Пользователь: {user_info}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['wintdraw']} Сумма запроса: <code>{amount:.2f}$ ({net_amount:.2f}$ после комиссии {fee_pct}%)</code>\n"
        f"{EMOJI['money']} Баланс: <code>{balance:.2f}</code> {EMOJI["dollar"]}\n\n"
        f"{EMOJI['stats']} Статистика пользователя\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {deposits:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['wintdraw']} Выводов: {wintdraw:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {_fa(bets)}{EMOJI['usdt']}\n"
        f"{EMOJI['winrate']} Винрейт: {winrate:.2f}%\n"
        f"{EMOJI['wins']} Выиграно: {amount_wins:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['loses']} Проиграно: {amount_loses:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['profit']} Профит: {profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{coefficient:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {max_win:.2f}{EMOJI["usdt"]}\n\n"
        f"{EMOJI['money']} Реф. баланс: {wintdraw_ref:.2f}{EMOJI["usdt"]}\n"
        f" {EMOJI['max_win']} Реф. доход: {invited_profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['invited']} Рефералы: {invited} чел.\n"
        f"</blockquote></b>"
    )


    text += "\n<b>⏳ Ожидание ссылки от админа...</b>\nВведите ссылку для пользователя:"


    await callback_query.message.edit_text(
        text=text,
        parse_mode="HTML"
    )


    await state.update_data(
        user_id=user_id,
        amount=amount,
        admin_message_id=callback_query.message.message_id,
        withdrawal_method=withdrawal_method
    )


    await state.set_state(WithdrawStates.waiting_for_admin_link)
    await callback_query.answer()


@dp.callback_query(F.data.startswith('admin_reject_'))
async def admin_reject_withdraw(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    """Админ отклоняет вывод"""

    parts = callback_query.data.split('_')
    user_id = int(parts[2])
    amount = float(parts[3])

    # Get withdrawal method from withdraw_requests
    withdrawal_method = "cryptobot"
    if user_id in withdraw_requests:
        withdrawal_method = withdraw_requests[user_id].get('withdrawal_method', 'cryptobot')

    row = await get_user_profile(user_id)

    if row:
        balance = row["balance"]
        first_name = row["first_name"] or ""
        last_name = row["last_name"] or ""
        username = row["username"] or ""
        bets = row["bets"]
        games = row["games"]
        winrate = row["winrate"]
        max_win = row["max_win"]
        coefficient = row["max_koefficient"]
        wintdraw = row["wintdraw"]
        deposits = row["deposits"]
        amount_wins = row["amount_wins"]
        amount_loses = row["amount_loses"]
        invited = row["invited"] or 0
        invited_profit = row["invited_profit"] or 0
        wintdraw_ref = row["wintdraw_ref"] or 0
    else:
        balance = bets = games = winrate = max_win = coefficient = wintdraw = deposits = amount_wins = amount_loses = 0
        invited = invited_profit = wintdraw_ref = 0
        first_name = last_name = username = ""

    profit = round(amount_wins - amount_loses, 2)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"

    # Calculate fee based on withdrawal method
    if withdrawal_method == "xrocket":
        fee_pct = 1.5
        fee_amount = amount * 0.015
        method_emoji = EMOJI['xrocket']
        method_name = "xRocket"
    else:
        fee_pct = 3.0
        fee_amount = amount * 0.03
        method_emoji = EMOJI['cryptobot']
        method_name = "CryptoBot / xRocket"

    net_amount = amount - fee_amount


    text = (
        f"<b>{EMOJI['add']} Новая заявка на вывод\n\n"
        f"{EMOJI['profile']} Пользователь: {user_info}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['wintdraw']} Сумма запроса: <code>{amount:.2f}$ ({net_amount:.2f}$ после комиссии {fee_pct}%)</code>\n"
        f"{EMOJI['money']} Баланс: <code>{balance:.2f}</code> {EMOJI["dollar"]}\n\n"
        f"{EMOJI['stats']} Статистика пользователя\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {deposits:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['wintdraw']} Выводов: {wintdraw:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {_fa(bets)}{EMOJI['usdt']}\n"
        f"{EMOJI['winrate']} Винрейт: {winrate:.2f}%\n"
        f"{EMOJI['wins']} Выиграно: {amount_wins:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['loses']} Проиграно: {amount_loses:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['profit']} Профит: {profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{coefficient:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {max_win:.2f}{EMOJI["usdt"]}\n\n"
        f"{EMOJI['money']} Реф. баланс: {wintdraw_ref:.2f}{EMOJI["usdt"]}\n"
        f" {EMOJI['max_win']} Реф. доход: {invited_profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['invited']} Рефералы: {invited} чел.\n"
        f"</blockquote></b>"
    )


    await callback_query.message.edit_text(
        text=text + f"\n<b>{EMOJI['krest']} Вывод отклонен</b>",
        parse_mode="HTML"
    )


    if user_id in withdraw_requests:
        del withdraw_requests[user_id]

    await callback_query.answer("Вывод отклонен")


@dp.message(WithdrawStates.waiting_for_admin_link)
async def process_admin_link(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    """Обработка ссылки от админа"""
    data = await state.get_data()
    user_id = data.get("user_id")
    amount = data.get("amount")
    admin_message_id = data.get("admin_message_id")

    link = message.text.strip()


    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute("""
            UPDATE users 
            SET wintdraw = wintdraw + ? 
            WHERE user_id = ?
        """, (amount, user_id))
        await db.commit()


    try:
        await message.delete()
    except:
        pass


    row = await get_user_profile(user_id)

    if row:
        balance = row["balance"]
        first_name = row["first_name"] or ""
        last_name = row["last_name"] or ""
        username = row["username"] or ""
        bets = row["bets"]
        games = row["games"]
        winrate = row["winrate"]
        max_win = row["max_win"]
        coefficient = row["max_koefficient"]
        wintdraw = row["wintdraw"]
        deposits = row["deposits"]
        amount_wins = row["amount_wins"]
        amount_loses = row["amount_loses"]
        invited = row["invited"] or 0
        invited_profit = row["invited_profit"] or 0
        wintdraw_ref = row["wintdraw_ref"] or 0
    else:
        balance = bets = games = winrate = max_win = coefficient = wintdraw = deposits = amount_wins = amount_loses = 0
        invited = invited_profit = wintdraw_ref = 0
        first_name = last_name = username = ""

    profit = round(amount_wins - amount_loses, 2)


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"


    text = (
        f"<b>{EMOJI['add']} Новая заявка на вывод\n\n"
        f"{EMOJI['profile']} Пользователь: {user_info}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['wintdraw']} Сумма запроса: <code>{amount:.2f}$ ({amount * 0.957:.2f}$)</code>\n"
        f"{EMOJI['money']} Баланс: <code>{balance:.2f}</code> {EMOJI["dollar"]}\n\n"
        f"{EMOJI['stats']} Статистика пользователя\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {deposits:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['wintdraw']} Выводов: {wintdraw:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {_fa(bets)}{EMOJI['usdt']}\n"
        f"{EMOJI['winrate']} Винрейт: {winrate:.2f}%\n"
        f"{EMOJI['wins']} Выиграно: {amount_wins:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['loses']} Проиграно: {amount_loses:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['profit']} Профит: {profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{coefficient:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {max_win:.2f}{EMOJI["usdt"]}\n\n"
        f"{EMOJI['money']} Реф. баланс: {wintdraw_ref:.2f}{EMOJI["usdt"]}\n"
        f" {EMOJI['max_win']} Реф. доход: {invited_profit:.2f}{EMOJI["usdt"]}\n"
        f"{EMOJI['invited']} Рефералы: {invited} чел.\n"
        f"</blockquote>\n"
        f"{EMOJI['da']} Вывод одобрен!\n"
        f"{EMOJI['link2']} Ссылка: {link}</b>"
    )


    try:
        await message.bot.edit_message_text(
            chat_id=ADMIN_ID,
            message_id=admin_message_id,
            text=text,
            parse_mode="HTML"
        )
    except:
        pass


    user_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Активировать чек", url=link, style="success",
                                  icon_custom_emoji_id="5431647832748612816")]
        ]
    )

    try:
        await message.bot.send_message(
            chat_id=user_id,
            text=f"<b>{EMOJI['galka']} Ваша заявка на вывод {fmt_cash(amount, 'usdt')} одобрена!\n\n"
                 f"{EMOJI['link']} Ссылка для получения средств:</b>",
            parse_mode="HTML",
            reply_markup=user_keyboard
        )
    except:
        pass


    row = await get_user_full(user_id)

    if row:
        (
            balance, bonusbalance, league, wins, games, bets,
            reg_date, winrate, xp, first_name, last_name
        ) = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0


    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""


    progress_percentage = calculate_progress_percentage(current_xp, current_league_xp, next_league_xp)
    progress_bar = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    if next_league_key:
        xp_text = f"{fmt_xp(current_xp)}/{fmt_xp(next_league_xp)} "
        progress_display = f"{current_league_emoji} {current_league_display} {EMOJI['right']} {next_league_emoji} {next_league_display}"
    else:
        xp_text = f"{fmt_xp(current_xp)}/♾️ "
        progress_display = f"{current_league_display} (Максимальная лига)"


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"


    row = await get_user_full(user_id)

    if row:
        (
            balance, bonusbalance, league, wins, games, bets,
            reg_date, winrate, xp, first_name, last_name
        ) = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0


    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

    admin_msg = await message.bot.send_photo(
        chat_id=FORWARD_ID,
        photo=PHOTO_WITHDRAW,  
        caption=(
            f"{EMOJI['gift']} <b>Успешный вывод средств!\n\n"
            f"{EMOJI['user']} Игрок: {user_info}\n"
            f"⤷ {EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]\n\n"
            f"{EMOJI['money']} Сумма {amount:.2f} {EMOJI['usdt']} отправлена на счёт {EMOJI['cryptobot']} Cryptobot\n<blockquote><b>{EMOJI['cat']} Хорошо поиграли!</b></blockquote></b>"
        ),
        parse_mode="HTML"
    )

    try:
        await message.bot.forward_message(
            chat_id=CHANNEL_ID,
            from_chat_id=FORWARD_ID,
            message_id=admin_msg.message_id
        )
    except Exception as e:
        print(f"Forward to channel error: {e}")


    if user_id in withdraw_requests:
        del withdraw_requests[user_id]


    await state.clear()


@dp.callback_query(F.data == 'withdrawal')
async def withdrawal(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await save_user(callback_query.from_user)
    user_id = callback_query.from_user.id
    stats_keyboard = create_stats_keyboard()

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT balance FROM users WHERE user_id = ? """, (user_id,)) as cursor:
            user = await cursor.fetchone()

    if not user:
        await callback_query.answer("❌ Зарегистрируйтесь [/start]", show_alert=True)
        return

    try:

        await callback_query.message.delete()


        await callback_query.answer()

    except Exception as e:
        pass

    balance = user["balance"]
    ucur = await user_currency(user_id)

    caption = (
        f"<b>{EMOJI['deposit']} Выберите способ вывода</b>\n\n"
        f"{EMOJI['xrocket']} <b>xRocket</b>\n"
        f"   <b>—</b> Мин: {fmt_cash(0.5, ucur)} Макс: {fmt_cash(10000, ucur)}\n\n"
        f"{EMOJI['cryptobot']} <b>CryptoBot</b>\n"
        f"   <b>—</b> Мин: {fmt_cash(0.5, ucur)} Макс: {fmt_cash(10000, ucur)}\n\n"
        f"{EMOJI['starsgold']} <b>Stars</b>\n"
        f"   <b>—</b> Мин: {fmt_cash(0.75, 'stars')} Макс: {fmt_cash(1500, 'stars')}\n\n"
        f"{EMOJI['sbp']} <b>СБП</b>\n"
        f"   <b>—</b> Временно не работает\n\n"
        f"{EMOJI['money']} Баланс: {fmt_cash(balance, ucur)}</b>"
    )


    sent_message = await bot.send_message(
        chat_id=callback_query.message.chat.id,
        text=caption,
        reply_markup=create_withdraw_keyboard(),
        parse_mode='HTML'
    )

    await state.update_data(
        withdrawal_message_id=sent_message.message_id
    )

    await _register_main_msg(user_id, sent_message.message_id)


@dp.callback_query(F.data == 'stats')
async def back1(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await save_user(callback_query.from_user)
    user_id = callback_query.from_user.id
    stats_keyboard = create_stats_keyboard()

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT 
                bets,
                games,
                winrate,
                max_win,
                wintdraw,
                deposits, 
                max_koefficient,
                amount_wins,
                amount_loses
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

    if not user:
        await callback_query.answer("❌ Статистика не найдена", show_alert=True)
        return

    bets = user["bets"]
    games = user["games"]
    winrate = user["winrate"]
    max_win = user["max_win"]
    coefficient = user["max_koefficient"]
    wintdraw = user["wintdraw"]
    deposits = user["deposits"]
    amount_wins = user["amount_wins"]
    amount_loses = user["amount_loses"]
    profit = round(amount_wins - amount_loses, 2)
    ucur = await user_currency(user_id)

    caption = (
        f"<b>{EMOJI['stats']} Статистика\n\n"
        f"<blockquote>"
        f"{EMOJI['deposit']} Пополнений: {fmt_cash(deposits, ucur)}\n"
        f"{EMOJI['wintdraw']} Выводов: {fmt_cash(wintdraw, ucur)}\n\n"
        f"{EMOJI['game']} Сыграно игр: {games}\n"
        f"{EMOJI['turnover']} Оборот: {fmt_cash(bets, ucur)}\n"
        f"{EMOJI['winrate']} Винрейт: {winrate:.2f}%\n\n"
        f"{EMOJI['wins']} Выиграно: {fmt_cash(amount_wins, ucur)}\n"
        f"{EMOJI['loses']} Проиграно: {fmt_cash(amount_loses, ucur)}\n"
        f"{EMOJI['profit']} Профит: {fmt_cash(profit, ucur)}\n\n"
        f"{EMOJI['rocket2']} Макс. коэффициент: x{coefficient:.2f}\n"
        f"{EMOJI['max_win']} Макс. выигрыш: {fmt_cash(max_win, ucur)}\n"
        f"</blockquote></b>"
    )


    await callback_query.message.delete()


    sent_message = await bot.send_message(
        chat_id=callback_query.message.chat.id,
        text=caption,
        reply_markup=stats_keyboard,
        parse_mode='HTML'
    )
    await _register_main_msg(user_id, sent_message.message_id)


@dp.message(F.text.lower().in_(['стат', 'статс', 'stat', 'stats']))
async def show_stats_no_buttons(message: Message):
    if not await is_bot_active():
        return
    await save_user(message.from_user)
    user_id = message.from_user.id

    first_name = message.from_user.first_name or "Аноним"
    user_id_stat = message.from_user.id

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT bets, games, winrate, max_win, wintdraw, deposits,
                   max_koefficient, amount_wins, amount_loses, wins, loses
            FROM users WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

        async with db.execute("""
            SELECT game_type, COUNT(*) as cnt FROM game_results_log
            WHERE user_id = ? GROUP BY game_type ORDER BY cnt DESC LIMIT 1
        """, (user_id,)) as cur:
            fav = await cur.fetchone()

    if not user:
        await message.answer("<b>❌ Статистика не найдена</b>", parse_mode="HTML")
        return

    bets = user["bets"] or 0
    games = user["games"] or 0
    winrate = user["winrate"] or 0
    max_win = user["max_win"] or 0
    mk = user["max_koefficient"] or 0
    wd = user["wintdraw"] or 0
    dep = user["deposits"] or 0
    aw = user["amount_wins"] or 0
    al = user["amount_loses"] or 0
    wins = user["wins"] or 0
    loses = user["loses"] or 0
    profit = round(aw - al, 2)
    fav_game = fav["game_type"] if fav else "—"
    ucur = await user_currency(user_id)

    caption = (
        f"<b>{EMOJI['stats']} Статистика — <a href='tg://user?id={user_id_stat}'>{first_name}</a></b>\n\n"
        f"<b><blockquote>"
        f"{EMOJI['deposit']} Финансы:\n"
        f"  ├ Пополнений: {fmt_cash(dep, ucur)}\n"
        f"  └ Выводов: {fmt_cash(wd, ucur)}\n\n"
        f"{EMOJI['game']} Игры:\n"
        f"  ├ Сыграно: {games}\n"
        f"  ├ Оборот: {fmt_cash(bets, ucur)}\n"
        f"  ├ Побед: {wins} • Поражений: {loses}\n"
        f"  ├ Винрейт: {winrate:.2f}%\n"
        f"  └ Любимая игра: {fav_game}\n\n"
        f"{EMOJI['wins']} Выиграно: {fmt_cash(aw, ucur)}\n"
        f"{EMOJI['loses']} Проиграно: {fmt_cash(al, ucur)}\n"
        f"{EMOJI['profit']} Профит: {fmt_cash(profit, ucur)}\n\n"
        f"{EMOJI['rocket2']} Рекорды:\n"
        f"  ├ Макс. коэффициент: x{mk:.2f}\n"
        f"  └ Макс. выигрыш: {fmt_cash(max_win, ucur)}\n"
        f"</blockquote></b>"
    )

    await message.answer(text=caption, parse_mode="HTML", disable_web_page_preview=True)



def create_top_keyboard(active_sort="turnover", active_period="all", user_id=None, show_back=True, shrx=False, funs=False):
    def _tbtn(label, active, cb):
        return InlineKeyboardButton(
            text=mark(label, active),
            style="success" if active else None,
            callback_data=cb
        )

    keyboard_rows = [
        [
            _tbtn("оборот", active_sort == "turnover", f"top_sort_turnover_{user_id}"),
            _tbtn("игры", active_sort == "games_count", f"top_sort_games_count_{user_id}"),
            _tbtn("выигрыш", active_sort == "max_win", f"top_sort_max_win_{user_id}"),
            _tbtn("коэфф", active_sort == "max_multiplier", f"top_sort_max_multiplier_{user_id}"),
        ],
        [
            _tbtn("все время", active_period == "all", f"top_period_all_{user_id}"),
            _tbtn("сегодня", active_period == "day", f"top_period_day_{user_id}"),
            _tbtn("неделя", active_period == "week", f"top_period_week_{user_id}"),
            _tbtn("месяц", active_period == "month", f"top_period_month_{user_id}"),
        ],
        [
            InlineKeyboardButton(
                text=mark("SHARX", shrx),
                style="primary" if shrx else None,
                callback_data=f"top_sort_shrx_{user_id}",
                icon_custom_emoji_id="5291970372386707834"
            ),
            InlineKeyboardButton(
                text=mark("FUNS", funs),
                style="primary" if funs else None,
                callback_data=f"top_sort_funs_{user_id}",
                icon_custom_emoji_id="5395765764697369708"
            ),
        ],
    ]


    if show_back:
        keyboard_rows.append(
            [InlineKeyboardButton(text="Назад", callback_data=f"back", icon_custom_emoji_id="5258236805890710909")])

    return InlineKeyboardMarkup(inline_keyboard=keyboard_rows)



@dp.message(lambda m: m.text and m.text.lower() in {"топ", "т", "top", "t"})
@dp.callback_query(F.data == "top")
async def show_top(event, state: FSMContext):
    if not await is_bot_active():
        if isinstance(event, CallbackQuery):
            await event.answer(
                "Тех. Работы\n\nПопробуйте немного позже",
                show_alert=True
            )
        return

    if isinstance(event, types.Message):
        user = event.from_user
        user_id = user.id
        chat_id = event.chat.id
        reply_to = event.message_id
        opened_via_command = True  
    elif isinstance(event, types.CallbackQuery):
        user = event.from_user
        user_id = user.id
        chat_id = event.message.chat.id
        reply_to = None
        opened_via_command = False  

        try:
            await _cleanup_user_msgs(chat_id, user_id)
        except Exception:
            pass
        try:
            await event.message.delete()
        except Exception:
            pass
    else:
        return  


    await save_user(user)


    await state.update_data(
        top_owner=user_id,
        top_sort="turnover",
        top_period="all",
        top_shrx=False,
        top_funs=False,
        top_opened_via_command=opened_via_command
    )


    top_users = await get_top_users(sort_by="turnover", period="all")
    text = render_top_text(top_users, sort_by="turnover",
                           ucur=await user_currency(event.from_user.id))


    show_back_button = not opened_via_command


    new_msg = await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=create_top_keyboard(
            active_sort="turnover",
            active_period="all",
            user_id=user_id,
            show_back=show_back_button,
            shrx=False,
            funs=False
        ),
        parse_mode="HTML",
        reply_to_message_id=reply_to
    )
    await state.update_data(main_msg_id=new_msg.message_id)
    await _register_main_msg(user_id, new_msg.message_id)


    if isinstance(event, types.CallbackQuery):
        await event.answer()


def _fmt_jackpot_time(seconds: int) -> str:
    """Форматирует секунды в '6д 2ч 36м' или '45м'."""
    if seconds <= 0:
        return "Розыгрыш!"
    d = seconds // 86400
    h = (seconds % 86400) // 3600
    m = (seconds % 3600) // 60
    parts = []
    if d > 0:
        parts.append(f"{d}д")
    if h > 0:
        parts.append(f"{h}ч")
    if m > 0 or not parts:
        parts.append(f"{m}м")
    return " ".join(parts)


def _jackpot_time_bar(elapsed: int) -> str:
    """Прогресс-бар джекпота с премиум-эмодзи на основе времени."""
    total = JACKPOT_DURATION
    clamped = min(max(elapsed, 0), total)
    pct = int(clamped * 100 / total) if total > 0 else 100

    START = '<tg-emoji emoji-id="5204180686805700616">🔹</tg-emoji>'
    MID_EMPTY = '<tg-emoji emoji-id="5204187734847030429">⬜</tg-emoji>'
    MID_HALF = '<tg-emoji emoji-id="5204242465615283272">🌓</tg-emoji>'
    MID_FULL = '<tg-emoji emoji-id="5204274106639356239">🟩</tg-emoji>'
    END_EMPTY = '<tg-emoji emoji-id="5204094160394554517">⚪</tg-emoji>'
    END_FULL = '<tg-emoji emoji-id="5204039236352775137">🏆</tg-emoji>'

    segments = 10
    filled_segments = pct // 10
    has_half = (pct % 10) >= 5

    if filled_segments >= segments:
        return START + (MID_FULL * (segments - 2)) + END_FULL

    parts = [START]
    for i in range(1, segments - 1):
        if i < filled_segments:
            parts.append(MID_FULL)
        elif i == filled_segments and has_half:
            parts.append(MID_HALF)
        else:
            parts.append(MID_EMPTY)

    if filled_segments >= segments - 1:
        parts.append(END_FULL)
    else:
        parts.append(END_EMPTY)

    return "".join(parts)


@dp.callback_query(F.data == "jackpot")
async def show_jackpot(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback.from_user.id
    data = await state.get_data()
    jp_currency = data.get("jp_currency", "real")

    rnd = await get_active_jackpot_round(jp_currency)

    ucur = await user_currency(user_id)
    jp_stars = jp_currency == "real" and ucur == "stars"
    jp_emoji = {"real": EMOJI['stars'] if jp_stars else EMOJI['usdt'],
                "shrx": EMOJI['SHARX'], "funs": EMOJI['funs']}.get(jp_currency, "")
    jfmt = (lambda v: fmt_amount(v / USD_PER_STAR, False)) if jp_stars else _fa

    label = JACKPOT_CURRENCIES.get(jp_currency, jp_currency)
    turnover = 0
    my_turnover = 0
    my_chance = 0
    has_bio = False
    has_bet = False

    try:
        chat = await bot.get_chat(user_id)
        about = chat.bio
        has_bio = has_duckwin_name(about)
    except Exception:
        has_bio = False

    if rnd:
        now = int(time.time())
        pool = rnd["total_pool"]
        participants = rnd["participants_count"]
        turnover = rnd["total_turnover"]
        ended_at = rnd["ended_at"]
        started_at = rnd["started_at"]

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT turnover FROM jackpot_participants WHERE round_id = ? AND user_id = ?",
                (rnd["id"], user_id)
            ) as cur:
                row = await cur.fetchone()
                if row:
                    my_turnover = row["turnover"]
                    has_bet = True
                    my_chance = (my_turnover / turnover * 100) if turnover > 0 else 0

        if started_at and started_at > 0 and ended_at and ended_at > started_at:
            elapsed = max(0, now - started_at)
            bar = _jackpot_time_bar(elapsed)
            remaining = max(0, ended_at - now)
            time_text = _fmt_jackpot_time(remaining)
        else:
            bar = _jackpot_time_bar(0)
            time_text = _fmt_jackpot_time(JACKPOT_DURATION)

        participating = has_bio and has_bet
        if participating:
            status_text = f"{EMOJI['galka']} <b>Вы участвуете!</b> Шанс: {my_chance:.1f}%"
        else:
            missing = []
            if not has_bet:
                missing.append("1 игра")
            if not has_bio:
                missing.append("приписка в био")
            status_text = (
                f"{EMOJI['krest']} <b>Вы не участвуете</b>\n"
                f"Нужно: {', '.join(missing)} для участия!"
            )

        bio_line = "" if has_bio else (
            f"<blockquote><code>@SharkW1ns — free case every day!</code></blockquote>"
        )

        caption = (
            f"<b>{EMOJI['jackpot']} Еженедельный джекпот</b>\n\n"
            f"{EMOJI['money']} <b>Банк:</b> <code>{jfmt(pool)}</code> {jp_emoji}\n"
            f"{bar} {EMOJI['gift']}\n"
            f"<b>До розыгрыша:</b> {time_text}\n\n"
            f"<b>├ Общий оборот:</b> <code>{jfmt(turnover)}</code> {jp_emoji}\n"
            f"<b>├ Мой оборот:</b> <code>{jfmt(my_turnover)}</code> {jp_emoji}\n"
            f"<b>└ Шанс:</b> {my_chance:.1f}%\n\n"
            f"{status_text}\n"
            f"{bio_line}"
        )
    else:
        bar = _jackpot_time_bar(0)
        participating = has_bio
        if participating:
            status_text = f"{EMOJI['galka']} <b>Био готово!</b> Сделайте первую ставку"
        else:
            status_text = (
                f"{EMOJI['krest']} <b>Вы не участвуете</b>\n"
                f"Нужно: 1 игра, приписка в био для участия!"
            )

        bio_line = "" if has_bio else (
            f"<blockquote><code>@SharkW1ns — free case every day!</code></blockquote>"
        )

        caption = (
            f"<b>{EMOJI['jackpot']} Еженедельный джекпот</b>\n\n"
            f"{EMOJI['money']} <b>Банк:</b> <code>0.00</code> {jp_emoji}\n"
            f"{bar} {EMOJI['gift']}\n"
            f"<b>До розыгрыша:</b> {_fmt_jackpot_time(JACKPOT_DURATION)}\n\n"
            f"<b>├ Общий оборот:</b> <code>0.00</code> {jp_emoji}\n"
            f"<b>├ Мой оборот:</b> <code>0.00</code> {jp_emoji}\n"
            f"<b>└ Шанс:</b> 0.0%\n\n"
            f"{status_text}\n"
            f"{bio_line}"
        )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Проверить участие", callback_data="jackpot_check_participation")],
        [
            InlineKeyboardButton(
                text="SHARX",
                callback_data="jackpot_cur_shrx",
                style="primary" if jp_currency == "shrx" else None,
                icon_custom_emoji_id="5291970372386707834"
            ),
            InlineKeyboardButton(
                text="FUNS",
                callback_data="jackpot_cur_funs",
                style="primary" if jp_currency == "funs" else None,
                icon_custom_emoji_id="5395765764697369708"
            ),
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="backk", icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text="Правила", callback_data="jackpot_rules"),
        ],
    ])

    try:
        await callback.message.edit_text(caption, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        try:
            await callback.message.delete()
        except Exception:
            pass
        new_msg = await callback.message.answer(caption, parse_mode="HTML", reply_markup=keyboard)
        await _register_main_msg(callback.from_user.id, new_msg.message_id)

    await callback.answer()


@dp.callback_query(F.data.startswith("jackpot_cur_"))
async def jackpot_currency_toggle(callback: CallbackQuery, state: FSMContext):
    currency = callback.data.split("_")[-1]
    data = await state.get_data()
    current = data.get("jp_currency", "real")
    new_currency = "real" if current == currency else currency
    await state.update_data(jp_currency=new_currency)
    await show_jackpot(callback, state)


@dp.callback_query(F.data == "jackpot_check_participation")
async def jackpot_check_participation(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    data = await state.get_data()
    jp_currency = data.get("jp_currency", "real")

    rnd = await get_active_jackpot_round(jp_currency)
    if not rnd:
        await callback.answer("Активного раунда нет", show_alert=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT turnover, contribution FROM jackpot_participants WHERE round_id = ? AND user_id = ?",
            (rnd["id"], user_id)
        ) as cur:
            row = await cur.fetchone()

    if row:
        label = JACKPOT_CURRENCIES.get(jp_currency, jp_currency)
        total_turnover = rnd["total_turnover"]
        chance = (row["turnover"] / total_turnover * 100) if total_turnover > 0 else 0
        await callback.answer(
            f"✅ Вы участвуете!\n"
            f"Оборот: {row['turnover']:.2f} {label}\n"
            f"Взнос: {row['contribution']:.4f} {label}\n"
            f"Шанс: {chance:.1f}%",
            show_alert=True
        )
    else:
        await callback.answer("❌ Вы пока не участвуете.\nСделайте ставку!", show_alert=True)


@dp.callback_query(F.data == "jackpot_rules")
async def handle_jackpot_rules(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    rules_text = (
        f"<b>{EMOJI['jackpot']} Еженедельный джекпот — Правила</b>\n\n"
        f"<b>Каждую неделю проводится розыгрыш банка джекпота.</b>\n\n"
        f"<b>Как участвовать:</b>\n"
        f"1. Сделайте хотя бы 1 ставку в любой игре\n"
        f"2. Установите <code>био</code> с текстом:\n"
        f"<code>@SharkW1ns — free case every day!</code>\n\n"
        f"<b>Как начисляются взносы:</b>\n"
        f"• 1.5% от каждой ставки идёт в банк\n"
        f"• В оборот идут все проигрыши\n"
        f"• Выигрыши с коэффициентом ≥1.35x тоже считаются\n\n"
        f"<b>Розыгрыш:</b>\n"
        f"• Проходит каждые 7 дней\n"
        f"• Победитель определяется случайно\n"
        f"• Шанс пропорционален вашему обороту\n"
        f"• Выигрыш начисляется в ту же валюту\n\n"
        f"<b>Валюты:</b> USDT, SHARX, FUNS — отдельные банки\n"
        f"<b>{EMOJI['info']} Удачи!</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Назад", callback_data="jackpot", icon_custom_emoji_id="5258236805890710909")],
    ])

    try:
        await callback.message.edit_text(rules_text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        try:
            await callback.message.delete()
        except Exception:
            pass
        new_msg = await callback.message.answer(rules_text, parse_mode="HTML", reply_markup=keyboard)
        await _register_main_msg(callback.from_user.id, new_msg.message_id)

    await callback.answer()


@dp.message(lambda m: m.text and m.text.lower() in {"джекпот", "jackpot", "/jackpot"})
async def jackpot_command(message: types.Message, state: FSMContext):
    if not await is_bot_active():
        return
    await state.update_data(jp_currency="real")
    callback = CallbackQuery(
        id="0", from_user=message.from_user, chat_instance="0",
        message=message, data="jackpot", bot=message.bot
    )
    await show_jackpot(callback, state)


@dp.message(lambda m: m.text and m.text.lower() in {"stats_sharx", "/stats_sharx"})
async def stats_sharx_command(message: types.Message):
    if not await is_bot_active():
        await message.reply("Тех. Работы\n\nПопробуйте немного позже")
        return

    if not is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет прав для использования этой команды.")
        return

    status_msg = await message.answer(f"{EMOJI['stats']} <b>Собираю статистику SHARX...</b>", parse_mode="HTML")

    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute("""
                SELECT
                    COUNT(*) as total_users,
                    SUM(CASE WHEN shrx_balance > 0 THEN 1 ELSE 0 END) as users_with_shrx,
                    SUM(shrx_balance) as total_shrx,
                    MAX(shrx_balance) as max_shrx,
                    SUM(total_shrx_earned) as total_earned,
                    SUM(shrx_games) as total_games,
                    SUM(shrx_wins) as total_wins,
                    SUM(shrx_losses) as total_losses,
                    SUM(shrx_bets) as total_bets,
                    MAX(shrx_max_win) as record_win,
                    MAX(shrx_max_coeff) as record_mult,
                    SUM(shrx_amount_wins) as total_won,
                    SUM(shrx_amount_loses) as total_lost
                FROM users
            """)
            row = await cursor.fetchone()

            total_users = row[0] or 0
            users_with_shrx = row[1] or 0
            total_shrx = row[2] or 0
            max_shrx = row[3] or 0
            total_earned = row[4] or 0
            total_games = row[5] or 0
            total_wins = row[6] or 0
            total_losses = row[7] or 0
            total_bets = row[8] or 0
            record_win = row[9] or 0
            record_mult = row[10] or 0
            total_won = row[11] or 0
            total_lost = row[12] or 0

            one_day_ago = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')

            cursor = await db.execute(
                "SELECT COUNT(*) FROM users WHERE registration_date >= ?",
                (one_day_ago,)
            )
            new_users_1d = (await cursor.fetchone())[0] or 0

            cursor = await db.execute(
                "SELECT COUNT(*) FROM users WHERE last_bet_update >= ?",
                (one_day_ago,)
            )
            active_1d = (await cursor.fetchone())[0] or 0

            cursor = await db.execute("""
                SELECT user_id, username, first_name, shrx_balance, league
                FROM users WHERE shrx_balance > 0
                ORDER BY shrx_balance DESC LIMIT 10
            """)
            top_shrx = await cursor.fetchall()

        winrate = (total_wins / (total_wins + total_losses) * 100) if (total_wins + total_losses) > 0 else 0
        avg_bet = (total_bets / total_games) if total_games > 0 else 0
        avg_shrx = (total_shrx / users_with_shrx) if users_with_shrx > 0 else 0

        d = EMOJI.get('SHARX', '💎')
        msg = f"{EMOJI['stats']} <b>СТАТИСТИКА SHARX</b>\n\n"

        msg += f"{EMOJI['profile']} <b>ПОЛЬЗОВАТЕЛИ:</b>\n"
        msg += f"• Всего пользователей: <code>{total_users:,}</code>\n"
        msg += f"• Новых за сутки: <code>{new_users_1d:,}</code>\n"
        msg += f"• Игроков за сутки: <code>{active_1d:,}</code>\n"
        msg += f"• С балансом SHARX: <code>{users_with_shrx:,}</code>\n\n"

        msg += f"{EMOJI['money']} <b>ФИНАНСЫ:</b>\n"
        msg += f"• Общий баланс SHARX: <code>{total_shrx:,.2f}</code>\n"
        msg += f"• Средний баланс: <code>{avg_shrx:,.2f}</code>\n"
        msg += f"• Самый большой баланс: <code>{max_shrx:,.2f}</code>\n"
        msg += f"• Заработано: <code>{total_earned:,.2f}</code>\n"
        total_issued = total_earned + 100 * total_users
        msg += f"• Всего выдано (с регистрацией): <code>{total_issued:,.2f}</code>\n\n"

        msg += f"{EMOJI['game']} <b>ИГРЫ:</b>\n"
        msg += f"• Всего игр: <code>{total_games:,}</code>\n"
        msg += f"• Оборот: <code>{total_bets:,.2f}</code> {d}\n"
        msg += f"• Побед: <code>{total_wins:,}</code>\n"
        msg += f"• Поражений: <code>{total_losses:,}</code>\n"
        msg += f"• Винрейт: <code>{winrate:.1f}%</code>\n"
        msg += f"• Средняя ставка: <code>{avg_bet:,.2f}</code> {d}\n"
        msg += f"• Выиграно: <code>{total_won:,.2f}</code> {d}\n"
        msg += f"• Проиграно: <code>{total_lost:,.2f}</code> {d}\n"
        shrx_profit = total_won - total_lost
        msg += f"• Профит: <code>{shrx_profit:+,.2f}</code> {d}\n"
        if total_bets > 0:
            rtp = (total_bets + total_won - total_lost) / total_bets * 100
            msg += f"• RTP: <code>{rtp:.1f}%</code>\n"
        msg += f"• Рекордный выигрыш: <code>{record_win:,.2f}</code> {d}\n"
        msg += f"• Рекордный множитель: <code>x{record_mult:,.2f}</code>\n\n"

        if top_shrx:
            msg += f"{EMOJI['rocket2']} <b>ТОП-10 ПО БАЛАНСУ SHARX:</b>\n"
            for i, (uid, uname, fname, bal, league) in enumerate(top_shrx, 1):
                name = uname or fname or f"ID: {uid}"
                lg = get_league_display_name(normalize_league_name(league))
                le = get_league_emoji(normalize_league_name(league))
                msg += f"{i}. {name}: <code>{bal:,.2f} </code>{d} ({le} {lg})\n"
            msg += "\n"

        msg += f"{EMOJI['info']} <i>Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}</i>"

        await status_msg.edit_text(msg, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Ошибка при сборе статистики SHARX: {e}")
        await status_msg.edit_text(
            f"{EMOJI['krest']} <b>Ошибка при сборе статистики:</b>\n<code>{str(e)}</code>",
            parse_mode="HTML"
        )


@dp.message(lambda m: m.text and m.text.lower() in {"stats_funs", "/stats_funs"})
async def stats_funs_command(message: types.Message):
    if not await is_bot_active():
        await message.reply("Тех. Работы\n\nПопробуйте немного позже")
        return

    if not is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет прав для использования этой команды.")
        return

    status_msg = await message.answer(f"{EMOJI['stats']} <b>Собираю статистику FUNS...</b>", parse_mode="HTML")

    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute("""
                SELECT
                    COUNT(*) as total_users,
                    SUM(CASE WHEN funs_balance > 1000 THEN 1 ELSE 0 END) as users_played,
                    SUM(funs_balance) as total_funs,
                    MAX(funs_balance) as max_funs,
                    SUM(funs_games) as total_games,
                    SUM(funs_wins) as total_wins,
                    SUM(funs_losses) as total_losses,
                    SUM(funs_bets) as total_bets,
                    SUM(funs_amount_wins) as total_won,
                    SUM(funs_amount_loses) as total_lost,
                    MAX(funs_max_win) as record_win,
                    MAX(funs_max_coeff) as record_mult
                FROM users
            """)
            row = await cursor.fetchone()

            total_users = row[0] or 0
            users_played = row[1] or 0
            total_funs = row[2] or 0
            max_funs = row[3] or 0
            total_games = row[4] or 0
            total_wins = row[5] or 0
            total_losses = row[6] or 0
            total_bets = row[7] or 0
            total_won = row[8] or 0
            total_lost = row[9] or 0
            record_win = row[10] or 0
            record_mult = row[11] or 0

            one_day_ago = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')

            cursor = await db.execute(
                "SELECT COUNT(*) FROM users WHERE registration_date >= ?", (one_day_ago,))
            new_users_1d = (await cursor.fetchone())[0] or 0

            cursor = await db.execute(
                "SELECT COUNT(*) FROM game_results_log WHERE currency='funs' AND created_at >= ?",
                (one_day_ago,))
            active_1d = (await cursor.fetchone())[0] or 0

            cursor = await db.execute("""
                SELECT user_id, username, first_name, funs_balance
                FROM users WHERE funs_balance > 1000
                ORDER BY funs_balance DESC LIMIT 10
            """)
            top_funs = await cursor.fetchall()

        winrate = (total_wins / (total_wins + total_losses) * 100) if (total_wins + total_losses) > 0 else 0
        avg_bet = (total_bets / total_games) if total_games > 0 else 0
        avg_funs = (total_funs / users_played) if users_played > 0 else 0
        funs_profit = total_won - total_lost

        msg = f"{EMOJI['stats']} <b>СТАТИСТИКА FUNS</b>\n\n"

        msg += f"{EMOJI['profile']} <b>ПОЛЬЗОВАТЕЛИ:</b>\n"
        msg += f"• Всего пользователей: <code>{total_users:,}</code>\n"
        msg += f"• Новых за сутки: <code>{new_users_1d:,}</code>\n"
        msg += f"• Играли за сутки: <code>{active_1d:,}</code>\n"
        msg += f"• С балансом > 1000: <code>{users_played:,}</code>\n\n"

        msg += f"{EMOJI['funs']} <b>ФИНАНСЫ:</b>\n"
        msg += f"• Общий баланс FUNS: <code>{total_funs:,.0f}</code>\n"
        msg += f"• Средний баланс: <code>{avg_funs:,.0f}</code>\n"
        msg += f"• Максимальный баланс: <code>{max_funs:,.0f}</code>\n\n"

        msg += f"{EMOJI['game']} <b>ИГРЫ:</b>\n"
        msg += f"• Всего игр: <code>{total_games:,}</code>\n"
        msg += f"• Оборот: <code>{total_bets:,.0f}</code> {EMOJI['funs']}\n"
        msg += f"• Побед: <code>{total_wins:,}</code>\n"
        msg += f"• Поражений: <code>{total_losses:,}</code>\n"
        msg += f"• Винрейт: <code>{winrate:.1f}%</code>\n"
        msg += f"• Средняя ставка: <code>{avg_bet:,.0f}</code> {EMOJI['funs']}\n"
        msg += f"• Выиграно: <code>{total_won:,.0f}</code> {EMOJI['funs']}\n"
        msg += f"• Проиграно: <code>{total_lost:,.0f}</code> {EMOJI['funs']}\n"
        msg += f"• Профит: <code>{funs_profit:+,.0f}</code> {EMOJI['funs']}\n"
        if total_bets > 0:
            rtp = (total_bets + total_won - total_lost) / total_bets * 100
            msg += f"• RTP: <code>{rtp:.1f}%</code>\n"
        msg += f"• Рекордный выигрыш: <code>{record_win:,.0f}</code> {EMOJI['funs']}\n"
        msg += f"• Рекордный множитель: <code>x{record_mult:,.2f}</code>\n\n"

        if top_funs:
            msg += f"{EMOJI['funs']} <b>ТОП-10 ПО БАЛАНСУ FUNS:</b>\n"
            for i, (uid, uname, fname, bal) in enumerate(top_funs, 1):
                name = uname or fname or f"ID: {uid}"
                msg += f"{i}. {name}: <code>{bal:,.0f}</code> {EMOJI['funs']}\n"
            msg += "\n"

        msg += f"{EMOJI['info']} <i>Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}</i>"

        await status_msg.edit_text(msg, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Ошибка при сборе статистики FUNS: {e}")
        await status_msg.edit_text(
            f"{EMOJI['krest']} <b>Ошибка при сборе статистики:</b>\n<code>{str(e)}</code>",
            parse_mode="HTML"
        )


@dp.callback_query(lambda c: c.data.startswith("top_"))
async def top_controls(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    parts = callback.data.split("_")
    await save_user(callback.from_user)

    print(f"[DEBUG] top_controls: callback.data = '{callback.data}', parts = {parts}")


    owner_id = int(parts[-1])

    if callback.from_user.id != owner_id:
        await callback.answer("❌ Это не ваш топ", show_alert=True)
        return

    data = await state.get_data()
    sort_by = data.get("top_sort", "turnover")
    period = data.get("top_period", "all")
    shrx = data.get("top_shrx", False)
    funs = data.get("top_funs", False)
    opened_via_command = data.get("top_opened_via_command", False)  



    if parts[1] == "sort":


        if parts[2] == "shrx":
            shrx = not shrx
            funs = False if shrx else funs
        elif parts[2] == "funs":
            funs = not funs
            shrx = False if funs else shrx
        else:
            if len(parts) >= 4:
                if parts[2] == "games" and parts[3] == "count":
                    sort_by = "games_count"
                elif parts[2] == "max" and parts[3] == "win":
                    sort_by = "max_win"
                elif parts[2] == "max" and parts[3] == "multiplier":
                    sort_by = "max_multiplier"
                else:

                    sort_by = parts[2]
            else:
                sort_by = parts[2]

        await state.update_data(top_sort=sort_by, top_shrx=shrx, top_funs=funs)

    elif parts[1] == "period":
        period = parts[2]
        await state.update_data(top_period=period)

    print(f"[DEBUG] top_controls: sort_by = {sort_by}, period = {period}, shrx = {shrx}, funs = {funs}")

    if funs:
        eff_sort = f"funs_{sort_by}"
    elif shrx:
        eff_sort = f"shrx_{sort_by}"
    else:
        eff_sort = sort_by

    top_users = await get_top_users(eff_sort, period)
    text = render_top_text(top_users, eff_sort,
                           ucur=await user_currency(callback.from_user.id))


    show_back_button = not opened_via_command  

    try:
        await callback.message.edit_text(
            text=text,
            reply_markup=create_top_keyboard(
                active_sort=sort_by,
                active_period=period,
                user_id=owner_id,
                show_back=show_back_button,
                shrx=shrx,
                funs=funs
            ),
            parse_mode="HTML"
        )
    except Exception as e:
        print(f"[ERROR] Failed to edit message: {e}")

        await callback.answer()

    await callback.answer()



def render_top_text(users, sort_by, ucur="usdt"):

    try:
        titles = {
            "turnover": f"{EMOJI.get('turnover', '🔄')} Топ по общему обороту",
            "games_count": f"{EMOJI.get('game', '🎮')} Топ по количеству игр",
            "max_win": f"{EMOJI.get('max_win', '💰')} Топ по максимальному выигрышу",
            "max_multiplier": f"{EMOJI.get('rocket2', '🚀')} Топ по максимальному множителю",
            "shrx": f"{EMOJI.get('SHARX', '💎')} Топ по балансу",
            "shrx_turnover": f"{EMOJI.get('turnover', '💎')} Топ по общему обороту",
            "shrx_games_count": f"{EMOJI.get('game', '💎')} Топ по количеству игр",
            "shrx_max_win": f"{EMOJI.get('max_win', '💎')} Топ по максимальному выигрышу",
            "shrx_max_multiplier": f"{EMOJI.get('rocket2', '💎')} Топ по максимальному множителю",
            "funs": f"{EMOJI.get('funs', '🍬')} Топ по балансу",
            "funs_turnover": f"{EMOJI.get('turnover', '🍬')} Топ по общему обороту",
            "funs_games_count": f"{EMOJI.get('game', '🍬')} Топ по количеству игр",
            "funs_max_win": f"{EMOJI.get('max_win', '🍬')} Топ по максимальному выигрышу",
            "funs_max_multiplier": f"{EMOJI.get('rocket2', '🍬')} Топ по максимальному множителю"
        }
    except NameError:

        titles = {
            "turnover": "🔄 Топ по общему обороту",
            "games_count": "🎮 Топ по количеству игр",
            "max_win": "💰 Топ по максимальному выигрышу",
            "max_multiplier": "🚀 Топ по максимальному множителю",
            "shrx": "💎 Топ по балансу",
            "shrx_turnover": "💎 Топ по общему обороту",
            "shrx_games_count": "💎 Топ по количеству игр",
            "shrx_max_win": "💎 Топ по максимальному выигрышу",
            "shrx_max_multiplier": "💎 Топ по максимальному множителю",
            "funs": "🍬 Топ по балансу",
            "funs_turnover": "🍬 Топ по общему обороту",
            "funs_games_count": "🍬 Топ по количеству игр",
            "funs_max_win": "🍬 Топ по максимальному выигрышу",
            "funs_max_multiplier": "🍬 Топ по максимальному множителю"
        }

    title = titles.get(sort_by, "Топ игроков")
    text = f"<b>{title}\n\n"

    if not users:
        return text + "Нет данных</b>"

    for i, user in enumerate(users, 1):
        try:

            user_id, username, first_name, last_name, balance, bets, games, max_win, max_mult, shrx_balance, funs_balance, sort_val = user


            first_name = (first_name or "").split("@")[0].strip()
            last_name = (last_name or "").split("@")[0].strip()
            username = username or ""


            name_parts = []
            if first_name:
                name_parts.append(first_name)
            if last_name:
                name_parts.append(last_name)
            if not name_parts and username.strip():
                name_parts.append(username.strip())
            if not name_parts:
                name_parts.append(f"ID {user_id}")

            raw_name = " ".join(name_parts)
            display_name = f'<a href="tg://user?id={user_id}">{raw_name}</a>'


            if sort_by == "turnover":
                value = fmt_cash(bets, ucur)
            elif sort_by == "games_count":
                value = f"{games} игр"
            elif sort_by == "max_win":
                value = fmt_cash(max_win, ucur)
            elif sort_by == "max_multiplier":
                value = f"x{max_mult:.2f}"
            elif sort_by == "shrx":
                value = f"{shrx_balance:.2f} {EMOJI.get('SHARX', '💎')}"
            elif sort_by == "shrx_turnover":
                value = f"{sort_val:.2f} {EMOJI.get('SHARX', '💎')}"
            elif sort_by == "shrx_games_count":
                value = f"{int(sort_val)} игр"
            elif sort_by == "shrx_max_win":
                value = f"{sort_val:.2f} {EMOJI.get('SHARX', '💎')}"
            elif sort_by == "shrx_max_multiplier":
                value = f"x{sort_val:.2f}"
            elif sort_by == "funs":
                value = f"{funs_balance:.2f} {EMOJI['funs']}"
            elif sort_by == "funs_turnover":
                value = f"{sort_val:.2f} {EMOJI['funs']}"
            elif sort_by == "funs_games_count":
                value = f"{int(sort_val)} игр"
            elif sort_by == "funs_max_win":
                value = f"{sort_val:.2f} {EMOJI['funs']}"
            elif sort_by == "funs_max_multiplier":
                value = f"x{sort_val:.2f}"
            else:
                value = "N/A"

            if i == 1:
                place = EMOJI.get("one", "1️⃣")
            elif i == 2:
                place = EMOJI.get("two", "2️⃣")
            else:
                place = f"{i}."

            text += f"<blockquote><b>{place} {display_name} — {value}</b></blockquote>\n"

        except Exception as e:
            print(f"[ERROR] Ошибка при обработке пользователя {i}: {e}")
            continue

    return text + "</b>"


class DiceGame(StatesGroup):
    waiting_for_bet = State()
    waiting_for_choice = State()


async def create_connection():
    try:
        conn = await aiosqlite.connect(DB_PATH)
        return conn
    except Exception as e:
        print(f"Ошибка подключения к базе данных: {e}")
        return None


async def increase_user_balance(user_id, amount):
    conn = await create_connection()
    if conn is None:
        raise RuntimeError("Не удалось подключиться к базе данных.")
    try:
        current = await get_user_balance(user_id)
        current_balance = current['balance']

        winnings = amount * 1.8 - amount
        new_balance = current_balance + winnings
        await conn.execute('UPDATE users SET balance=? WHERE user_id=?', (q2(new_balance), user_id))
        await conn.commit()
        return new_balance
    finally:
        await conn.close()


async def decrease_user_balance(user_id, amount):
    conn = await create_connection()
    if conn is None:
        raise RuntimeError("Не удалось подключиться к базе данных.")
    try:
        current = await get_user_balance(user_id)
        current_balance = current['balance']
        new_balance = current_balance - amount
        await conn.execute('UPDATE users SET balance=? WHERE user_id=?', (q2(new_balance), user_id))
        await conn.commit()
        return new_balance
    finally:
        await conn.close()


async def get_monthly_profit(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                """
                SELECT
                    COALESCE(SUM(amount_win), 0),
                    COALESCE(SUM(amount_lose), 0)
                FROM game_results_log
                WHERE user_id = ?
                  AND created_at >= datetime('now', '-30 days')
                """,
                (user_id,)
        ) as cursor:
            wins, loses = await cursor.fetchone()

    return wins - loses


from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

MAIN_KEYBOARD = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="Эмодзи игры", callback_data="xuy", style="primary")],
        [InlineKeyboardButton(text="Кубики", callback_data="dice", icon_custom_emoji_id="5890885351152553528"),
         InlineKeyboardButton(text="Слоты", callback_data="slots", icon_custom_emoji_id="5915833712368424979")],
        [InlineKeyboardButton(text="Футбол", callback_data="football", icon_custom_emoji_id="5451811677706167149"),
         InlineKeyboardButton(text="Баскетбол", callback_data="basketball",
                              icon_custom_emoji_id="5384088040677319401")],
        [InlineKeyboardButton(text="Боулинг", callback_data="bowling", icon_custom_emoji_id="5891120371762990493"),
         InlineKeyboardButton(text="Дартс", callback_data="darts", icon_custom_emoji_id="5891181334528789506")],
        [InlineKeyboardButton(text="Специальные игры", callback_data="chlen", style="primary")],
        [InlineKeyboardButton(text="Мины", callback_data="mines", icon_custom_emoji_id="5469654973308476699"),
         InlineKeyboardButton(text="Башня", callback_data="tower", icon_custom_emoji_id="5452032666658444888"),
         InlineKeyboardButton(text="Твист", callback_data="twist", icon_custom_emoji_id="5461126473928691442")],
        [InlineKeyboardButton(text="Рулетка", callback_data="roulete", icon_custom_emoji_id="6231189310960311699"),
         InlineKeyboardButton(text="Русская рулетка", callback_data="russianroulete",
                              icon_custom_emoji_id="5222378729526811041")],
        [InlineKeyboardButton(text="Кено", callback_data="keno", icon_custom_emoji_id="5426900601101374618"),
         InlineKeyboardButton(text="Коллектор", callback_data="collector", icon_custom_emoji_id="5220181540222291016"),
         InlineKeyboardButton(text="Рыбалка", callback_data="fishing", icon_custom_emoji_id="5343609421316521960")],
        [InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")]
    ]
)

DICE_GAME_KEYBOARD = [
    [InlineKeyboardButton(text="Больше | 1.9x", callback_data="more"),
     InlineKeyboardButton(text="Меньше | 1.9x", callback_data="less")],
    [InlineKeyboardButton(text="Чётное | 1.9x", callback_data="even"),
     InlineKeyboardButton(text="Нечётное | 1.9x", callback_data="odd")],
    [InlineKeyboardButton(text="Назад", callback_data="back4", icon_custom_emoji_id="5258236805890710909")]

]

AMOUNT_SELECTION_KEYBOARD = [
    [InlineKeyboardButton(text="Своя сумма", callback_data="custom_amount")],
    [InlineKeyboardButton(text=f"0.1$", callback_data="amount_0.1"),
     InlineKeyboardButton(text=f"0.25$", callback_data="amount_0.25"),
     InlineKeyboardButton(text=f"0.5$", callback_data="amount_0.5")],
    [InlineKeyboardButton(text=f"1$", callback_data="amount_1"),
     InlineKeyboardButton(text=f"2.5$", callback_data="amount_2.5"),
     InlineKeyboardButton(text=f"5$", callback_data="amount_5")],
    [InlineKeyboardButton(text="☑️ Бонус баланс", callback_data="bonuse"),
     InlineKeyboardButton(text="Назад", callback_data="back3", icon_custom_emoji_id="5258236805890710909")]
]


_REPEAT_GAMES = {
    "repeat": {"game": "dice", "needs_choice": True, "use_shrx_capable": True, "shrx_key": "use_shrx"},
    "repeat_football": {"game": "football", "needs_choice": False, "use_shrx_capable": True},
    "repeat_basketball": {"game": "basketball", "needs_choice": False, "use_shrx_capable": True},
    "repeat_bowling": {"game": "bowling", "needs_choice": False, "use_shrx_capable": True},
    "repeat_darts": {"game": "darts", "needs_choice": False, "use_shrx_capable": True},
    "repeat_russianroulete": {"game": "russianroulete", "needs_choice": False, "use_shrx_capable": False},
    "repeat_fishing": {"game": "fishing", "needs_choice": False, "use_shrx_capable": False},
}


@dp.callback_query(F.data.in_(_REPEAT_GAMES.keys()))
async def handle_repeat(callback_query: CallbackQuery, state: FSMContext):
    cfg = _REPEAT_GAMES[callback_query.data]
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    data = await state.get_data()
    previous_amount = data.get("previous_amount")
    if previous_amount is None or (cfg["needs_choice"] and data.get("previous_choice") is None):
        await callback_query.answer("Нет данных для повторения ставки.", show_alert=True)
        return

    user_id = callback_query.from_user.id
    balances = await get_user_balance(user_id)

    if cfg["use_shrx_capable"]:
        use_shrx = data.get(cfg.get("shrx_key", "use_shrx"), False)
        use_funs = data.get(cfg.get("funs_key", "use_funs"), False)
        if use_funs:
            balance_value = balances.get("funs_balance", 0) or 0
        elif use_shrx:
            balance_value = balances["shrx_balance"]
        else:
            balance_value = balances["balance"]
    else:
        use_shrx = False
        balance_value = balances["balance"]

    amount = float(previous_amount)

    if amount > balance_value + 0.0001:
        await callback_query.answer("Ваш баланс недостаточен для совершения ставки", show_alert=True)
        return

    if cfg["game"] == "dice":
        await process_place_bet(callback_query, state, amount, data.get("previous_choice"), use_shrx=use_shrx)
    elif cfg["game"] == "football":
        await process_football_bet(callback_query, state, amount=amount)
    elif cfg["game"] == "basketball":
        await process_basketball_bet(callback_query, state, amount=amount)
    elif cfg["game"] == "bowling":
        await handle_bowling_callback(callback_query, state, amount=amount)
    elif cfg["game"] == "darts":
        await process_darts_bet(callback_query, state, amount=amount)
    elif cfg["game"] == "russianroulete":
        await process_russianroulete_bet(callback_query, state, amount=amount)
    elif cfg["game"] == "fishing":
        await fish_game(callback_query, state, amount=amount)


@dp.callback_query(F.data == "helps")
async def helps_callback(call: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await call.answer("Тех. Работы", show_alert=True)
        return

    user_id = call.from_user.id

    async with aiosqlite.connect(DB_PATH) as db:
        one_day_ago = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')
        async with db.execute("SELECT COUNT(*) FROM users") as cur:
            total_users = (await cur.fetchone())[0] or 0
        async with db.execute("SELECT COUNT(*) FROM users WHERE registration_date >= ?", (one_day_ago,)) as cur:
            new_users_1d = (await cur.fetchone())[0] or 0
        async with db.execute("SELECT COUNT(*) FROM game_results_log") as cur:
            total_games = (await cur.fetchone())[0] or 0
        async with db.execute("SELECT COUNT(*) FROM game_results_log WHERE created_at >= ?", (one_day_ago,)) as cur:
            games_1d = (await cur.fetchone())[0] or 0
        async with db.execute("SELECT COALESCE(SUM(bets), 0) FROM users") as cur:
            total_bets = (await cur.fetchone())[0] or 0
        async with db.execute("SELECT COALESCE(SUM(bets), 0) FROM users WHERE last_bet_update >= ?", (one_day_ago,)) as cur:
            bets_1d = (await cur.fetchone())[0] or 0
        async with db.execute("SELECT COALESCE(SUM(wintdraw), 0) FROM users") as cur:
            total_wd = (await cur.fetchone())[0] or 0
        async with db.execute("SELECT COUNT(*) FROM wintdraw_log WHERE created_at >= ?", (one_day_ago,)) as cur:
            wd_1d = (await cur.fetchone())[0] or 0

    text = (
        f"{EMOJI.get('stats', '📊')} <b>Помощь / Статистика</b>\n\n"
        f"{EMOJI.get('profile', '👤')} <b>Пользователи:</b>\n"
        f"<b>├ Всего: {total_users}</b>\n"
        f"<b>└ Новых за 24ч: {new_users_1d}</b>\n\n"
        f"{EMOJI.get('game', '🎮')} <b>Сыграно игр:</b>\n"
        f"<b>├ Всего: {total_games}</b>\n"
        f"<b>└ За 24ч: {games_1d}</b>\n\n"
        f"{EMOJI.get('turnover', '🔄')} <b>Оборот:</b>\n"
        f"<b>├ Всего: {fmt_cash(total_bets, await user_currency(user_id))}</b>\n"
        f"<b>└ За 24ч: {fmt_cash(bets_1d, await user_currency(user_id))}</b>\n\n"
        f"{EMOJI.get('wintdraw', '💸')} <b>Выведено средств:</b>\n"
        f"<b>├ Всего: {fmt_cash(total_wd, await user_currency(user_id))}</b>\n"
        f"<b>└ За 24ч: {fmt_cash(wd_1d, await user_currency(user_id))}</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Поддержка 24/7",
                              url=f"https://t.me/{ADMIN_USERNAME}",
                              icon_custom_emoji_id="5316727448644103237")],
        [InlineKeyboardButton(text="Новости",
                              url=f"https://t.me/{CHANNEL_NEWS_US}",
                              icon_custom_emoji_id="5260268501515377807"),
         InlineKeyboardButton(text="Live-Ставки",
                              url=f"https://t.me/{CHANNEL_ID_US}",
                              icon_custom_emoji_id="5269212826743873309")],
        [InlineKeyboardButton(text="Моя статистика",
                              callback_data="my_stats",
                              icon_custom_emoji_id="5323761960829862762")],
        [InlineKeyboardButton(text="Назад",
                              callback_data="back",
                              icon_custom_emoji_id="5258236805890710909")]
    ])

    from_my_stats = False
    try:
        rows = call.message.reply_markup.inline_keyboard if call.message.reply_markup else []
        from_my_stats = any(btn.callback_data == "my_transactions" for row in rows for btn in row)
    except Exception:
        from_my_stats = False

    if from_my_stats:
        try:
            await call.message.edit_text(text=text, parse_mode="HTML", reply_markup=keyboard)
            await call.answer()
            return
        except Exception:
            pass

    try:
        await _cleanup_user_msgs(call.message.chat.id, user_id)
    except Exception:
        pass
    try:
        await call.message.delete()
    except Exception:
        pass
    try:
        new_msg = await call.message.answer(text=text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        import re as _re
        plain = _re.sub(r'</?(b|i|u|s|code|pre|blockquote|a)[^>]*>', '', text)
        new_msg = await call.message.answer(text=plain, reply_markup=keyboard)
    await state.update_data(main_msg_id=new_msg.message_id)
    await _register_main_msg(user_id, new_msg.message_id)
    await call.answer()


async def build_my_stats_text(user_id: int, cur: str = "real", first_name: str = "Аноним") -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT games, wins, loses, bets, amount_wins, amount_loses, winrate, "
            "max_win, max_koefficient, deposits, wintdraw, invited, invited_profit, "
            "ref_bonus_earn, "
            "shrx_games, shrx_wins, shrx_losses, shrx_bets, shrx_amount_wins, shrx_amount_loses, "
            "shrx_max_win, shrx_max_coeff, "
            "funs_games, funs_wins, funs_losses, funs_bets, funs_amount_wins, funs_amount_loses, "
            "funs_max_win, funs_max_coeff "
            "FROM users WHERE user_id = ?", (user_id,)
        ) as cur_:
            u = await cur_.fetchone()

        async with db.execute("""
            SELECT game_type, COUNT(*) as cnt FROM game_results_log
            WHERE user_id = ? GROUP BY game_type ORDER BY cnt DESC LIMIT 1
        """, (user_id,)) as cur_:
            fav = await cur_.fetchone()

    if not u:
        return "<b>Профиль не найден</b>"

    if cur == "shrx":
        games = u["shrx_games"] or 0
        wins = u["shrx_wins"] or 0
        loses = u["shrx_losses"] or 0
        bets = u["shrx_bets"] or 0
        a_wins = u["shrx_amount_wins"] or 0
        a_loses = u["shrx_amount_loses"] or 0
        dep = wd = None
        d = EMOJI['SHARX']
        cur_title = "SHARX"
    elif cur == "funs":
        games = u["funs_games"] or 0
        wins = u["funs_wins"] or 0
        loses = u["funs_losses"] or 0
        bets = u["funs_bets"] or 0
        a_wins = u["funs_amount_wins"] or 0
        a_loses = u["funs_amount_loses"] or 0
        dep = wd = None
        d = EMOJI['funs']
        cur_title = "FUNS"
    else:
        games = u["games"] or 0
        wins = u["wins"] or 0
        loses = u["loses"] or 0
        bets = u["bets"] or 0
        a_wins = u["amount_wins"] or 0
        a_loses = u["amount_loses"] or 0
        dep = u["deposits"] or 0
        wd = u["wintdraw"] or 0
        d = EMOJI['usdt']
        cur_title = None

    winrate = (wins / (wins + loses) * 100) if (wins + loses) > 0 else 0
    profit = round(a_wins - a_loses, 2)
    if cur == "shrx":
        max_win = u["shrx_max_win"] or 0
        max_koef = u["shrx_max_coeff"] or 0
    elif cur == "funs":
        max_win = u["funs_max_win"] or 0
        max_koef = u["funs_max_coeff"] or 0
    else:
        max_win = u["max_win"] or 0
        max_koef = u["max_koefficient"] or 0
    invited = u["invited"] or 0
    invited_profit = u["invited_profit"] or 0
    ref_bonus_earn = u["ref_bonus_earn"] or 0
    ref_income = round(invited_profit + ref_bonus_earn, 2)
    fav_game = fav["game_type"] if fav else "—"
    ucur = await user_currency(user_id) if cur == "real" else "usdt"
    fm = (lambda v: fmt_cash(v, ucur)) if cur == "real" else (lambda v: f"{v:.2f} {d}")

    ref_block = ""
    if cur == "real":
        ref_block = (
            f"{EMOJI.get('invited', '')} <b>Рефералы:</b>\n"
            f"<b>  ├ Приглашено: {invited}</b>\n"
            f"<b>  └ Доход: {fm(ref_income)}</b>\n\n"
        )

    fin_lines = ""
    if dep is not None:
        fin_lines += f"<b>  ├ Пополнений: {fm(dep)}</b>\n"
        fin_lines += f"<b>  ├ Выводов: {fm(wd)}</b>\n"
    fin_lines += (
        f"<b>  ├ Выиграно: {fm(a_wins)}</b>\n"
        f"<b>  ├ Проиграно: {fm(a_loses)}</b>\n"
        f"<b>  └ Профит: {fm(profit)}</b>"
    )

    title_cur = ""
    return (
        f"{EMOJI.get('stats', '')} <b>Статистика — <a href='tg://user?id={user_id}'>{first_name}</a></b>\n\n"
        f"{EMOJI.get('deposit', '')} <b>Финансы:</b>\n"
        f"{fin_lines}\n\n"
        f"{ref_block}"
        f"{EMOJI.get('game', '')} <b>Игры:</b>\n"
        f"<b>  ├ Сыграно: {games}</b>\n"
        f"<b>  ├ Оборот: {fm(bets)}</b>\n"
        f"<b>  ├ Побед: {wins} • Поражений: {loses}</b>\n"
        f"<b>  ├ Винрейт: {winrate:.2f}%</b>\n"
        f"<b>  └ Любимая игра: {fav_game}</b>\n\n"
        f"{EMOJI.get('rocket2', '')} <b>Рекорды:</b>\n"
        f"<b>  ├ Макс. коэффициент: x{max_koef:.2f}</b>\n"
        f"<b>  └ Макс. выигрыш: {fm(max_win)}</b>"
    )


@dp.message(lambda m: m.text and m.text.lower() in {"статс", "/статс"})
async def stats_cmd(message: types.Message):
    if not await is_bot_active():
        await message.reply("Тех. Работы\n\nПопробуйте немного позже")
        return
    user_id = message.from_user.id
    await save_user(message.from_user)
    text = await build_my_stats_text(user_id, "real", message.from_user.first_name or "Аноним")
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="SHARX", callback_data=f"stats_cmd_shrx_{user_id}",
                                 style="primary", icon_custom_emoji_id="5291970372386707834"),
            InlineKeyboardButton(text="FUNS", callback_data=f"stats_cmd_funs_{user_id}",
                                 style="primary", icon_custom_emoji_id="5395765764697369708"),
        ]
    ])
    await message.answer(text=text, parse_mode="HTML", reply_markup=keyboard)


@dp.callback_query(lambda c: c.data.startswith("stats_cmd_shrx_") or c.data.startswith("stats_cmd_funs_"))
async def stats_cmd_switch(call: CallbackQuery):
    try:
        owner = int(call.data.rsplit("_", 1)[-1])
    except Exception:
        await call.answer()
        return
    if call.from_user.id != owner:
        await call.answer("Кнопка доступна только автору команды «статс»", show_alert=True)
        return
    cur = "shrx" if call.data.startswith("stats_cmd_shrx_") else "funs"
    text = await build_my_stats_text(owner, cur, call.from_user.first_name or "Аноним")
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="SHARX", callback_data=f"stats_cmd_shrx_{owner}",
                                 style="primary" if cur == "shrx" else None,
                                 icon_custom_emoji_id="5291970372386707834"),
            InlineKeyboardButton(text="FUNS", callback_data=f"stats_cmd_funs_{owner}",
                                 style="primary" if cur == "funs" else None,
                                 icon_custom_emoji_id="5395765764697369708"),
        ]
    ])
    try:
        await call.message.edit_text(text=text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        pass
    await call.answer()


@dp.callback_query(F.data.in_({"my_stats", "mystats_real", "mystats_shrx", "mystats_funs"}))
async def my_stats_callback(call: CallbackQuery):
    user_id = call.from_user.id
    cur = call.data.replace("mystats_", "") if call.data.startswith("mystats_") else "real"

    if cur != "real":
        try:
            rows = call.message.reply_markup.inline_keyboard if call.message.reply_markup else []
            for row in rows:
                for btn in row:
                    if btn.callback_data == call.data and getattr(btn, "style", None) == "primary":
                        cur = "real"
                        break
        except Exception:
            pass

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT games, wins, loses, bets, amount_wins, amount_loses, winrate, "
            "max_win, max_koefficient, deposits, wintdraw, invited, invited_profit, ref_bonus_earn, "
            "shrx_games, shrx_wins, shrx_losses, shrx_bets, shrx_amount_wins, shrx_amount_loses, "
            "shrx_max_win, shrx_max_coeff, "
            "funs_games, funs_wins, funs_losses, funs_bets, funs_amount_wins, funs_amount_loses, "
            "funs_max_win, funs_max_coeff "
            "FROM users WHERE user_id = ?", (user_id,)
        ) as cur_:
            u = await cur_.fetchone()

        async with db.execute("""
            SELECT game_type, COUNT(*) as cnt FROM game_results_log
            WHERE user_id = ? GROUP BY game_type ORDER BY cnt DESC LIMIT 1
        """, (user_id,)) as cur_:
            fav = await cur_.fetchone()

    if not u:
        await call.answer("Профиль не найден", show_alert=True)
        return

    if cur == "shrx":
        games = u["shrx_games"] or 0
        wins = u["shrx_wins"] or 0
        loses = u["shrx_losses"] or 0
        bets = u["shrx_bets"] or 0
        a_wins = u["shrx_amount_wins"] or 0
        a_loses = u["shrx_amount_loses"] or 0
        dep = wd = None
        d = EMOJI['SHARX']
        cur_title = "SHARX"
    elif cur == "funs":
        games = u["funs_games"] or 0
        wins = u["funs_wins"] or 0
        loses = u["funs_losses"] or 0
        bets = u["funs_bets"] or 0
        a_wins = u["funs_amount_wins"] or 0
        a_loses = u["funs_amount_loses"] or 0
        dep = wd = None
        d = EMOJI['funs']
        cur_title = "FUNS"
    else:
        games = u["games"] or 0
        wins = u["wins"] or 0
        loses = u["loses"] or 0
        bets = u["bets"] or 0
        a_wins = u["amount_wins"] or 0
        a_loses = u["amount_loses"] or 0
        dep = u["deposits"] or 0
        wd = u["wintdraw"] or 0
        d = EMOJI['usdt']
        cur_title = None

    winrate = (wins / (wins + loses) * 100) if (wins + loses) > 0 else 0
    profit = round(a_wins - a_loses, 2)
    if cur == "shrx":
        max_win = u["shrx_max_win"] or 0
        max_koef = u["shrx_max_coeff"] or 0
    elif cur == "funs":
        max_win = u["funs_max_win"] or 0
        max_koef = u["funs_max_coeff"] or 0
    else:
        max_win = u["max_win"] or 0
        max_koef = u["max_koefficient"] or 0
    invited = u["invited"] or 0
    invited_profit = u["invited_profit"] or 0
    ref_bonus_earn = u["ref_bonus_earn"] or 0
    ref_income = round(invited_profit + ref_bonus_earn, 2)
    fav_game = fav["game_type"] if fav else "\u2014"
    ucur = await user_currency(user_id) if cur == "real" else "usdt"
    fm = (lambda v: fmt_cash(v, ucur)) if cur == "real" else (lambda v: f"{v:.2f} {d}")

    ref_block = ""
    if cur == "real":
        ref_block = (
            f"{EMOJI.get('invited', '')} <b>\u0420\u0435\u0444\u0435\u0440\u0430\u043b\u044b:</b>\n"
            f"<b>  \u251c \u041f\u0440\u0438\u0433\u043b\u0430\u0448\u0435\u043d\u043e: {invited}</b>\n"
            f"<b>  \u2514 \u0414\u043e\u0445\u043e\u0434: {fm(ref_income)}</b>\n\n"
        )

    first_name = call.from_user.first_name or "\u0410\u043d\u043e\u043d\u0438\u043c"

    fin_lines = ""
    if dep is not None:
        fin_lines += f"<b>  \u251c \u041f\u043e\u043f\u043e\u043b\u043d\u0435\u043d\u0438\u0439: {fm(dep)}</b>\n"
        fin_lines += f"<b>  \u251c \u0412\u044b\u0432\u043e\u0434\u043e\u0432: {fm(wd)}</b>\n"
    fin_lines += (
        f"<b>  \u251c \u0412\u044b\u0438\u0433\u0440\u0430\u043d\u043e: {fm(a_wins)}</b>\n"
        f"<b>  \u251c \u041f\u0440\u043e\u0438\u0433\u0440\u0430\u043d\u043e: {fm(a_loses)}</b>\n"
        f"<b>  \u2514 \u041f\u0440\u043e\u0444\u0438\u0442: {fm(profit)}</b>"
    )

    title_cur = f" ({cur_title})" if cur_title else ""
    text = (
        f"{EMOJI.get('stats', '')} <b>\u0421\u0442\u0430\u0442\u0438\u0441\u0442\u0438\u043a\u0430 \u2014 <a href='tg://user?id={user_id}'>{first_name}</a>{title_cur}</b>\n\n"
        f"{EMOJI.get('deposit', '')} <b>\u0424\u0438\u043d\u0430\u043d\u0441\u044b:</b>\n"
        f"{fin_lines}\n\n"
        f"{ref_block}"
        f"{EMOJI.get('game', '')} <b>\u0418\u0433\u0440\u044b:</b>\n"
        f"<b>  \u251c \u0421\u044b\u0433\u0440\u0430\u043d\u043e: {games}</b>\n"
        f"<b>  \u251c \u041e\u0431\u043e\u0440\u043e\u0442: {fm(bets)}</b>\n"
        f"<b>  \u251c \u041f\u043e\u0431\u0435\u0434: {wins} | \u041f\u043e\u0440\u0430\u0436\u0435\u043d\u0438\u0439: {loses}</b>\n"
        f"<b>  \u251c \u0412\u0438\u043d\u0440\u0435\u0439\u0442: {winrate:.2f}%</b>\n"
        f"<b>  \u2514 \u041b\u044e\u0431\u0438\u043c\u0430\u044f \u0438\u0433\u0440\u0430: {fav_game}</b>\n\n"
        f"{EMOJI.get('rocket2', '')} <b>\u0420\u0435\u043a\u043e\u0440\u0434\u044b:</b>\n"
        f"<b>  \u251c \u041c\u0430\u043a\u0441. \u043a\u043e\u044d\u0444\u0444\u0438\u0446\u0438\u0435\u043d\u0442: x{max_koef:.2f}</b>\n"
        f"<b>  \u2514 \u041c\u0430\u043a\u0441. \u0432\u044b\u0438\u0433\u0440\u044b\u0448: {fm(max_win)}</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="\u0422\u0440\u0430\u043d\u0437\u0430\u043a\u0446\u0438\u0438", callback_data="my_transactions",
                              icon_custom_emoji_id="5258336354642697821"),
         InlineKeyboardButton(text="\u0418\u0441\u0442\u043e\u0440\u0438\u044f \u0438\u0433\u0440", callback_data="my_game_history",
                              icon_custom_emoji_id="5258508428212445001")],
        [InlineKeyboardButton(text="SHARX", callback_data="mystats_shrx",
                              style="primary" if cur == "shrx" else None,
                              icon_custom_emoji_id="5291970372386707834"),
         InlineKeyboardButton(text="FUNS", callback_data="mystats_funs",
                              style="primary" if cur == "funs" else None,
                              icon_custom_emoji_id="5395765764697369708")],
        [InlineKeyboardButton(text="\u041d\u0430\u0437\u0430\u0434", callback_data="helps",
                              icon_custom_emoji_id="5258236805890710909")]
    ])

    await call.message.edit_text(text=text, parse_mode="HTML", reply_markup=keyboard)
    await call.answer()


@dp.callback_query(F.data.startswith("my_transactions"))
async def my_transactions_callback(call: CallbackQuery):
    user_id = call.from_user.id
    parts = call.data.split("|")
    page = int(parts[1]) if len(parts) > 1 else 0
    cur_filter = parts[2] if len(parts) > 2 else "all"
    show_dates = parts[3] != "nodt" if len(parts) > 3 else True
    PAGE_SIZE = 5

    if cur_filter in ("", "all"):
        cur_filter = "both"

    if cur_filter == "dep":
        show_dep, show_wd = True, False
    elif cur_filter == "wd":
        show_dep, show_wd = False, True
    else:
        show_dep, show_wd = True, True

    all_txns = []
    async with aiosqlite.connect(DB_PATH) as db:
        if show_dep:
            async with db.execute(
                "SELECT amount, created_at, 'deposit' as type FROM deposits_log WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,)
            ) as cur:
                all_txns.extend(await cur.fetchall())
        if show_wd:
            async with db.execute(
                "SELECT amount, created_at, 'withdrawal' as type FROM wintdraw_log WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,)
            ) as cur:
                all_txns.extend(await cur.fetchall())

    all_txns.sort(key=lambda x: x[1] or "", reverse=True)
    total = len(all_txns)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, total_pages - 1)
    page_items = all_txns[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    first_name = call.from_user.first_name or "Аноним"
    _ucur = await user_currency(user_id)

    if not page_items:
        lines = ["<b>Нет транзакций</b>"]
    else:
        lines = []
        for amt, dt, typ in page_items:
            icon = "↙" if typ == "deposit" else "↗"
            label = "Депозит" if typ == "deposit" else "Вывод"
            amt = amt or 0
            if show_dates:
                lines.append(f"<b>{icon} {label} — {fmt_cash(amt, _ucur)}</b>\n<b>📅 {dt}</b>")
            else:
                lines.append(f"<b>{icon} {label} — {fmt_cash(amt, _ucur)}</b>")

    text = f"<b>↑↓ История транзакций — <a href='tg://user?id={user_id}'>{first_name}</a></b>\n\n" + "\n\n".join(lines)

    nav = f"{page + 1} из {total_pages}"
    dt_label = "Скрыть дату" if show_dates else "Показать дату"
    dt_val = "nodt" if show_dates else "dt"
    dt_cur = "dt" if show_dates else "nodt"

    dep_active = cur_filter in ("both", "dep")
    wd_active = cur_filter in ("both", "wd")

    if cur_filter == "both":
        dep_next = "wd"
    elif cur_filter == "dep":
        dep_next = "dep_off"
    else:
        dep_next = "both"

    if cur_filter == "both":
        wd_next = "dep"
    elif cur_filter == "wd":
        wd_next = "wd_off"
    else:
        wd_next = "both"

    kb_rows = [
        [InlineKeyboardButton(text="◀", callback_data=f"my_transactions|{max(0, page-1)}|{cur_filter}|{dt_cur}"),
         InlineKeyboardButton(text=nav, callback_data="ignore"),
         InlineKeyboardButton(text="▶", callback_data=f"my_transactions|{min(total_pages-1, page+1)}|{cur_filter}|{dt_cur}")],
        [InlineKeyboardButton(text="Депозиты", callback_data=f"my_transactions|{page}|{dep_next}|{dt_cur}",
                              style="primary" if dep_active else None),
         InlineKeyboardButton(text="Выводы", callback_data=f"my_transactions|{page}|{wd_next}|{dt_cur}",
                              style="primary" if wd_active else None)],
        [InlineKeyboardButton(text=dt_label, callback_data=f"my_transactions|{page}|{cur_filter}|{dt_val}")],
        [InlineKeyboardButton(text="Назад", callback_data="my_stats",
                              icon_custom_emoji_id="5258236805890710909")]
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    if cur_filter in ("dep_off", "wd_off"):
        await call.answer("Выберите хотя бы один тип транзакций", show_alert=True)
        return
    try:
        await call.message.edit_text(text=text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        pass
    await call.answer()


@dp.callback_query(F.data == "my_game_history")
async def my_game_history_callback(call: CallbackQuery):
    game_buttons = [
        [InlineKeyboardButton(text="Эмодзи игры", callback_data="ignore", style="primary")],
        [InlineKeyboardButton(text="Кубики", callback_data="gh_dice",
                              icon_custom_emoji_id="5890885351152553528"),
         InlineKeyboardButton(text="Слоты", callback_data="gh_slots",
                              icon_custom_emoji_id="5915833712368424979")],
        [InlineKeyboardButton(text="Футбол", callback_data="gh_football",
                              icon_custom_emoji_id="5451811677706167149"),
         InlineKeyboardButton(text="Баскетбол", callback_data="gh_basketball",
                              icon_custom_emoji_id="5384088040677319401")],
        [InlineKeyboardButton(text="Боулинг", callback_data="gh_bowling",
                              icon_custom_emoji_id="5891120371762990493"),
         InlineKeyboardButton(text="Дартс", callback_data="gh_darts",
                              icon_custom_emoji_id="5891181334528789506")],
        [InlineKeyboardButton(text="Специальные игры", callback_data="ignore", style="primary")],
        [InlineKeyboardButton(text="Мины", callback_data="gh_mines",
                              icon_custom_emoji_id="5469654973308476699"),
         InlineKeyboardButton(text="Башня", callback_data="gh_tower",
                              icon_custom_emoji_id="5452032666658444888"),
         InlineKeyboardButton(text="Твист", callback_data="gh_twist",
                              icon_custom_emoji_id="5461126473928691442")],
        [InlineKeyboardButton(text="Рулетка", callback_data="gh_roulete",
                              icon_custom_emoji_id="6231189310960311699"),
         InlineKeyboardButton(text="Русская рулетка", callback_data="gh_russianroulete",
                              icon_custom_emoji_id="5222378729526811041")],
        [InlineKeyboardButton(text="Кено", callback_data="gh_keno",
                              icon_custom_emoji_id="5426900601101374618"),
         InlineKeyboardButton(text="Коллектор", callback_data="gh_collector",
                              icon_custom_emoji_id="5220181540222291016"),
         InlineKeyboardButton(text="Рыбалка", callback_data="gh_fishing",
                              icon_custom_emoji_id="5343609421316521960")],
        [InlineKeyboardButton(text="Назад", callback_data="my_stats",
                              icon_custom_emoji_id="5258236805890710909")]
    ]

    text = (
        f"{EMOJI.get('game', '')} <b>История игр</b>\n\n"
        f"<b>Выберите игру для просмотра статистики</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=game_buttons)
    await call.message.edit_text(text=text, parse_mode="HTML", reply_markup=keyboard)
    await call.answer()


@dp.callback_query(F.data.startswith("gh_"))
async def game_history_detail_callback(call: CallbackQuery):
    user_id = call.from_user.id
    game_type = call.data[3:]
    currency = "real"

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT COUNT(*) as cnt, SUM(bet_amount) as total_bet,
                   SUM(amount_win) as total_won, SUM(amount_lose) as total_lost,
                   MAX(coefficient) as max_koef,
                   SUM(CASE WHEN amount_win > 0 THEN 1 ELSE 0 END) as wins,
                   SUM(CASE WHEN amount_lose > 0 THEN 1 ELSE 0 END) as losses
            FROM game_results_log WHERE user_id = ? AND game_type = ?
        """, (user_id, game_type)) as cur:
            row = await cur.fetchone()

    await _render_gh_detail(call, game_type, currency, row)


async def _render_gh_detail(call: CallbackQuery, game_type: str, currency: str, row):
    user_id = call.from_user.id

    if currency != "all":
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("""
                SELECT COUNT(*) as cnt, SUM(bet_amount) as total_bet,
                       SUM(amount_win) as total_won, SUM(amount_lose) as total_lost,
                       MAX(coefficient) as max_koef,
                       SUM(CASE WHEN amount_win > 0 THEN 1 ELSE 0 END) as wins,
                       SUM(CASE WHEN amount_lose > 0 THEN 1 ELSE 0 END) as losses
                FROM game_results_log WHERE user_id = ? AND game_type = ? AND currency = ?
            """, (user_id, game_type, currency)) as cur:
                row = await cur.fetchone()

    cur_btn = currency
    d = EMOJI['usdt'] if currency != 'shrx' else EMOJI['SHARX']
    if currency == 'funs':
        d = EMOJI['funs']
    ucur = await user_currency(user_id) if d == EMOJI['usdt'] else "usdt"
    fm = (lambda v: fmt_cash(v, ucur)) if ucur == "stars" else (lambda v: f"{v:.2f} {d}")

    if not row or not row["cnt"]:
        text = f"{EMOJI.get('game', '')} <b>{game_type}</b>\n\n<b>Нет данных по этой игре</b>"
    else:
        total_cnt = row["cnt"] or 0
        total_bet = row["total_bet"] or 0
        total_won = row["total_won"] or 0
        total_lost = row["total_lost"] or 0
        max_koef = row["max_koef"] or 0
        wins = row["wins"] or 0
        losses = row["losses"] or 0
        profit = total_won - total_lost
        winrate = (wins / total_cnt * 100) if total_cnt > 0 else 0
        arrow = "\u2197" if profit >= 0 else "\u2198"

        text = (
            f"{EMOJI.get('stats', '')} <b>{game_type}</b>\n\n"
            f"<b><blockquote>"
            f"{EMOJI.get('game', '')} Ставок \u2014 {total_cnt}\n\n"
            f"{EMOJI.get('wins', '')} Выиграно ставок \u2014 {wins}\n"
            f"{EMOJI.get('loses', '')} Проиграно ставок \u2014 {losses}\n\n"
            f"{EMOJI.get('winrate', '')} Процент побед \u2014 {winrate:.0f}%\n\n"
            f"{EMOJI.get('rocket2', '')} Макс. множитель \u2014 x{max_koef:.2f}\n\n"
            f"{EMOJI.get('turnover', '')} Оборот \u2014 {fm(total_bet)}\n"
            f"{EMOJI.get('wins', '')} Выиграно \u2014 {fm(total_won)}\n\n"
            f"{EMOJI.get('profit', '')} Профит игры \u2014 {arrow} {fm(profit)}"
            f"</blockquote></b>"
        )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="SHARX", callback_data=f"ghc_{game_type}_shrx",
                              style="primary" if cur_btn == "shrx" else None,
                              icon_custom_emoji_id="5291970372386707834"),
         InlineKeyboardButton(text="FUNS", callback_data=f"ghc_{game_type}_funs",
                              style="primary" if cur_btn == "funs" else None,
                              icon_custom_emoji_id="5395765764697369708")],
        [InlineKeyboardButton(text="Назад", callback_data="my_game_history",
                              icon_custom_emoji_id="5258236805890710909")]
    ])

    try:
        await call.message.edit_text(text=text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        pass
    await call.answer()


@dp.callback_query(F.data.startswith("ghc_"))
async def game_history_currency_callback(call: CallbackQuery):
    parts = call.data.split("_")
    game_type = parts[1]
    currency = parts[2] if len(parts) > 2 else "all"

    if currency != "all":
        try:
            rows = call.message.reply_markup.inline_keyboard if call.message.reply_markup else []
            for row in rows:
                for btn in row:
                    if btn.callback_data == call.data and getattr(btn, "style", None) == "primary":
                        currency = "real"
                        break
        except Exception:
            pass

    await _render_gh_detail(call, game_type, currency, None)



from aiogram import F


@dp.callback_query(F.data == "checks")
async def checks_callback(call: CallbackQuery):
    await call.answer("⚙️ В разработке", show_alert=True)


@dp.callback_query(F.data == "play")
async def handle_play(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.from_user.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']


    game_active = data.get("game_active", False)
    game_type = data.get("game_type")
    game_message_id = data.get("game_message_id")
    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else tower_bet

    if game_active and game_message_id and bet_amount > 0:
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )
        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"<b>{EMOJI['game']} Игра уже запущена\n\n"
                f"{EMOJI['eye']} Режим: {f'{EMOJI['bomb']} Мины' if game_type == 'mines' else f'{EMOJI['tower']} Башня'}\n\n"
                f"{EMOJI['money']} Ставка: {_amt_disp(bet_amount, data)}{_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]}\n\n"
                f"{EMOJI['voskl']} Хотите отменить игру и вернуть ставку?</b>"
            ),
            reply_to_message_id=game_message_id,
            reply_markup=cancel_keyboard,
            parse_mode='HTML'
        )
        return

    photo_file_id = "AgACAgIAAxkBAAPOajp-lwJ1_nPN8owy3Wjez9-xvskAAscZaxswpdlJ-jNI9zQ7BHABAAMCAAN5AAM8BA"

    balances = await get_user_balance(user_id)
    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0
    media = InputMediaPhoto(
        media=photo_file_id,
        caption=f"<b>{EMOJI['money']} Баланс: {fmt_cash(balance, await user_currency(user_id))} \u2022 {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} \u2022 {funs_balance:.0f} {EMOJI['funs']}</b>",
        parse_mode='HTML'
    )

    try:

        await callback_query.message.edit_media(
            media=media,
            reply_markup=MAIN_KEYBOARD  
        )
    except Exception as e:


        print(f"Ошибка при редактировании фото: {e}")

        await callback_query.message.delete()

        balances = await get_user_balance(user_id)
        shrx_balance = balances.get("shrx_balance", 0)
        funs_balance = balances.get("funs_balance", 0) or 0

        await bot.send_photo(
            chat_id=chat_id,
            photo=photo_file_id,
            caption=f"<b>{EMOJI['money']} Баланс: {fmt_cash(balance, await user_currency(user_id))} \u2022 {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} \u2022 {(funs_balance or 0):.0f} {EMOJI['funs']}</b>",
            parse_mode='HTML',
            reply_markup=MAIN_KEYBOARD  
        )


class BetChoice(StatesGroup):
    CHOOSING_AMOUNT = State()
    ENTERING_CUSTOM_AMOUNT = State()  
    FOOTBALL_CUSTOM_AMOUNT = State()  
    BASKETBALL_CUSTOM_AMOUNT = State()  
    BOWLING_CUSTOM_AMOUNT = State()  
    FISHING_CUSTOM_AMOUNT = State()  
    DARTS_CUSTOM_AMOUNT = State()  
    TWIST_CUSTOM_AMOUNT = State()
    KENO_CUSTOM_AMOUNT = State()
    RUSSIANROULETE_CUSTOM_AMOUNT = State()
    COLLECTOR_CUSTOM_AMOUNT = State()  
    CHOOSING_OUTCOME = State()


_CUSTOM_BET_CONFIGS = {
    "BetChoice:ENTERING_CUSTOM_AMOUNT": {
        "handler": "handle_bet_type1", "has_shrx": True, "has_back": False,
        "shrx_sym": "SHARX", "usd_sym": EMOJI["usdt"],
        "valid": "Ставка от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max} {cur}",
    },
    "BetChoice:FOOTBALL_CUSTOM_AMOUNT": {
        "handler": "handle_bet_football1", "has_shrx": True, "has_back": True,
        "shrx_sym": EMOJI["SHARX"], "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max} {cur}",
    },
    "BetChoice:BASKETBALL_CUSTOM_AMOUNT": {
        "handler": "handle_bet_basketball1", "has_shrx": True, "has_back": True,
        "shrx_sym": EMOJI["SHARX"], "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max} {cur}",
    },
    "BetChoice:BOWLING_CUSTOM_AMOUNT": {
        "handler": "handle_bet_bowling1", "has_shrx": True, "has_back": True,
        "shrx_sym": EMOJI["SHARX"], "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max} {cur}",
    },
    "BetChoice:DARTS_CUSTOM_AMOUNT": {
        "handler": "handle_bet_darts1", "has_shrx": True, "has_back": True,
        "shrx_sym": EMOJI["SHARX"], "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max} {cur}",
    },
    "BetChoice:COLLECTOR_CUSTOM_AMOUNT": {
        "handler": "handle_bet_collector1", "has_shrx": False, "has_back": True,
        "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max}",
    },
    "BetChoice:TWIST_CUSTOM_AMOUNT": {
        "handler": "handle_bet_twist1", "has_shrx": False, "has_back": True,
        "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max}",
    },
    "BetChoice:KENO_CUSTOM_AMOUNT": {
        "handler": "handle_bet_keno1", "has_shrx": False, "has_back": True,
        "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max}",
    },
    "BetChoice:RUSSIANROULETE_CUSTOM_AMOUNT": {
        "handler": "handle_bet_russianroulete1", "has_shrx": False, "has_back": True,
        "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max}",
    },
    "BetChoice:FISHING_CUSTOM_AMOUNT": {
        "handler": "handle_bet_fishing1", "has_shrx": False, "has_back": True,
        "usd_sym": EMOJI["usdt"],
        "valid": "Ставка должна быть от {min} до {max} {cur}",
        "error": "Введите число от {min} до {max}",
    },
}


@dp.message(StateFilter(
    BetChoice.ENTERING_CUSTOM_AMOUNT,
    BetChoice.FOOTBALL_CUSTOM_AMOUNT,
    BetChoice.BASKETBALL_CUSTOM_AMOUNT,
    BetChoice.BOWLING_CUSTOM_AMOUNT,
    BetChoice.DARTS_CUSTOM_AMOUNT,
    BetChoice.COLLECTOR_CUSTOM_AMOUNT,
    BetChoice.TWIST_CUSTOM_AMOUNT,
    BetChoice.KENO_CUSTOM_AMOUNT,
    BetChoice.RUSSIANROULETE_CUSTOM_AMOUNT,
    BetChoice.FISHING_CUSTOM_AMOUNT,
))
async def handle_custom_bet_input(message: types.Message, state: FSMContext):
    if not await is_bot_active():
        return

    user_id = message.from_user.id
    chat_id = message.from_user.id

    try:
        await message.delete()
    except Exception:
        pass

    cfg = _CUSTOM_BET_CONFIGS.get(await state.get_state())
    if not cfg:
        return

    back_keyboard = None
    if cfg["has_back"]:
        back_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Отменить",
                        callback_data="backk",
                        icon_custom_emoji_id="5260342697075416641"
                    )
                ]
            ]
        )

    previous_message_id = user_message_ids.get(user_id)
    if previous_message_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=previous_message_id)
        except Exception:
            pass

    try:
        if not message.text:
            raise ValueError

        data = await state.get_data()
        use_shrx = data.get("use_shrx", False)
        use_funs = data.get("use_funs", False)
        ucur = await user_currency(user_id)

        text = message.text.strip().replace(",", ".")
        text = "".join(ch for ch in text if ch.isdigit() or ch == ".")
        amount = float(text)

        if cfg["has_shrx"]:
            if use_shrx:
                min_bet, max_bet, currency = 10, 50000, cfg["shrx_sym"]
            elif ucur == "stars":
                min_bet, max_bet, currency = MIN_BET / USD_PER_STAR, MAX_BET / USD_PER_STAR, EMOJI["stars"]
            else:
                min_bet, max_bet, currency = 0.1, 200, cfg["usd_sym"]
        elif ucur == "stars":
            min_bet, max_bet, currency = MIN_BET / USD_PER_STAR, MAX_BET / USD_PER_STAR, EMOJI["stars"]
        else:
            min_bet, max_bet, currency = 0.1, 200, cfg["usd_sym"]

        if amount < min_bet or amount > max_bet:
            await message.answer(
                f"<b>{EMOJI['krest']} {cfg['valid'].format(min=min_bet, max=max_bet, cur=currency)}</b>",
                parse_mode="HTML",
                reply_markup=back_keyboard
            )
            return

        if ucur == "stars" and not use_shrx and not use_funs:
            amount = amount * USD_PER_STAR

        await state.update_data(dice_bet_amount=amount, ucur=ucur)
        await state.set_state(BetChoice.CHOOSING_OUTCOME)

        await globals()[cfg["handler"]](message, state)

    except Exception as e:
        print("CUSTOM BET INPUT ERROR:", e)

        data = await state.get_data()
        use_shrx = data.get("use_shrx", False)
        use_funs = data.get("use_funs", False)
        ucur = await user_currency(user_id)

        if cfg["has_shrx"]:
            if use_shrx:
                min_bet, max_bet = 10, 50000
                currency = cfg["shrx_sym"]
            elif ucur == "stars":
                min_bet, max_bet = MIN_BET / USD_PER_STAR, MAX_BET / USD_PER_STAR
                currency = EMOJI["stars"]
            else:
                min_bet, max_bet = 0.1, 200
                currency = cfg["usd_sym"]
        elif ucur == "stars":
            min_bet, max_bet = MIN_BET / USD_PER_STAR, MAX_BET / USD_PER_STAR
            currency = EMOJI["stars"]
        else:
            min_bet, max_bet, currency = 0.1, 200, cfg["usd_sym"]

        await message.answer(
            f"<b>{EMOJI['krest']} {cfg['error'].format(min=min_bet, max=max_bet, cur=currency)}</b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )


@dp.callback_query(F.data == "dice")
async def handle_start_dice(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    await state.set_state(BetChoice.ENTERING_CUSTOM_AMOUNT)

    await state.update_data(
        current_mode="dice"
    )

    text, markup = await build_bet_menu("dice", user_id, state)

    await _game_entry_msg(callback_query, user_id, chat_id, state, text, markup)


@dp.callback_query(F.data == "twist")
async def handle_start_twist(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    await state.set_state(BetChoice.TWIST_CUSTOM_AMOUNT)

    text, markup = await build_bet_menu("twist", user_id, state)
    await state.update_data(current_mode="twist")
    await _game_entry_msg(callback_query, user_id, chat_id, state, text, markup)


@dp.callback_query(F.data == "show_twist")
async def handle_show_twist(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    await state.set_state(BetChoice.TWIST_CUSTOM_AMOUNT)

    text, markup = await build_bet_menu("twist", user_id, state)
    await state.update_data(current_mode="twist")
    await _game_entry_msg(callback_query, user_id, chat_id, state, text, markup)


@dp.callback_query(F.data == "collector")
async def handle_start_collector(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    await state.set_state(BetChoice.COLLECTOR_CUSTOM_AMOUNT)

    text, markup = await build_bet_menu("collector", user_id, state)
    await state.update_data(current_mode="collector")
    await _game_entry_msg(callback_query, user_id, chat_id, state, text, markup)


@dp.callback_query(F.data == "keno")
async def handle_start_keno_game(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    await state.set_state(BetChoice.KENO_CUSTOM_AMOUNT)

    text, markup = await build_bet_menu("keno", user_id, state)
    await state.update_data(current_mode="keno")
    await _game_entry_msg(callback_query, user_id, chat_id, state, text, markup)


@dp.callback_query(F.data == "russianroulete")
async def handle_start_rr(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    await state.set_state(BetChoice.RUSSIANROULETE_CUSTOM_AMOUNT)
    await state.update_data(current_mode="russianroulete")

    text, markup = await build_bet_menu("russianroulete", user_id, state)
    await _game_entry_msg(callback_query, user_id, chat_id, state, text, markup)


@dp.callback_query(F.data == "roulete")
async def handle_start_roulette(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    msg = await callback_query.answer(text="⚙️ В разработке", show_alert=True)


@dp.callback_query(F.data == "fishing")
async def handle_start_fishing_game(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    await state.set_state(BetChoice.FISHING_CUSTOM_AMOUNT)

    text, markup = await build_bet_menu("fishing", user_id, state)
    await state.update_data(current_mode="fishing")
    await _game_entry_msg(callback_query, user_id, chat_id, state, text, markup)


@dp.callback_query(F.data == "fish_rules")
async def handle_fish_rules(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    message_id_to_delete = user_message_ids.get(user_id)
    await state.set_state(BetChoice.FISHING_CUSTOM_AMOUNT)

    message_text = (
        f"<b>{EMOJI['fishing']} Рыбалка — Правила игры</b>\n\n"
        f"<b><blockquote>Возможный улов:</blockquote>\n"
        f"{EMOJI['sapog']} Сапог — от x0.1 до x0.2\n"
        f"{EMOJI['banka']} Банка — от x0.2 до x0.5\n"
        f"{EMOJI['tropicfish']} Тропическая рыбка — от x2 до х3\n"
        f"{EMOJI['bluefish']} Синяя рыбка — от x3 до х5\n"
        f"{EMOJI['circlefish']} Круглая рыбка — от x5 до х10\n"
        f"{EMOJI['pikefish']} Щука — от x10 до х30\n"
        f"{EMOJI['goldfish']} Золотая рыбка — от х30 до х100\n\n"
        f"{EMOJI['info']} У рыбы есть 15% шанс соскочить с крючка!</b>"
    )

    keyboard = [
        [
            InlineKeyboardButton(text="Назад", callback_data="fishing_edit", icon_custom_emoji_id="5258236805890710909")
        ]
    ]

    markup = InlineKeyboardMarkup(inline_keyboard=keyboard)
    await state.update_data(current_mode="fishing")  
    msg = await callback_query.message.edit_text(text=message_text, reply_markup=markup, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)


@dp.callback_query(F.data == "collector_rules")
async def handle_collector_rules(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    message_id_to_delete = user_message_ids.get(user_id)
    await state.set_state(BetChoice.FISHING_CUSTOM_AMOUNT)
    collector = data.get("collector")
    if collector and collector.get("active"):
        bank = calculate_collector_bank(
            collector["amount"],
            collector["shells"],
            collector["stars"],
            collector["anchors"]
        )
        if bank > 0:
            await callback_query.answer(
                "❗ У вас есть активная игра с банком\n\nСначала закончите игру",
                show_alert=True
            )
            return

    message_text = (
        f"<b>{EMOJI['collector']} Коллектор — Правила игры</b>\n\n<blockquote><b>Символы</b></blockquote>\nСимволы {EMOJI['yakoron']}, {EMOJI['zvezdaon']} и {EMOJI['rakushkaon']} являются выигрышными, они заполняют секции. Профит добавляется в ваш игровой банк.\n\nСимвол {EMOJI['kostion']} является пустым. В этом случае вы теряете свою ставку, но заполнение секций остается неизменным.\n\nСимвол {EMOJI['cherepon']} возвращает вас на один шаг назад в каждой секции.\n\nВы можете забрать часть игрового банка и продолжить игру с уже собранными символами в секциях, однако есть 30% шанс вернуться на 1 шаг назад в каждой секции и не получить часть банка\n\n<blockquote><b>Бонусы</b></blockquote>\n\n{EMOJI['rakushkaon']}{EMOJI['moneyoff']} {EMOJI['right']} x256\n{EMOJI['zvezdaon']}{EMOJI['moneyoff']} {EMOJI['right']} x48\n{EMOJI['yakoron']}{EMOJI['moneyoff']} {EMOJI['right']} x9.6\n\nПри достижении символа {EMOJI['moneyoff']} у {EMOJI['yakoron']}, {EMOJI['zvezdaon']} и {EMOJI['rakushkaon']} вы получите выплату на свой баланс, прогресс этой секции сбросится, остальные секции не изменятся"
    )

    keyboard = [
        [
            InlineKeyboardButton(text="Назад", callback_data="collector_edit",
                                 icon_custom_emoji_id="5258236805890710909")
        ]
    ]

    markup = InlineKeyboardMarkup(inline_keyboard=keyboard)
    await state.update_data(current_mode="fishing")  
    msg = await callback_query.message.edit_text(text=message_text, reply_markup=markup, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)


@dp.callback_query(F.data == "football")
async def handle_start_football(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer(
            "Тех. Работы\n\nПопробуйте немного позже",
            show_alert=True
        )
        return

    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances["shrx_balance"] if use_shrx else balances["balance"]
    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["dollar"])

    await state.set_state(BetChoice.FOOTBALL_CUSTOM_AMOUNT)
    await state.update_data(current_mode="football")

    if use_funs:
        balance_label = f"{EMOJI['funs']} FUNS"
        min_bet = 100
        max_bet = 50000
        buttons = [100, 250, 500, 1000, 2500, 5000]
    elif use_shrx:
        balance_label = f"{EMOJI['SHARX']} SHARX"
        min_bet = 10
        max_bet = 50000
        buttons = [10, 25, 50, 100, 250, 500]
        emoji_id = "5260416304224936047"
    else:
        balance_label = f"{EMOJI['money']} Баланс"
        min_bet = 0.1
        max_bet = 200
        buttons = [0.1, 0.25, 0.5, 1, 2.5, 5]
        emoji_id = "5260342697075416641"

    ucur = await user_currency(user_id)
    if not use_shrx and not use_funs and ucur == "stars":
        currency = EMOJI["stars"]
        min_bet = min_bet / USD_PER_STAR
        max_bet = max_bet / USD_PER_STAR
        balance = balance / USD_PER_STAR

    message_text = (
        f"<b>{EMOJI['football']} Футбол — угадайте куда попадёт мяч!\n\n"
        f"Введите сумму ставки, чтобы сыграть!\n"
        f"<blockquote>{EMOJI['info']} Мин: {fmt_amount(min_bet, use_shrx)} {currency} "
        f"Макс: {fmt_amount(max_bet, use_shrx)} {currency}</blockquote>\n\n"
        f"{EMOJI['wallet']} Баланс: {fmt_amount(balance, use_shrx)} {currency}</b>"
    )

    def btn(v):
        if use_shrx:
            return fmt_amount(v, use_shrx)
        if not use_funs and ucur == "stars":
            return f"{fmt_amount(v / USD_PER_STAR, False)}{EMOJI['stars']}"
        return f"{v}{EMOJI['usdt'] if (ucur == 'usdt' and not use_funs) else '$'}"

    keyboard = [
        [
            InlineKeyboardButton(text=btn(buttons[0]), callback_data=f"set_amount_to_game:{buttons[0]}"),
            InlineKeyboardButton(text=btn(buttons[1]), callback_data=f"set_amount_to_game:{buttons[1]}"),
            InlineKeyboardButton(text=btn(buttons[2]), callback_data=f"set_amount_to_game:{buttons[2]}"),
            InlineKeyboardButton(text=btn(buttons[3]), callback_data=f"set_amount_to_game:{buttons[3]}"),
            InlineKeyboardButton(text=btn(buttons[4]), callback_data=f"set_amount_to_game:{buttons[4]}"),
            InlineKeyboardButton(text=btn(buttons[5]), callback_data=f"set_amount_to_game:{buttons[5]}"),
        ],
        [
            InlineKeyboardButton(
                text="SHARX",
                callback_data="toggle_shrx",
                style="primary" if use_shrx else None,
                icon_custom_emoji_id="5291970372386707834"
            ),
            InlineKeyboardButton(
                text="FUNS",
                callback_data="toggle_funs",
                style="primary" if data.get("use_funs", False) else None,
                icon_custom_emoji_id="5395765764697369708"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back4",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ]

    await _game_entry_msg(
        callback_query, user_id, chat_id, state,
        message_text,
        InlineKeyboardMarkup(inline_keyboard=keyboard)
    )


@dp.callback_query(F.data == "basketball")
async def handle_start_basketball(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances["shrx_balance"] if use_shrx else balances["balance"]
    currency = EMOJI["SHARX"] if use_shrx else EMOJI["usdt"]

    await state.set_state(BetChoice.BASKETBALL_CUSTOM_AMOUNT)
    await state.update_data(current_mode="basketball")




    if use_funs:
        balance_label = f"{EMOJI['funs']} FUNS"
        min_bet = 100
        max_bet = 50000
        buttons = [100, 250, 500, 1000, 2500, 5000]
    elif use_shrx:
        balance_label = f"{EMOJI['SHARX']} SHARX"
        min_bet = 10
        max_bet = 50000
        buttons = [10, 25, 50, 100, 250, 500]
        emoji_id = "5260416304224936047"
    else:
        balance_label = f"{EMOJI['money']} Баланс"
        min_bet = 0.1
        max_bet = 200
        buttons = [0.1, 0.25, 0.5, 1, 2.5, 5]
        emoji_id = "5260342697075416641"

    ucur = await user_currency(user_id)
    if not use_shrx and not use_funs and ucur == "stars":
        currency = EMOJI["stars"]
        min_bet = min_bet / USD_PER_STAR
        max_bet = max_bet / USD_PER_STAR
        balance = balance / USD_PER_STAR

    message_text = (
        f"<b>{EMOJI['basketball']} Баскетбол — угадайте куда попадёт мяч!\n\n"
        f"Введите сумму ставки, чтобы сыграть!\n"
        f"<blockquote>{EMOJI['info']} Мин: {fmt_amount(min_bet, use_shrx)} {currency} "
        f"Макс: {fmt_amount(max_bet, use_shrx)} {currency}</blockquote>\n\n"
        f"{EMOJI['wallet']} Баланс: {fmt_amount(balance, use_shrx)} {currency}</b>"
    )

    def _btn(v):
        if use_shrx:
            return fmt_amount(v, use_shrx)
        if not use_funs and ucur == "stars":
            return f"{fmt_amount(v / USD_PER_STAR, False)}{EMOJI['stars']}"
        return f"{v}{EMOJI['usdt'] if (ucur == 'usdt' and not use_funs) else '$'}"

    keyboard = [
        [
            InlineKeyboardButton(text=_btn(buttons[0]), callback_data=f"set_amount_to_game:{buttons[0]}"),
            InlineKeyboardButton(text=_btn(buttons[1]), callback_data=f"set_amount_to_game:{buttons[1]}"),
            InlineKeyboardButton(text=_btn(buttons[2]), callback_data=f"set_amount_to_game:{buttons[2]}"),
            InlineKeyboardButton(text=_btn(buttons[3]), callback_data=f"set_amount_to_game:{buttons[3]}"),
            InlineKeyboardButton(text=_btn(buttons[4]), callback_data=f"set_amount_to_game:{buttons[4]}"),
            InlineKeyboardButton(text=_btn(buttons[5]), callback_data=f"set_amount_to_game:{buttons[5]}"),
        ],
        [
            InlineKeyboardButton(
                text="SHARX",
                callback_data="toggle_shrx",
                style="primary" if use_shrx else None,
                icon_custom_emoji_id="5291970372386707834"
            ),
            InlineKeyboardButton(
                text="FUNS",
                callback_data="toggle_funs",
                style="primary" if data.get("use_funs", False) else None,
                icon_custom_emoji_id="5395765764697369708"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back4",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ]

    markup = InlineKeyboardMarkup(inline_keyboard=keyboard)
    await _game_entry_msg(callback_query, user_id, chat_id, state, message_text, markup)


@dp.callback_query(F.data == "bowling")
async def handle_start_bowling(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances["shrx_balance"] if use_shrx else balances["balance"]
    currency = EMOJI["SHARX"] if use_shrx else EMOJI["usdt"]

    await state.set_state(BetChoice.BOWLING_CUSTOM_AMOUNT)
    await state.update_data(current_mode="bowling")




    if use_funs:
        balance_label = f"{EMOJI['funs']} FUNS"
        min_bet = 100
        max_bet = 50000
        buttons = [100, 250, 500, 1000, 2500, 5000]
    elif use_shrx:
        balance_label = f"{EMOJI['SHARX']} SHARX"
        min_bet = 10
        max_bet = 50000
        buttons = [10, 25, 50, 100, 250, 500]
        emoji_id = "5260416304224936047"
    else:
        balance_label = f"{EMOJI['money']} Баланс"
        min_bet = 0.1
        max_bet = 200
        buttons = [0.1, 0.25, 0.5, 1, 2.5, 5]
        emoji_id = "5260342697075416641"

    ucur = await user_currency(user_id)
    if not use_shrx and not use_funs and ucur == "stars":
        currency = EMOJI["stars"]
        min_bet = min_bet / USD_PER_STAR
        max_bet = max_bet / USD_PER_STAR
        balance = balance / USD_PER_STAR

    message_text = (
        f"<b>{EMOJI['bowling']} Боулинг — угадайте сколько кеглей собьет шар!\n\n"
        f"Введите сумму ставки, чтобы сыграть!\n"
        f"<blockquote>{EMOJI['info']} Мин: {fmt_amount(min_bet, use_shrx)} {currency} "
        f"Макс: {fmt_amount(max_bet, use_shrx)} {currency}</blockquote>\n\n"
        f"{EMOJI['wallet']} Баланс: {fmt_amount(balance, use_shrx)} {currency}</b>"
    )

    def __btn(v):
        if use_shrx:
            return fmt_amount(v, True)
        if not use_funs and ucur == "stars":
            return f"{fmt_amount(v / USD_PER_STAR, False)}{EMOJI['stars']}"
        return f"{v}{EMOJI['usdt'] if (ucur == 'usdt' and not use_funs) else '$'}"

    keyboard = [
        [
            InlineKeyboardButton(text=__btn(buttons[0]), callback_data=f"set_amount_to_game:{buttons[0]}"),
            InlineKeyboardButton(text=__btn(buttons[1]), callback_data=f"set_amount_to_game:{buttons[1]}"),
            InlineKeyboardButton(text=__btn(buttons[2]), callback_data=f"set_amount_to_game:{buttons[2]}"),
            InlineKeyboardButton(text=__btn(buttons[3]), callback_data=f"set_amount_to_game:{buttons[3]}"),
            InlineKeyboardButton(text=__btn(buttons[4]), callback_data=f"set_amount_to_game:{buttons[4]}"),
            InlineKeyboardButton(text=__btn(buttons[5]), callback_data=f"set_amount_to_game:{buttons[5]}"),
        ],
        [
            InlineKeyboardButton(
                text="SHARX",
                callback_data="toggle_shrx",
                style="primary" if use_shrx else None,
                icon_custom_emoji_id="5291970372386707834"
            ),
            InlineKeyboardButton(
                text="FUNS",
                callback_data="toggle_funs",
                style="primary" if data.get("use_funs", False) else None,
                icon_custom_emoji_id="5395765764697369708"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back4",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ]

    markup = InlineKeyboardMarkup(inline_keyboard=keyboard)

    await _game_entry_msg(callback_query, user_id, chat_id, state, message_text, markup)


@dp.callback_query(F.data == "darts")
async def handle_start_darts(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer(
            "Тех. Работы\n\nПопробуйте немного позже",
            show_alert=True
        )
        return

    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)

    balance = balances["shrx_balance"] if use_shrx else balances["balance"]
    currency = EMOJI["SHARX"] if use_shrx else EMOJI["usdt"]

    await state.set_state(BetChoice.DARTS_CUSTOM_AMOUNT)

    if use_funs:
        balance_label = f"{EMOJI['funs']} FUNS"
        min_bet = 100
        max_bet = 50000
        buttons = [100, 250, 500, 1000, 2500, 5000]
    elif use_shrx:
        balance_label = f"{EMOJI['SHARX']} SHARX"
        min_bet = 10
        max_bet = 50000
        buttons = [10, 25, 50, 100, 250, 500]
        toggle_text = "SHARX-Баланс"
        emoji_id = "5260416304224936047"
    else:
        balance_label = f"{EMOJI['money']} Баланс"
        min_bet = 0.1
        max_bet = 200
        buttons = [0.1, 0.25, 0.5, 1, 2.5, 5]
        toggle_text = "SHARX-Баланс"
        emoji_id = "5260342697075416641"

    ucur = await user_currency(user_id)
    if not use_shrx and not use_funs and ucur == "stars":
        currency = EMOJI["stars"]
        min_bet = min_bet / USD_PER_STAR
        max_bet = max_bet / USD_PER_STAR
        balance = balance / USD_PER_STAR

    message_text = (
        f"<b>{EMOJI['darts']} Дартс — угадайте исход броска дротика!\n\n"
        f"Введите сумму ставки, чтобы сыграть!\n"
        f"<blockquote>{EMOJI['info']} Мин: {fmt_amount(min_bet, use_shrx)} {currency} "
        f"Макс: {fmt_amount(max_bet, use_shrx)} {currency}</blockquote>\n\n"
        f"{EMOJI['wallet']} Баланс: {fmt_amount(balance, use_shrx)} {currency}</b>"
    )

    def ___btn(v):
        if use_shrx:
            return fmt_amount(v, True)
        if not use_funs and ucur == "stars":
            return f"{fmt_amount(v / USD_PER_STAR, False)}{EMOJI['stars']}"
        return f"{v}{EMOJI['usdt'] if (ucur == 'usdt' and not use_funs) else '$'}"

    keyboard = [
        [
            InlineKeyboardButton(text=f"{___btn(buttons[0])}", callback_data=f"set_amount_to_game:{buttons[0]}"),
            InlineKeyboardButton(text=f"{___btn(buttons[1])}", callback_data=f"set_amount_to_game:{buttons[1]}"),
            InlineKeyboardButton(text=f"{___btn(buttons[2])}", callback_data=f"set_amount_to_game:{buttons[2]}"),
            InlineKeyboardButton(text=f"{___btn(buttons[3])}", callback_data=f"set_amount_to_game:{buttons[3]}"),
            InlineKeyboardButton(text=f"{___btn(buttons[4])}", callback_data=f"set_amount_to_game:{buttons[4]}"),
            InlineKeyboardButton(text=f"{___btn(buttons[5])}", callback_data=f"set_amount_to_game:{buttons[5]}"),
        ],
        [
            InlineKeyboardButton(
                text="SHARX",
                callback_data="toggle_shrx",
                style="primary" if use_shrx else None,
                icon_custom_emoji_id="5291970372386707834"
            ),
            InlineKeyboardButton(
                text="FUNS",
                callback_data="toggle_funs",
                style="primary" if data.get("use_funs", False) else None,
                icon_custom_emoji_id="5395765764697369708"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back4",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ]

    markup = InlineKeyboardMarkup(inline_keyboard=keyboard)

    await state.update_data(current_mode="darts")

    await _game_entry_msg(callback_query, user_id, chat_id, state, message_text, markup)


@dp.callback_query(F.data == "back4")
async def handle_back4(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    await state.update_data(choice=None, choices=[], previous_choice=None,
                            current_mode=None, slot_selected=[],
                            collector=None, slot_bet_amount=0)
    user_selections.pop(user_id, None)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']

    photo_file_id = "AgACAgIAAxkBAAPOajp-lwJ1_nPN8owy3Wjez9-xvskAAscZaxswpdlJ-jNI9zQ7BHABAAMCAAN5AAM8BA"

    balances = await get_user_balance(user_id)
    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0  


    media = InputMediaPhoto(
        media=photo_file_id,
        caption=f"<b>{EMOJI['money']} Баланс: {fmt_cash(balance, await user_currency(user_id))} \u2022 {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} \u2022 {(funs_balance or 0):.0f} {EMOJI['funs']}</b>",
        parse_mode='HTML'
    )

    try:
        await callback_query.message.edit_media(
            media=media,
            reply_markup=MAIN_KEYBOARD
        )
    except Exception as e:

        print(f"Ошибка при редактировании медиа в back4: {e}")

        try:
            await callback_query.message.delete()
        except:
            pass

        balances = await get_user_balance(user_id)
        shrx_balance = balances.get("shrx_balance", 0)
        funs_balance = balances.get("funs_balance", 0) or 0

        msg = await callback_query.message.answer_photo(
            photo=photo_file_id,
            caption=f"<b>{EMOJI['money']} Баланс: {fmt_cash(balance, await user_currency(user_id))} \u2022 {fmt_amount(shrx_balance, True)} {EMOJI['SHARX']} \u2022 {(funs_balance or 0):.0f} {EMOJI['funs']}</b>",
            parse_mode='HTML',
            reply_markup=MAIN_KEYBOARD
        )
        await _register_main_msg(user_id, msg.message_id)


@dp.callback_query(F.data == "bonuse")
async def toggle_shrx_balance(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']

    use_shrx = not use_shrx
    await state.update_data(use_shrx=use_shrx)

    message = callback_query.message

    original_text = message.text

    text_lines = original_text.splitlines()

    first_line = text_lines[0]
    last_line = text_lines[-1]

    if "Бонус баланс" in last_line or "Баланс" in last_line:
        if use_shrx:
            text_lines[-1] = f"<b>💰 SHARX: {shrx_balance:.2f}$</b>"
        else:
            text_lines[-1] = f"<b>💰 Баланс: {fmt_cash(balance, await user_currency(user_id))}</b>"

    first_line = f"<b>{text_lines[0].strip()}</b>\n\n"  

    inner_content = "\n".join(text_lines[1:-1]).strip()

    if inner_content:
        blockquote_content = f"<blockquote><b>{inner_content}</b></blockquote>\n\n"  
    else:
        blockquote_content = ""

    last_line = f"<b>{text_lines[-1].strip()}</b>"

    final_text = first_line + blockquote_content + last_line

    await message.edit_text(
        text=final_text,
        reply_markup=message.reply_markup,
        parse_mode='HTML'
    )

    bonus_text = "✅ Бонус баланс" if use_shrx else "☑️ Бонус баланс"
    keyboard = message.reply_markup
    for row in keyboard.inline_keyboard:
        for btn in row:
            if btn.text.startswith("✅") or btn.text.startswith("☑️"):
                btn.text = bonus_text
                break

    await message.edit_reply_markup(reply_markup=keyboard)


async def _back_show(game, callback_query, state):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    await state.update_data(current_mode=game, choice=None, choices=[], previous_choice=None)
    text, keyboard = await build_bet_outcome(game, user_id, state)
    if text is None:
        text, keyboard = await build_bet_menu(game, user_id, state)
    if text is None:
        await callback_query.answer("Ошибка", show_alert=True)
        return
    try:
        await callback_query.message.edit_text(text=text, reply_markup=keyboard, parse_mode="HTML")
        return
    except Exception:
        pass
    try:
        await callback_query.message.delete()
    except Exception:
        pass
    msg = await callback_query.message.answer(text=text, reply_markup=keyboard, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)


@dp.callback_query(F.data == "back33")
async def handle_bet_back(callback_query: types.CallbackQuery, state: FSMContext):
    await _back_show("dice", callback_query, state)


@dp.callback_query(F.data == "back34")
async def handle_bet_football_back34(callback_query: types.CallbackQuery, state: FSMContext):
    await _back_show("football", callback_query, state)


async def handle_bet_type(callback_query: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    user_id = callback_query.from_user.id

    balances = await get_user_balance(user_id)

    amount = data.get("dice_bet_amount") or 0
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["usdt"])
    balance_label = (
        f"{EMOJI['funs']} FUNS"
        if use_funs
        else (f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс")
    )
    balance_value = (
        balances.get("funs_balance", 0)
        if use_funs
        else (balances.get("shrx_balance", 0) if use_shrx else balances.get("balance", 0))
    )




    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))

    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
        f"<b>{EMOJI['cube']} Выберите исход подброса кубикаㅤㅤ</b>\n\n"
        f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
        f"<blockquote>"
        f"• Чётное/Нечётное — 1.9x\n"
        f"• Больше/Меньше — 1.9x\n"
        f"• Число 1-6 — 5.7x"
        f"</blockquote></b>\n\n"
        f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Меньше (1-3)", callback_data="less"),
            InlineKeyboardButton(text="Больше (4-6)", callback_data="more"),
        ],
        [
            InlineKeyboardButton(text="Чётное (2,4,6)", callback_data="even"),
            InlineKeyboardButton(text="Нечётное (1,3,5)", callback_data="odd"),
        ],
        [
            InlineKeyboardButton(text="1", callback_data="number_1"),
            InlineKeyboardButton(text="2", callback_data="number_2"),
            InlineKeyboardButton(text="3", callback_data="number_3"),
            InlineKeyboardButton(text="4", callback_data="number_4"),
            InlineKeyboardButton(text="5", callback_data="number_5"),
            InlineKeyboardButton(text="6", callback_data="number_6"),
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="show_dice",
                icon_custom_emoji_id="5258236805890710909"
            ),
        ]
    ])

    await callback_query.message.edit_text(
        text=message_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )


_OUTCOME_CONFIGS = {
    "football": {
        "emoji": EMOJI["football"],
        "title": "Выберите исходы попадания мячаㅤㅤ",
        "coeff": "Выберите исходы, чтобы увидеть коэффициент!",
        "buttons": [
            ["⚽️ Мимо ворот:mimo_vorot", "⚽️ В штангу:shtanga"],
            ["⚽️ Гол в угол:gol_ugol", "⚽️ Гол от штанги:gol_shtanga"],
            ["⚽️ Гол в центр:gol_center"],
        ],
        "back": "show_football",
    },
    "basketball": {
        "emoji": EMOJI["basketball"],
        "title": "Выберите исходы попадания мячаㅤㅤ",
        "coeff": "Выберите исходы, чтобы увидеть коэффициент!",
        "buttons": [
            ["🏀 Отскок:otskok", "🏀 Близко:blizko"],
            ["🏀 Застрял:zastryanet", "🏀 Попал с краем:kray"],
            ["🏀 Прямое попадание:pryamo"],
        ],
        "back": "show_basketball",
    },
    "bowling": {
        "emoji": EMOJI["bowling"],
        "title": "Выберите исход броска шараㅤㅤ",
        "coeff": "Выберите исход, чтобы увидеть коэффициент!",
        "buttons": [
            ["Промах 🎳:promah", "Сбито 1 / 6 🎳:sbito1"],
            ["Сбито 3 / 6 🎳:sbito3", "Сбито 4 / 6 🎳:sbito4"],
            ["Сбито 5 / 6 🎳:sbito5", "Страйк 🎳:strike"],
        ],
        "back": "show_bowling",
    },
    "darts": {
        "emoji": EMOJI["darts"],
        "title": "Выберите исход броска дротикаㅤㅤ",
        "coeff": "Выберите исход, чтобы увидеть коэффициент!",
        "buttons": [
            ["🎯 В Центр:centr", "🎯 Промах:promax"],
            ["🎯 Сектор 1 🔴:beloe1", "🎯 Сектор 2 ⚪️:krasnoe1"],
            ["🎯 Сектор 3 🔴:beloe2", "🎯 Сектор 4 ⚪️:karsnoe2"],
        ],
        "back": "show_darts",
    },
    "russianroulete": {
        "emoji": EMOJI["pistolet"],
        "title": "Выберите число пуль в барабанеㅤㅤ",
        "coeff": "• 1 Пуля — 1.13х\n• 2 Пули — 1.3х\n• 3 Пули  — 1.9х\n• 4 Пули — 2.8х\n• 5 Пуль — 5.6х",
        "buttons": [
            ["1 Пуля:1pulya", "2 Пули:2pulya"],
            ["3 Пули:3pulya", "4 Пули:4pulya", "5 Пуль:5pulya"],
        ],
        "back": "show_russianroulete",
    },
}


async def build_bet_outcome(game, user_id, state, from_text=False):
    cfg = _OUTCOME_CONFIGS.get(game)
    if cfg is None:
        return None, None
    if "build" in cfg:
        return await cfg["build"](user_id, state, from_text)

    data = await state.get_data()
    balances = await get_user_balance(user_id)
    amount = data.get("dice_bet_amount") or 0
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    ucur = data.get("ucur", "usdt")
    if cfg.get("usd_only"):
        balance_value = balances["balance"]
        balance_label = f"{EMOJI['money']} Баланс"
        if ucur == "stars":
            amount_text = fmt_amount(float(amount) / USD_PER_STAR, False)
            currency = EMOJI["stars"]
            balance_text = fmt_amount(balance_value / USD_PER_STAR, False)
        else:
            amount_text = f"{float(amount):.2f}"
            currency = EMOJI["usdt"]
            balance_text = f"{balance_value:.2f}"
    else:
        if use_funs:
            balance_value = balances.get("funs_balance", 0) or 0
            balance_label = f"{EMOJI['funs']} FUNS"
        elif use_shrx:
            balance_value = balances["shrx_balance"]
            balance_label = f"{EMOJI['SHARX']} SHARX"
        else:
            balance_value = balances["balance"]
            balance_label = f"{EMOJI['money']} Баланс"
        currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, ucur)

    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
        f"<b>{cfg['emoji']} {cfg['title']}</b>\n\n"
        f"<b>{EMOJI['rocket2']} Коэффициенты:</b>\n<blockquote><b>{cfg['coeff']}</b></blockquote>\n\n"
        f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
    )

    choices = data.get("choices", [])

    def _mk(row):
        out = []
        for bt in row:
            label, key = bt.split(":", 1)
            out.append(InlineKeyboardButton(
                text=label,
                callback_data=key,
                style="primary" if key in choices else None,
            ))
        return out

    keyboard_rows = [_mk(row) for row in cfg["buttons"]]

    if choices and amount > 0:
        keyboard_rows.insert(0, [
            InlineKeyboardButton(
                text="Поставить",
                callback_data=f"{game}_{amount}",
                icon_custom_emoji_id="5260416304224936047"
            )
        ])

    keyboard_rows.append([
        InlineKeyboardButton(
            text="Назад",
            callback_data=cfg["back"],
            icon_custom_emoji_id="5258236805890710909"
        )
    ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    return message_text, keyboard


async def _build_fishing_outcome(user_id, state, from_text=False):
    data = await state.get_data()
    amount = data.get("dice_bet_amount") or 0
    use_funs, currency, balance_value, balance_label, is_token = await _cur_for(user_id, state)
    amount_text = fmt_amount(amount / USD_PER_STAR if currency == EMOJI["stars"] else amount, is_token)
    balance_text = fmt_amount(balance_value, is_token)
    message_text = (
        f"<b>{EMOJI['fishing']} Рыбалка</b>\n\n"
        f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
        f"<b>{EMOJI['money']} Баланс: {balance_text} {currency}</b>"
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"Рыбачить • {amount_text}{('$' if currency == EMOJI['dollar'] else (EMOJI['stars'] if currency == EMOJI['stars'] else ''))}", callback_data=f"fish_{amount}",
                                 icon_custom_emoji_id="5343609421316521960")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="show_fishing",
                                 icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text="Правила", callback_data="fish_rules", icon_custom_emoji_id="5258328383183396223")
        ]
    ])
    return message_text, keyboard


async def _build_twist_outcome(user_id, state, from_text=False):
    data = await state.get_data()
    amount = data.get("dice_bet_amount") or 0
    use_funs, currency, balance_value, balance_label, is_token = await _cur_for(user_id, state)
    amount_text = fmt_amount(amount / USD_PER_STAR if currency == EMOJI["stars"] else amount, is_token)
    balance_text = fmt_amount(balance_value, is_token)
    message_text = (
        f"<b>{EMOJI['twist']} Твист</b>\n\n"
        f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ\n\n"
        f"<b>{EMOJI['fullblue'] * 5} — {EMOJI['x']} 50</b>\n"
        f"<b>{EMOJI['fullblue'] * 4}{EMOJI['notblue']} — {EMOJI['x']} 6</b>\n"
        f"<b>{EMOJI['fullblue'] * 3}{EMOJI['needblue'] * 2} — {EMOJI['x']} 5</b>\n"
        f"<b>{EMOJI['fullblue'] * 3}{EMOJI['notblue'] * 2} — {EMOJI['x']} 3.4</b>\n"
        f"<b>{EMOJI['fullblue'] * 2}{EMOJI['needblue'] * 2}{EMOJI['notblue']} — {EMOJI['x']} 2.2</b>\n"
        f"<b>{EMOJI['fullblue'] * 2}{EMOJI['notblue'] * 3} — {EMOJI['x']} 0.1</b>\n"
        f"<b>{EMOJI['notblue'] * 5} — {EMOJI['x']} 0 {EMOJI['left']}</b>\n\n"
        f"<b>{EMOJI['l1up']}{EMOJI['lineup'] * 2}{EMOJI['centrup']}{EMOJI['lineup'] * 2}{EMOJI['l2down']}</b>\n"
        f"<b>{EMOJI['lineleft']}{EMOJI['blueheart']}{EMOJI['greenheart']}{EMOJI['yellowheart']}{EMOJI['orangeheart']}{EMOJI['redheart']}{EMOJI['lineright']}</b>\n"
        f"<b>{EMOJI['r1up']}{EMOJI['linedown'] * 2}{EMOJI['centrdown']}{EMOJI['linedown'] * 2}{EMOJI['r2down']}</b>\n\n"
        f"<b>{EMOJI['money']} Баланс: {balance_text} {currency}</b>"
    )
    keyboard_buttons = [
        [
            InlineKeyboardButton(
                text=f"Играть • {amount_text}{('$' if currency == EMOJI['dollar'] else (EMOJI['stars'] if currency == EMOJI['stars'] else ''))}",
                callback_data=f"twist_{amount}_{user_id}", icon_custom_emoji_id="5258508428212445001"
            )
        ]
    ]
    if not from_text:
        keyboard_buttons.append(
            [InlineKeyboardButton(text="Назад", callback_data="show_twist", icon_custom_emoji_id="5258236805890710909")]
        )
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return message_text, keyboard


async def _build_collector_outcome(user_id, state, from_text=False):
    data = await state.get_data()
    amount = data.get("dice_bet_amount", 0.0) or 0.0
    use_funs, currency, balance_value, balance_label, is_token = await _cur_for(user_id, state)
    amount_text = fmt_amount(amount / USD_PER_STAR if currency == EMOJI["stars"] else amount, is_token)
    balance_text = fmt_amount(balance_value, is_token)
    message_text = (
        f"<b>{EMOJI['collector']} Коллектор</b>\n\n"
        f"<b>{EMOJI['earn']} Ставка — {amount_text} {currency}\n\n{EMOJI['money2']} Банк игры — 0.00{currency}</b>\n\n"
        f"<b><blockquote><b>Прогресс</b></blockquote>\n"
        f"{EMOJI['rakushkaoff'] * 7}{EMOJI['moneyoff']}\n"
        f"<code>x2·x4·x8·x16·x32·x64·x128·256</code>\n\n"
        f"{EMOJI['zvezdaoff'] * 5}{EMOJI['moneyoff']}\n"
        f"<code>x1.5·x3·x6·x12·x24·х48</code>\n\n"
        f"{EMOJI['yakoroff'] * 3}{EMOJI['moneyoff']}\n"
        f"<code>x1.2·x2.4·x4.8·х9.6</code>\n\n"
        f"<blockquote><b>Вращаем!</b></blockquote></b>\n"
        f"<b>{EMOJI['l1up']}{EMOJI['lineup'] * 2}{EMOJI['centrup']}{EMOJI['lineup'] * 2}{EMOJI['l2down']}</b>\n"
        f"<b>{EMOJI['lineleft']}{EMOJI['kostion']}{EMOJI['cherepon']}{EMOJI['zvezdaon']}"
        f"{EMOJI['yakoron']}{EMOJI['rakushkaon']}{EMOJI['lineright']}</b>\n"
        f"<b>{EMOJI['r1up']}{EMOJI['linedown'] * 2}{EMOJI['centrdown']}{EMOJI['linedown'] * 2}{EMOJI['r2down']}</b>\n\n"
        f"<b>{EMOJI['money']} Баланс: {balance_text} {currency}</b>"
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=f"Играть • {amount_text}{('$' if currency == EMOJI['dollar'] else (EMOJI['stars'] if currency == EMOJI['stars'] else ''))}",
                callback_data=f"collector_{amount}"
            )
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="show_collector",
                                 icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text="Правила", callback_data="collector_rules",
                                 icon_custom_emoji_id="5258328383183396223")
        ]
    ])
    return message_text, keyboard


async def _build_keno_outcome(user_id, state, from_text=False):
    data = await state.get_data()
    amount = data.get("dice_bet_amount", 0) or 0
    use_funs, currency, balance_value, balance_label, is_token = await _cur_for(user_id, state)
    amount_text = fmt_amount(amount / USD_PER_STAR if currency == EMOJI["stars"] else amount, is_token)
    balance_text = fmt_amount(balance_value, is_token)
    if from_text:
        user = user_selections.get(user_id, {"numbers": [], "level": "low"})
        level_names = {"low": "Низкий", "medium": "Средний", "high": "Высокий"}
        level = user.get("level", data.get("keno_level", "low"))
    else:
        user = get_user_keno(user_id)
        level_names = {
            "low": f"Низкий {EMOJI.get('low', '')}",
            "medium": f"Средний {EMOJI.get('medium', '')}",
            "high": f"Высокий {EMOJI.get('high', '')}"
        }
        level = user.get("level", "low")
    numbers = user.get("numbers", [])
    num_chosen = len(numbers)
    selected_level_name = level_names.get(level, "Низкий")
    message_text = (
        f"<b>{EMOJI.get('keno', '')} Кено</b>\n\n"
        f"<b>{EMOJI.get('earn', '')} Ставка: {amount_text} {currency}</b>\n\n"
        f"Выбрано чисел — <b>{num_chosen}</b>\n"
        f"Уровень риска — <b>{selected_level_name}</b>\n\n"
    )
    if num_chosen > 0:
        message_text += f"Числа — <b>{', '.join(map(str, numbers))}</b>\n\n"
    message_text += f"<b>{EMOJI['money']} Баланс: {balance_text} {currency}</b>"
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"Играть • {amount_text}{('$' if currency == EMOJI['dollar'] else (EMOJI['stars'] if currency == EMOJI['stars'] else ''))}", callback_data=f"keno_{amount}",
                                 icon_custom_emoji_id="5258508428212445001")
        ],
        [
            InlineKeyboardButton(text="Числа", callback_data="keno_choose", icon_custom_emoji_id="5226513232549664618"),
            InlineKeyboardButton(text="Риск", callback_data="keno_level", icon_custom_emoji_id="5999357413092756455")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="show_kenoo", icon_custom_emoji_id="5258236805890710909"),
        ]
    ])
    return message_text, keyboard


_OUTCOME_CONFIGS.update({
    "fishing": {"build": _build_fishing_outcome},
    "twist": {"build": _build_twist_outcome},
    "collector": {"build": _build_collector_outcome},
    "keno": {"build": _build_keno_outcome},
})


async def handle_bet_russianroulete(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("russianroulete", user_id, state)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
async def handle_bet_russianroulete1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("russianroulete", user_id, state)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)
@dp.callback_query(F.data == "fishing_edit")
async def handle_bet_fishing(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("fishing", user_id, state)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")

async def handle_bet_fishing1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("fishing", user_id, state)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)

async def handle_bet_twist(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("twist", user_id, state, from_text=False)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")

async def handle_bet_twist1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("twist", user_id, state, from_text=False)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)

async def handle_bet_keno(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    data = await state.get_data()
    amount = data.get("dice_bet_amount", 0.0) or 0.0
    if amount <= 0:
        await callback_query.answer("Сначала выбери ставку", show_alert=True)
        return
    user_id = callback_query.from_user.id
    text, kb = await _build_keno_outcome(user_id, state)
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")

async def handle_bet_keno1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await _build_keno_outcome(user_id, state)
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)

async def handle_bet_collector(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    data = await state.get_data()
    amount = data.get("dice_bet_amount", 0.0)
    if amount is None:
        amount = 0.0
    if amount <= 0:
        await callback_query.answer("Сначала выбери ставку", show_alert=True)
        return
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("collector", user_id, state)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")

async def auto_take(user_id, collector, balances, first_name, last_name):
    payouts = []
    collected_symbol = None


    if collector["shells"] >= MAX_SHELLS:  
        mult = SHELL_MULTS[-1]  
        collector["shells"] = 0
        collected_symbol = "shell"
        payouts.append(mult)


    if collector["stars"] >= MAX_STARS:
        mult = STAR_MULTS[-1]
        collector["stars"] = 0
        collected_symbol = "star"
        payouts.append(mult)


    if collector["anchors"] >= MAX_ANCHORS:
        mult = ANCHOR_MULTS[-1]
        collector["anchors"] = 0
        collected_symbol = "anchor"
        payouts.append(mult)

    if not payouts:
        return 0, None


    mult = random.choice(payouts)
    win = collector["amount"] * mult

    _u_data = await state.get_data() if state is not None else {}
    _u_funs = _u_data.get("use_funs", False)
    _u_shrx = _u_data.get("use_shrx", False)
    if _u_funs:
        await set_user_balance(
            user_id,
            balance=balances["balance"],
            bonusbalance=balances["shrx_balance"],
            funs_balance=(balances.get("funs_balance", 0) or 0) + win
        )
    elif _u_shrx:
        await set_user_balance(
            user_id,
            balance=balances["balance"],
            bonusbalance=(balances.get("shrx_balance", 0) or 0) + win,
            funs_balance=balances.get("funs_balance", 0) or 0
        )
    else:
        await set_user_balance(
            user_id,
            balance=balances["balance"] + win,
            bonusbalance=balances["shrx_balance"],
            funs_balance=balances.get("funs_balance", 0) or 0
        )
    return win, collected_symbol


import random



def maybe_decrement_progress(collector):
    if random.random() < 0.42:  
        if collector["shells"] > 0:
            collector["shells"] -= 1
        if collector["stars"] > 0:
            collector["stars"] -= 1
        if collector["anchors"] > 0:
            collector["anchors"] -= 1
        return True
    return False


@dp.callback_query(F.data == "collector_take")
async def collector_take(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    data = await state.get_data()
    _, _ks = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
    collector = data.get("collector")
    if not collector or not collector.get("active"):
        await callback_query.answer("Игра не активна", show_alert=True)
        return


    from_message = data.get("from_message", False)

    balances = await get_user_balance(user_id)
    first_name, last_name = await get_user_names(user_id)


    base_bank = calculate_collector_bank(
        collector["amount"],
        collector["shells"],
        collector["stars"],
        collector["anchors"]
    )

    if base_bank <= 0:
        await callback_query.answer(
            "Банк пуст",
            show_alert=True
        )
        return

    bonus_text = ""
    bonus_amount = 0.0
    total_bank = base_bank  


    current_mults = []
    if collector["shells"] > 0:
        current_mults.append(SHELL_MULTS[collector["shells"] - 1])
    if collector["stars"] > 0:
        current_mults.append(STAR_MULTS[collector["stars"] - 1])
    if collector["anchors"] > 0:
        current_mults.append(ANCHOR_MULTS[collector["anchors"] - 1])

    max_mult = max(current_mults) if current_mults else 0


    _use_funs_c = data.get("use_funs", False)
    _use_shrx_c = data.get("use_shrx", False)
    if _use_funs_c:
        await set_user_balance(
            user_id,
            balance=balances["balance"],
            bonusbalance=balances["shrx_balance"],
            funs_balance=(balances.get("funs_balance", 0) or 0) + total_bank
        )
    elif _use_shrx_c:
        await set_user_balance(
            user_id,
            balance=balances["balance"],
            bonusbalance=balances["shrx_balance"] + total_bank,
            funs_balance=balances.get("funs_balance", 0) or 0
        )
    else:
        await set_user_balance(
            user_id,
            balance=balances["balance"] + total_bank,
            bonusbalance=balances["shrx_balance"],
            funs_balance=balances.get("funs_balance", 0) or 0
        )


    balances = await get_user_balance(user_id)


    await state.update_data(collector=None)


    display_bank = 0.0


    _cur_e, _cur_s = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
    _cur_bal = _amt_ctx(data.get("use_shrx", False), data.get("use_funs", False), balances, data.get("ucur", "usdt"))[0]
    text = render_collector_text(
        collector,
        balances,
        current_bank=display_bank,
        winning=base_bank,
        cur_emoji=_cur_e,
        cur_sfx=_cur_s,
        cur_balance=_cur_bal,
        ucur=data.get("ucur", "usdt")
    )

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    await save_game_results(
        user_id=user_id,
        bet_amount=collector["amount"],
        is_win=total_bank,  
        use_shrx=use_shrx,
        use_funs=use_funs,
        coefficient=round(total_bank / collector["amount"], 2),
        settle=False,
        game_type="collector"
    )


    if from_message:
        play_callback = f"collector_msg_{collector['amount']}_{user_id}"
        part_callback = "collector_part"
        take_callback = "collector_take"
    else:
        play_callback = f"collector_{collector['amount']}_{user_id}"
        part_callback = "collector_part"
        take_callback = "collector_take"


    keyboard_rows = [
        [
            InlineKeyboardButton(
                text=f"Играть · {_amt_disp(collector['amount'], data)}{_cur_s}",
                callback_data=play_callback
            )
        ],
        [
            InlineKeyboardButton(
                text=f"Забрать · {_amt_disp(display_bank * 0.10, data)}{_cur_s}",
                callback_data=part_callback
            ),
            InlineKeyboardButton(
                text=f"Всё · {_amt_disp(display_bank, data)}{_cur_s}",
                callback_data=take_callback
            )
        ]
    ]


    if not from_message:
        keyboard_rows.append([
            InlineKeyboardButton(text="Назад", callback_data="show_collector",
                                 icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text="Правила", callback_data="collector_rules",
                                 icon_custom_emoji_id="5258328383183396223")
        ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)


    await callback_query.message.edit_text(
        text=text,
        parse_mode="HTML",
        reply_markup=keyboard
    )


    try:

        row = await get_user_full(user_id)

        if row:
            balance_db, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name_db, last_name_db = row
            if reg_date:
                registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                days = (datetime.now() - registration_date).days
            else:
                days = 0
        else:
            balance_db = bonusbalance = league = wins = games = bets = winrate = xp = 0
            first_name_db = last_name_db = None
            days = 0




        current_xp = xp

        current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
            current_xp)

        current_league_display = get_league_display_name(current_league_key)
        current_league_emoji = get_league_emoji(current_league_key)


        if first_name_db:
            if last_name_db:
                display_name = f"{first_name_db} {last_name_db}"
            else:
                display_name = first_name_db
        else:
            display_name = "Аноним"


        progress_before = (
            f"{EMOJI['rakushkaon']} Ракушки: {collector['shells']}/{MAX_SHELLS}\n"
            f"{EMOJI['zvezdaon']} Звёзды: {collector['stars']}/{MAX_STARS}\n"
            f"{EMOJI['yakoron']} Якоря: {collector['anchors']}/{MAX_ANCHORS}"
        )


        message_channel = render_collector_text(
            collector,
            balances,
            current_bank=display_bank,
            winning=base_bank,
            cur_emoji=_cur_e,
            cur_sfx=_cur_s,
            cur_balance=_cur_bal,
            ucur=data.get("ucur", "usdt")
        )


        message_channel = message_channel.replace(
            f"<b>{EMOJI['money']} Баланс: {_cur_bal} {_cur_e}</b>", "")


        message_channel += (
            f"<blockquote>"
            f"<i><b>{EMOJI['max_win']} Выигрыш зачислен на счёт "
            f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n"
            f"{EMOJI['lucky']} Желаем удачи в следующих ставках!</b></i>"
            f"</blockquote>"
        )


        take_admin = (
            f"<b>{EMOJI['profile']} Игрок: {display_name}</b>"
            f"<blockquote><b>⤷{EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</b></blockquote>\n\n"
            f"<b>{EMOJI['collector']} Игра: Коллектор</b>\n\n"
            f"<b>{EMOJI['deposit']} Прогресс до авто-выигрыша:</b>\n"
            f"<blockquote><b>{progress_before}</b></blockquote>\n\n"
            f"<b>{EMOJI['bank']} Забран банк: {_amt_disp(base_bank, data)}{_ks}</b>\n"
        )

        take_admin += f"\n<b>{EMOJI['rocket2']} Смотрим игру {EMOJI['strelka']}</b>"


        msg_admin = await bot.send_message(
            chat_id=FORWARD_ID,
            text=take_admin,
            parse_mode="HTML"
        )


        msg_gif = await bot.send_animation(
            chat_id=FORWARD_ID,
            animation=WIN_GIF,  
            caption=message_channel,
            parse_mode="HTML"
        )


        if CHANNEL_ID:
            if msg_admin:
                await bot.forward_message(
                    chat_id=CHANNEL_ID,
                    from_chat_id=FORWARD_ID,
                    message_id=msg_admin.message_id
                )
            await asyncio.sleep(1)
            if msg_gif:
                await bot.forward_message(
                    chat_id=CHANNEL_ID,
                    from_chat_id=FORWARD_ID,
                    message_id=msg_gif.message_id
                )

    except Exception as e:
        print(f"Ошибка при отправке забора банка админу/в канал: {e}")



@dp.callback_query(F.data == "collector_part")
async def collector_part(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    data = await state.get_data()
    _, _ks = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
    collector = data.get("collector")
    if not collector or not collector.get("active"):
        await callback_query.answer("Игра не активна", show_alert=True)
        return

    data = await state.get_data()

    if data.get("cashout_locked"):
        await callback_query.answer("Подождите", show_alert=True)
        return

    await state.update_data(cashout_locked=True)


    from_message = data.get("from_message", False)

    balances = await get_user_balance(user_id)
    first_name, last_name = await get_user_names(user_id)


    bank = calculate_collector_bank(
        collector["amount"],
        collector["shells"],
        collector["stars"],
        collector["anchors"]
    )

    if bank <= 0:
        await callback_query.answer(
            "Банк пуст",
            show_alert=True
        )
        return

    part_amount = 0.0
    info_text = ""
    unlucky = random.random() < 0.42

    if unlucky:

        collector["shells"] = max(0, collector["shells"] - 1)
        collector["stars"] = max(0, collector["stars"] - 1)
        collector["anchors"] = max(0, collector["anchors"] - 1)
        info_text = f"{EMOJI['sad']} Увы! Прогресс уменьшен"
        bank = calculate_collector_bank(
            collector["amount"],
            collector["shells"],
            collector["stars"],
            collector["anchors"]
        )  
    else:

        part_amount = round(bank * 0.10, 2)
        bank -= part_amount  
        info_text = f"{EMOJI['add']} Вы забрали 10% банка: {_amt_disp(part_amount, data)}{EMOJI["usdt"]}"

        _use_funs_p = data.get("use_funs", False)
        _use_shrx_p = data.get("use_shrx", False)
        if _use_funs_p:
            await set_user_balance(
                user_id,
                balance=balances["balance"],
                bonusbalance=balances["shrx_balance"],
                funs_balance=(balances.get("funs_balance", 0) or 0) + part_amount
            )
        elif _use_shrx_p:
            await set_user_balance(
                user_id,
                balance=balances["balance"],
                bonusbalance=balances["shrx_balance"] + part_amount,
                funs_balance=balances.get("funs_balance", 0) or 0
            )
        else:
            await set_user_balance(
                user_id,
                balance=balances["balance"] + part_amount,
                bonusbalance=balances["shrx_balance"],
                funs_balance=balances.get("funs_balance", 0) or 0
            )


    await state.update_data(collector=collector)


    balances = await get_user_balance(user_id)

    await state.update_data(
        partial_withdrawn=data.get("partial_withdrawn", 0) + part_amount,
        cashout_locked=False
    )


    if from_message:
        play_callback = f"collector_msg_{collector['amount']}_{user_id}"
        part_callback = "collector_part"
        take_callback = "collector_take"
    else:
        play_callback = f"collector_{collector['amount']}_{user_id}"
        part_callback = "collector_part"
        take_callback = "collector_take"

    _cur_e, _cur_s = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))

    keyboard_rows = [
        [
            InlineKeyboardButton(
                text=f"Играть · {_amt_disp(collector['amount'], data)}{_cur_s}",
                callback_data=play_callback
            )
        ],
        [
            InlineKeyboardButton(
                text=f"Забрать · {_amt_disp(round(bank * 0.10, 2), data)}{_cur_s}",
                callback_data=part_callback
            ),
            InlineKeyboardButton(
                text=f"Всё · {_amt_disp(bank, data)}{_cur_s}",
                callback_data=take_callback
            )
        ]
    ]


    if not from_message:
        keyboard_rows.append([
            InlineKeyboardButton(text="Назад", callback_data="show_collector",
                                 icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text="Правила", callback_data="collector_rules",
                                 icon_custom_emoji_id="5258328383183396223")
        ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    await save_game_results(
        user_id=user_id,
        bet_amount=collector["amount"],  
        is_win=part_amount,  
        use_shrx=use_shrx,
        use_funs=use_funs,
        coefficient=round(part_amount / collector["amount"], 2) if part_amount > 0 else 0,
        settle=False,
        game_type="collector"
    )

    _cur_bal = _amt_ctx(data.get("use_shrx", False), data.get("use_funs", False), balances, data.get("ucur", "usdt"))[0]
    text = render_collector_text(
        collector,
        balances,
        current_bank=bank,
        cur_emoji=_cur_e,
        cur_sfx=_cur_s,
        cur_balance=_cur_bal,
        ucur=data.get("ucur", "usdt")
    )

    await callback_query.message.edit_text(
        text=text,
        parse_mode="HTML",
        reply_markup=keyboard
    )


async def collector_spin(user_id, amount, from_message, callback_query, state):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    callback_data = callback_query.data
    parts = callback_data.split("_")
    try:
        if from_message:
            amount = float(parts[2])
            owner_id = int(parts[3])
        else:
            amount = float(parts[1])
            owner_id = int(parts[2]) if len(parts) >= 3 else user_id
    except (IndexError, ValueError):
        await callback_query.answer("Ошибка обработки запроса", show_alert=True)
        return
    if user_id != owner_id:
        await callback_query.answer("❌ Это не твоя игра", show_alert=True)
        return

    if from_message:
        spin_cb = f"collector_msg_{amount}_{user_id}"
        part_cb = "collector_part"
        take_cb = "collector_take"
    else:
        spin_cb = f"collector_{amount}_{user_id}"
        part_cb = "collector_part"
        take_cb = "collector_take"

    await state.update_data(from_message=from_message)

    data = await state.get_data()
    _, _ks = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
    balances = await get_user_balance(user_id)
    first_name = callback_query.from_user.first_name
    last_name = callback_query.from_user.last_name

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    earned_xp = await add_user_xp(user_id, amount, first_name, last_name) if not use_shrx and not use_funs else 0

    collector = data.get("collector")
    if not collector:
        collector = {
            "amount": amount,
            "shells": 0,
            "stars": 0,
            "anchors": 0,
            "active": True
        }

    _use_funs_s = use_funs
    _use_shrx_s = use_shrx
    if _use_funs_s:
        _bal_c = balances.get("funs_balance", 0) or 0
    elif _use_shrx_s:
        _bal_c = balances.get("shrx_balance", 0) or 0
    else:
        _bal_c = balances.get("balance", 0) or 0

    if _bal_c < amount:
        await callback_query.answer("Недостаточно средств", show_alert=True)
        return

    if amount is None or amount <= 0:
        return

    import uuid

    game_id = str(uuid.uuid4())

    await state.update_data(
        game_id=game_id,
        cashout_processed=False,
        partial_withdrawn=0,
        cashout_locked=False
    )

    await record_game_cashout(game_id, user_id)

    if _use_funs_s:
        await set_user_balance(user_id, balances["balance"], balances["shrx_balance"], _bal_c - amount)
    elif _use_shrx_s:
        await set_user_balance(user_id, balances["balance"], _bal_c - amount, balances.get("funs_balance", 0) or 0)
    else:
        await set_user_balance(user_id, _bal_c - amount, balances["shrx_balance"], balances.get("funs_balance", 0) or 0)

    symbol = random.choices(COLLECTOR_SYMBOLS, weights=COLLECTOR_WEIGHTS)[0]

    winning_symbols = ["shell", "star", "anchor"]
    losing_symbols = ["cherepon", "kosti"]

    if symbol == "shell" and collector["shells"] < MAX_SHELLS:
        collector["shells"] += 1
    elif symbol == "star" and collector["stars"] < MAX_STARS:
        collector["stars"] += 1
    elif symbol == "anchor" and collector["anchors"] < MAX_ANCHORS:
        collector["anchors"] += 1
    elif symbol == "cherepon":
        collector["shells"] = max(0, collector["shells"] - 1)
        collector["stars"] = max(0, collector["stars"] - 1)
        collector["anchors"] = max(0, collector["anchors"] - 1)

    payout = 0
    collected_symbol = None
    winning = None
    bonus_amount = 0
    win_bonus_percent = 0
    bonus_text = 0
    if collector["shells"] >= MAX_SHELLS:
        payout = collector["amount"] * SHELL_MULTS[-1]
        collector["shells"] = 0
        collected_symbol = "shell"
        winning = payout
    elif collector["stars"] >= MAX_STARS:
        payout = collector["amount"] * STAR_MULTS[-1]
        collector["stars"] = 0
        collected_symbol = "star"
        winning = payout
    elif collector["anchors"] >= MAX_ANCHORS:
        payout = collector["amount"] * ANCHOR_MULTS[-1]
        collector["anchors"] = 0
        collected_symbol = "anchor"
        winning = payout

    if payout > 0:
        balances = await get_user_balance(user_id)
        if _use_funs_s:
            await set_user_balance(user_id, balances["balance"], balances["shrx_balance"], (balances.get("funs_balance", 0) or 0) + payout)
        elif _use_shrx_s:
            await set_user_balance(user_id, balances["balance"], (balances.get("shrx_balance", 0) or 0) + payout, balances.get("funs_balance", 0) or 0)
        else:
            await set_user_balance(user_id, balances["balance"] + payout, balances["shrx_balance"], balances.get("funs_balance", 0) or 0)
        balances = await get_user_balance(user_id)

    await state.update_data(collector=collector)

    bank = calculate_collector_bank(
        collector["amount"],
        collector["shells"],
        collector["stars"],
        collector["anchors"]
    )

    _cur_e, _cur_s = _cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))
    _cur_bal = _amt_ctx(data.get('use_shrx', False), data.get('use_funs', False), balances, data.get('ucur', 'usdt'))[0]
    text = render_collector_text(
        collector=collector,
        balances=balances,
        dropped_symbol=symbol,
        current_bank=bank,
        earned_xp=earned_xp,
        user_id=user_id,
        winning=winning,
        cur_emoji=_cur_e,
        cur_sfx=_cur_s,
        cur_balance=_cur_bal,
        ucur=data.get("ucur", "usdt")
    )

    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    await save_game_results(
        user_id=user_id,
        bet_amount=amount,
        is_win=(payout > 0),
        use_shrx=use_shrx,
        use_funs=use_funs,
        coefficient=(payout / amount if payout > 0 else 0),
        settle=False,
        game_type="collector"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=f"Играть · {_amt_disp(collector['amount'], data)}{_cur_s}",
                callback_data=spin_cb,
                icon_custom_emoji_id="5258508428212445001"
            )
        ],
        [
            InlineKeyboardButton(
                text=f"Забрать · {_amt_disp(bank * 0.10, data)}{_cur_s}",
                callback_data=part_cb
            ),
            InlineKeyboardButton(
                text=f"Всё · {_amt_disp(bank, data)}{_cur_s}",
                callback_data=take_cb
            )
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="show_collector",
                                 icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text="Правила", callback_data="collector_rules",
                                 icon_custom_emoji_id="5258328383183396223")
        ]
    ])

    try:
        await callback_query.message.edit_text(
            text=text,
            reply_markup=keyboard,
            parse_mode='HTML'
        )
    except Exception:
        try:
            await callback_query.message.delete()
        except Exception:
            pass
        await callback_query.message.answer(
            text=text,
            reply_markup=keyboard,
            parse_mode='HTML'
        )

    await check_league_promotions(user_id, bot)

    try:
        row = await get_user_full(user_id)
        if row:
            balance_db, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name_db, last_name_db = row
            if reg_date:
                registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                days = (datetime.now() - registration_date).days
            else:
                days = 0
        else:
            balance_db = bonusbalance = league = wins = games = bets = winrate = xp = 0
            first_name_db = last_name_db = None
            days = 0

        current_xp = xp

        current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
            current_xp)

        current_league_display = get_league_display_name(current_league_key)
        current_league_emoji = get_league_emoji(current_league_key)

        if first_name_db:
            if last_name_db:
                display_name = f"{first_name_db} {last_name_db}"
            else:
                display_name = first_name_db
        else:
            display_name = "Аноним"

        symbol_emoji = {
            "shell": EMOJI["rakushkaon"],
            "star": EMOJI["zvezdaon"],
            "anchor": EMOJI["yakoron"],
            "cherepon": EMOJI["cherepon"],
            "kosti": EMOJI["kostion"]
        }.get(symbol, "❓")

        progress_text = (
            f"{EMOJI['rakushkaon']} Ракушки: {collector['shells']}/{MAX_SHELLS}\n"
            f"{EMOJI['zvezdaon']} Звёзды: {collector['stars']}/{MAX_STARS}\n"
            f"{EMOJI['yakoron']} Якоря: {collector['anchors']}/{MAX_ANCHORS}"
        )

        result_info = ""
        if payout > 0:
            result_info = f"<b>{EMOJI['galka']} Выигрыш: +{_amt_disp(payout, data)}{_ks}</b>\n"
            result_info += f"<b>{EMOJI['trophy']} VIP прогресс: +{earned_xp:.2f} XP</b>\n"
        else:
            result_info = f"<b>{EMOJI['krest']} Проигрыш: {_amt_disp(amount, data)}{_ks}\n{EMOJI['trophy']} VIP прогресс: +{earned_xp:.2f} XP</b>\n"

        lines = []
        if winning is not None and winning > 0:
            lines.append(f"<blockquote><b>{EMOJI['galka']} Победа! (+{_amt_disp(winning, data)}{_ks})</b></blockquote>")
        if bonus_text:
            lines.append(f"<blockquote><b>{bonus_text}</b></blockquote>")
        if earned_xp is not None:
            lines.append(f"<blockquote><b>{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</b></blockquote>")
        top_block_channel = "\n".join(lines)

        message_channel = render_collector_text(
            collector=collector,
            balances=balances,
            dropped_symbol=symbol,
            current_bank=bank,
            earned_xp=earned_xp,
            user_id=user_id,
            winning=winning,
            cur_emoji=_cur_e,
            cur_sfx=_cur_s,
            cur_balance=_cur_bal,
            ucur=data.get("ucur", "usdt")
        )

        message_channel = message_channel.replace(
            f"<b>{EMOJI['money']} Баланс: {_cur_bal} {_cur_e}</b>", "")

        if payout > 0:
            message_channel += (
                f"\n<blockquote>"
                f"<i><b>{EMOJI['max_win']} Выигрыш зачислен на счёт "
                f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n"
                f"{EMOJI['lucky']} Желаем удачи в следующих ставках!</b></i>"
                f"</blockquote>"
            )
        else:
            message_channel += f"<b><i><blockquote><b>{EMOJI['lucky']} Желаем удачи в следующих ставках!</b></blockquote></i></b>"

        bet_admin = (
            f"<b>{EMOJI['profile']} Игрок: {display_name}</b>"
            f"<blockquote><b>⤷{EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</b></blockquote>\n\n"
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}</b>\n\n"
            f"<b>{EMOJI['collector']} Игра: Коллектор\n\n"
            f"{EMOJI['rocket2']} Смотрим результат {EMOJI['strelka']}</b>"
        )

        if symbol in winning_symbols:
            gif_file_id = WIN_GIF
        elif symbol in losing_symbols:
            gif_file_id = LOSE_GIF
        else:
            gif_file_id = WIN_GIF if payout > 0 else LOSE_GIF

        msg1 = await bot.send_message(
            chat_id=FORWARD_ID,
            text=bet_admin,
            parse_mode="HTML"
        )

        msg3 = await bot.send_animation(
            chat_id=FORWARD_ID,
            animation=gif_file_id,
            caption=message_channel,
            parse_mode="HTML"
        )

        await add_to_queue({
            "chat_id": CHANNEL_ID,
            "steps": [
                {
                    "type": "forward",
                    "from_chat_id": FORWARD_ID,
                    "message_id": msg1.message_id
                },
                {
                    "type": "forward",
                    "from_chat_id": FORWARD_ID,
                    "message_id": msg3.message_id
                }
            ]
        })

    except Exception as e:
        print(f"Ошибка при отправке коллектора админу/в канал: {e}")


@dp.callback_query(F.data.startswith("collector_") & ~F.data.startswith("collector_msg_") & ~F.data.startswith(
    "collector_part_msg_") & ~F.data.startswith("collector_all_msg_"))
async def play_collector(callback_query: CallbackQuery, state: FSMContext):
    """Обработчик для игры Коллектор (кнопка)"""
    user_id = callback_query.from_user.id
    parts = callback_query.data.split("_")
    if len(parts) >= 2:
        action = parts[1]
        if action == "take":
            await collector_take(callback_query, state)
            return
        if action == "part":
            await collector_part(callback_query, state)
            return
        if action == "rules":
            await handle_collector_rules(callback_query, state)
            return
    await collector_spin(user_id, None, False, callback_query, state)

async def play_collector_from_message(callback_query: CallbackQuery, state: FSMContext):
    """Обработчик для игры Коллектор из сообщения"""
    user_id = callback_query.from_user.id
    await collector_spin(user_id, None, True, callback_query, state)

@dp.callback_query(F.data.startswith("collector_msg_"))
async def play_collector_msg(callback_query: CallbackQuery, state: FSMContext):
    """Обработчик спина Коллектора из сообщения (collector_msg_...)"""
    user_id = callback_query.from_user.id
    await collector_spin(user_id, None, True, callback_query, state)


@dp.callback_query(F.data.startswith("keno_level_"))
async def process_level_choice(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id

    level_key = callback_query.data.split("_")[-1]


    await state.update_data(keno_level=level_key)


    if user_id in user_selections:
        user_selections[user_id]["level"] = level_key
    else:
        user_selections[user_id] = {"numbers": [], "level": level_key}


    await handle_keno_level(callback_query, state)
    await callback_query.answer(f"Выбран уровень: {level_key.capitalize()}")


async def handle_keno_level(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    data = await state.get_data()
    level_key = data.get("keno_level", "low")
    user = user_selections.get(user_id, {"numbers": [], "level": "low"})
    selected_numbers = user.get("numbers", [])
    numbers_count = len(selected_numbers)
    level_names = {
        "low": f"Низкий {EMOJI['low']}",
        "medium": f"Средний {EMOJI['medium']}",
        "high": f"Высокий {EMOJI['high']}"
    }
    numbers_str = ", ".join(str(n) for n in selected_numbers) if selected_numbers else ""
    text = f"<b>Уровень риска — {level_names.get(level_key, 'Низкий')}</b>\n\nВыберите число от 1 до 40, чтобы узнать коэффициенты!"
    if numbers_count > 0:
        coeffs = get_keno_coeffs(level_key, numbers_count)
        coeffs_text = ' '.join(
            f"{c} {EMOJI['right']}" if i < len(coeffs) - 1 else str(c)
            for i, c in enumerate(coeffs)
        )
        text = (
            f"<b>Уровень риска — {level_names.get(level_key, 'Низкий')}</b>\n\n"
            f"<b>Выбрано чисел — {numbers_count}</b>\n"
            f"<b>Числа — {numbers_str}</b>\n\n"
            f"<b><blockquote>Коэффициенты — {coeffs_text}</blockquote></b>"
        )
    level_emojis = {"low": "🟢", "medium": "🟡", "high": "🔴"}
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=f"{level_emojis['low']} Низкий" if level_key == "low" else "Низкий",
                callback_data="keno_level_low"
            ),
            InlineKeyboardButton(
                text=f"{level_emojis['medium']} Средний" if level_key == "medium" else "Средний",
                callback_data="keno_level_medium"
            ),
            InlineKeyboardButton(
                text=f"{level_emojis['high']} Высокий" if level_key == "high" else "Высокий",
                callback_data="keno_level_high"
            )
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="keno_confirm", icon_custom_emoji_id="5258236805890710909")
        ]
    ])
    await callback_query.message.edit_text(text=text, reply_markup=keyboard, parse_mode="HTML")


@dp.callback_query(lambda c: c.data.startswith("twist_"))
async def handle_twist_play(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    parts = callback_query.data.split("_")
    amount = float(parts[1])
    try:
        owner_id = int(parts[2])
    except (IndexError, ValueError):
        owner_id = None
    if callback_query.from_user.id != owner_id:
        await callback_query.answer("❌ Это не твоя игра", show_alert=True)
        return

    import time
    user_id = callback_query.from_user.id
    now = time.time()
    last = TWIST_COOLDOWN.get(user_id, 0)
    if now - last < 1:
        await callback_query.answer("⏳ Подождите перед следующим спином", show_alert=True)
        return
    TWIST_COOLDOWN[user_id] = now

    data = await state.get_data()
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    data["ucur"] = await user_currency(user_id)
    balances = await get_user_balance(user_id)

    if use_funs:
        if (balances.get("funs_balance", 0) or 0) < amount:
            await callback_query.answer(f"{EMOJI['krest']} <b>Недостаточно средств</b>", show_alert=True)
            return
    elif use_shrx:
        if balances.get("shrx_balance", 0) < amount:
            await callback_query.answer(f"{EMOJI['krest']} <b>Недостаточно средств</b>", show_alert=True)
            return
    else:
        if balances['balance'] < amount:
            await callback_query.answer(f"{EMOJI['krest']} <b>Недостаточно средств</b>", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    balance = balances["balance"]
    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0
    bonus_balance = balances.get("bonus_balance", 0)

    rolled_colors = random.choices(list(TWIST_HEARTS.keys()), k=5)
    counter = Counter(rolled_colors)

    winning_combinations = []
    total_win_amount = 0
    special_combo_type = None
    current_multiplier = 0

    sorted_colors = sorted(counter.items(), key=lambda x: x[1], reverse=True)
    colors_with_3 = [color for color, count in sorted_colors if count == 3]
    colors_with_2 = [color for color, count in sorted_colors if count == 2]

    if colors_with_3 and colors_with_2:
        special_combo_type = "3+2"
        color_3 = colors_with_3[0]
        color_2 = colors_with_2[0]
        multiplier = SPECIAL_MULTIPLIERS["3+2"]
        current_multiplier = multiplier
        win_amount = amount * multiplier
        winning_combinations.append({
            'type': 'special', 'combo_type': '3+2',
            'color_3': color_3, 'color_2': color_2,
            'heart_emoji_3': TWIST_HEARTS[color_3], 'heart_emoji_2': TWIST_HEARTS[color_2],
            'multiplier': multiplier, 'win_amount': win_amount
        })
        total_win_amount += win_amount

    elif len(colors_with_2) >= 2 and not special_combo_type:
        special_combo_type = "2+2"
        color_2_1 = colors_with_2[0]
        color_2_2 = colors_with_2[1]
        multiplier = SPECIAL_MULTIPLIERS["2+2"]
        current_multiplier = multiplier
        win_amount = amount * multiplier
        winning_combinations.append({
            'type': 'special', 'combo_type': '2+2',
            'color_2_1': color_2_1, 'color_2_2': color_2_2,
            'heart_emoji_1': TWIST_HEARTS[color_2_1], 'heart_emoji_2': TWIST_HEARTS[color_2_2],
            'multiplier': multiplier, 'win_amount': win_amount
        })
        total_win_amount += win_amount

    if not special_combo_type:
        for color, count in sorted_colors:
            if count >= 2:
                multiplier = TWIST_MULTIPLIERS.get(count, 0)
                current_multiplier = multiplier
                win_amount = amount * multiplier
                if win_amount > 0:
                    winning_combinations.append({
                        'type': 'regular', 'color': color, 'count': count,
                        'heart_emoji': TWIST_HEARTS[color],
                        'multiplier': multiplier, 'win_amount': win_amount
                    })
                    total_win_amount += win_amount

    if use_funs:
        new_funs = funs_balance - amount + total_win_amount
        await set_user_balance(user_id, balance, shrx_balance, new_funs)
    elif use_shrx:
        new_shrx = shrx_balance - amount + total_win_amount
        await set_user_balance(user_id, balance, new_shrx, funs_balance)
    else:
        new_balance = balance - amount + total_win_amount
        await set_user_balance(user_id, new_balance, shrx_balance, funs_balance)

    bonus_active = data.get('bonus_active', False)
    await save_game_results(
        user_id=user_id, bet_amount=amount, is_win=total_win_amount > amount,
        bonus_used=bonus_active, coefficient=current_multiplier,
        use_shrx=use_shrx, use_funs=use_funs, settle=False
    )

    balances = await get_user_balance(user_id)
    jp_emoji = EMOJI['shrx'] if use_shrx else EMOJI['funs'] if use_funs else EMOJI['usdt']
    cur_label = (EMOJI['shrx'] if use_shrx else EMOJI['funs'] if use_funs
                 else (EMOJI['stars'] if data.get("ucur") == "stars" else EMOJI['usdt']))

    winning_line = ""
    winning_index = 6

    if winning_combinations:
        main_combo = winning_combinations[0]
        if main_combo['type'] == 'special':
            if main_combo['combo_type'] == '3+2':
                winning_index = 2
                hearts_display = main_combo['heart_emoji_3'] * 3 + main_combo['heart_emoji_2'] * 2
                winning_line = f"<b>{hearts_display} — {EMOJI['x']} 5</b>"
            elif main_combo['combo_type'] == '2+2':
                winning_index = 4
                hearts_display = main_combo['heart_emoji_1'] * 2 + main_combo['heart_emoji_2'] * 2 + EMOJI['notblue']
                winning_line = f"<b>{hearts_display} — {EMOJI['x']} 2.2</b>"
        else:
            hearts_display = main_combo['heart_emoji'] * main_combo['count']
            if main_combo['count'] == 5:
                winning_index = 0
                winning_line = f"<b>{hearts_display} — {EMOJI['x']} 50</b>"
            elif main_combo['count'] == 4:
                winning_index = 1
                winning_line = f"<b>{hearts_display}{EMOJI['notblue']} — {EMOJI['x']} 6</b>"
            elif main_combo['count'] == 3:
                winning_index = 3
                winning_line = f"<b>{hearts_display}{EMOJI['notblue']}{EMOJI['notblue']} — {EMOJI['x']} 3.4</b>"
            elif main_combo['count'] == 2:
                winning_index = 5
                winning_line = f"<b>{hearts_display}{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']} — {EMOJI['x']} 0.1</b>"
    else:
        winning_line = f"<b>{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']} — {EMOJI['x']} 0</b>"

    multiplier_lines = [
        f"<b>{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['fullblue']} — {EMOJI['x']} 50</b>",
        f"<b>{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['notblue']} — {EMOJI['x']} 6</b>",
        f"<b>{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['needblue']}{EMOJI['needblue']} — {EMOJI['x']} 5</b>",
        f"<b>{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['notblue']}{EMOJI['notblue']} — {EMOJI['x']} 3.4</b>",
        f"<b>{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['needblue']}{EMOJI['needblue']}{EMOJI['notblue']} — {EMOJI['x']} 2.2</b>",
        f"<b>{EMOJI['fullblue']}{EMOJI['fullblue']}{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']} — {EMOJI['x']} 0.1</b>",
        f"<b>{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']}{EMOJI['notblue']} — {EMOJI['x']} 0</b>"
    ]
    multiplier_lines[winning_index] = winning_line
    multiplier_lines[winning_index] = multiplier_lines[winning_index].replace("</b>", f" {EMOJI['left']}</b>")

    first_name, last_name = await get_user_names(user_id)
    if use_shrx or use_funs:
        earned_xp = 0
    else:
        earned_xp = await add_user_xp(user_id, amount, first_name, last_name)

    if total_win_amount > 0:
        result_info = f"<b>{EMOJI['galka']} Выигрыш: (+{_amt_disp(total_win_amount, data)}{cur_label})</b>\n"
        result_info += f"<b>{EMOJI['trophy']} VIP прогресс: +{_fa(earned_xp)} XP</b>\n"
    else:
        result_info = f"<b>{EMOJI['krest']} Проигрыш: ({_amt_disp(amount, data)}{cur_label})\n{EMOJI['trophy']} VIP прогресс: +{_fa(earned_xp)} XP</b>\n"

    if use_funs:
        disp_bal = _fa(funs_balance - amount + total_win_amount)
    elif use_shrx:
        disp_bal = _fa(shrx_balance - amount + total_win_amount)
    else:
        disp_bal = _amt_disp(balance - amount + total_win_amount, data)

    message_text = (
        f"<b>{EMOJI['twist']} Твист</b>\n\n"
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_label}{EMOJI['strelka']}ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ</b>"
        f"<blockquote>{result_info}</blockquote>\n"
        f"{multiplier_lines[0]}\n"
        f"{multiplier_lines[1]}\n"
        f"{multiplier_lines[2]}\n"
        f"{multiplier_lines[3]}\n"
        f"{multiplier_lines[4]}\n"
        f"{multiplier_lines[5]}\n"
        f"{multiplier_lines[6]}\n\n"
        f"<b>{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}</b>\n"
        f"<b>{EMOJI['lineleft']}{''.join([TWIST_HEARTS[color] for color in rolled_colors])}{EMOJI['lineright']}</b>\n"
        f"<b>{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}</b>\n\n"
        f"<b>{EMOJI['money']} Баланс: {disp_bal} {cur_label}</b>"
    )

    message_channel = (
        f"<b>{EMOJI['twist']} Твист</b>\n\n"
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_label} {EMOJI['strelka']}</b>\n"
        f"<blockquote>{result_info}</blockquote>\n"
        f"{multiplier_lines[0]}\n"
        f"{multiplier_lines[1]}\n"
        f"{multiplier_lines[2]}\n"
        f"{multiplier_lines[3]}\n"
        f"{multiplier_lines[4]}\n"
        f"{multiplier_lines[5]}\n"
        f"{multiplier_lines[6]}\n\n"
        f"<b>{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}"
        f"{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}</b>\n"
        f"<b>{EMOJI['lineleft']}{''.join(TWIST_HEARTS[color] for color in rolled_colors)}{EMOJI['lineright']}</b>\n"
        f"<b>{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}"
        f"{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}</b>\n"
    )
    message_channel += "\n<blockquote>"
    if total_win_amount > 0:
        message_channel += (
            f"<i><b>{EMOJI['max_win']} Выигрыш зачислен на счёт "
            f"<a href='https://t.me/SharkWinRobot'>SharkWin!</a></b></i>\n"
        )
    message_channel += f"<i>{EMOJI['lucky']} <b>Желаем удачи в следующих ставках!</b></i></blockquote>"

    keyboard_buttons = [
        [InlineKeyboardButton(
            text=f"Играть • {_amt_disp(amount, data)}{cur_label}",
            callback_data=f"twist_{amount}_{owner_id}",
            icon_custom_emoji_id="5258508428212445001"
        )]
    ]
    from_text = data.get("twist_from_text", False)
    if not from_text:
        keyboard_buttons.append(
            [InlineKeyboardButton(text="Назад", callback_data="show_twist", icon_custom_emoji_id="5258236805890710909")]
        )
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

    await callback_query.message.edit_text(
        text=message_text, reply_markup=keyboard, parse_mode="HTML"
    )

    try:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                'SELECT balance, bonusbalance, league, wins, games, bets, registration_date, winrate, xp, first_name, last_name '
                'FROM users WHERE user_id = ?', (user_id,)
            ) as cursor:
                row = await cursor.fetchone()

        if row:
            balance_db, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, fn, ln = row
            if reg_date:
                days = (datetime.now() - datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')).days
            else:
                days = 0
        else:
            balance_db = bonusbalance = league = wins = games = bets = winrate = xp = 0
            fn = ln = None
            days = 0

        current_xp = xp
        current_league_key, _, _, current_league_xp, _ = get_xp_to_next_league(current_xp)
        current_league_display = get_league_display_name(current_league_key)
        current_league_emoji = get_league_emoji(current_league_key)

        if fn:
            display_name = f"{fn} {ln}" if ln else fn
        else:
            display_name = "Аноним"
    except Exception as e:
        print(f"Ошибка при отправке твиста: {e}")
        return

    if not use_funs:
        try:
            bet_admin = (
                f"<b>{EMOJI['profile']} Игрок: {display_name}</b>"
                f"<b><blockquote>⤷{EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</blockquote></b>\n\n"
                f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_label}</b>\n\n"
                f"<b>{EMOJI['twist']} Игра: Твист\n\n"
                f"{EMOJI['rocket2']} Смотрим результат {EMOJI['strelka']}</b>"
            )
            msg1 = await bot.send_message(chat_id=FORWARD_ID, text=bet_admin, parse_mode="HTML")

            gif_file_id = WIN_GIF if total_win_amount > 0 else LOSE_GIF
            msg3 = await bot.send_animation(chat_id=FORWARD_ID, animation=gif_file_id, caption=message_channel, parse_mode="HTML")

            await add_to_queue({
                "chat_id": CHANNEL_ID,
                "steps": [
                    {"type": "forward", "from_chat_id": FORWARD_ID, "message_id": msg1.message_id},
                    {"type": "forward", "from_chat_id": FORWARD_ID, "message_id": msg3.message_id}
                ]
            })
        except Exception as e:
            print(f"Ошибка при отправке твиста: {e}")


keno_router = Router()
user_selections: dict[int, dict] = {}


NUM_DRAWN = 10  


def get_user_keno(user_id: int) -> dict:
    if user_id not in user_selections or not isinstance(user_selections[user_id], dict):
        user_selections[user_id] = {"numbers": [], "level": "low"}
    return user_selections[user_id]


from PIL import Image, ImageDraw, ImageFont
from io import BytesIO

import random
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO


async def generate_keno_board(user_picks, drawn_numbers=None):
    """
    Генерирует доску Кено.

    Args:
        user_picks: числа, выбранные пользователем
        drawn_numbers: числа, которые выпали (если None, генерируются случайно)
    """
    cols, rows = 8, 5
    CELL = 54
    GAP = 8
    PAD = 36
    TILE_RADIUS = 6
    BALL_RADIUS = 21

    COLOR_BG = "#1E1E2C"
    COLOR_TILE = "#222836"
    COLOR_SELECTED_TILE = "#1976D2"  


    COLOR_WINNING_TILE = "#1A4D2E"  
    BALL_NORMAL = (110, 120, 140)  
    BALL_WIN = (120, 220, 120)  

    grid_width = cols * CELL + (cols - 1) * GAP
    grid_height = rows * CELL + (rows - 1) * GAP
    width = grid_width + PAD * 2
    height = grid_height + PAD * 2
    offset_x = (width - grid_width) // 2
    offset_y = (height - grid_height) // 2

    img = Image.new("RGBA", (width, height), COLOR_BG)
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("arialbd.ttf", 18)  
    except:
        font = ImageFont.load_default()


    def draw_ball(img, cx, cy, r, base_color):
        ball = Image.new("RGBA", img.size, (0, 0, 0, 0))
        bd = ImageDraw.Draw(ball)


        for i in range(r, 0, -1):
            alpha = int(200 * (1 - i / r) * 0.6 + 50)
            color = tuple(min(255, int(c + (255 - c) * 0.15)) for c in base_color)
            bd.ellipse((cx - i, cy - i, cx + i, cy + i), fill=(*color, alpha))


        shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        for i in range(r):
            alpha = int(60 * (i / r))
            sd.ellipse((cx - r, cy - r + i * 0.6, cx + r, cy + r), fill=(0, 0, 0, alpha))


        highlight = Image.new("RGBA", img.size, (0, 0, 0, 0))
        hd = ImageDraw.Draw(highlight)
        hd.ellipse((cx - r * 0.55, cy - r * 0.55, cx - r * 0.1, cy - r * 0.1), fill=(255, 255, 255, 60))
        hd.ellipse((cx - r * 0.35, cy - r * 0.35, cx - r * 0.15, cy - r * 0.15), fill=(255, 255, 255, 120))

        img.alpha_composite(ball)
        img.alpha_composite(shadow)
        img.alpha_composite(highlight)

    def draw_centered_text(x, y, text, color):
        text = str(text)
        bbox = draw.textbbox((0, 0), text, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        draw.text((x - w // 2, y - h // 2 - 1), text, fill=color, font=font)


    if drawn_numbers is None:
        drawn_numbers = random.sample(range(1, 41), NUM_DRAWN)


    positions = {}

    for n in range(1, 41):
        col = (n - 1) % cols
        row = (n - 1) // cols
        x0 = offset_x + col * (CELL + GAP)
        y0 = offset_y + row * (CELL + GAP)
        x1 = x0 + CELL
        y1 = y0 + CELL





        if n in drawn_numbers and n in user_picks:
            tile_color = COLOR_WINNING_TILE  
        elif n in user_picks:
            tile_color = COLOR_SELECTED_TILE  
        else:
            tile_color = COLOR_TILE  

        draw.rounded_rectangle((x0, y0, x1, y1), radius=TILE_RADIUS, fill=tile_color)

        cx = (x0 + x1) // 2
        cy = (y0 + y1) // 2
        positions[n] = (cx, cy)  


        if n in drawn_numbers and n in user_picks:
            text_color = "#FFFFFF"  
        elif n in user_picks:
            text_color = "#CCFFFF"  
        else:
            text_color = "#AAAAAA"  

        draw_centered_text(cx, cy, n, text_color)


    for n in drawn_numbers:
        cx, cy = positions[n]
        color = BALL_WIN if n in user_picks else BALL_NORMAL
        draw_ball(img, cx, cy, BALL_RADIUS, color)


    for n in range(1, 41):
        cx, cy = positions[n]


        if n in drawn_numbers and n in user_picks:
            text_color = "#FFFFFF"  
        elif n in user_picks:
            text_color = "#CCFFFF"  
        else:
            text_color = "#AAAAAA"  

        draw_centered_text(cx, cy, n, text_color)

    buf = BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return buf.getvalue(), drawn_numbers


@keno_router.callback_query(F.data.regexp(r"^keno_(\d+(?:\.\d+)?)$"))
async def handle_keno_amount(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    amount = float(callback_query.data.split("_")[1])
    data = await state.get_data()
    _, _ks = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
    user_numbers = data.get("numbers", [])
    if not user_numbers:
        user = get_user_keno(user_id)
        user_numbers = user.get("numbers", [])
    if not user_numbers:
        await callback_query.answer("❌ Выберите хотя бы одно число!", show_alert=True)
        return
    balances = await get_user_balance(user_id)
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    if use_funs:
        if (balances.get("funs_balance", 0) or 0) < amount:
            await callback_query.answer(f"❌ Недостаточно средств!", show_alert=True)
            return
    elif use_shrx:
        if balances.get("shrx_balance", 0) < amount:
            await callback_query.answer(f"❌ Недостаточно средств!", show_alert=True)
            return
    else:
        if balances['balance'] < amount:
            await callback_query.answer(f"❌ Недостаточно средств!", show_alert=True)
            return
    if amount is None or amount <= 0:
        return
    ok, remaining = check_cooldown(user_id)
    if not ok:
        await callback_query.answer(f"⏳ Подождите {remaining} сек", show_alert=True)
        return
    user_numbers = user_numbers[:10]
    level = data.get("level", "low")
    if not level:
        user = get_user_keno(user_id)
        level = user.get("level", "low")
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    first_name = callback_query.from_user.first_name or ""
    last_name = callback_query.from_user.last_name or ""

    drawn_numbers = random.sample(range(1, 41), 10)

    try:
        board_bytes, _ = await generate_keno_board(user_numbers, drawn_numbers)
        from aiogram.types import BufferedInputFile
        photo_file = BufferedInputFile(board_bytes, filename="keno_board.png")
        await callback_query.message.answer_photo(
            photo=photo_file,
            reply_to_message_id=callback_query.message.message_id
        )
    except Exception:
        pass

    await play_core(
        game="keno",
        user_id=user_id,
        chat_id=callback_query.message.chat.id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices={"numbers": user_numbers, "level": level, "drawn": drawn_numbers},
        use_shrx=use_shrx,
        state=state,
        from_chat_id=callback_query.message.chat.id,
        with_reward=True,
        edit_source_message=callback_query.message,
    )
    return

    guessed_numbers = [n for n in user_numbers if n in drawn_numbers]
    guessed_count = len(guessed_numbers)

    coeff_list = get_keno_coeffs(level, len(user_numbers))


    if guessed_count == 0:
        if len(user_numbers) == 1 and level in ("low", "medium"):
            coefficient = float(coeff_list[0].replace("x", ""))
        else:
            coefficient = 0.0
    elif guessed_count <= len(coeff_list):
        coefficient = float(coeff_list[guessed_count - 1].replace("x", ""))
    else:
        coefficient = 0.0

    win = round(amount * coefficient, 2)


    first_name, last_name = await get_user_names(user_id)


    earned_xp = await add_user_xp(user_id, amount, first_name, last_name) if not use_shrx and not use_funs else 0


    is_win = win > 0


    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']


    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    from_message = data.get('from_message', False)


    if is_win:

        winnings = win

        pure_profit = winnings - amount
        if use_shrx:
            new_shrx_balance = shrx_balance + pure_profit
        else:
            new_balance = balance + pure_profit

        result_text = (
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}\n\n"
            f"{EMOJI['keno']} Угадано: {guessed_count} из {len(user_numbers)} чисел (x{coefficient})\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote>{EMOJI['galka']} Победа! (+{_amt_disp(winnings, data)}{_ks})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</blockquote>\n\n"
            f"{EMOJI['money']} {'Бонус баланс' if use_shrx else 'Баланс'}: "
            f"{f'{new_shrx_balance:.2f} {EMOJI["dollar"]}' if use_shrx else _amt_disp(new_balance, data) + _ks}</b>"
        )

        result_channel = (
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}\n\n"
            f"{EMOJI['keno']} Угадано: {guessed_count} из {len(user_numbers)} чисел (x{coefficient})\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote>{EMOJI['galka']} Победа! (+{_amt_disp(winnings, data)}{_ks})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</blockquote>\n\n"
            f"<blockquote><i>{EMOJI['max_win']} Выигрыш зачислен на счёт <a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n"
            f"{EMOJI['lucky']} Желаем удачи в следующих ставках!</i></blockquote></b>"
        )
    else:

        if use_shrx:
            new_shrx_balance = shrx_balance - amount
        else:
            new_balance = balance - amount

        result_text = (
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}\n\n"
            f"{EMOJI['keno']} Угадано: {guessed_count} из {len(user_numbers)} чисел (x{coefficient})\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote>{EMOJI['krest']} Проигрыш ({_amt_disp(amount, data)}{_ks})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</blockquote>\n\n"
            f"{EMOJI['money']} {'Бонус баланс' if use_shrx else 'Баланс'}: "
            f"{f'{new_shrx_balance:.2f} {EMOJI["dollar"]}' if use_shrx else _amt_disp(new_balance, data) + _ks}</b>"
        )

        result_channel = (
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}\n\n"
            f"{EMOJI['keno']} Угадано: {guessed_count} из {len(user_numbers)} чисел (x{coefficient})\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote>{EMOJI['krest']} Проигрыш ({_amt_disp(amount, data)}{_ks})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</blockquote>\n\n"
            f"<blockquote><b><i>{EMOJI['lucky']} Желаем удачи в следующих ставках!</i></b></blockquote></b>"
        )


    await save_game_results(
        user_id=user_id,
        bet_amount=amount,
        is_win=is_win,
        use_shrx=use_shrx,
        use_funs=use_funs,
        coefficient=coefficient,
        game_type="keno"
    )


    await state.update_data(previous_numbers=user_numbers, previous_amount=amount)


    try:

        row = await get_user_full(user_id)

        if row:
            balance_db, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name, last_name = row
            if reg_date:
                registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                days = (datetime.now() - registration_date).days
            else:
                days = 0
        else:
            balance_db = bonusbalance = league = wins = games = bets = winrate = xp = 0
            first_name = last_name = None
            days = 0




        current_xp = xp

        current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
            current_xp)

        current_league_display = get_league_display_name(current_league_key)
        current_league_emoji = get_league_emoji(current_league_key)


        if first_name:
            if last_name:
                display_name = f"{first_name} {last_name}"
            else:
                display_name = first_name
        else:
            display_name = "Аноним"


        numbers_text = ", ".join(str(num) for num in user_numbers)


        potential_win = amount * coefficient


        bet_message = (
            f"<b>{EMOJI['profile']} Игрок: {display_name}</b>"
            f"<blockquote><b>⤷{EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</b></blockquote>\n\n"
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}</b>\n\n"
            f"<b>{EMOJI['keno']} Выбранные числа: {numbers_text}\n\n"
            f"Количество чисел: {len(user_numbers)}\n"
            f"Уровень риска: {level_text}\n\n"
            f"{EMOJI['rocket2']} Смотрим результат {EMOJI['strelka']}</b>"
        )


        photo_file = BufferedInputFile(board_bytes, filename="keno_board.png")
        photo_message = await callback_query.message.answer_photo(
            photo=photo_file,
            reply_to_message_id=callback_query.message.message_id
        )


        if from_message:

            await callback_query.message.answer(
                text=result_text,
                parse_mode="HTML",
                reply_to_message_id=photo_message.message_id
            )
        else:

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=f"Играть • {_amt_disp(amount, data)}{_ks}", callback_data=f"keno_{amount}",
                                      icon_custom_emoji_id="5258508428212445001")],
                [InlineKeyboardButton(text="Числа", callback_data="keno_choose",
                                      icon_custom_emoji_id="5226513232549664618"),
                 InlineKeyboardButton(text="Риск", callback_data="keno_level",
                                      icon_custom_emoji_id="5999357413092756455")],
                [InlineKeyboardButton(text="Назад", callback_data="show_kenoo",
                                      icon_custom_emoji_id="5258236805890710909")]
            ])

            await callback_query.message.answer(
                text=result_text,
                reply_markup=keyboard,
                parse_mode="HTML",
                reply_to_message_id=photo_message.message_id
            )


            await check_league_promotions(user_id, bot)

            msg1 = msg2 = msg3 = None


        msg1 = await bot.send_message(
            chat_id=FORWARD_ID,
            text=bet_message,
            parse_mode='HTML'
        )


        photo_file_admin = BufferedInputFile(board_bytes, filename="keno_board.png")
        msg2 = await bot.send_photo(
            chat_id=FORWARD_ID,
            photo=photo_file_admin
        )


        gif_file_id = WIN_GIF if is_win else LOSE_GIF

        msg3 = await bot.send_animation(
            chat_id=FORWARD_ID,
            animation=gif_file_id,
            caption=result_channel,
            parse_mode='HTML'
        )

        await add_to_queue({
            "chat_id": CHANNEL_ID,
            "steps": [
                {
                    "type": "forward",
                    "from_chat_id": FORWARD_ID,
                    "message_id": msg1.message_id
                },
                {
                    "type": "forward",
                    "from_chat_id": FORWARD_ID,
                    "message_id": msg2.message_id
                },
                {
                    "type": "forward",
                    "from_chat_id": FORWARD_ID,
                    "message_id": msg3.message_id
                }
            ]
        })

    except Exception as e:
        print(f"Ошибка при отправке гифки/результата: {e}")


@keno_router.callback_query(F.data.regexp(r"^keno_(\d+(?:\.\d+)?)_(\d+)$"))
async def handle_keno_amount_message(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    parts = callback_query.data.split("_")
    if len(parts) < 3:
        await callback_query.answer("❌ Ошибка формата", show_alert=True)
        return
    callback_user_id = int(parts[2])
    if user_id != callback_user_id:
        await callback_query.answer("❌ Эта кнопка не для вас!", show_alert=True)
        return
    ok, remaining = check_cooldown(user_id)
    if not ok:
        await callback_query.answer(f"⏳ Подождите {remaining} сек", show_alert=True)
        return
    data = await state.get_data()
    _, _ks = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
    amount = float(parts[1])
    balances = await get_user_balance(user_id)
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    if use_funs:
        if (balances.get("funs_balance", 0) or 0) < amount:
            await callback_query.answer(f"❌ Недостаточно средств!", show_alert=True)
            return
    elif use_shrx:
        if balances.get("shrx_balance", 0) < amount:
            await callback_query.answer(f"❌ Недостаточно средств!", show_alert=True)
            return
    else:
        if balances['balance'] < amount:
            await callback_query.answer(f"❌ Недостаточно средств!", show_alert=True)
            return
    user_numbers = data.get("numbers", [])
    if not user_numbers:
        user = get_user_keno(user_id)
        user_numbers = user.get("numbers", [])
    if not user_numbers:
        await callback_query.answer("❌ Выберите хотя бы одно число или начните игру через сообщение", show_alert=True)
        return
    user_numbers = user_numbers[:10]
    level = data.get("level", "low")
    if not level:
        user = get_user_keno(user_id)
        level = user.get("level", "low")
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    from_message = data.get('from_message', True)
    first_name = callback_query.from_user.first_name or ""
    last_name = callback_query.from_user.last_name or ""

    drawn_numbers = random.sample(range(1, 41), 10)
    try:
        board_bytes, _ = await generate_keno_board(user_numbers, drawn_numbers)
        from aiogram.types import BufferedInputFile
        photo_file = BufferedInputFile(board_bytes, filename="keno_board.png")
        await callback_query.message.answer_photo(
            photo=photo_file,
            reply_to_message_id=callback_query.message.message_id
        )
    except Exception:
        pass

    await play_core(
        game="keno",
        user_id=user_id,
        chat_id=callback_query.message.chat.id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices={"numbers": user_numbers, "level": level, "drawn": drawn_numbers},
        use_shrx=use_shrx,
        state=state,
        from_chat_id=callback_query.message.chat.id,
        with_reward=True,
        edit_source_message=callback_query.message,
    )
    return


@keno_router.callback_query(F.data.regexp(r"^keno_random_\d+$"))
async def handle_keno_random_from_message(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id


    parts = callback_query.data.split("_")
    if len(parts) < 3:
        await callback_query.answer("❌ Ошибка формата", show_alert=True)
        return

    callback_user_id = int(parts[2])
    if user_id != callback_user_id:
        await callback_query.answer("❌ Эта кнопка не для вас!", show_alert=True)
        return


    data = await state.get_data()
    _, _ks = _cur_emoji_sfx_ucur(data.get("use_shrx", False), data.get("use_funs", False), data.get("ucur", "usdt"))
    amount = data.get("previous_amount", 0.0)
    numbers_count = data.get("numbers_count", 3)


    balances = await get_user_balance(user_id)
    balance = balances['balance']


    if numbers_count > 10:
        numbers_count = 10
    elif numbers_count < 1:
        numbers_count = 1

    random_numbers = sorted(random.sample(range(1, 41), numbers_count))


    await state.update_data(numbers=random_numbers)


    if user_id not in user_selections:
        user_selections[user_id] = {}
    user_selections[user_id]["numbers"] = random_numbers


    level = data.get("level", "low")
    level_names = {"low": f"Низкий {EMOJI['low']}", "medium": f"Средний {EMOJI['medium']}",
                   "high": f"Высокий {EMOJI['high']}"}
    level_display = level_names.get(level, f"Низкий {EMOJI['low']}")


    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Играть • {_amt_disp(amount, data)}{_ks}", callback_data=f"keno_{amount}_{user_id}",
                              icon_custom_emoji_id="5258508428212445001")],
        [InlineKeyboardButton(text="🎲 Рандом", callback_data=f"keno_random_{user_id}")]
    ])


    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}\n\n"
        f"Выбрано чисел — {numbers_count}\n"
        f"Уровень риска — {level_display}\n\n"
        f"Числа — {', '.join(map(str, random_numbers))}\n\n"
        f"{EMOJI['money']} Баланс: {_amt_disp(balance, data)}{_ks}</b>"
    )

    await callback_query.message.edit_text(
        message_text,
        reply_markup=keyboard, parse_mode='HTML'
    )

    await callback_query.answer("✅ Числа обновлены!")


import re


@keno_router.message(F.text.regexp(r"^(кено|keno)\s+\d+(\.\d+)?\s+\d+\s+[1-3]$"))
async def handle_keno_message(message: types.Message, state: FSMContext):

    match = re.match(r"^(?:кено|keno)\s+(\d+(?:\.\d+)?)\s+(\d+)\s+([1-3])$", message.text)
    if not match:
        await message.reply("❌ Неверный формат. Используйте: кено <ставка> <числа> <сложность (1-3)>")
        return

    user_id = message.from_user.id
    amount = float(match.group(1))
    numbers_count = int(match.group(2))
    level = int(match.group(3))


    amount = await resolve_bet_amount(message, amount, False, False)
    if amount is None:
        return

    balances = await get_user_balance(user_id)
    balance = balances['balance']


    if balance < amount:
        await message.reply(f"<b>{EMOJI['krest']} Недостаточно средств!</b>", parse_mode='HTML')
        return


    if numbers_count > 10:
        numbers_count = 10
    elif numbers_count < 1:
        numbers_count = 1


    random_numbers = sorted(random.sample(range(1, 41), numbers_count))


    level_map = {1: "low", 2: "medium", 3: "high"}
    level_str = level_map.get(level, "low")


    level_names = {"low": f"Низкий {EMOJI['low']}", "medium": f"Средний {EMOJI['medium']}",
                   "high": f"Высокий {EMOJI['high']}"}
    level_display = level_names.get(level_str, f"Низкий {EMOJI['low']}")


    await state.update_data(
        numbers=random_numbers,
        numbers_count=numbers_count,
        level=level_str,
        previous_amount=amount,
        keno_level=level_str,
        from_message=True,
        message_user_id=user_id
    )


    if user_id not in user_selections:
        user_selections[user_id] = {}
    user_selections[user_id]["numbers"] = random_numbers
    user_selections[user_id]["level"] = level_str


    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Играть • {_amt_disp(amount, data)}{_ks}", callback_data=f"keno_{amount}_{user_id}",
                              icon_custom_emoji_id="5258508428212445001")],
        [InlineKeyboardButton(text="🎲 Рандом", callback_data=f"keno_random_{user_id}")]
    ])

    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_ks}\n\n"
        f"Выбрано чисел — {numbers_count}\n"
        f"Уровень риска — {level_display}\n\n"
        f"Числа — {', '.join(map(str, random_numbers))}\n\n"
        f"{EMOJI['money']} Баланс: {_amt_disp(balance, data)}{_ks}</b>"
    )

    await message.reply(
        message_text,
        reply_markup=keyboard, parse_mode='HTML'
    )


@keno_router.callback_query(F.data == "keno_choose")
async def handle_keno_choose(callback_query: CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id


    if user_id not in user_selections:
        user_selections[user_id] = {
            "numbers": [],
            "level": "low"
        }

    user = user_selections[user_id]
    selected = user["numbers"]
    level_key = user["level"]


    data = await state.get_data()
    level_key = data.get("keno_level", level_key)


    level_names = {
        "low": f"Низкий {EMOJI['low']}",
        "medium": f"Средний {EMOJI['medium']}",
        "high": f"Высокий {EMOJI['high']}"
    }

    numbers_count = len(selected) or 1
    coeffs = get_keno_coeffs(level_key, numbers_count)

    text = f"{EMOJI['keno']} <b>Кеноㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ</b>\n\n"
    text += f"<b>Уровень риска — {level_names.get(level_key, 'Низкий')}</b>\n\n"

    if selected:
        coeffs_text = f' {EMOJI["right"]} '.join(coeffs)
        text += (
            f"<b>Выбрано чисел — {len(selected)}</b>\n"
            f"<b>Числа — {', '.join(map(str, selected))}</b>\n\n"
            f"<blockquote><b>Коэффициенты — {coeffs_text}</b></blockquote>"
        )
    else:
        text += "<b>Выберите от 1 до 10 чисел, чтобы узнать коэффициенты!</b>"

    keyboard = build_keno_keyboard(selected)

    await callback_query.message.edit_text(
        text=text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )


@keno_router.callback_query(F.data == "keno_random")
async def handle_keno_random(callback_query: CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    user = get_user_keno(user_id)
    user["numbers"] = sorted(random.sample(range(1, 41), 10))
    await render_keno_choose(callback_query, state)


@keno_router.callback_query(lambda c: c.data.startswith("keno_pick_"))
async def handle_keno_pick(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    user = get_user_keno(user_id)
    numbers = user["numbers"]

    num = int(callback_query.data.split("_")[2])

    if num in numbers:
        numbers.remove(num)
    else:
        if len(numbers) >= 10:
            await callback_query.answer("Максимум 10 чисел", show_alert=True)
            return
        numbers.append(num)

    await render_keno_choose(callback_query, state)


async def render_keno_choose(callback_query: CallbackQuery, state: FSMContext):
    user = get_user_keno(callback_query.from_user.id)
    selected = user["numbers"]
    level_key = user["level"]


    data = await state.get_data()
    level_key = data.get("keno_level", level_key)


    level_names = {
        "low": f"Низкий {EMOJI['low']}",
        "medium": f"Средний {EMOJI['medium']}",
        "high": f"Высокий {EMOJI['high']}"
    }

    numbers_count = len(selected) or 1
    coeffs = get_keno_coeffs(level_key, numbers_count)

    if selected:
        coeffs_text = f' {EMOJI["right"]} '.join(coeffs)
        text = (
            f"{EMOJI['keno']} <b>Кеноㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ</b>\n\n"
            f"<b>Уровень риска — {level_names.get(level_key, 'Низкий')}</b>\n\n"
            f"<b>Выбрано чисел — {len(selected)}</b>\n"
            f"<b>Числа — {', '.join(map(str, selected))}</b>\n\n"
            f"<blockquote><b>Коэффициенты — {coeffs_text}</b></blockquote>"
        )
    else:
        text = (
            f"{EMOJI['keno']} <b>Кеноㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ</b>\n\n"
            f"<b>Уровень риска — {level_names.get(level_key, 'Низкий')}</b>\n\n"
            "<b>Выберите от 1 до 10 чисел, чтобы узнать коэффициенты!</b>"
        )

    keyboard = build_keno_keyboard(selected)

    await callback_query.message.edit_text(
        text=text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )


def build_keno_keyboard(selected: list[int]) -> InlineKeyboardMarkup:
    keyboard = []


    row = []
    for number in range(1, 41):
        if number in selected:
            text = f"-{number}-"
        else:
            text = str(number)

        row.append(
            InlineKeyboardButton(
                text=text,
                callback_data=f"keno_pick_{number}"
            )
        )

        if len(row) == 5:
            keyboard.append(row)
            row = []

    if row:
        keyboard.append(row)


    keyboard.append([
        InlineKeyboardButton(text="✔️ Готово", callback_data="keno_confirm")
    ])
    keyboard.append([
        InlineKeyboardButton(text="🎲 Рандом", callback_data="keno_random"),
        InlineKeyboardButton(text="♻️ Сбросить", callback_data="keno_reset")
    ])
    keyboard.append([
        InlineKeyboardButton(text="Назад", callback_data="show_keno", icon_custom_emoji_id="5258236805890710909")
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


@keno_router.callback_query(F.data == "keno_reset")
async def handle_keno_reset(callback_query: CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    user = get_user_keno(user_id)

    user["numbers"].clear()

    await render_keno_choose(callback_query, state)


@keno_router.callback_query(F.data == "keno_confirm")
async def handle_konfirm_keno(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    data = await state.get_data()

    user = get_user_keno(user_id)
    selected_numbers = user["numbers"]
    numbers_count = len(selected_numbers)


    balances = await get_user_balance(user_id)
    amount = data.get("dice_bet_amount", 0)


    level_key = data.get("keno_level", user.get("level", "low"))
    level_names = {"low": f"Низкий {EMOJI['low']}",
                   "medium": f"Средний {EMOJI['medium']}",
                   "high": f"Высокий {EMOJI['high']}"}
    selected_level_name = level_names.get(level_key, f"Низкий {EMOJI['low']}")

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    _cur_e, _cur_s = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))
    if use_funs:
        bal = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        bal = float(balances.get("shrx_balance", 0) or 0)
    else:
        bal = float(balances.get("balance", 0))

    message_text = (
        f"{EMOJI['keno']} <b>Кено</b>\n\n"
        f"{EMOJI['earn']} <b>Ставка:</b> {_amt_disp(amount, data)}{_cur_s}\n\n"
        f"Выбрано чисел — <b>{numbers_count}</b>\n"
        f"Уровень риска — <b>{selected_level_name}</b>\n\n"
    )


    if selected_numbers:
        message_text += f"Числа — <b>{', '.join(map(str, selected_numbers))}</b>\n\n"


    message_text += f"{EMOJI['money']} <b>Баланс:</b> {_amt_disp(bal, data)}{_cur_s}"


    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"Играть • {_amt_disp(amount, data)}{_cur_s}", callback_data=f"keno_{amount}",
                                 icon_custom_emoji_id="5258508428212445001")
        ],
        [
            InlineKeyboardButton(text="Числа", callback_data="keno_choose", icon_custom_emoji_id="5226513232549664618"),
            InlineKeyboardButton(text="Риск", callback_data="keno_level", icon_custom_emoji_id="5999357413092756455")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="show_kenoo", icon_custom_emoji_id="5258236805890710909"),
        ]
    ])

    await callback_query.message.edit_text(
        text=message_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )



def setup_keno_handlers(dp):
    """Регистрация обработчиков Keno"""
    dp.include_router(keno_router)


@keno_router.callback_query(F.data == "show_kenoo")
async def handle_show_kenoo(callback_query: types.CallbackQuery, state: FSMContext):
    await show_game_menu_keno(callback_query, state)


@dp.callback_query(F.data == "repeat_keno")
async def handle_repeat_keno(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    data = await state.get_data()
    previous_amount = data.get("previous_amount")
    if previous_amount is None:
        await callback_query.answer("Нет данных для повторения.", show_alert=True)
        return
    user_id = callback_query.from_user.id
    user_numbers = data.get("numbers", [])
    if not user_numbers:
        user = get_user_keno(user_id)
        user_numbers = user.get("numbers", [])
    if not user_numbers:
        await callback_query.answer("❌ Выберите хотя бы одно число!", show_alert=True)
        return
    amount = float(previous_amount)
    fake_data = f"keno_{amount}_{user_id}"
    object.__setattr__(callback_query, 'data', fake_data)
    await handle_keno_amount_message(callback_query, state)


async def handle_bet_football(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("football", user_id, state)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
async def handle_bet_basketball(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("basketball", user_id, state)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
async def handle_bet_bowling(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("bowling", user_id, state)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
async def handle_bet_darts(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    text, kb = await build_bet_outcome("darts", user_id, state)
    if text is None:
        return
    await callback_query.message.edit_text(text=text, reply_markup=kb, parse_mode="HTML")
async def handle_bet_type1(message: types.Message, state: FSMContext):
    data = await state.get_data()
    user_id = message.from_user.id

    balances = await get_user_balance(user_id)

    amount = data.get("dice_bet_amount") or 0.0
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    if use_funs:
        currency = EMOJI["funs"]
        balance_label = f"{EMOJI['funs']} FUNS"
        balance_value = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        currency = EMOJI["SHARX"]
        balance_label = f"{EMOJI['SHARX']} SHARX"
        balance_value = balances.get("shrx_balance", 0)
    else:
        currency = EMOJI["usdt"]
        balance_label = f"{EMOJI['money']} Баланс"
        balance_value = balances.get("balance", 0)

    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))

    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
        f"<b>{EMOJI['cube']} Выберите исход подброса кубикаㅤㅤ</b>\n\n"
        f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
        f"<blockquote>"
        f"• Чётное/Нечётное — 1.9x\n"
        f"• Больше/Меньше — 1.9x\n"
        f"• Число 1-6 — 5.7x"
        f"</blockquote></b>\n\n"
        f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Меньше (1-3)", callback_data="less"),
            InlineKeyboardButton(text="Больше (4-6)", callback_data="more"),
        ],
        [
            InlineKeyboardButton(text="Чётное (2,4,6)", callback_data="even"),
            InlineKeyboardButton(text="Нечётное (1,3,5)", callback_data="odd"),
        ],
        [
            InlineKeyboardButton(text="1", callback_data="number_1"),
            InlineKeyboardButton(text="2", callback_data="number_2"),
            InlineKeyboardButton(text="3", callback_data="number_3"),
            InlineKeyboardButton(text="4", callback_data="number_4"),
            InlineKeyboardButton(text="5", callback_data="number_5"),
            InlineKeyboardButton(text="6", callback_data="number_6"),
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="show_dice",
                icon_custom_emoji_id="5258236805890710909"
            ),
        ]
    ])

    msg = await message.answer(
        text=message_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )

    await _register_main_msg(user_id, msg.message_id)


async def handle_bet_football1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("football", user_id, state)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)
async def handle_bet_basketball1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("basketball", user_id, state)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)
async def handle_bet_bowling1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("bowling", user_id, state)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)
async def handle_bet_darts1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("darts", user_id, state)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)
async def handle_bet_collector1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    text, kb = await build_bet_outcome("collector", user_id, state)
    if text is None:
        return
    msg = await message.answer(text=text, reply_markup=kb, parse_mode="HTML")
    await _register_main_msg(user_id, msg.message_id)

async def handle_bet_football_back(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    data = await state.get_data()
    user_id = callback_query.from_user.id

    balances = await get_user_balance(user_id)

    amount = data.get("dice_bet_amount") or 0
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balance_value = balances["shrx_balance"] if use_shrx else balances["balance"]
    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["dollar"])

    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))


    await state.update_data(choice=None)
    balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
        f"<b>{EMOJI['football']} Выберите исход попадания мячаㅤㅤ</b>\n\n"
        f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
        f"<blockquote>• Гол — 1.4х\n"
        f"• Мимо — 2.1х\n"
        f"• Штанга — 4.3х</blockquote></b>\n\n"
        f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Гол", callback_data="gol")
        ],
        [
            InlineKeyboardButton(text="Мимо", callback_data="mimo"),
            InlineKeyboardButton(text="Штанга", callback_data="shtanga"),
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="show_football",
                icon_custom_emoji_id="5258236805890710909"
            ),
        ]
    ])

    msg = await callback_query.message.answer(
        text=message_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )

    await _register_main_msg(user_id, msg.message_id)


@dp.callback_query(F.data == "back35")
async def handle_bet_football_back35(callback_query: types.CallbackQuery, state: FSMContext):
    await _back_show("basketball", callback_query, state)


@dp.callback_query(F.data == "back36")
async def handle_back36(callback_query: types.CallbackQuery, state: FSMContext):
    await _back_show("bowling", callback_query, state)


@dp.callback_query(F.data == "back37")
async def handle_bet_football_back37(callback_query: types.CallbackQuery, state: FSMContext):
    await _back_show("darts", callback_query, state)


@dp.callback_query(F.data == "back38")
async def handle_bet_football_back38(callback_query: types.CallbackQuery, state: FSMContext):
    await _back_show("russianroulete", callback_query, state)


@dp.callback_query(F.data == "back39")
async def handle_bet_football_back39(callback_query: types.CallbackQuery, state: FSMContext):
    await _back_show("fishing", callback_query, state)


@dp.callback_query(
    F.data.in_([
        "more", "less", "even", "odd",
        "number_1", "number_2", "number_3",
        "number_4", "number_5", "number_6"
    ])
)
async def handle_dice_outcome_custom(
        callback_query: types.CallbackQuery,        state: FSMContext
):
    if not await is_bot_active():
        await callback_query.answer(
            "Тех. Работы\n\nПопробуйте немного позже",
            show_alert=True
        )
        return

    selected_outcome = callback_query.data

    data = await state.get_data()

    previous_choice = data.get("choice")
    user_id = callback_query.from_user.id

    balances = await get_user_balance(user_id)

    amount = data.get("dice_bet_amount", 0)
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    use_funs = data.get("use_funs", False)

    if use_funs:
        balance_label = f"{EMOJI['funs']} FUNS"
        balance_value = balances.get("funs_balance", 0) or 0
        currency = EMOJI["funs"]
        amount_text = fmt_amount(amount, True)
        balance_text = fmt_amount(balance_value, True)
    elif use_shrx:
        balance_label = f"{EMOJI['SHARX']} SHARX"
        row = await get_shrx_balance(user_id)

        balance_value = row if row is not None else 0

        currency = EMOJI["SHARX"]
        amount_text = fmt_amount(amount, True)
        balance_text = fmt_amount(balance_value, True)
    else:
        balance_label = f"{EMOJI['money']} Баланс"
        balance_value = balances.get("balance", 0)

        if data.get("ucur", "usdt") == "stars":
            currency = EMOJI["stars"]
            amount_text = fmt_amount(amount / USD_PER_STAR, False)
            balance_text = fmt_amount(balance_value / USD_PER_STAR, False)
        else:
            currency = EMOJI["usdt"]
            amount_text = f"{amount:.2f}"
            balance_text = f"{balance_value:.2f}"


    if previous_choice == selected_outcome:
        await state.update_data(choice=None)

        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['cube']} Выберите исход подброса кубикаㅤㅤ</b>\n\n"
            f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
            f"<blockquote>"
            f"• Чётное/Нечётное — 1.9x\n"
            f"• Больше/Меньше — 1.9x\n"
            f"• Число 1-6 — 5.7x"
            f"</blockquote></b>\n\n"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Меньше (1-3)",
                        callback_data="less"
                    ),
                    InlineKeyboardButton(
                        text="Больше (4-6)",
                        callback_data="more"
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text="Чётное (2,4,6)",
                        callback_data="even"
                    ),
                    InlineKeyboardButton(
                        text="Нечётное (1,3,5)",
                        callback_data="odd"
                    ),
                ],
                [
                    InlineKeyboardButton(text="1", callback_data="number_1"),
                    InlineKeyboardButton(text="2", callback_data="number_2"),
                    InlineKeyboardButton(text="3", callback_data="number_3"),
                    InlineKeyboardButton(text="4", callback_data="number_4"),
                    InlineKeyboardButton(text="5", callback_data="number_5"),
                    InlineKeyboardButton(text="6", callback_data="number_6"),
                ],
                [
                    InlineKeyboardButton(
                        text="Назад",
                        callback_data="show_dice",
                        icon_custom_emoji_id="5258236805890710909"
                    )
                ]
            ]
        )

        try:
            await callback_query.message.edit_text(
                text=message_text,
                reply_markup=keyboard,
                parse_mode='HTML'
            )
        except Exception:
            pass
        return

    await state.update_data(choice=selected_outcome)

    outcome_descriptions = {
        "more": "Больше (4-6)",
        "less": "Меньше (1-3)",
        "even": "Чётное (2,4,6)",
        "odd": "Нечётное (1,3,5)",
        "number_1": "Число 1",
        "number_2": "Число 2",
        "number_3": "Число 3",
        "number_4": "Число 4",
        "number_5": "Число 5",
        "number_6": "Число 6"
    }

    outcome_text = outcome_descriptions.get(
        selected_outcome,
        "—"
    )

    if selected_outcome.startswith("number_"):
        koeff = 5.7
    else:
        koeff = 1.9

    profit = amount * koeff

    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))
    profit_text = _amt3(profit, use_shrx, use_funs, data.get("ucur", "usdt"))

    def _ob(label, key):
        active = key == selected_outcome
        return InlineKeyboardButton(
            text=mark(label, active),
            style="primary" if active else None,
            callback_data=key
        )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Поставить",
                    callback_data=f"place_{amount}",
                    icon_custom_emoji_id="5260416304224936047"
                )
            ],
            [
                _ob("Меньше (1-3)", "less"),
                _ob("Больше (4-6)", "more"),
            ],
            [
                _ob("Чётное (2,4,6)", "even"),
                _ob("Нечётное (1,3,5)", "odd"),
            ],
            [
                _ob("1", "number_1"),
                _ob("2", "number_2"),
                _ob("3", "number_3"),
                _ob("4", "number_4"),
                _ob("5", "number_5"),
                _ob("6", "number_6"),
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="show_dice",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ]
    )

    balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"

    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
        f"<b>{EMOJI['cube']} Выбранный исход: {outcome_text}\n\n"
        f"{EMOJI['rocket2']} Коэффициент: {koeff:.1f}x "
        f"{EMOJI['strelka']}"
        f"<blockquote>"
        f"{EMOJI['max_win']} Потенциальный выигрыш: "
        f"{profit_text} {currency}"
        f"</blockquote></b>\n\n"
        f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
    )

    try:
        await callback_query.message.edit_text(
            text=message_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    except Exception:
        pass


@dp.callback_query(F.data.in_(["mimo_vorot", "shtanga", "gol_center", "gol_shtanga", "gol_ugol"]))
async def handle_football_outcome_selection(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    selected = callback_query.data
    data = await state.get_data()

    user_id = callback_query.from_user.id
    balances = await get_user_balance(user_id)

    amount = float(data.get("dice_bet_amount", 0))
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    choices = data.get("choices", [])

    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["dollar"])

    if use_funs:
        balance_value = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        balance_value = balances.get("shrx_balance", 0) or 0
    else:
        balance_value = balances.get("balance", 0)

    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))

    outcome_names = {
        "mimo_vorot": "⚽️ Мимо ворот",
        "shtanga": "⚽️ В штангу",
        "gol_ugol": "⚽️ Гол в угол",
        "gol_shtanga": "⚽️ Гол от штанги",
        "gol_center": "⚽️ Гол в центр",
    }

    if selected in choices:
        choices.remove(selected)
    else:
        if len(choices) >= 4:
            await callback_query.answer("Можно выбрать максимум 4 исхода", show_alert=True)
            return
        choices.append(selected)

    await state.update_data(choices=choices)

    MULTI_KOEF = {1: 4.5, 2: 2.2, 3: 1.50, 4: 1.13}

    count = len(choices)
    koeff = MULTI_KOEF.get(count, 0)

    selected_text = ", ".join(outcome_names[i] for i in choices) if choices else "—"

    if count == 0:
        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['football']} Выберите исходы попадания мячаㅤㅤ</b>\n\n"
            f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
            f"<blockquote><b>Выберите исходы, чтобы увидеть коэффициент!</b></blockquote></b>\n\n"
            f"{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )
    else:
        potential_win = amount * koeff
        profit_text = _amt3(potential_win, use_shrx, use_funs, data.get("ucur", "usdt"))
        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['football']} Выбрано: {selected_text}\n\n"
            f"{EMOJI['rocket2']} Коэффициент: {koeff:.2f}x {EMOJI['strelka']}\n"
            f"<blockquote>{EMOJI['max_win']} Потенциальный выигрыш: "
            f"{profit_text} {currency}</blockquote></b>\n\n"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )

    keyboard_rows = []

    if count > 0:
        keyboard_rows.append([
            InlineKeyboardButton(
                text="Поставить",
                callback_data=f"football_{amount}",
                icon_custom_emoji_id="5260416304224936047"
            )
        ])

    def _fb(key):
        return InlineKeyboardButton(
            text=outcome_names[key],
            callback_data=key,
            style="primary" if key in choices else None,
        )

    keyboard_rows.extend([
        [
            _fb("mimo_vorot"),
            _fb("shtanga"),
        ],
        [
            _fb("gol_ugol"),
            _fb("gol_shtanga"),
        ],
        [
            _fb("gol_center"),
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="show_football",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    try:
        await callback_query.message.edit_text(
            text=message_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
            parse_mode="HTML"
        )
    except Exception:
        pass


@dp.callback_query(F.data.in_(["otskok", "zastryanet", "blizko", "kray", "pryamo"]))
async def handle_basketball_outcome_selection(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    selected = callback_query.data
    data = await state.get_data()

    user_id = callback_query.from_user.id
    balances = await get_user_balance(user_id)

    amount = float(data.get("dice_bet_amount", 0))
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    choices = data.get("choices", [])

    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["dollar"])

    if use_funs:
        balance_value = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        balance_value = balances.get("shrx_balance", 0) or 0
    else:
        balance_value = balances.get("balance", 0)

    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))

    outcome_names = {
        "otskok": "🏀 Отскок",
        "blizko": "🏀 Близко",
        "zastryanet": "🏀 Застрял",
        "kray": "🏀 Попал с краем",
        "pryamo": "🏀 Прямое попадание",
    }

    if selected in choices:
        choices.remove(selected)
    else:
        if len(choices) >= 4:
            await callback_query.answer("Можно выбрать максимум 4 исхода", show_alert=True)
            return
        choices.append(selected)

    await state.update_data(choices=choices)

    MULTI_KOEF = {1: 4.5, 2: 2.2, 3: 1.50, 4: 1.13}

    count = len(choices)
    koeff = MULTI_KOEF.get(count, 0)

    selected_text = ", ".join(outcome_names[i] for i in choices) if choices else "—"

    if count == 0:
        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['basketball']} Выберите исходы попадания мячаㅤㅤ</b>\n\n"
            f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
            f"<blockquote><b>Выберите исходы, чтобы увидеть коэффициент!</b></blockquote></b>\n\n"
            f"{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )
    else:
        potential_win = amount * koeff
        profit_text = _amt3(potential_win, use_shrx, use_funs, data.get("ucur", "usdt"))
        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['basketball']} Выбрано: {selected_text}\n\n"
            f"{EMOJI['rocket2']} Коэффициент: {koeff:.2f}x {EMOJI['strelka']}\n"
            f"<blockquote>{EMOJI['max_win']} Потенциальный выигрыш: "
            f"{profit_text} {currency}</blockquote></b>\n\n"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )

    keyboard_rows = []

    if count > 0:
        keyboard_rows.append([
            InlineKeyboardButton(
                text="Поставить",
                callback_data=f"basketball_{amount}",
                icon_custom_emoji_id="5260416304224936047"
            )
        ])

    def _bb(key):
        return InlineKeyboardButton(
            text=outcome_names[key],
            callback_data=key,
            style="primary" if key in choices else None,
        )

    keyboard_rows.extend([
        [
            _bb("otskok"),
            _bb("blizko"),
        ],
        [
            _bb("zastryanet"),
            _bb("kray"),
        ],
        [
            _bb("pryamo"),
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="show_basketball",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    try:
        await callback_query.message.edit_text(
            text=message_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
            parse_mode="HTML"
        )
    except Exception:
        pass


BOWLING_LABELS = {
    "promah": "Промах 🎳",
    "sbito1": "Сбито 1 / 6 🎳",
    "sbito3": "Сбито 3 / 6 🎳",
    "sbito4": "Сбито 4 / 6 🎳",
    "sbito5": "Сбито 5 / 6 🎳",
    "strike": "Страйк 🎳",
}


def get_button_text(key, selected=False):
    return BOWLING_LABELS.get(key, key)


@dp.callback_query(F.data.in_([
    "promah",
    "sbito1",
    "sbito3",
    "sbito4",
    "sbito5",
    "strike"
]))
async def handle_bowling_outcome_selection(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    selected = callback_query.data
    data = await state.get_data()

    user_id = callback_query.from_user.id
    balances = await get_user_balance(user_id)

    amount = float(data.get("dice_bet_amount", 0))
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    choices = data.get("choices", [])

    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["dollar"])

    if use_funs:
        balance_value = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        balance_value = balances.get("shrx_balance", 0) or 0
    else:
        balance_value = balances.get("balance", 0)

    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))

    outcome_names = {
        "promah": "Промах 🎳",
        "sbito1": "Сбито 1 / 6 🎳",
        "sbito3": "Сбито 3 / 6 🎳",
        "sbito4": "Сбито 4 / 6 🎳",
        "sbito5": "Сбито 5 / 6 🎳",
        "strike": "Страйк 🎳",
    }

    outcome_names1 = {
        "promah": "Промах",
        "sbito1": "Сбито 1 / 6",
        "sbito3": "Сбито 3 / 6",
        "sbito4": "Сбито 4 / 6",
        "sbito5": "Сбито 5 / 6",
        "strike": "Страйк",
    }


    if selected in choices:
        choices.remove(selected)
    else:
        if len(choices) >= 4:
            await callback_query.answer("Можно выбрать максимум 4 исхода", show_alert=True)
            return
        choices.append(selected)

    await state.update_data(choices=choices)

    MULTI_KOEF = {
        1: 5.7,
        2: 2.8,
        3: 1.9,
        4: 1.45
    }

    count = len(choices)
    koeff = MULTI_KOEF.get(count, 0)

    selected_text = ", ".join(outcome_names1[i] for i in choices) if choices else "—"

    if count == 0:
        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['bowling']} Выберите исход броска шараㅤㅤ</b>\n\n"
            f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
            f"<blockquote><b>Выберите исход, чтобы увидеть коэффициент!</b></blockquote></b>\n\n"
            f"{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )
    else:
        potential_win = amount * koeff
        profit_text = _amt3(potential_win, use_shrx, use_funs, data.get("ucur", "usdt"))
        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['bowling']} Выбрано: {selected_text}\n\n"
            f"{EMOJI['rocket2']} Коэффициент: {koeff:.2f}x {EMOJI['strelka']}\n"
            f"<blockquote>{EMOJI['max_win']} Потенциальный выигрыш: "
            f"{profit_text} {currency}</blockquote></b>\n\n"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )

    keyboard_rows = []

    if count > 0:
        keyboard_rows.append([
            InlineKeyboardButton(
                text="Поставить",
                callback_data=f"bowling_{amount}",
                icon_custom_emoji_id="5260416304224936047"
            )
        ])

    def _bk(key):
        return InlineKeyboardButton(
            text=get_button_text(key),
            callback_data=key,
            style="primary" if key in choices else None,
        )

    keyboard_rows.extend([
        [
            _bk("promah"),
            _bk("sbito1"),
        ],
        [
            _bk("sbito3"),
            _bk("sbito4"),
        ],
        [
            _bk("sbito5"),
            _bk("strike"),
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="show_bowling",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    try:
        await callback_query.message.edit_text(
            text=message_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
            parse_mode="HTML"
        )
    except Exception:
        pass


@dp.callback_query(F.data.in_([
    "centr", "promax",
    "beloe1", "krasnoe1",
    "beloe2", "krasnoe2"
]))
async def handle_dice_outcome_basketball(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    selected = callback_query.data
    data = await state.get_data()

    user_id = callback_query.from_user.id
    balances = await get_user_balance(user_id)

    amount = float(data.get("dice_bet_amount", 0))
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    choices = data.get("choices", [])

    outcome_names = {
        "centr": "🎯 В центр",
        "promax": "🎯 Промах",
        "beloe1": "🎯 Сектор 1 🔴",
        "krasnoe1": "🎯 Сектор 2 ⚪️",
        "beloe2": "🎯 Сектор 3 🔴",
        "krasnoe2": "🎯 Сектор 4 ⚪️",
    }

    outcome_names1 = {
        "centr": "В центр",
        "promax": "Промах",
        "beloe1": "Сектор 1",
        "krasnoe1": "Сектор 2",
        "beloe2": "Сектор 3",
        "krasnoe2": "Сектор 4",
    }

    def _get_button_text_darts(outcome_key):
        return outcome_names[outcome_key]


    if selected in choices:
        choices.remove(selected)
    else:
        if len(choices) >= 4:
            await callback_query.answer("Можно выбрать максимум 4 исхода", show_alert=True)
            return
        choices.append(selected)

    await state.update_data(choices=choices)

    MULTI_KOEF = {
        1: 5.7,
        2: 2.8,
        3: 1.9,
        4: 1.45
    }

    count = len(choices)
    koeff = MULTI_KOEF.get(count, 0)

    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["dollar"])

    if use_funs:
        balance_value = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        balance_value = balances.get("shrx_balance", 0) or 0
    else:
        balance_value = balances.get("balance", 0)

    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))

    selected_text = (
        ", ".join(outcome_names1[i] for i in choices if i in outcome_names)
        if choices else "—"
    )

    if count == 0:

        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['darts']} Выберите исход броска дротикаㅤㅤ</b>\n\n"
            f"<b>{EMOJI['rocket2']} Коэффициенты:\n"
            f"<blockquote><b>Выберите исход, чтобы увидеть коэффициент!</b></blockquote></b>\n\n"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )
    else:
        potential_win = amount * koeff
        profit_text = _amt3(potential_win, use_shrx, use_funs, data.get("ucur", "usdt"))
        balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"
        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['darts']} Выбрано: {selected_text}\n\n"
            f"{EMOJI['rocket2']} Коэффициент: {koeff:.2f}x {EMOJI['strelka']}\n"
            f"<blockquote>{EMOJI['max_win']} Потенциальный выигрыш: "
            f"{profit_text} {currency}</blockquote></b>\n\n"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )

    keyboard_rows = []

    if count > 0:
        keyboard_rows.append([
            InlineKeyboardButton(
                text="Поставить",
                callback_data=f"darts_{amount}",
                icon_custom_emoji_id="5260416304224936047"
            )
        ])

    def _dk(key):
        return InlineKeyboardButton(
            text=_get_button_text_darts(key),
            callback_data=key,
            style="primary" if key in choices else None,
        )

    keyboard_rows.extend([
        [
            _dk("centr"),
            _dk("promax"),
        ],
        [
            _dk("beloe1"),
            _dk("krasnoe1"),
        ],
        [
            _dk("beloe2"),
            _dk("krasnoe2"),
        ],
    ])

    keyboard_rows.append([
        InlineKeyboardButton(
            text="Назад",
            callback_data="show_darts",
            icon_custom_emoji_id="5258236805890710909"
        )
    ])

    try:
        await callback_query.message.edit_text(
            text=message_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
            parse_mode="HTML"
        )
    except Exception:
        pass


@dp.callback_query(F.data.in_(["1pulya", "2pulya", "3pulya", "4pulya", "5pulya"]))
async def handle_dice_outcome_rr(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    selected_outcome = callback_query.data
    data = await state.get_data()
    previous_choice = data.get("choice")

    user_id = callback_query.from_user.id
    balances = await get_user_balance(user_id)
    amount = data.get("dice_bet_amount", 0)
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else EMOJI["usdt"])
    if use_funs:
        balance_value = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        balance_value = balances.get("shrx_balance", 0) or 0
    else:
        balance_value = balances.get("balance", 0) or 0
    currency, amount_text, balance_text = _cur3(amount, balance_value, use_shrx, use_funs, data.get("ucur", "usdt"))


    outcome_descriptions = {
        "1pulya": "1 Пуля",
        "2pulya": "2 Пули",
        "3pulya": "3 Пули",
        "4pulya": "4 Пули",
        "5pulya": "5 Пуль"
    }


    outcome_koeff = {
        "1pulya": 1.13,
        "2pulya": 1.3,
        "3pulya": 1.9,
        "4pulya": 2.8,
        "5pulya": 5.6

    }


    outcome_text = outcome_descriptions.get(selected_outcome, "—")


    koeff = outcome_koeff.get(selected_outcome, 1.0)


    profit = amount * koeff


    if previous_choice == selected_outcome:
        await state.update_data(choice=None)


        current_choice = None

        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['pistolet']} Выберите число пуль в барабанеㅤㅤ</b>\n\n"
            f"<b>{EMOJI['rocket2']} Коэффициенты:\n<blockquote><b>• 1 Пуля — 1.13х\n• 2 Пули — 1.3х\n• 3 Пули — 1.9х\n• 4 Пули — 2.8х\n• 5 Пуль — 5.6х</b></blockquote></b>\n\n"
            f"<b>{EMOJI['money']} Баланс: {balance_text} {currency}</b>"
        )
    else:

        await state.update_data(choice=selected_outcome)
        current_choice = selected_outcome


        message_text = (
            f"<b>{EMOJI['earn']} Ставка: {amount_text} {currency}</b>\n\n"
            f"<b>{EMOJI['pistolet']} Выбранное число: {outcome_text}</b>\n\n"
            f"{EMOJI['rocket2']} Коэффициент: {koeff:g}х {EMOJI['strelka']}\n"
            f"<blockquote><b>{EMOJI['max_win']} Потенциальный выигрыш: {fmt_amount(profit, use_shrx or use_funs)} {currency}</b></blockquote>\n\n"
            f"<b>{EMOJI['money']} Баланс: {balance_text} {currency}</b>"
        )



    def _rb(label, key):
        active = key == current_choice
        return InlineKeyboardButton(
            text=mark(label, active),
            style="primary" if active else None,
            callback_data=key
        )


    keyboard_rows = []


    if current_choice is not None:
        keyboard_rows.append([
            InlineKeyboardButton(text="Поставить", callback_data=f"russianroulete_{amount}",
                                 icon_custom_emoji_id="5260416304224936047"),
        ])


    keyboard_rows.append([
        _rb("1 Пуля", "1pulya"),
        _rb("2 Пуля", "2pulya")
    ])

    keyboard_rows.append([
        _rb("3 Пули", "3pulya"),
        _rb("4 Пули", "4pulya"),
        _rb("5 Пуль", "5pulya")
    ])


    keyboard_rows.append([
        InlineKeyboardButton(text="Назад", callback_data="show_russianroulete",
                             icon_custom_emoji_id="5258236805890710909"),
    ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    await callback_query.message.edit_text(
        text=message_text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )


class CustomAmountState(StatesGroup):
    ENTERING_AMOUNT = State()


def fmt_amount(value: float, use_shrx: bool) -> str:
    value = float(value)
    if value.is_integer():
        return str(int(value))
    return f"{value:.2f}"


async def send_game_to_channel(*, bet_text, dice_message, win_condition, response_channel, from_chat_id, copy_fallback=False):
    msg1 = await bot.send_message(
        chat_id=FORWARD_ID,
        text=bet_text,
        parse_mode='HTML'
    )
    msg2 = None
    if dice_message is not None:
        try:
            msg2 = await bot.forward_message(
                chat_id=FORWARD_ID,
                from_chat_id=from_chat_id,
                message_id=dice_message.message_id
            )
        except Exception as e:
            if copy_fallback:
                print(f"forward не сработал, fallback на copy: {e}")
                msg2 = await bot.copy_message(
                    chat_id=FORWARD_ID,
                    from_chat_id=from_chat_id,
                    message_id=dice_message.message_id
                )
            else:
                raise
    msg3 = await bot.send_animation(
        chat_id=FORWARD_ID,
        animation=WIN_GIF if win_condition else LOSE_GIF,
        caption=response_channel,
        parse_mode='HTML'
    )
    steps = [
        {
            "type": "forward",
            "from_chat_id": FORWARD_ID,
            "message_id": msg1.message_id
        }
    ]
    if msg2 is not None:
        steps.append({
            "type": "forward",
            "from_chat_id": FORWARD_ID,
            "message_id": msg2.message_id
        })
    steps.append({
        "type": "forward",
        "from_chat_id": FORWARD_ID,
        "message_id": msg3.message_id
    })
    await add_to_queue({
        "chat_id": CHANNEL_ID,
        "steps": steps
    })


async def send_session_to_channel(*, animation, caption, reply_markup=None):
    """Единый канальный блок для сессионных игр (Mines/Tower).

    Шлёт анимацию-результат с клавиатурой игрового поля напрямую в канал.
    Отличается от send_game_to_channel (Группа A): там поле — это эмодзи/стикир/числа,
    пересылаемые из FORWARD_ID; здесь поле — интерактивная сетка-кнопка в caption анимации.
    """
    if not CHANNEL_ID:
        return
    payload = {
        "chat_id": CHANNEL_ID,
        "animation": animation,
        "caption": caption,
        "reply_markup": (
            reply_markup.model_dump()
            if reply_markup is not None else None
        ),
    }
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO channel_queue (payload, status) VALUES (?, 0)",
            (json.dumps(payload, ensure_ascii=False),)
        )
        await db.commit()


def _dice_win(choices, result):
    choice = choices[0] if choices else ""
    if choice == "more":
        return result >= 4
    if choice == "less":
        return result <= 3
    if choice == "even":
        return result % 2 == 0
    if choice == "odd":
        return result % 2 != 0
    if choice.startswith("number_"):
        try:
            return result == int(choice.split("_")[1])
        except (ValueError, IndexError):
            return False
    return False


def _dice_koeff(choices, result):
    choice = choices[0] if choices else ""
    if choice.startswith("number_"):
        try:
            int(choice.split("_")[1])
            return 5.7
        except (ValueError, IndexError):
            return 1.9
    return 1.9


def _dice_choice_text(choices):
    choice = choices[0] if choices else ""
    if choice == "more":
        return "Больше (4-6)"
    if choice == "less":
        return "Меньше (1-3)"
    if choice == "even":
        return "Чётное"
    if choice == "odd":
        return "Нечётное"
    if choice.startswith("number_"):
        try:
            return f"Число {int(choice.split('_')[1])}"
        except (ValueError, IndexError):
            return "Число"
    return "—"


def _dice_outcome_line(result):
    parity_result = "Чёт" if result % 2 == 0 else "Нечёт"
    return f"{EMOJI['cube']} Выпало {parity_result} | {result}"


_FOOTBALL_OUTCOMES = ["mimo_vorot", "shtanga", "gol_center", "gol_shtanga", "gol_ugol"]
_FOOTBALL_RESULT_TEXT = {
    "mimo_vorot": "Мимо ворот",
    "shtanga": "В штангу",
    "gol_center": "Гол в центр",
    "gol_shtanga": "Гол от штанги",
    "gol_ugol": "Гол в угол",
}
_FOOTBALL_KOEFF_BY_NUM = {1: 4.5, 2: 2.2, 3: 1.50, 4: 1.13, 5: 0.9}


def _football_win(choices, result):
    return bool(choices) and result in choices


def _football_koeff(choices, result):
    return _FOOTBALL_KOEFF_BY_NUM.get(len(choices), 1.0)


def _football_choice_text(choices):
    return ", ".join(_FOOTBALL_RESULT_TEXT.get(c, c) for c in choices) if choices else "—"


def _football_outcome_line(result):
    return f"{EMOJI['football']} Результат: {_FOOTBALL_RESULT_TEXT.get(result, result)}"


_BASKETBALL_OUTCOMES = ["otskok", "zastryanet", "blizko", "kray", "pryamo"]
_BASKETBALL_RESULT_TEXT = {
    "otskok": "Отскок",
    "zastryanet": "Застрял",
    "blizko": "Близко",
    "kray": "Попал с краем",
    "pryamo": "Прямое попадание",
}
_BASKETBALL_KOEFF_BY_NUM = {1: 4.5, 2: 2.2, 3: 1.50, 4: 1.13, 5: 0.9}


def _basketball_win(choices, result):
    return bool(choices) and result in choices


def _basketball_koeff(choices, result):
    return _BASKETBALL_KOEFF_BY_NUM.get(len(choices), 1.0)


def _basketball_choice_text(choices):
    return ", ".join(_BASKETBALL_RESULT_TEXT.get(c, c) for c in choices) if choices else "—"


def _basketball_outcome_line(result):
    return f"{EMOJI['basketball']} Результат: {_BASKETBALL_RESULT_TEXT.get(result, result)}"


_BOWLING_RESULT_MAP = {6: "strike", 1: "promah", 2: "sbito1", 3: "sbito3", 4: "sbito4"}
_BOWLING_RESULT_TEXT = {
    "strike": "Страйк",
    "promah": "Промах",
    "sbito1": "Сбито 1 / 6",
    "sbito3": "Сбито 3 / 6",
    "sbito4": "Сбито 4 / 6",
    "sbito5": "Сбито 5 / 6",
}
_BOWLING_KOEFF = {1: 5.7, 2: 2.8, 3: 1.9, 4: 1.45, 5: 1.19}


def _bowling_actual_result(result):
    return _BOWLING_RESULT_MAP.get(result, "sbito5")


def _bowling_win(choices, result):
    return choices and _bowling_actual_result(result) in choices


def _bowling_koeff(choices, result):
    return _BOWLING_KOEFF.get(len(choices) if choices else 0, 1.0)


def _bowling_choice_text(choices):
    if not choices:
        return "—"
    return ", ".join(_BOWLING_RESULT_TEXT.get(c, c) for c in choices)


def _bowling_outcome_line(result):
    result_text = _BOWLING_RESULT_TEXT[_bowling_actual_result(result)]
    return f"{EMOJI['bowling']} Попадание: {result_text}"


_DARTS_RESULT_MAP = {6: "centr", 1: "promax", 2: "beloe1", 3: "krasnoe1", 4: "beloe2", 5: "krasnoe2"}
_DARTS_RESULT_TEXT = {
    "centr": "В Центр",
    "promax": "Промах",
    "beloe1": "Сектор 1",
    "krasnoe1": "Сектор 2",
    "beloe2": "Сектор 3",
    "krasnoe2": "Сектор 4",
}
_DARTS_KOEFF = {1: 5.7, 2: 2.8, 3: 1.9, 4: 1.45, 5: 1.19, 6: 1.05}


def _darts_actual_result(result):
    return _DARTS_RESULT_MAP.get(result, "centr")


def _darts_win(choices, result):
    return choices and _darts_actual_result(result) in choices


def _darts_koeff(choices, result):
    return _DARTS_KOEFF.get(len(choices) if choices else 0, 1.0)


def _darts_choice_text(choices):
    if not choices:
        return "—"
    return ", ".join(_DARTS_RESULT_TEXT.get(c, c) for c in choices)


def _darts_outcome_line(result):
    result_text = _DARTS_RESULT_TEXT[_darts_actual_result(result)]
    return f"{EMOJI['darts']} Попадание: {result_text}"


_RR_KOEFF = {"1pulya": 1.13, "2pulya": 1.3, "3pulya": 1.9, "4pulya": 2.8, "5pulya": 5.6}
_RR_CHOICE_TEXT = {"1pulya": "1 пуля", "2pulya": "2 пули", "3pulya": "3 пули", "4pulya": "4 пули", "5pulya": "5 пуль"}


def _rr_win(choices, sticker_data):
    return sticker_data["win"]


def _rr_koeff(choices, sticker_data):
    return _RR_KOEFF.get(choices[0] if choices else "", 1.0)


def _rr_choice_text(choices):
    return _RR_CHOICE_TEXT.get(choices[0] if choices else "", "—")


def _rr_outcome_line(sticker_data):
    if sticker_data["win"]:
        return f"{EMOJI['pistolet']} Выстрел: Холостой"
    return f"{EMOJI['pistolet']} Выстрел: Смертельный"


_FISH_CATEGORIES = {
    "sapog": 0.43,
    "banka": 0.36,
    "tropicfish": 0.011,
    "bluefish": 0.05,
    "circlefish": 0.03,
    "pikefish": 0.00999,
    "goldfish": 0.0001,
}
_FISH_KOEFF_RANGE = {
    "sapog": (0.1, 0.2),
    "banka": (0.2, 0.5),
    "tropicfish": (2, 3),
    "bluefish": (3, 5),
    "circlefish": (5, 10),
    "pikefish": (10, 30),
    "goldfish": (30, 100),
}
_FISH_NAMES = {
    "sapog": f"{EMOJI['sapog']} Сапог",
    "banka": f"{EMOJI['banka']} Банка",
    "tropicfish": f"{EMOJI['tropicfish']} Тропическая рыба",
    "bluefish": f"{EMOJI['bluefish']} Синяя рыба",
    "circlefish": f"{EMOJI['circlefish']} Круглая рыба",
    "pikefish": f"{EMOJI['pikefish']} Щука",
    "goldfish": f"{EMOJI['goldfish']} Золотая рыба",
}


def _fishing_sticker_pool(choice):
    r = random.random()
    cumulative = 0
    chosen = "sapog"
    for cat, chance in _FISH_CATEGORIES.items():
        cumulative += chance
        if r <= cumulative:
            chosen = cat
            break
    fish_escaped = False
    if chosen not in ("sapog", "banka"):
        fish_escaped = random.random() < 0.36
    sticker_list = FISH_STICKERS.get(chosen, [])
    if not sticker_list:
        return []
    if chosen == "banka":
        sticker_data = random.choice(sticker_list)
    else:
        sticker_data = sticker_list[1] if fish_escaped and len(sticker_list) > 1 else sticker_list[0]
    koeff_min, koeff_max = _FISH_KOEFF_RANGE.get(chosen, (0, 0))
    koeff = random.uniform(koeff_min, koeff_max)
    won = (not fish_escaped) and (koeff >= 1)
    return [{
        "id": sticker_data["id"],
        "win": won,
        "koeff": koeff if won else 0,
        "category": chosen,
        "name": _FISH_NAMES.get(chosen, chosen.capitalize()),
    }]


def _fishing_win(choices, sticker_data):
    return sticker_data["win"]


def _fishing_koeff(choices, sticker_data):
    if sticker_data is None:
        return None
    return sticker_data["koeff"]


def _fishing_choice_text(choices):
    return "Рыбалка"


def _fishing_outcome_line(sticker_data):
    return f"{EMOJI['fishing']} Улов — {sticker_data['name']}"


SLOT_COMBO_DICE = {"1": 64, "2": 22, "3": 43, "4": 1}
SLOT_COMBO_TEXT = {"1": "3 семёрки", "2": "3 винограда", "3": "3 лимона", "4": "3 бара"}
SLOT_COMBO_EMOJI = {"1": "sem", "2": "vinograd", "3": "lemon", "4": "bar"}
SLOT_TOTAL_K = {4: 15, 3: 20, 2: 30, 1: 60}


def _slots_win(choices, result):
    if isinstance(choices, int):
        choices = [choices]
    if not isinstance(choices, (list, tuple, set)):
        return False
    return any(SLOT_COMBO_DICE.get(c) == result for c in choices)


def _slots_koeff(choices, result):
    if not _slots_win(choices, result):
        return 0
    return SLOT_TOTAL_K.get(len(choices), 0)


def _slots_choice_text(choices):
    if not choices:
        return "—"
    return ", ".join(EMOJI.get(SLOT_COMBO_EMOJI.get(c, ""), SLOT_COMBO_TEXT.get(c, c)) * 3 for c in choices)


def _slots_outcome_line(choices, result):
    if _slots_win(choices, result):
        for c, d in SLOT_COMBO_DICE.items():
            if d == result:
                emoji_str = EMOJI.get(SLOT_COMBO_EMOJI.get(c, ""), "") * 3
                return f"{emoji_str} Выпало: {SLOT_COMBO_TEXT[c]}"
        return f"Выпало: {result}"
    return "Увы, выигрышной комбинации нет :("


def _keno_actual_result(drawn_numbers, user_numbers):
    return [n for n in user_numbers if n in drawn_numbers]


def _keno_win(choices, result):
    if isinstance(choices, dict):
        user_numbers = choices.get("numbers", [])
    else:
        user_numbers = choices
    if isinstance(result, dict):
        drawn_numbers = result.get("drawn", [])
    else:
        drawn_numbers = result
    guessed = _keno_actual_result(drawn_numbers, user_numbers)
    if not guessed:
        return False
    koeff = _keno_koeff(choices, result)
    return koeff >= 1


def _keno_koeff(choices, result):
    if isinstance(choices, dict):
        user_numbers = choices.get('numbers', [])
        level = choices.get('level', 'low')
    else:
        user_numbers = choices
        level = 'low'
    if isinstance(result, dict):
        drawn_numbers = result.get('drawn', [])
    else:
        drawn_numbers = result
    guessed = _keno_actual_result(drawn_numbers, user_numbers)
    guessed_count = len(guessed)
    numbers_count = len(user_numbers)
    coeff_list = get_keno_coeffs(level, numbers_count)
    if guessed_count == 0:
        if numbers_count == 1 and level in ("low", "medium"):
            coefficient = float(coeff_list[0].replace("x", ""))
        else:
            coefficient = 0.0
    elif guessed_count <= len(coeff_list):
        coefficient = float(coeff_list[guessed_count - 1].replace("x", ""))
    else:
        coefficient = 0.0
    return coefficient


def _keno_choice_text(choices):
    if isinstance(choices, dict):
        numbers = choices.get('numbers', [])
    else:
        numbers = choices
    return f"{', '.join(map(str, numbers))}"


def _keno_outcome_line(result):
    guessed = _keno_actual_result(result.get('drawn', []), result.get('user_numbers', []))
    return f"Угадано: {len(guessed)} из {len(result.get('user_numbers', []))} чисел"


def _twist_actual_result(rolled_colors):
    from collections import Counter
    counter = Counter(rolled_colors)
    sorted_colors = sorted(counter.items(), key=lambda x: x[1], reverse=True)
    colors_with_3 = [color for color, count in sorted_colors if count == 3]
    colors_with_2 = [color for color, count in sorted_colors if count == 2]
    if colors_with_3 and colors_with_2:
        return {"type": "3+2", "color_3": colors_with_3[0], "color_2": colors_with_2[0]}
    elif len(colors_with_2) >= 2:
        return {"type": "2+2", "color_1": colors_with_2[0], "color_2": colors_with_2[1]}
    elif sorted_colors and sorted_colors[0][1] >= 2:
        return {"type": "regular", "color": sorted_colors[0][0], "count": sorted_colors[0][1]}
    return {"type": "lose"}


def _twist_win(choices, result):
    actual = _twist_actual_result(result)
    return actual["type"] != "lose"


def _twist_koeff(choices, result):
    actual = _twist_actual_result(result)
    if actual["type"] == "3+2":
        return SPECIAL_MULTIPLIERS["3+2"]
    elif actual["type"] == "2+2":
        return SPECIAL_MULTIPLIERS["2+2"]
    elif actual["type"] == "regular":
        return TWIST_MULTIPLIERS.get(actual["count"], 0)
    return 0


def _twist_choice_text(choices):
    return "Твист"


def _twist_outcome_line(result):
    actual = _twist_actual_result(result)
    if actual["type"] == "3+2":
        color_3 = actual["color_3"]
        color_2 = actual["color_2"]
        hearts_display = TWIST_HEARTS[color_3] * 3 + TWIST_HEARTS[color_2] * 2
        return f"{hearts_display} — {EMOJI['x']} 5"
    elif actual["type"] == "2+2":
        color_1 = actual["color_1"]
        color_2 = actual["color_2"]
        hearts_display = TWIST_HEARTS[color_1] * 2 + TWIST_HEARTS[color_2] * 2 + EMOJI['notblue']
        return f"{hearts_display} — {EMOJI['x']} 2.2"
    elif actual["type"] == "regular":
        color = actual["color"]
        count = actual["count"]
        hearts_display = TWIST_HEARTS[color] * count
        remaining = EMOJI['notblue'] * (5 - count)
        multipliers = {5: 50, 4: 6, 3: 3.4, 2: 0.1}
        return f"{hearts_display}{remaining} — {EMOJI['x']} {multipliers.get(count, 0)}"
    return f"{EMOJI['notblue'] * 5} — {EMOJI['x']} 0"


GAME_CONFIGS = {
    "dice": {
        "label": "Кости",
        "title": "Кубик",
        "emoji": "🎲",
        "roll": "dice",
        "sleep": 3,
        "has_shrx": True,
        "repeat_cb": "repeat",
        "back_cb": "back33",
    },
    "football": {
        "label": "Футбол",
        "title": "Футбол",
        "emoji": "⚽",
        "roll": "random",
        "outcomes": _FOOTBALL_OUTCOMES,
        "sleep": 3,
        "has_shrx": True,
        "bet_emoji": "football",
        "win_word": "Выигрыш",
        "lose_word": "Проигрыш",
        "lose_minus": True,
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "win_fn": _football_win,
        "koeff_fn": _football_koeff,
        "choice_text_fn": _football_choice_text,
        "outcome_line_fn": _football_outcome_line,
        "repeat_cb": "repeat_football",
        "back_cb": "back34",
    },
    "basketball": {
        "label": "Баскетбол",
        "title": "Баскетбол",
        "emoji": "🏀",
        "roll": "random",
        "outcomes": _BASKETBALL_OUTCOMES,
        "sleep": 3,
        "has_shrx": True,
        "bet_emoji": "basketball",
        "win_word": "Выигрыш",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "win_fn": _basketball_win,
        "koeff_fn": _basketball_koeff,
        "choice_text_fn": _basketball_choice_text,
        "outcome_line_fn": _basketball_outcome_line,
        "repeat_cb": "repeat_basketball",
        "back_cb": "back35",
    },
    "bowling": {
        "label": "Боулинг",
        "title": "Боулинг",
        "emoji": "🎳",
        "roll": "dice",
        "sleep": 3,
        "has_shrx": True,
        "bet_emoji": "bowling",
        "choice_label": "Выбранные исходы",
        "win_word": "Выигрыш",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "win_fn": _bowling_win,
        "koeff_fn": _bowling_koeff,
        "choice_text_fn": _bowling_choice_text,
        "outcome_line_fn": _bowling_outcome_line,
        "repeat_cb": "repeat_bowling",
        "back_cb": "back36",
    },
    "darts": {
        "label": "Дартс",
        "title": "Дартс",
        "emoji": "🎯",
        "roll": "dice",
        "sleep": 3,
        "has_shrx": True,
        "bet_emoji": "darts",
        "choice_label": "Выбранные исходы",
        "win_word": "Победа",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "usdt",
        "win_fn": _darts_win,
        "koeff_fn": _darts_koeff,
        "choice_text_fn": _darts_choice_text,
        "outcome_line_fn": _darts_outcome_line,
        "repeat_cb": "repeat_darts",
        "back_cb": "back37",
    },

    "russianroulette": {
        "label": "Русская рулетка",
        "title": "Русская рулетка",
        "emoji": "🔫",
        "roll": "sticker",
        "sleep": 2,
        "has_shrx": True,
        "bet_emoji": "pistolet",
        "choice_label": "Выбранный вариант",
        "win_word": "Победа",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_header": "Вы выжили!ㅤㅤㅤㅤㅤㅤ",
        "lose_header": "Вы погибли...ㅤㅤㅤㅤㅤ",
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "koeff_fmt": "{:g}",
        "sticker_pool": lambda choice: SPIN_STICKERS.get(choice, []),
        "win_fn": _rr_win,
        "koeff_fn": _rr_koeff,
        "choice_text_fn": _rr_choice_text,
        "outcome_line_fn": _rr_outcome_line,
        "repeat_cb": "repeat_russianroulete",
        "back_cb": "back38",
    },

    "fishing": {
        "label": "Рыбалка",
        "title": "Рыбалка",
        "emoji": "🎣",
        "roll": "sticker",
        "sleep": 1,
        "has_shrx": True,
        "bet_emoji": "fishing",
        "choice_label": "Игра",
        "win_word": "Выигрыш",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_header": "Рыбалка — Улов!",
        "lose_header": "Рыбалка — Мимо...",
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "sticker_pool": _fishing_sticker_pool,
        "win_fn": _fishing_win,
        "koeff_fn": _fishing_koeff,
        "choice_text_fn": _fishing_choice_text,
        "outcome_line_fn": _fishing_outcome_line,
        "bet_footer": f"{EMOJI['rocket2']} Смотрим улов {EMOJI['strelka']}",
        "repeat_cb": "repeat_fishing",
        "back_cb": "back39",
    },

    "slots": {
        "label": "Слоты",
        "title": "Слоты",
        "emoji": "🎰",
        "roll": "dice",
        "sleep": 3,
        "has_shrx": True,
        "bet_emoji": "slots",
        "choice_label": "Комбинации",
        "win_word": "Выигрыш",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_header": "Вы победили!ㅤㅤㅤㅤㅤㅤ",
        "lose_header": "Вы проиграли!",
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "win_fn": _slots_win,
        "koeff_fn": _slots_koeff,
        "choice_text_fn": _slots_choice_text,
        "outcome_line_fn": _slots_outcome_line,
        "repeat_cb": "spin_again",
        "back_cb": "back8",
    },
    "keno": {
        "label": "Кено",
        "title": "Кено",
        "emoji": "🎱",
        "roll": "random",
        "sleep": 2,
        "has_shrx": True,
        "bet_emoji": "keno",
        "choice_label": "Выбранные числа",
        "win_word": "Победа",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "win_fn": _keno_win,
        "koeff_fn": _keno_koeff,
        "choice_text_fn": _keno_choice_text,
        "outcome_line_fn": _keno_outcome_line,
        "repeat_cb": "repeat_keno",
        "back_cb": "show_kenoo",
    },
    "twist": {
        "label": "Твист",
        "title": "Твист",
        "emoji": "💙",
        "roll": "random",
        "sleep": 1,
        "has_shrx": True,
        "bet_emoji": "twist",
        "win_word": "Победа",
        "lose_word": "Проигрыш",
        "lose_minus": False,
        "win_reward_rule": "always",
        "lose_reward_league": "lvl1",
        "currency_emoji": "dollar",
        "win_fn": _twist_win,
        "koeff_fn": _twist_koeff,
        "choice_text_fn": _twist_choice_text,
        "outcome_line_fn": _twist_outcome_line,
        "repeat_cb": "twist",
        "back_cb": "show_twist",
    },
}


def build_repeat_keyboard(game):
    cfg = GAME_CONFIGS.get(game, {})
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Повторить", callback_data=cfg.get("repeat_cb", "repeat"),
                                 icon_custom_emoji_id="5260687119092817530")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data=cfg.get("back_cb", "back33"),
                                 icon_custom_emoji_id="5258236805890710909")
        ],
    ])


async def send_roll_reply(chat_id, game, choices, *, reply_to_message_id=None, message_thread_id=None):
    """Отправляет эмодзи-результат (dice/sticker) как reply на команду/сообщение.
    Работает для всех эмодзи-игр (dice/football/basketball/bowling/darts/RR/fishing/slots)."""
    cfg = GAME_CONFIGS[game]
    roll = cfg.get("roll", "dice")
    if roll == "sticker":
        sticker_list = cfg["sticker_pool"](choices[0] if choices else "")
        sticker_data = random.choice(sticker_list)
        roll_kwargs = {"chat_id": chat_id, "sticker": sticker_data["id"]}
        if reply_to_message_id is not None:
            roll_kwargs["reply_to_message_id"] = reply_to_message_id
        if message_thread_id is not None:
            roll_kwargs["message_thread_id"] = message_thread_id
        dice_message = await bot.send_sticker(**roll_kwargs)
        await asyncio.sleep(cfg["sleep"])
        return dice_message, sticker_data
    roll_kwargs = {"chat_id": chat_id, "emoji": cfg["emoji"]}
    if reply_to_message_id is not None:
        roll_kwargs["reply_to_message_id"] = reply_to_message_id
    if message_thread_id is not None:
        roll_kwargs["message_thread_id"] = message_thread_id
    dice_message = await bot.send_dice(**roll_kwargs)
    await asyncio.sleep(cfg["sleep"])
    return dice_message, dice_message.dice.value


async def play_core(
        game: str,
        *,
        user_id: int,
        chat_id: int,
        first_name: str,
        last_name: str,
        amount: float,
        choices: list,
        use_shrx: bool,
        use_funs: bool | None = None,
        state: FSMContext | None = None,
        reply_to_message_id: int | None = None,
        message_thread_id: int | None = None,
        from_chat_id: int,
        with_reward: bool = True,
        copy_fallback: bool = False,
        edit_source_message=None,
):
    cfg = GAME_CONFIGS[game]
    if choices is not None and not isinstance(choices, list):
        if game == "keno" and isinstance(choices, dict):
            pass
        else:
            choices = [choices]
    use_funs_val = False
    if use_funs is not None:
        use_funs_val = use_funs
    elif state is not None:
        use_funs_val = (await state.get_data()).get("use_funs", False)
    use_funs = use_funs_val
    ucur = "usdt"
    if not (use_shrx or use_funs):
        ucur = await user_currency(user_id)

    def _disp(v):
        if ucur == "stars":
            return fmt_amount(v / USD_PER_STAR, False)
        return fmt_amount(v, use_shrx or use_funs)

    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else (EMOJI["stars"] if ucur == "stars" else EMOJI[cfg.get("currency_emoji", "usdt")]))
    amount_text = _disp(amount)
    balance_label = f"{EMOJI['funs']} FUNS" if use_funs else (f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс")

    if edit_source_message is not None:
        pre_row = await get_user_full(user_id)
        pre_xp = pre_row[8] if pre_row else 0
        pre_league_key, pre_next_key, _, pre_cur_xp, pre_next_xp = get_xp_to_next_league(pre_xp)
        pre_league_display = get_league_display_name(pre_league_key)
        pre_league_emoji = get_league_emoji(pre_league_key)
        pre_choice_text = cfg.get("choice_text_fn", _dice_choice_text)(choices)
        if game == "keno":
            pre_koeff = None
        elif game == "slots":
            pre_koeff = SLOT_TOTAL_K.get(len(choices), 0)
        else:
            pre_koeff = cfg.get("koeff_fn", _dice_koeff)(choices, None)
        if pre_koeff is None:
            pre_koeff_display = "?"
            pre_profit_text = "?"
        else:
            pre_koeff_display = cfg.get("koeff_fmt", "{:.1f}").format(pre_koeff)
            pre_profit_text = _disp(amount * pre_koeff)

        if game == "fishing":
            pre_bet_text = (
                f"<b>"
                f"{EMOJI['profile']} Игрок: <a href='tg://user?id={user_id}'>{first_name}</a>\n"
                f"⤷{EMOJI['trophy']} Лига: {pre_league_display} {pre_league_emoji} [{pre_xp:.2f}XP]\n\n"
                f"{EMOJI['game']} Игра: «{cfg.get('title', game)}»\n"
                f"<blockquote>{EMOJI['wallet']} Ставка: {amount_text} {currency}</blockquote>\n\n"
                f"{EMOJI['immortal']} Смотрим улов {EMOJI['strelka']}"
                f"</b>"
            )
        elif game == "keno":
            pre_bet_text = (
                f"<b>"
                f"{EMOJI['profile']} Игрок: <a href='tg://user?id={user_id}'>{first_name}</a>\n"
                f"⤷{EMOJI['trophy']} Лига: {pre_league_display} {pre_league_emoji} [{pre_xp:.2f}XP]\n\n"
                f"{EMOJI['game']} Игра: «{cfg.get('title', game)}»\n"
                f"<blockquote>{EMOJI['wallet']} Ставка: {amount_text} {currency}</blockquote>\n\n"
                f"{EMOJI['immortal']} Смотрим результат {EMOJI['strelka']}"
                f"</b>"
            )
        else:
            pre_bet_text = (
                f"<b>"
                f"{EMOJI['profile']} Игрок: <a href='tg://user?id={user_id}'>{first_name}</a>\n"
                f"⤷{EMOJI['trophy']} Лига: {pre_league_display} {pre_league_emoji} [{pre_xp:.2f}XP]\n\n"
                f"{EMOJI['game']} Игра: «{cfg.get('title', game)}»\n"
                f"<blockquote>{EMOJI['wallet']} Ставка: {amount_text} {currency}</blockquote>\n\n"
                f"{EMOJI[cfg.get('bet_emoji', 'cube')]} {cfg.get('choice_label', 'Выбранный исход')}: {pre_choice_text}\n\n"
                f"{EMOJI['rocket2']} Коэффициент: {pre_koeff_display}х\n"
                f"<blockquote>{EMOJI['max_win']} Потенциальный выигрыш: {pre_profit_text} {currency}</blockquote>\n\n{EMOJI['immortal']} Смотрим результат {EMOJI['strelka']}"
                f"</b>"
            )
        try:
            await edit_source_message.edit_text(pre_bet_text, parse_mode="HTML", reply_markup=None)
        except Exception:
            try:
                await bot.send_message(chat_id=user_id, text=pre_bet_text, parse_mode='HTML')
            except Exception:
                pass

    roll = cfg.get("roll", "dice")
    if roll == "random":
        if game == "keno":
            user_numbers = choices.get("numbers", []) if isinstance(choices, dict) else choices
            level = choices.get("level", "low") if isinstance(choices, dict) else "low"
            drawn_numbers = choices.get("drawn", None) if isinstance(choices, dict) else None
            if not drawn_numbers:
                drawn_numbers = random.sample(range(1, 41), 10)
            result_value = {"drawn": drawn_numbers, "user_numbers": user_numbers, "level": level}
            dice_message = None
        elif game == "twist":
            rolled_colors = random.choices(list(TWIST_HEARTS.keys()), k=5)
            result_value = rolled_colors
            dice_message = None
        elif game in ("football", "basketball"):
            dice_message, dice_value = await send_roll_reply(
                chat_id, game, choices,
                reply_to_message_id=reply_to_message_id,
                message_thread_id=message_thread_id
            )
            if game == "football":
                # 1 — мимо, 2/6 — штанга, 3/4/5 — гол (уточнение по анимации)
                if dice_value == 1:
                    result_value = "mimo_vorot"
                elif dice_value in (2, 6):
                    result_value = "shtanga"
                elif dice_value == 3:
                    result_value = "gol_center"
                elif dice_value == 4:
                    result_value = "gol_ugol"
                else:
                    result_value = "gol_shtanga"
            else:
                # 1/2 — отскок, 3 — застрял, 4 — близко, 5 — прямое, 6 — с краем
                if dice_value in (1, 2):
                    result_value = "otskok"
                elif dice_value == 3:
                    result_value = "zastryanet"
                elif dice_value == 4:
                    result_value = "blizko"
                elif dice_value == 5:
                    result_value = "pryamo"
                else:
                    result_value = "kray"
        else:
            result_value = None
            dice_message = None
        await asyncio.sleep(cfg["sleep"])
    else:
        dice_message, result_value = await send_roll_reply(
            chat_id, game, choices,
            reply_to_message_id=reply_to_message_id,
            message_thread_id=message_thread_id
        )
    win_condition = cfg.get("win_fn", _dice_win)(choices, result_value)
    koeff = cfg.get("koeff_fn", _dice_koeff)(choices, result_value)
    choice_text = cfg.get("choice_text_fn", _dice_choice_text)(choices)
    outcome_line_fn = cfg.get("outcome_line_fn", _dice_outcome_line)
    if game == "slots":
        outcome_line = outcome_line_fn(result_value, choices)
    else:
        outcome_line = outcome_line_fn(result_value)

    if use_shrx or use_funs:
        earned_xp = 0
    else:
        earned_xp = await add_user_xp(
            user_id,
            amount,
            first_name,
            last_name
        )

    win_word = cfg.get("win_word", "Победа")
    lose_word = cfg.get("lose_word", "Проигрыш")
    lose_minus = cfg.get("lose_minus", False)
    lose_amount_text = f"-{amount_text}" if lose_minus else amount_text
    win_header = cfg.get("win_header", "Вы победили!ㅤㅤㅤㅤㅤㅤ")
    lose_header = cfg.get("lose_header", "Вы проиграли!")
    koeff_display = cfg.get("koeff_fmt", "{:.1f}").format(koeff)

    if win_condition:
        await save_game_results(
            user_id=user_id,
            bet_amount=amount,
            is_win=True,
            bonus_used=False,
            coefficient=koeff,
            use_shrx=use_shrx,
            use_funs=use_funs,
            game_type=game
        )
        balances = await get_user_balance(user_id)
        new_balance = balances["balance"]
        new_shrx_balance = balances["shrx_balance"]
        new_funs_balance = balances.get("funs_balance", 0)
        profit = amount * koeff
        profit_text = _disp(profit)

        reward_text = ""
        if with_reward and not use_shrx and not use_funs:
            if cfg.get("win_reward_rule", "koeff_min") == "always" or koeff >= 1.35:
                shrx_reward = calculate_shrx(amount, 1)
                shrx_text = (
                    f"{fmt_amount(shrx_reward, True)}"
                    if shrx_reward.is_integer()
                    else f"{shrx_reward:.2f}".rstrip("0").rstrip(".")
                )
                reward_text = (
                    f"{EMOJI['gift']} Награда +{shrx_text} {EMOJI['SHARX']} за игру!\n\n"
                )

        balance_value = new_funs_balance if use_funs else (new_shrx_balance if use_shrx else new_balance)
        balance_text = _disp(balance_value)
        response_text = (
            f"<b>{EMOJI['pobeda']} | {win_header}</b>\n\n"
            f"{outcome_line}\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote><b>{EMOJI['galka']} {win_word} (+{profit_text} {currency})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</b></blockquote>\n\n"
            f"{reward_text}"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )
        response_channel = (
            f"<b>{EMOJI['pobeda']} | {win_header}</b>\n\n"
            f"{outcome_line}\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote><b>{EMOJI['galka']} {win_word} (+{profit_text} {currency})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</b></blockquote>\n\n"
            f"{reward_text}"
            f"<blockquote><b>{EMOJI['max_win']} Выигрыш зачислен на счёт "
            f"<a href='https://t.me/SharkWinRobot'>SharkWin</a>\n"
            f"{EMOJI['lucky']} Желаем удачи в следующих ставках!</b></blockquote>"
        )
    else:
        row = await get_user_full(user_id)
        league_for_shrx = clean_league_name(row[2]) if row and row[2] else "ghost"
        reward_text_for_lose_shrx = ""

        if with_reward and not use_shrx and not use_funs:
            shrx_reward_for_lose = calculate_shrx(amount, 1 if cfg.get("lose_reward_league", "user") == "lvl1" else league_for_shrx)
            shrx_text = (
                f"{int(shrx_reward_for_lose)}"
                if float(shrx_reward_for_lose).is_integer()
                else f"{float(shrx_reward_for_lose):.2f}".rstrip("0").rstrip(".")
            )
            reward_text_for_lose_shrx = (
                f"{EMOJI['gift']} Награда +{shrx_text} {EMOJI['SHARX']} за игру!\n\n"
            )

        await save_game_results(
            user_id=user_id,
            bet_amount=amount,
            is_win=False,
            bonus_used=False,
            coefficient=koeff,
            use_shrx=use_shrx,
            use_funs=use_funs,
            game_type=game
        )
        balances = await get_user_balance(user_id)
        new_balance = balances["balance"]
        new_shrx_balance = balances["shrx_balance"]
        new_funs_balance = balances.get("funs_balance", 0)
        profit = amount * koeff
        profit_text = _disp(profit)

        balance_value = new_funs_balance if use_funs else (new_shrx_balance if use_shrx else new_balance)
        balance_text = _disp(balance_value)
        response_text = (
            f"<b>{EMOJI['sad']} | {lose_header}</b>\n\n"
            f"{outcome_line}\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote><b>{EMOJI['krest']} {lose_word} ({lose_amount_text} {currency})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</b></blockquote>\n\n"
            f"{reward_text_for_lose_shrx}"
            f"<b>{EMOJI['wallet']} Баланс: {balance_text} {currency}</b>"
        )
        response_channel = (
            f"<b>{EMOJI['sad']} | {lose_header}</b>\n\n"
            f"{outcome_line}\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote><b>{EMOJI['krest']} {lose_word} ({lose_amount_text} {currency})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP</b></blockquote>\n\n"
            f"{reward_text_for_lose_shrx}"
            f"<blockquote><b><i>{EMOJI['lucky']} Желаем удачи в следующих ставках!</i></b></blockquote>"
        )

    full_row = await get_user_full(user_id)
    if full_row:
        xp = full_row[8]
    else:
        xp = 0

    current_xp = xp
    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)
    current_league_display = get_league_display_name(current_league_key)
    current_league_emoji = get_league_emoji(current_league_key)

    if first_name:
        if last_name:
            display_name = f"{first_name} {last_name}"
        else:
            display_name = first_name
    else:
        display_name = "Аноним"

    bet_footer = cfg.get("bet_footer")
    if bet_footer is None:
        bet_footer = (
            f"{EMOJI['rocket2']} Коэффициент: {koeff_display}х {EMOJI['strelka']}\n"
            f"<blockquote><b>{EMOJI['max_win']} Потенциальный выигрыш: {profit_text} {currency}</b></blockquote>"
        )
    bet_text = (
        f"<b>"
        f"{EMOJI['profile']} Игрок: <a href='tg://user?id={user_id}'>{first_name}</a>\n"
        f"⤷{EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [{current_xp:.2f}XP]\n\n"
        f"{EMOJI['game']} Игра: «{cfg.get('title', game)}»\n"
        f"<blockquote>{EMOJI['wallet']} Ставка: {amount_text} {currency}</blockquote>\n\n"
        f"{EMOJI[cfg.get('bet_emoji', 'cube')]} {cfg.get('choice_label', 'Выбранный исход')}: {choice_text}\n\n"
        f"{EMOJI['rocket2']} Коэффициент: {koeff_display}х {EMOJI['strelka']}\n"
        f"<blockquote>{EMOJI['max_win']} Потенциальный выигрыш: {profit_text} {currency}</blockquote>"
        f"</b>"
    )

    response_text = f"<b>{response_text.replace('<b>', '').replace('</b>', '')}</b>"

    if state is not None:
        if user_id in user_message_ids:
            del user_message_ids[user_id]
        prev = ""
        if isinstance(choices, dict):
            prev = str(choices.get("numbers", []))
        elif choices:
            prev = choices[0]
        await state.update_data(
            previous_choice=prev,
            previous_amount=amount,
            previous_use_shrx=use_shrx
        )
        if edit_source_message is not None:
            repeat_kb = build_repeat_keyboard(game)
            try:
                result_msg = await bot.send_message(
                    chat_id=user_id,
                    text=response_text,
                    parse_mode='HTML',
                    reply_markup=repeat_kb
                )
                await _register_main_msg(user_id, result_msg.message_id)
            except Exception:
                pass
        else:
            try:
                result_msg = await bot.send_message(
                    chat_id=user_id,
                    text=response_text,
                    parse_mode='HTML',
                    reply_markup=None
                )
                await _register_main_msg(user_id, result_msg.message_id)
            except Exception:
                pass
    else:
        reply_kwargs = {"parse_mode": 'HTML'}
        if dice_message is not None:
            reply_kwargs["reply_to_message_id"] = dice_message.message_id
        try:
            result_msg = await bot.send_message(
                chat_id=chat_id,
                text=response_text,
                **reply_kwargs
            )
            await _register_main_msg(user_id, result_msg.message_id)
        except Exception:
            pass

    await check_league_promotions(user_id, bot)
    if not use_funs:
        await send_game_to_channel(
            bet_text=bet_text,
            dice_message=dice_message,
            win_condition=win_condition,
            response_channel=response_channel,
            from_chat_id=from_chat_id,
            copy_fallback=copy_fallback
        )


def build_mines_board():
    return [
        [InlineKeyboardButton(text="\u200b", callback_data=f"mine_cell_{i * 5 + j}",
                              icon_custom_emoji_id="5884332803016891855") for j in range(5)]
        for i in range(5)
    ]


def _render_mines_start(state_data, amount, game_mode="button"):
    _, cur_sfx = _cur_emoji_sfx_ucur(state_data.get("use_shrx"), state_data.get("use_funs"), state_data.get("ucur", "usdt"))
    board = build_mines_board()
    board += [
        [InlineKeyboardButton(text=f"Забрать {_amt_disp(amount, state_data)}{cur_sfx}", callback_data="mine_cashout", style="success",
                              icon_custom_emoji_id="5274008024585871702")],
        [
            InlineKeyboardButton(text=f"Ставка: {_amt_disp(amount, state_data)}{cur_sfx}", callback_data="show_bet",
                                 icon_custom_emoji_id="5258204546391351475"),
            InlineKeyboardButton(text=f"Мины: {state_data['mine_count']}", callback_data="change_mines",
                                 icon_custom_emoji_id="5469654973308476699")
        ],
        [InlineKeyboardButton(text="Назад", callback_data="show_bet", icon_custom_emoji_id="5258236805890710909")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=board)


def _mines_start_text(amount, new_balance, state_data):
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(state_data.get("use_shrx"), state_data.get("use_funs"), state_data.get("ucur", "usdt"))
    mult = multipliers[state_data["mine_count"]]
    mult_text = " ➞ ".join(f"х{m:.2f}" for m in mult[1:6])
    return (
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, state_data)}{cur_sfx}</b>\n\n"
        f"<b>{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{mult_text}</b></blockquote>\n\n"
        f"{EMOJI['money']} Баланс: {_amt_disp(new_balance, state_data)} {cur_emoji}</b>"
    )


def _render_tower_start(state_data, amount, game_mode):
    _, cur_sfx = _cur_emoji_sfx_ucur(state_data.get("use_shrx"), state_data.get("use_funs"), state_data.get("ucur", "usdt"))
    return render_tower_keyboard(
        grid=state_data["tower_grid"],
        current_row=0,
        opened_rows=[],
        clicked_position=None,
        next_row=0,
        amount=amount,
        tower_count=state_data["tower_count"],
        multipliers=towermultipliers[state_data["tower_count"]],
        current_win=amount,
        game_over=False,
        game_mode=game_mode,
        user_id=state_data["owner_id"],
        cur_sfx=cur_sfx,
        ucur=state_data.get("ucur", "usdt")
    )


def _tower_start_text(amount, new_balance, state_data):
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(state_data.get("use_shrx"), state_data.get("use_funs"), state_data.get("ucur", "usdt"))
    mult = towermultipliers[state_data["tower_count"]]
    mult_text = " ➞ ".join(f"х{m:.2f}" for m in mult[:6])
    return (
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, state_data)}{cur_sfx}</b>\n\n"
        f"<b>{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{mult_text}</b></blockquote>\n\n"
        f"{EMOJI['money']} Баланс: {_amt_disp(new_balance, state_data)} {cur_emoji}</b>"
    )

towermultipliers = {
    1: [1.21, 1.51, 1.88, 2.36, 2.94, 3.68, 4.61, 5.75, 7.19, 8.99],
    2: [1.61, 2.68, 4.47, 7.45, 12.4, 20.7, 34.5, 56.5, 95.8, 160],
    3: [2.41, 6.03, 15.1, 37.7, 94.2, 236, 589, 1500, 3700, 9200],
    4: [4.83, 24.1, 121, 603, 3000, 15000, 75000, 377000, 1900000, 9400000],
}
async def session_start_commit(game, *, update, state, state_data, amount, game_mode, **kwargs):
    """Единый финальный шаг старта сессии: рендер поля, отправка игроку, сохранение state.

    Вызывается из handle_start_*/handle_*_regex ПОСЛЕ play_session_core (который списал ставку
    и сгенерировал state_data). Объединяет дублирующийся код 4-х путей (button/text × mines/tower).
    """
    config = SESSION_CONFIG.get(game)
    if config is None:
        raise ValueError(f"Unknown session game: {game}")
    user_id = state_data.get("owner_id") or update.from_user.id
    balances = await get_user_balance(user_id)
    sdata = await state.get_data()
    use_shrx = sdata.get("use_shrx", False)
    use_funs = sdata.get("use_funs", False)
    state_data = dict(state_data)
    state_data["use_shrx"] = use_shrx
    state_data["use_funs"] = use_funs
    if not (use_shrx or use_funs):
        state_data["ucur"] = await user_currency(user_id)
    if use_funs:
        new_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        new_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        new_balance = float(balances.get("balance", 0) or 0)
    keyboard = config["render"](state_data, amount, game_mode)
    text = config["text"](amount, new_balance, state_data)
    if game_mode == "button":
        msg = await update.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    else:
        msg = await update.reply(text, reply_markup=keyboard, parse_mode="HTML")
    import uuid
    game_id = str(uuid.uuid4())
    await record_game_cashout(game_id, user_id)
    state_data.pop("game_active", None)
    state_data.pop("game_id", None)
    state_data.pop("game_type", None)
    await state.update_data(
        **state_data,
        game_id=game_id,
        cashout_processed=False,
        game_active=True,
        game_type=game,
        game_message_id=msg.message_id,
        game_chat_id=msg.chat.id,
    )
    await _register_main_msg(user_id, msg.message_id)
    await state.set_state(config["state_cls"])
    return msg


async def play_session_core(
    game: str,
    *,
    user_id: int,
    chat_id: int,
    first_name: str,
    last_name: str,
    amount: float,
    state: FSMContext,
    **kwargs
):
    """
    Ядро для сессионных игр (Mines, Tower, Collector).
    Логика:
    - Списание ставки на старте
    - Сохранение состояния игры в state
    - Обработка ходов игрока
    - Выплата выигрыша по событиям
    """
    game_config = SESSION_CONFIG

    config = game_config.get(game)
    if not config:
        raise ValueError(f"Unknown session game: {game}")

    # Проверка баланса
    balances = await get_user_balance(user_id)
    balance = balances["balance"]
    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0

    _data = await state.get_data() if state is not None else {}
    use_shrx = _data.get("use_shrx", False)
    use_funs = _data.get("use_funs", False)
    use_funs = _data.get("use_funs", False)

    if use_funs:
        if funs_balance < amount:
            raise ValueError("Недостаточно средств")
        await set_user_balance(user_id, balance, shrx_balance, funs_balance - amount)
    elif use_shrx:
        if shrx_balance < amount:
            raise ValueError("Недостаточно средств")
        await set_user_balance(user_id, balance, shrx_balance - amount, funs_balance)
    else:
        if balance < amount:
            raise ValueError("Недостаточно средств")
        await set_user_balance(user_id, balance - amount, shrx_balance, funs_balance)

    # Генерация начального состояния игры
    if game == "mines":
        mine_count = kwargs.get("mine_count", config["default_mine_count"])
        total_cells = config["total_cells"]
        cells = [0] * total_cells
        mines_positions = random.sample(range(total_cells), mine_count)
        for i in mines_positions:
            cells[i] = -1
        diamonds = [i for i in range(total_cells) if i not in mines_positions]
        for i in diamonds:
            cells[i] = 1
        revealed = set()
        state_data = {
            "game_type": "mines",
            "game_active": True,
            "symbols": cells,
            "revealed": list(revealed),
            "mine_count": mine_count,
            "mine_bet_amount": amount,
            "multipliers_position": 0,
            "current_win": amount,
            "owner_id": user_id,
            "game_mode": kwargs.get("game_mode", "button"),
            "use_shrx": use_shrx,
            "use_funs": use_funs,
        }
    elif game == "tower":
        tower_count = kwargs.get("tower_count", config["default_count"])
        tower_grid = generate_tower_grid(tower_count)
        state_data = {
            "game_type": "tower",
            "game_active": True,
            "tower_grid": tower_grid,
            "tower_count": tower_count,
            "tower_bet_amount": amount,
            "current_row": 0,
            "opened_rows": [],
            "current_win": amount,
            "owner_id": user_id,
            "game_mode": kwargs.get("game_mode", "button"),
            "use_shrx": use_shrx,
            "use_funs": use_funs,
        }
    else:
        raise ValueError(f"Unsupported game: {game}")

    await state.update_data(**state_data)
    return state_data


@dp.callback_query(lambda cq: cq.data.startswith('place_'))
async def process_place_bet(callback_query: CallbackQuery, state: FSMContext, amount=None, choice=None, use_shrx=False):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    data = await state.get_data()


    user = callback_query.from_user
    user_id = user.id
    first_name = user.first_name or ""
    last_name = user.last_name or ""


    amount_str = data.get('dice_bet_amount')
    if amount_str is None:
        try:
            amount = float(callback_query.data.split('_')[1])
        except (IndexError, ValueError):
            await callback_query.answer("Некорректная ставка", show_alert=True)
            return
    else:
        amount = float(amount_str)


    if amount is None or amount <= 0:
        await callback_query.answer("Сумма ставки должна быть больше нуля", show_alert=True)
        return

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    use_funs = data.get("use_funs", False)

    if use_funs:
        currency = EMOJI["funs"]
    elif use_shrx:
        currency = EMOJI["SHARX"]
    else:
        currency = EMOJI["usdt"]


    if choice is None:
        choice = data.get('choice')
    if not choice:
        await callback_query.answer("Выберите исход игры!", show_alert=True)
        return

    ok, remaining = check_cooldown(user_id)

    if not ok:
        await callback_query.answer(
            f"⏳ Подождите {remaining} сек",
            show_alert=True
        )
        return

    await save_user(callback_query.from_user)


    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    funs_balance = balances.get('funs_balance', 0) or 0

    if use_funs:
        available_balance = funs_balance
    elif use_shrx:
        available_balance = shrx_balance
    else:
        available_balance = balance

    if amount > available_balance + 0.0001:
        await callback_query.answer("Недостаточно средств для этой ставки!", show_alert=True)
        return


    if abs(balance) < 0.01:
        balance = 0.00
    if abs(shrx_balance) < 0.01:
        shrx_balance = 0.00


    await play_core(
        "dice",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=[choice] if choice else [],
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=True,
        copy_fallback=False,
        edit_source_message=callback_query.message
    )

@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("куб", "кубик", "dice"))
async def handle_dice_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    args = message.text.lower().split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    if len(args) not in [3, 4]:
        await message.reply(
            "Неправильный формат. Используйте:\n"
            "• куб <сумма> <чет/нечет/больше/меньше>\n"
            "• куб <сумма> <число от 1 до 6>\n"
            "Примеры:\n"
            "куб 0.15 чет\n"
            "куб 0.15 3\n"
            "шкуб 0.15 чет (SHARX)\n"
            "фкуб 0.15 чет (FUNS)"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("Сумма должна быть числом. Пример: куб 0.15 чет")
        return

    user_id = message.from_user.id

    if not await check_text_cooldown(message, user_id, seconds=4):
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return

    if len(args) == 3:
        valid_outcomes = {
            "чет": "chet",
            "нечет": "nechet",
            "больше": "bolshe",
            "меньше": "menshe"
        }
        outcome_text = args[2]
        if outcome_text not in valid_outcomes:
            try:
                number_choice = int(outcome_text)
                if 1 <= number_choice <= 6:
                    choice = f"number_{number_choice}"
                else:
                    await message.reply("Число должно быть от 1 до 6")
                    return
            except ValueError:
                await message.reply("Исход должен быть одним из: чет, нечет, больше, меньше или число от 1 до 6")
                return
        else:
            choice = valid_outcomes[outcome_text]
    else:
        if args[2] == "число":
            try:
                number_choice = int(args[3])
                if 1 <= number_choice <= 6:
                    choice = f"number_{number_choice}"
                else:
                    await message.reply("Число должно быть от 1 до 6")
                    return
            except ValueError:
                await message.reply("Число должно быть от 1 до 6. Пример: куб 0.15 число 3")
                return
        else:
            await message.reply("Неправильный формат. Для ставки на число используйте: куб <сумма> число <число>")
            return

    chat_id = message.chat.id
    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player

    choice_map = {
        "chet": "even",
        "nechet": "odd",
        "bolshe": "more",
        "menshe": "less"
    }
    core_choice = choice_map.get(choice, choice)

    await play_core(
        "dice",
        user_id=user_id,
        chat_id=chat_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=[core_choice],
        use_shrx=use_shrx,
        use_funs=use_funs,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=chat_id,
        with_reward=False,
        copy_fallback=True
    )

@dp.callback_query(lambda cq: cq.data.startswith('football_'))
async def process_football_bet(callback_query: CallbackQuery, state: FSMContext, amount: float | None = None):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if amount is None:
        parts = callback_query.data.split('_')
        if len(parts) < 2:
            await callback_query.answer("Некорректная ставка", show_alert=True)
            return
        try:
            amount = float(parts[1])
        except ValueError:
            await callback_query.answer("Некорректная сумма ставки", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    user_id = callback_query.from_user.id

    data = await state.get_data()
    choices = data.get('choices', [])

    if not choices:
        await callback_query.answer("Выберите исход игры!", show_alert=True)
        return

    ok, remaining = check_cooldown(user_id)

    if not ok:
        await callback_query.answer(
            f"⏳ Подождите {remaining} сек",
            show_alert=True
        )
        return

    await save_user(callback_query.from_user)
    first_name, last_name = await get_user_names(user_id)
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    funs_balance = balances.get('funs_balance', 0) or 0
    if use_funs:
        available_balance = funs_balance
    elif use_shrx:
        available_balance = shrx_balance
    else:
        available_balance = balance

    if amount > available_balance + 0.0001:
        await callback_query.answer("Недостаточно средств для этой ставки!", show_alert=True)
        return

    await play_core(
        "football",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=True,
        copy_fallback=False,
        edit_source_message=callback_query.message
    )



@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("фут", "футбол"))
async def handle_football_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    args = message.text.lower().split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    if len(args) < 3:
        await message.reply(
            "Неправильный формат. Используйте: фут/футбол <сумма> <исходы>\nПример: фут 0.15 гол центр мимо\n"
            "шфут — SHARX, ффут — FUNS"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("Сумма должна быть числом. Пример: фут 0.15 гол центр")
        return

    user_id = message.from_user.id

    if not await check_text_cooldown(message, user_id, seconds=4):
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return

    valid_outcomes = {"мимо": "mimo_vorot", "штанга": "shtanga", "гол центр": "gol_center", "гол штанга": "gol_shtanga", "гол угол": "gol_ugol"}
    outcome_texts = args[2:]
    choices = [valid_outcomes[t] for t in outcome_texts if t in valid_outcomes]
    if not choices:
        await message.reply("Исход должен быть одним из: мимо, штанга, гол центр, гол штанга, гол угол")
        return

    chat_id = message.chat.id
    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player

    await play_core(
        "football",
        user_id=user_id,
        chat_id=chat_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        use_funs=use_funs,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=chat_id,
        with_reward=False,
        copy_fallback=True
    )




@dp.callback_query(lambda cq: cq.data.startswith('basketball_'))
async def process_basketball_bet(callback_query: CallbackQuery, state: FSMContext, amount: float | None = None):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    if amount is None:
        parts = callback_query.data.split('_')
        if len(parts) < 2:
            await callback_query.answer("Некорректная ставка", show_alert=True)
            return
        try:
            amount = float(parts[1])
        except ValueError:
            await callback_query.answer("Некорректная сумма ставки", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    user_id = callback_query.from_user.id

    data = await state.get_data()
    choices = data.get('choices', [])

    if not choices:
        await callback_query.answer("Выберите исход игры!", show_alert=True)
        return

    ok, remaining = check_cooldown(user_id)

    if not ok:
        await callback_query.answer(
            f"⏳ Подождите {remaining} сек",
            show_alert=True
        )
        return

    await save_user(callback_query.from_user)
    first_name, last_name = await get_user_names(user_id)
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    funs_balance = balances.get('funs_balance', 0) or 0
    if use_funs:
        available_balance = funs_balance
    elif use_shrx:
        available_balance = shrx_balance
    else:
        available_balance = balance

    if amount > available_balance + 0.0001:
        await callback_query.answer("Недостаточно средств для этой ставки!", show_alert=True)
        return

    await play_core(
        "basketball",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=True,
        copy_fallback=False,
        edit_source_message=callback_query.message
    )



@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("баскет", "баскетбол"))
async def handle_basketball_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    args = message.text.lower().split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    if len(args) < 3:
        await message.reply(
            "Неправильный формат. Используйте: баскет/баскетбол <сумма> <исходы>\n"
            "Пример: баскет 0.15 отскок близко\n"
            "шбаскет — SHARX, фбаскет — FUNS"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("Сумма должна быть числом. Пример: баскет 0.15 гол")
        return

    user_id = message.from_user.id

    if not await check_text_cooldown(message, user_id, seconds=4):
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return

    valid_outcomes = {"отскок": "otskok", "застрял": "zastryanet", "близко": "blizko", "край": "kray", "прямо": "pryamo"}
    outcome_texts = args[2:]

    choices = [valid_outcomes[t] for t in outcome_texts if t in valid_outcomes]
    if not choices:
        await message.reply("Исход должен быть одним из: отскок, застрял, близко, край, прямо")
        return

    chat_id = message.chat.id
    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player

    await play_core(
        "basketball",
        user_id=user_id,
        chat_id=chat_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        use_funs=use_funs,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=chat_id,
        with_reward=False,
        copy_fallback=True
    )




@dp.callback_query(lambda cq: cq.data.startswith('bowling_'))
async def handle_bowling_callback(
        callback: types.CallbackQuery,
        state: FSMContext,
        amount: float = None
):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback.from_user.id

    if amount is None:
        try:
            amount_text = callback.data.replace("bowling_", "")
            amount = float(amount_text.replace(",", "."))
        except Exception:
            await callback.answer("Ошибка ставки", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    current_time = time.time()
    last_time = user_cooldowns.get(user_id, 0)

    if current_time - last_time < 4:
        await callback.answer("⏳ Подождите результат прошлой игры", show_alert=True)
        return

    user_cooldowns[user_id] = current_time

    data = await state.get_data()
    choices = data.get("choices", [])
    if not isinstance(choices, list):
        choices = []
    choices = list(dict.fromkeys(choices))

    if not choices:
        await callback.answer("Выберите исход игры!", show_alert=True)
        return

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    await save_user(callback.from_user)
    first_name, last_name = await get_user_names(user_id)
    balances = await get_user_balance(user_id)

    if use_funs:
        balance_value = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        balance_value = balances["shrx_balance"]
    else:
        balance_value = balances["balance"]

    if amount > balance_value + 0.0001:
        await callback.answer("Недостаточно средств для этой ставки!", show_alert=True)
        return

    await state.update_data(bowling_bet_amount=amount)
    await callback.answer()

    await play_core(
        "bowling",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=True,
        copy_fallback=False,
        edit_source_message=callback.message
    )


@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("боулинг", "боул"))
async def handle_bowling_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return

    user_id = message.from_user.id

    current_time = time.time()
    last_time = user_cooldowns.get(user_id, 0)

    if current_time - last_time < 4:
        await message.reply("⏳ Подождите результат прошлой игры")
        return

    user_cooldowns[user_id] = current_time

    TEXT_TO_KEY = {
        "страйк": "strike",
        "промах": "promah",
        "1": "sbito1",
        "3": "sbito3",
        "4": "sbito4",
        "5": "sbito5",
    }

    args = message.text.lower().split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    if len(args) < 3:
        await message.reply(
            "Формат: боулинг <сумма> <исходы>\n"
            "Пример: боулинг 0.25 1 3 промах\n"
            "шбоул — SHARX, фбоул — FUNS"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("Сумма должна быть числом")
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs, word="сумму")
    if amount is None:
        return
        return

    raw_choices = args[2:]

    choices = []
    for r in raw_choices:
        if r in TEXT_TO_KEY:
            choices.append(TEXT_TO_KEY[r])
        elif r in ["страйк", "strike", "str"]:
            choices.append("strike")
        elif r in ["промах", "miss", "мимо"]:
            choices.append("promah")

    choices = list(dict.fromkeys(choices))

    if not choices:
        await message.reply("Введите корректные исходы")
        return

    chat_id = message.chat.id
    player = await load_text_player(message, user_id, amount, error_text="Недостаточно средств")
    if player is None:
        return
    first_name, last_name = player

    await play_core(
        "bowling",
        user_id=user_id,
        chat_id=chat_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        use_funs=use_funs,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=chat_id,
        with_reward=False,
        copy_fallback=True
    )


@dp.callback_query(lambda cq: cq.data.startswith('darts_'))
async def process_darts_bet(callback_query: CallbackQuery, state: FSMContext, amount: float | None = None):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    if amount is None:
        parts = callback_query.data.split('_')
        if len(parts) < 2:
            await callback_query.answer("Некорректная ставка", show_alert=True)
            return
        try:
            amount = float(parts[1])
        except ValueError:
            await callback_query.answer("Некорректная сумма ставки", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    data = await state.get_data()
    choices = list(set(data.get('choices', [])))

    if not choices:
        await callback_query.answer("Выберите исходы игры!", show_alert=True)
        return

    user_id = callback_query.from_user.id

    ok, remaining = check_cooldown(user_id)
    if not ok:
        await callback_query.answer(f"⏳ Подождите {remaining} сек", show_alert=True)
        return

    await save_user(callback_query.from_user)
    first_name, last_name = await get_user_names(user_id)
    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']
    funs_balance = balances.get('funs_balance', 0) or 0
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)

    if use_funs:
        available_balance = funs_balance
    elif use_shrx:
        available_balance = shrx_balance
    else:
        available_balance = balance

    if amount > available_balance + 0.0001:
        await callback_query.answer("Недостаточно средств для этой ставки!", show_alert=True)
        return

    await play_core(
        "darts",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=True,
        copy_fallback=False,
        edit_source_message=callback_query.message
    )


@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("дартс", "darts"))
async def handle_darts_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return

    args = message.text.lower().split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    if len(args) < 3:
        await message.reply(
            "Неправильный формат. Используйте: дартс/darts <сумма> <исход1> [<исход2>] ...\n"
            "Примеры: дартс 0.15 белое промах, darts 0.25 с1 с2 с3 промах\n"
            "шдартс — SHARX, фдартс — FUNS"
        )
        return

    try:
        amount_str = args[1].replace(",", ".")
        amount = float(amount_str)
    except ValueError:
        await message.reply("Сумма должна быть числом.")
        return

    user_id = message.from_user.id

    if not await check_text_cooldown(message, user_id, seconds=4):
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return

    user_choices_raw = args[2:]
    valid_outcomes_map = {
        "центр": "centr", "центер": "centr", "center": "centr", "centre": "centr",
        "промах": "promax", "мимо": "promax", "miss": "promax",
        "с1": "beloe1", "сектор1": "beloe1",
        "с2": "krasnoe1", "сектор2": "krasnoe1",
        "с3": "beloe2", "сектор3": "beloe2",
        "с4": "krasnoe2", "сектор4": "krasnoe2",
    }

    choices = list(set())
    for choice_raw in user_choices_raw:
        normalized_choice = choice_raw.strip().lower()
        canonical_choice = valid_outcomes_map.get(normalized_choice)
        if canonical_choice:
            choices.append(canonical_choice)

    choices = list(set(choices))

    if not choices:
        await message.reply("Не удалось распознать ни одного исхода. Проверьте правильность написания.")
        return

    chat_id = message.chat.id
    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player

    await play_core(
        "darts",
        user_id=user_id,
        chat_id=chat_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=choices,
        use_shrx=use_shrx,
        use_funs=use_funs,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=chat_id,
        with_reward=False,
        copy_fallback=True
    )


SPIN_STICKERS = {
    "1pulya": [
        {"id": "CAACAgIAAxkBAAEQclFphtAp82E9u_ABEw_Os6Y0-ouyqgACDo8AArRlOEhbikZryWPFGzoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQclNphtBIrt91ARr34OE_0bf2u2REygAC554AAtVhOEjZg44hSEiADjoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQclVphtBTdNiuWoJTKM-rX5RSvqwWTAACyooAAmXSOUhlbK8IXqDBYDoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcldphtBdwC7_c1LDaIrZgFQdQbDRbAACkJkAAvW4MEg-x7ewV_dmhjoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcllphtBm3sCbv2ufYxu2M3ErUFN3MwACB5AAAvVPOEhC8NCttybY7ToE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcltphtBwqpkb7tTWrY9DVNlleTSPwwACGJ4AAj3aMUit3ywFsxGWvjoE", "win": False},
    ],

    "2pulya": [
        {"id": "CAACAgIAAxkBAAEQcl1phtB6-RZNOBYGFQLmCs7x-aQMdwAC4pQAAnFEOUhwbXbeTw1cUzoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcl9phtCIHnSPWv5AmYO12EWpobu5fAACX40AArHnOUgWw8S2KZhpezoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcmFphtCVKYucYgV1zoUyol2hAwfFCwACTpEAAgs6OEjh7P9PaD12nzoE", "win": True},
    ],

    "3pulya": [
        {"id": "CAACAgIAAxkBAAEQcmVphtC02rIakw8i1qnshnjNMONFGwACcoYAAhEwOEgTqFrWHjxLgzoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcmdphtDG_EmElvYg-GaZJA7whW6T0QACTZcAAmDwOUib4HAKdbNKTToE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcmtphtDY2ZWYHb2kRxfjD9D3XdXjCAAChocAAlFAOEgLRrpz1nuNxDoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcmlphtDSq9iuKqDpOyMjTWai-seo-gACWIwAAmPKOEgOZucXRPxrLDoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcm9phtDphweob2TZsCG8yLbRwLZNJAACX5QAAt_kMUi0iT4smZB6SDoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcmNphtCkyFNdXeGO73TjO9VOa2mTcAACkYoAArfEOEiTyMNatNJ5xToE", "win": True},
    ],

    "4pulya": [
        {"id": "CAACAgIAAxkBAAEQcnNphtEAAZfKqUuqcwAB5VoH24Vph-DjAAKCigACGWY5SDKI4TYx48f-OgQ", "win": False},
        {"id": "CAACAgIAAxkBAAEQcnVphtEKpVpja6yftJsrB1NqMH2jywACMIYAAqaoOUhQfh0-Bkva9joE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcndphtEXzU5Uh6ZA08SpxKYiyPt1ZgACuKgAAspNOUhiUT-3IYzi2zoE", "win": True},
    ],

    "5pulya": [
        {"id": "CAACAgIAAxkBAAEQcnlphtEmoeGfBiPIKMqIvXHrq7HHOAACl5EAAmWnOUhWJ2CIWkrhpjoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcntphtExsxZi1mawiWOVJyiIriRW6AACg5MAAviIOUijjnAY4ZnMfzoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcn1phtE8461L6dE5FMuiERAIYIV3YgACmZAAAqmHOUjiyAkrws2T5ToE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcn1phtE8461L6dE5FMuiERAIYIV3YgACmZAAAqmHOUjiyAkrws2T5ToE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcoFphtFPiKSiCB0DolAz1hIaZRIxzAACdIoAAgS7OEjCfvjYgqfwLDoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcoNphtFZWSFkgJbXk7tXLzotHfndNgACwZIAAtkLOUjKCkjeG1AAAUY6BA", "win": True},
    ],
}


@dp.callback_query(F.data.regexp(r"^russianroulete_\d+(\.\d+)?$"))
async def process_russianroulete_bet(callback_query: CallbackQuery, state: FSMContext, amount: float | None = None):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id

    if amount is None:
        data = await state.get_data()
        amount = data.get('dice_bet_amount')
    if amount is None:
        parts = callback_query.data.split('_')
        if len(parts) < 2:
            await callback_query.answer("Некорректная ставка", show_alert=True)
            return
        try:
            amount = float(parts[1])
        except ValueError:
            await callback_query.answer("Некорректная сумма ставки", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    ok, remaining = check_cooldown(user_id)
    if not ok:
        await callback_query.answer(f"⏳ Подождите {remaining} сек", show_alert=True)
        return

    await state.update_data(dice_bet_amount=amount)

    data = await state.get_data()
    choice = data.get('choice')
    if not choice:
        await callback_query.answer("Выберите пулю!", show_alert=True)
        return
    use_shrx = data.get('use_shrx', False)
    use_funs = data.get('use_funs', False)

    await save_user(callback_query.from_user)
    first_name, last_name = await get_user_names(user_id)
    balances = await get_user_balance(user_id)
    if use_funs:
        available_balance = balances.get('funs_balance', 0) or 0
    elif use_shrx:
        available_balance = balances['shrx_balance']
    else:
        available_balance = balances['balance']

    if amount > available_balance + 0.0001:
        await callback_query.answer("Недостаточно средств!", show_alert=True)
        return

    await play_core(
        "russianroulette",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=[choice] if not isinstance(choice, list) else choice,
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=True,
        copy_fallback=False,
        edit_source_message=callback_query.message
    )


@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("рев", "рус", "rus", "револьвер"))
async def handle_russianroulette_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    text = message.text.strip().lower()
    args = text.split()

    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    valid_commands = {"рус", "rus", "револьвер", "рев"}
    if game_word not in valid_commands:
        return

    if len(args) != 3:
        await message.reply(
            "Неправильный формат. Используйте: рус/rus/револьвер/рев <сумма> <пуля>\n"
            "Примеры: рус 0.15 1, шрус 0.15 2 (SHARX), фрус 0.15 4 (FUNS)"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("Сумма должна быть числом. Пример: рус 0.15 1")
        return

    user_id = message.from_user.id

    if not await check_text_cooldown(message, user_id, seconds=4):
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return

    try:
        choice_num = int(args[2])
        if choice_num < 1 or choice_num > 5:
            raise ValueError
    except ValueError:
        await message.reply("Пуля должна быть числом от 1 до 5. Пример: рус 0.15 3")
        return

    bullet_choices = {1: "1pulya", 2: "2pulya", 3: "3pulya", 4: "4pulya", 5: "5pulya"}
    choice = bullet_choices[choice_num]

    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player

    await play_core(
        "russianroulette",
        user_id=user_id,
        chat_id=message.chat.id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=[choice],
        use_shrx=use_shrx,
        use_funs=use_funs,
        state=None,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=message.chat.id,
        with_reward=False,
        copy_fallback=True
    )


FISH_STICKERS = {
    "banka": [
        {"id": "CAACAgIAAxkBAAEQcoVphtF1tF-w1O7tSCyRtbfQxdLAbQACco4AArprOUiDI_zjFeuDgToE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcodphtGCq73qHZEjA_GXYpwhn9IZtgACbZgAAsEEOEj-2OTitVyTDDoE", "win": True},
        {"id": "CAACAgIAAxkBAAEQcolphtGKG2G-qfGD6KcbxXczv4-vJwAC3okAAjeuOEjtIOUtijEAAbY6BA", "win": True},
    ],

    "sapog": [
        {"id": "CAACAgIAAxkBAAEQcotphtGTnBq6ahXev4C9Fk8ufkQ4ZQACyIwAAuz1OEhhkP8swhXUNDoE", "win": False},
    ],

    "tropicfish": [
        {"id": "CAACAgIAAxkBAAEQco9phtHF5S22rKMQIoPNAjDO2I_S6QACho0AAtAoOEhK6Ed-iwPi0ToE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcpFphtHXGys1_gb-cSYBo7By-X9aFgACP4cAAmgiOEhhE8KnnxuHfjoE", "win": False},
    ],

    "bluefish": [
        {"id": "CAACAgIAAxkBAAEQcpNphtHkc7k0cdpFCNt5-5SqX3KeqwACL48AAuztOEjUoggvzYW7xjoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcpVphtHvwmQXkXgGJGeI0xUD0n9b4wAC54UAAvKwOUhjsaQ3fBz4ozoE", "win": False},
    ],

    "circlefish": [
        {"id": "CAACAgIAAxkBAAEQcpdphtH5nSYbF94qwBMm1Z1Yvu44WAACSI8AAkqHOUjQub8C4qy-JjoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcplphtIFZOR_fJNo-Aq-5yZG9rvo6AACPpIAAhk5OEg8LXRDYs8FjDoE", "win": False},
    ],

    "pikefish": [
        {"id": "CAACAgIAAxkBAAEQcptphtIT7XizdNQ29bbWsU10Y2-49wACZpcAAph0OUia4fQFNq1i8zoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcp1phtIfx4IRr5TGKT6bZX1VBphtMwACSYsAAjSCOUgLGAoHORw0wToE", "win": False},
    ],

    "goldfish": [
        {"id": "CAACAgIAAxkBAAEQcp9phtInvvFsWstBg0jpEG4iYX5qAgAC35EAAtOtOUikLU837_gZdjoE", "win": False},
        {"id": "CAACAgIAAxkBAAEQcqFphtIvXDqCQUZx42tqx5xH0Gyh4gACN4EAAsFSOEjek3N4L5phnzoE", "win": False},
],
}


@dp.callback_query(F.data.startswith("fish_"))
async def fish_game(callback_query: CallbackQuery, state: FSMContext, amount=None):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id

    if amount is None:
        parts = callback_query.data.split("_")
        if len(parts) < 2:
            await callback_query.answer("Некорректная ставка", show_alert=True)
            return
        try:
            amount = float(parts[1])
        except ValueError:
            await callback_query.answer("Некорректная сумма ставки", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    ok, remaining = check_cooldown(user_id)
    if not ok:
        await callback_query.answer(f"⏳ Подождите {remaining} сек", show_alert=True)
        return

    await state.update_data(previous_amount=str(amount))

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    use_funs = data.get("use_funs", False)

    await save_user(callback_query.from_user)
    first_name, last_name = await get_user_names(user_id)
    balances = await get_user_balance(user_id)
    if use_funs:
        available_balance = balances.get("funs_balance", 0) or 0
    elif use_shrx:
        available_balance = balances["shrx_balance"]
    else:
        available_balance = balances["balance"]

    if amount > available_balance + 0.0001:
        await callback_query.answer("Недостаточно средств!", show_alert=True)
        return

    await play_core(
        "fishing",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=[""],
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=False,
        copy_fallback=False,
        edit_source_message=callback_query.message,
    )


@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("фиш", "fish", "рыба", "fishing", "рыбалка"))
async def handle_fish_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    args = message.text.lower().split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    if len(args) != 2:
        await message.reply(
            "Неправильный формат. Используйте: фиш/рыба/fish/fishing/рыбалка <сумма>\n"
            "Пример: фиш 0.15\n"
            "шфиш — SHARX, ффиш — FUNS"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("Сумма должна быть числом. Пример: фиш 0.15")
        return

    user_id = message.from_user.id

    if not await check_text_cooldown(message, user_id, seconds=3):
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return

    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player

    await play_core(
        "fishing",
        user_id=user_id,
        chat_id=message.chat.id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=[""],
        use_shrx=use_shrx,
        use_funs=use_funs,
        state=None,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=message.chat.id,
        with_reward=False,
        copy_fallback=True,
    )


@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("твист", "twist"))
async def handle_twist_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    args = message.text.replace(",", ".").split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])
    if len(args) != 2:
        await message.reply("❌ Формат: твист <сумма>\nПример: твист 0.15\nштвист — SHARX, фтвист — FUNS")
        return
    try:
        amount = float(args[1])
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.reply("❌ Некорректная сумма ставки")
        return
    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return
    user_id = message.from_user.id
    if not await check_text_cooldown(message, user_id, seconds=3):
        return
    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player
    await state.update_data(dice_bet_amount=amount, bonus_active=False,
                            twist_owner_id=user_id, twist_from_text=True,
                            use_shrx=use_shrx, use_funs=use_funs)
    await handle_bet_twist1(message, state)


@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("кол", "col"))
async def handle_collector_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    args = message.text.replace(",", ".").split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])
    if len(args) != 2:
        await message.reply("❌ Формат: кол <сумма>\nПример: кол 0.15\nшкол — SHARX, фкол — FUNS")
        return
    try:
        amount = float(args[1])
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.reply("❌ Некорректная сумма ставки")
        return
    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return
    user_id = message.from_user.id
    if not await check_text_cooldown(message, user_id, seconds=3):
        return
    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player
    collector = {"amount": amount, "shells": 0, "stars": 0, "anchors": 0, "active": True}
    await state.update_data(dice_bet_amount=amount, from_text=True,
                            message_user_id=user_id, collector=collector,
                            use_shrx=use_shrx, use_funs=use_funs)
    await handle_bet_collector1(message, state)


@dp.callback_query(F.data == "back2")
async def handle_back_button(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    user_id = callback_query.from_user.id
    balances = await get_user_balance(user_id)
    ucur = await user_currency(user_id)
    _d = {"ucur": ucur, "use_shrx": use_shrx, "use_funs": use_funs}
    _, _cur_s = _cur_emoji_sfx_ucur(use_shrx, use_funs, ucur)
    if use_funs:
        cur_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        cur_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        cur_balance = float(balances.get("balance", 0) or 0)

    bonus_text = "✅ Бонус баланс" if use_shrx else "☑️ Бонус баланс"

    choice = data.get("choice", "")
    outcome_description = {
        "more": f"{EMOJI['cube']} Ожидаемый исход: Больше (4-6)",
        "less": f"{EMOJI['cube']} Ожидаемый исход: Меньше (1-3)",
        "even": f"{EMOJI['cube']} Ожидаемый исход: Четное (2,4,6)",
        "odd": f"{EMOJI['cube']} Ожидаемый исход: Нечетное (1,3,5)"
    }.get(choice, "")

    message_text = (
        f"<b>{EMOJI['rocket2']} Выберите сумму для игры\n\n<blockquote><b>{outcome_description}</b></blockquote>\n\n{EMOJI['money']} Баланс: {_amt_disp(cur_balance, _d)}{_cur_s}</b>"
    )

    third_row = [InlineKeyboardButton(text="Своя сумма", callback_data="custom_amount")]
    first_row = [
        InlineKeyboardButton(text=f"{_amt_disp(0.1, _d)}{_cur_s}", callback_data="amount_0.1"),
        InlineKeyboardButton(text=f"{_amt_disp(0.25, _d)}{_cur_s}", callback_data="amount_0.25"),
        InlineKeyboardButton(text=f"{_amt_disp(0.5, _d)}{_cur_s}", callback_data="amount_0.5"),
    ]
    second_row = [
        InlineKeyboardButton(text=f"{_amt_disp(1, _d)}{_cur_s}", callback_data="amount_1"),
        InlineKeyboardButton(text=f"{_amt_disp(2.5, _d)}{_cur_s}", callback_data="amount_2.5"),
        InlineKeyboardButton(text=f"{_amt_disp(5, _d)}{_cur_s}", callback_data="amount_5"),
    ]
    fourth_row = [
        InlineKeyboardButton(text=bonus_text, callback_data="bonuse"),
        InlineKeyboardButton(text="Назад", callback_data="back3", icon_custom_emoji_id="5258236805890710909")
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        third_row,
        first_row,
        second_row,
        fourth_row
    ])

    await callback_query.message.edit_text(
        text=message_text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )
    reset_button_states(user_id)


SLOTS_AMOUNT_BUTTONS = [
    {"text": "0.1$", "callback_data": "slot_amount_0.1"},
    {"text": "0.25$", "callback_data": "slot_amount_0.25"},
    {"text": "0.5$", "callback_data": "slot_amount_0.5"},
    {"text": "1$", "callback_data": "slot_amount_1"},
    {"text": "2.5$", "callback_data": "slot_amount_2.5"},
    {"text": "5$", "callback_data": "slot_amount_5"}
]



@dp.callback_query(lambda call: call.data == "slots")
async def begin_game_slots(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    await state.update_data(current_mode="slots", slot_selected=[], slot_bet_amount=0.0)

    user_id = callback_query.from_user.id

    text, markup = await build_bet_menu("slots", user_id, state)

    try:
        await callback_query.message.edit_text(
            text,
            reply_markup=markup,
            parse_mode="HTML"
        )
    except Exception:
        await callback_query.message.delete()

        msg = await callback_query.message.bot.send_message(
            chat_id=callback_query.message.chat.id,
            text=text,
            reply_markup=markup,
            parse_mode="HTML"
        )
        await _register_main_msg(user_id, msg.message_id)

    await callback_query.answer()


async def _slot_combo_screen(user_id: int, state: FSMContext, amount: float):
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    selected = data.get("slot_selected", []) or []

    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']

    current_display_balance = shrx_balance if use_shrx else balance

    ucur = await user_currency(user_id)
    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else "")
    balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"

    def _fmt_slots(v: float):
        if use_shrx or use_funs:
            return fmt_amount(v, use_shrx)
        return fmt_cash(v, ucur)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="3 семёрки", callback_data="slot_pick_1",
                                 icon_custom_emoji_id="5474461415374867476",
                                 style="primary" if "1" in selected else None),
            InlineKeyboardButton(text="3 винограда", callback_data="slot_pick_2",
                                 icon_custom_emoji_id="5915967083987864750",
                                 style="primary" if "2" in selected else None),
        ],
        [
            InlineKeyboardButton(text="3 лимона", callback_data="slot_pick_3",
                                 icon_custom_emoji_id="5915560994830028266",
                                 style="primary" if "3" in selected else None),
            InlineKeyboardButton(text="3 бара", callback_data="slot_pick_4",
                                 icon_custom_emoji_id="5915589848420322417",
                                 style="primary" if "4" in selected else None),
        ],
        [
            InlineKeyboardButton(
                text="🫐 Играть 🫐",
                callback_data="spin"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="slots",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {_fmt_slots(amount)} {currency}\n\n"
        f"<b>Выберите выигрышные комбинации</b>\n\n"
        f"{EMOJI['wallet']} Баланс: {_fmt_slots(current_display_balance)} {currency}</b>"
    )
    return keyboard, message_text


@dp.callback_query(lambda c: c.data.startswith("slot_amount_"))
async def slot_amount_selected(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback_query.from_user.id
    amount = float(callback_query.data.split("_")[-1])

    keyboard, message_text = await _slot_combo_screen(user_id, state, amount)

    msg = await callback_query.message.edit_text(
        text=message_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )

    await state.update_data(slot_bet_amount=amount, previous_message_id=msg.message_id)
    await callback_query.answer()


@dp.callback_query(lambda c: c.data.startswith("slot_pick_"))
async def slot_pick(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback_query.from_user.id
    data = await state.get_data()

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances['shrx_balance']

    current_display_balance = shrx_balance if use_shrx else balance
    currency = EMOJI["funs"] if use_funs else (EMOJI["SHARX"] if use_shrx else (EMOJI["stars"] if data.get("ucur", "usdt") == "stars" else EMOJI["usdt"]))

    slot_bet = data.get("slot_bet_amount", 0)

    selected = data.get("slot_selected", [])
    if not isinstance(selected, list):
        selected = []

    pick = callback_query.data.split("_")[-1]


    if pick in selected:
        selected.remove(pick)
    else:
        if len(selected) >= 4:
            await callback_query.answer("Можно выбрать максимум 4 комбинации", show_alert=True)
            return
        selected.append(pick)

    await state.update_data(slot_selected=selected)

    multipliers = {
        "1": (EMOJI['sem'] * 3, 60),
        "2": (EMOJI['vinograd'] * 3, 30),
        "3": (EMOJI['lemon'] * 3, 20),
        "4": (EMOJI['bar'] * 3, 15),
    }


    if len(selected) >= 4:
        total_k = 15
    elif len(selected) == 3:
        total_k = 20
    elif len(selected) == 2:
        total_k = 30
    elif len(selected) == 1:
        total_k = 60
    else:
        total_k = 0

    profit = slot_bet * total_k

    def fmt_btn(k, text):
        return text


    if total_k > 0:
        play_text = f"🫐 Играть ({total_k}x) 🫐"
    else:
        play_text = "🫐 Играть 🫐"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="3 семёрки",
                callback_data="slot_pick_1",
                icon_custom_emoji_id="5474461415374867476",
                style="primary" if "1" in selected else None
            ),
            InlineKeyboardButton(
                text="3 винограда",
                callback_data="slot_pick_2",
                icon_custom_emoji_id="5915967083987864750",
                style="primary" if "2" in selected else None
            ),
        ],
        [
            InlineKeyboardButton(
                text="3 лимона",
                callback_data="slot_pick_3",
                icon_custom_emoji_id="5915560994830028266",
                style="primary" if "3" in selected else None
            ),
            InlineKeyboardButton(
                text="3 бара",
                callback_data="slot_pick_4",
                icon_custom_emoji_id="5915589848420322417",
                style="primary" if "4" in selected else None
            ),
        ],
        [
            InlineKeyboardButton(
                text=play_text,
                callback_data="spin"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="slots",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    if selected:
        combo_text = "<b>Выигрышные комбинации:</b>\n\n<blockquote>"
        for k in selected:
            if k in multipliers:
                emoji_line, _ = multipliers[k]
                combo_text += f"{emoji_line} — {total_k}x {EMOJI['right']} {_amt3(slot_bet * total_k, use_shrx, use_funs, data.get('ucur', 'usdt'))} {currency}\n"
        combo_text += "</blockquote>\n"
    else:
        combo_text = "Выберите выигрышные комбинации\n\n"

    balance_label = f"{EMOJI['SHARX']} SHARX" if use_shrx else f"{EMOJI['money']} Баланс"

    message_text = (
        f"<b>{EMOJI['earn']} Ставка: {_amt3(slot_bet, use_shrx, use_funs, data.get('ucur', 'usdt'))} {currency}\n\n"
        f"{combo_text}"
        f"{EMOJI['wallet']} Баланс: {_amt3(current_display_balance, use_shrx, use_funs, data.get('ucur', 'usdt'))} {currency}</b>"
    )

    await callback_query.message.edit_text(
        text=message_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )

    await callback_query.answer()


@dp.callback_query(lambda c: c.data == "spin")
async def slot_spin(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    data = await state.get_data()
    selected = data.get("slot_selected", [])
    if not isinstance(selected, list):
        selected = []
    if not selected:
        await callback_query.answer("нужно выбрать хотя бы один вариант", show_alert=True)
        return

    user_id = callback_query.from_user.id
    amount = data.get("slot_bet_amount", 0)
    if not amount or float(amount) <= 0:
        await callback_query.answer("Некорректная сумма ставки", show_alert=True)
        return
    amount = float(amount)

    ok, remaining = check_cooldown(user_id)
    if not ok:
        await callback_query.answer(f"⏳ Подождите {remaining} сек", show_alert=True)
        return

    await state.update_data(previous_amount=str(amount))

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    await save_user(callback_query.from_user)
    first_name, last_name = await get_user_names(user_id)
    balances = await get_user_balance(user_id)
    if use_funs:
        available_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        available_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        available_balance = float(balances.get("balance", 0) or 0)

    if amount > available_balance + 0.0001:
        await callback_query.answer("Недостаточно средств!", show_alert=True)
        return

    await state.set_state(None)

    await play_core(
        "slots",
        user_id=user_id,
        chat_id=user_id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=selected,
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=False,
        copy_fallback=False,
        edit_source_message=callback_query.message,
    )


class SlotCustomAmountState(StatesGroup):
    ENTERING_AMOUNT = State()


@dp.message(SlotCustomAmountState.ENTERING_AMOUNT)
async def handle_slot_custom_amount_input(message: Message, state: FSMContext):
    if not await is_bot_active():
        return

    user_id = message.from_user.id
    chat_id = message.chat.id

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="back4", icon_custom_emoji_id="5260342697075416641")]
        ]
    )

    _sdata0 = await state.get_data()
    _ucur0 = ("usdt" if (_sdata0.get("use_shrx") or _sdata0.get("use_funs"))
              else await user_currency(user_id))
    if _ucur0 == "stars":
        _rng = (f"от {fmt_amount(MIN_BET / USD_PER_STAR, False)}{EMOJI['stars']} "
                f"до {fmt_amount(MAX_BET / USD_PER_STAR, False)}{EMOJI['stars']}")
    else:
        _rng = f"от {MIN_BET}{EMOJI['usdt']} до {MAX_BET}{EMOJI['usdt']}"
    try:
        amount = round(float(message.text.replace(",", ".").strip()), 2)
    except ValueError:
        await message.answer(
            f"<b>{EMOJI['krest']} Введите корректную сумму {_rng}</b>",
            parse_mode="HTML"
        )
        return

    _sdata = await state.get_data()
    amount = await resolve_bet_amount(message, amount, _sdata.get("use_shrx", False),
                                      _sdata.get("use_funs", False), use_answer=True)
    if amount is None:
        return

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances["balance"]
    shrx_balance = balances["shrx_balance"]

    available_balance = shrx_balance if use_shrx else balance

    EPSILON = 0.0001

    if amount > available_balance + EPSILON:
        await message.answer(
            f"<b>{EMOJI['krest']} Сумма превышает ваш баланс!</b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return

    await message.delete()

    previous_message_id = user_message_ids.get(user_id)
    if previous_message_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=previous_message_id)
        except Exception:
            pass

    await state.update_data(dice_bet_amount=amount, slot_bet_amount=amount)

    keyboard, message_text = await _slot_combo_screen(user_id, state, amount)

    msg = await bot.send_message(
        chat_id=chat_id,
        text=message_text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )

    await state.update_data(slot_bet_amount=amount, previous_message_id=msg.message_id)


@dp.callback_query(lambda call: call.data == "back8")
async def begin_game1_slots(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    user_id = callback_query.from_user.id
    await state.update_data(slot_selected=[], slot_bet_amount=0)

    balances = await get_user_balance(user_id)
    ucur = await user_currency(user_id)
    _d = {"ucur": ucur, "use_shrx": use_shrx, "use_funs": use_funs}
    _, _cur_s = _cur_emoji_sfx_ucur(use_shrx, use_funs, ucur)
    if use_funs:
        cur_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        cur_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        cur_balance = float(balances.get("balance", 0) or 0)

    third_row = [InlineKeyboardButton(text=f"{_amt_disp(0.1, _d)}{_cur_s}", callback_data="slot_amount_0.1"),
                 InlineKeyboardButton(text=f"{_amt_disp(0.25, _d)}{_cur_s}", callback_data="slot_amount_0.25"),
                 InlineKeyboardButton(text=f"{_amt_disp(0.5, _d)}{_cur_s}", callback_data="slot_amount_0.5"),
                 InlineKeyboardButton(text=f"{_amt_disp(1, _d)}{_cur_s}", callback_data="slot_amount_1"),
                 InlineKeyboardButton(text=f"{_amt_disp(2.5, _d)}{_cur_s}", callback_data="slot_amount_2.5"),
                 InlineKeyboardButton(text=f"{_amt_disp(5, _d)}{_cur_s}", callback_data="slot_amount_5")]
    fourth_row = [
        InlineKeyboardButton(text="Назад", callback_data="back4", icon_custom_emoji_id="5258236805890710909")
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[third_row, fourth_row])

    msg = await bot.send_message(chat_id=callback_query.from_user.id,
                                 text=f"<b>{EMOJI['slots']} Cлоты — испытай удачу в классических слотах!\n\n"
                                      f"<blockquote>{EMOJI['earn']} Выигрышные комбинации:\n\n"
                                      f"{EMOJI['lemon']}{EMOJI['lemon']}{EMOJI['lemon']} — 3.5x\n{EMOJI['vinograd']}{EMOJI['vinograd']}{EMOJI['vinograd']} — 4.2x\n{EMOJI['bar']}{EMOJI['bar']}{EMOJI['bar']} — 4.8x\n{EMOJI['sem']}{EMOJI['sem']}{EMOJI['sem']} — 15x</blockquote>\n\nВыберите сумму для игры\n<blockquote><b>{EMOJI['info']} Мин: {_amt_disp(0.1, _d)}{_cur_s} Макс: {_amt_disp(200, _d)}{_cur_s}</b></blockquote>\n\n"
                                      f"{EMOJI['money']} Баланс: {_amt_disp(cur_balance, data)}{_cur_s}</b>",
                                 reply_markup=keyboard, parse_mode='HTML')

    await callback_query.answer()
    await _register_main_msg(user_id, msg.message_id)
    await state.set_state(SlotCustomAmountState.ENTERING_AMOUNT)


@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("слот", "слоты", "slot", "slots"))
async def handle_slots_text(message: Message, state: FSMContext):
    if not await is_bot_active():
        return
    args = message.text.lower().split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0])

    if len(args) != 2:
        await message.reply(
            "Неправильный формат. Используйте: слот/slot <сумма>\n"
            "Примеры: слот 0.15, шслот 0.15 (SHARX), фслот 0.15 (FUNS)"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("Сумма должна быть числом. Пример: слот 0.15")
        return

    user_id = message.from_user.id

    if not await check_text_cooldown(message, user_id, seconds=4):
        return

    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
        return

    player = await load_text_player(message, user_id, amount)
    if player is None:
        return
    first_name, last_name = player

    await play_core(
        "slots",
        user_id=user_id,
        chat_id=message.chat.id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=["1", "2", "3", "4"],
        use_shrx=use_shrx,
        use_funs=use_funs,
        state=None,
        reply_to_message_id=message.message_id,
        message_thread_id=message.message_thread_id,
        from_chat_id=message.chat.id,
        with_reward=False,
        copy_fallback=True,
    )


@dp.callback_query(lambda c: c.data == "spin_again")
async def handle_spin_again(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    data = await state.get_data()
    previous_amount = data.get('previous_amount')
    if previous_amount is None:
        await callback_query.answer("Нет данных для повторной ставки.", show_alert=True)
        return
    amount = float(previous_amount)
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    if use_funs:
        available_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        available_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        available_balance = float(balances.get("balance", 0) or 0)
    if amount > available_balance + 0.0001:
        await callback_query.answer("Ваш баланс недостаточен для повторной ставки.", show_alert=True)
        return
    await start_slot_game(callback_query, amount, user_id, state)


async def start_slot_game(callback_query: CallbackQuery, amount: float, user_id: int, state: FSMContext):
    await state.update_data(previous_amount=str(amount))

    await save_user(callback_query.from_user)
    first_name, last_name = await get_user_names(user_id)

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    selected = data.get("slot_selected", [])
    if not isinstance(selected, list) or not selected:
        selected = ["1", "2", "3", "4"]

    await play_core(
        "slots",
        user_id=user_id,
        chat_id=callback_query.message.chat.id,
        first_name=first_name,
        last_name=last_name,
        amount=amount,
        choices=selected,
        use_shrx=use_shrx,
        state=state,
        from_chat_id=user_id,
        with_reward=False,
        copy_fallback=False,
        edit_source_message=callback_query.message,
    )


class MinesStates(StatesGroup):
    waiting_for_bet_amount = State()
    in_game = State()  


class TowerStates(StatesGroup):
    waiting_for_tower_amount = State()
    in_tower = State()  


multipliers = {
    2: [1.00, 1.02, 1.11, 1.21, 1.34, 1.48, 1.64, 1.83, 2.06, 2.34, 2.67, 3.08, 3.6, 4.25, 5.1, 6.23, 7.79, 10.02,
        13.36, 18.7, 28.05, 46.75, 93.5, 280.5],
    3: [1.00, 1.06, 1.21, 1.4, 1.62, 1.89, 2.22, 2.64, 3.16, 3.84, 4.73, 5.91, 7.52, 9.78, 13.03, 17.92, 25.6, 38.4,
        61.44, 107.53, 215.05, 537.63, 2150.5],
    4: [1.00, 1.11, 1.34, 1.62, 1.98, 2.44, 3.05, 3.87, 4.97, 6.5, 8.66, 11.82, 16.54, 23.89, 35.84, 56.32, 93.87,
        168.97, 337.94, 788.52, 2365.55, 11827.75],
    5: [1.00, 1.17, 1.48, 1.89, 2.44, 3.2, 4.27, 5.8, 8.03, 11.37, 16.54, 24.81, 38.6, 62.72, 107.53, 197.13, 394.26,
        887.08, 2365.55, 8279.42, 49676.55],
    6: [1.00, 1.23, 1.64, 2.22, 3.05, 4.27, 6.1, 8.92, 13.38, 20.68, 33.08, 55.14, 96.5, 179.21, 358.42, 788.52,
        1971.29, 5913.88, 23655.5, 165588.5],
    7: [1.00, 1.3, 1.83, 2.64, 3.87, 5.8, 8.92, 14.12, 23.11, 39.29, 69.85, 130.96, 261.92, 567.49, 1361.98, 3745.45,
        12484.85, 56181.81, 449454.5],
    8: [1.00, 1.38, 2.06, 3.16, 4.97, 8.03, 13.38, 23.11, 41.6, 78.58, 157.15, 336.75, 785.76, 2042.98, 6128.93,
        22472.73, 112363.63, 1011272.63],
    9: [1.00, 1.46, 2.34, 3.84, 6.5, 11.37, 20.68, 39.29, 78.58, 166.97, 381.65, 954.14, 2671.58, 8682.64, 34730.57,
        191018.16, 1910181.63],
    10: [1.00, 1.56, 2.67, 4.73, 8.66, 16.54, 33.08, 69.85, 157.15, 381.65, 1017.75, 3053.24, 10686.33, 46307.43,
         277844.6, 3056290.6],
    11: [1.00, 1.67, 3.08, 5.91, 11.82, 24.81, 55.14, 130.96, 336.75, 954.14, 3053.24, 11449.64, 53431.65, 347305.75,
         4167669],
    12: [1.00, 1.8, 3.6, 7.52, 16.54, 38.6, 96.5, 261.92, 785.76, 2671.58, 10686.33, 53431.65, 374021.58, 4862280.5],
    13: [1.00, 1.95, 4.25, 9.78, 23.89, 62.72, 179.21, 567.49, 2042.98, 8682.64, 46307.43, 347305.75, 4862280.5],
    14: [1.00, 2.13, 5.1, 13.03, 35.84, 107.53, 358.42, 1361.98, 6128.93, 34730.57, 277844.6, 4167669],
    15: [1.00, 2.34, 6.23, 17.92, 56.32, 197.13, 788.52, 3745.45, 22472.73, 191018.16, 3056290.6],
    16: [1.00, 2.6, 7.79, 25.6, 93.87, 394.26, 1971.29, 12484.85, 112363.63, 1910181.63],
    17: [1.00, 2.92, 10.02, 38.4, 168.97, 887.08, 5913.88, 56181.81, 1011272.63],
    18: [1.00, 3.34, 13.36, 61.44, 337.94, 2365.55, 23655.5, 449454.5],
    19: [1.00, 3.9, 18.7, 107.53, 788.52, 8279.42, 165588.5],
    20: [1.00, 4.68, 28.05, 215.05, 2365.55, 49676.55],
    21: [1.00, 5.84, 46.75, 537.63, 11827.75],
    22: [1.00, 7.79, 93.5, 2150.5],
    23: [1.00, 11.69, 280.5],
    24: [1.00, 23.38]
}

jabamultipliers = {
    1: [1.21, 1.51, 1.88, 2.36, 2.94, 3.68, 4.61, 5.75, 7.19, 8.99],
    2: [1.61, 2.68, 4.47, 7.45, 12.4, 20.7, 34.5, 56.5, 95.8, 160],
    3: [2.41, 6.03, 15.1, 37.7, 94.2, 236, 589, 1500, 3700, 9200],
    4: [4.83, 24.1, 121, 603, 3000, 15000, 75000, 377000, 1900000, 9400000],

}


async def get_user_about(bot: Bot, user_id: int) -> str | None:
    chat = await bot.get_chat(user_id)
    return chat.bio


@dp.callback_query(lambda call: call.data == "check_name")
async def check_name(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer(
            "Тех. Работы\n\nПопробуйте немного позже",
            show_alert=True
        )
        return

    user = callback.from_user
    user_id = user.id


    first_name = user.first_name or ""
    last_name = user.last_name or ""


    about = await get_user_about(callback.bot, user_id)

    has_duckwin = has_duckwin_name(about)

    if has_duckwin:
        await callback.answer(f"✅ Приписка @{PEREXODNIK} активна!", show_alert=True)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET has_bio = 1, case_lock = 1 WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()
    else:
        await callback.answer(f"⚠️ Приписка @{PEREXODNIK} не обнаружена!", show_alert=True)


async def get_user_balance(user_id):
    conn = await aiosqlite.connect(DB_PATH)
    try:
        async with conn.cursor() as cursor:
            await cursor.execute(
                'SELECT balance, shrx_balance, funs_balance FROM users WHERE user_id=?',
                (user_id,)
            )
            row = await cursor.fetchone()

        if row:
            return {
                'balance': row[0],
                'shrx_balance': row[1],
                'funs_balance': row[2]
            }
        else:
            return {
                'balance': 0,
                'shrx_balance': 0,
                'funs_balance': 0
            }

    finally:
        await conn.close()


async def get_user_full(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                'SELECT balance, bonusbalance, league, wins, games, bets, registration_date, winrate, xp, first_name, last_name '
                'FROM users WHERE user_id = ?',
                (user_id,)
        ) as cursor:
            return await cursor.fetchone()


async def get_user_profile(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT balance, first_name, last_name, username,
                   bets, games, winrate, max_win, wintdraw,
                   deposits, max_koefficient, amount_wins, amount_loses,
                   invited, invited_profit, wintdraw_ref
            FROM users WHERE user_id = ?
        """, (user_id,)) as cursor:
            return await cursor.fetchone()


async def get_shrx_balance(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                "SELECT shrx_balance FROM users WHERE user_id=?",
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return row[0] if row and row[0] is not None else 0


async def get_ref_stats(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT ref_bonus, ref_bonus_earn, invited
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            return await cursor.fetchone()


async def record_game_cashout(game_id, user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO game_cashouts
            (game_id, user_id, processed)
            VALUES (?, ?, 0)
        """, (game_id, user_id))
        await db.commit()
async def _mark_game_processed(game_id):
    if not game_id:
        return
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE game_cashouts SET processed=1 WHERE game_id=? AND processed=0", (game_id,))
            await db.commit()
    except Exception:
        pass


async def _auto_cancel_stale_game(user_id, state):
    """Если зависла незавершённая сессия — возвращает ставку ОДИН раз и сбрасывает состояние."""
    data = await state.get_data()
    if not data.get("game_active", False):
        return
    game_id = data.get("game_id")
    if game_id:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT processed FROM game_cashouts WHERE game_id=?", (game_id,)) as cur:
                row = await cur.fetchone()
            if row and row[0]:
                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0,
                )
                return
            await db.execute("UPDATE game_cashouts SET processed=1 WHERE game_id=? AND processed=0", (game_id,))
            await db.commit()
    amount = float(data.get("mine_bet_amount", 0) or data.get("tower_bet_amount", 0) or data.get("jaba_bet_amount", 0) or 0)
    balances = await get_user_balance(user_id)
    balance = float(balances.get("balance", 0) or 0)
    shrx_balance = float(balances.get("shrx_balance", 0) or 0)
    funs_balance = float(balances.get("funs_balance", 0) or 0)
    use_funs = data.get("use_funs", False)
    use_shrx = data.get("use_shrx", False)
    if use_funs:
        await set_user_balance(user_id, balance, shrx_balance, funs_balance + amount)
    elif use_shrx:
        await set_user_balance(user_id, balance, shrx_balance + amount, funs_balance)
    else:
        await set_user_balance(user_id, balance + amount, shrx_balance, funs_balance)
    game_message_id = data.get("game_message_id")
    game_chat_id = data.get("game_chat_id")
    if game_message_id and game_chat_id:
        try:
            await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)
        except Exception:
            pass
    await state.update_data(
        game_active=False,
        game_message_id=None,
        game_chat_id=None,
        owner_id=None,
        mine_bet_amount=0,
        tower_bet_amount=0,
        jaba_bet_amount=0,
    )


@dp.callback_query(lambda call: call.data == "mines")
async def handle_mines(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    data = await state.get_data()
    game_active = data.get("game_active", False)
    bet_amount = data.get("mine_bet_amount", 0)
    owner_id = data.get("owner_id")

    if game_active and bet_amount > 0:
        if user_id != owner_id:
            await callback_query.answer("Игра уже запущена", show_alert=True)
            return
        await _auto_cancel_stale_game(user_id, state)

    await state.update_data(current_mode="mines")

    text, keyboard = await build_bet_menu("mines", user_id, state)

    await _game_entry_msg(callback_query, user_id, chat_id, state, text, keyboard)

    await state.set_state(MinesStates.waiting_for_bet_amount)


@dp.callback_query(lambda call: call.data == "tower")
async def handle_tower(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    data = await state.get_data()
    game_active = data.get("game_active", False)
    bet_amount = data.get("tower_bet_amount", 0)
    owner_id = data.get("owner_id")

    if game_active and bet_amount > 0:
        if user_id != owner_id:
            await callback_query.answer("Игра уже запущена", show_alert=True)
            return
        await _auto_cancel_stale_game(user_id, state)

    await state.update_data(current_mode="tower")

    text, keyboard = await build_bet_menu("tower", user_id, state)

    await _game_entry_msg(callback_query, user_id, chat_id, state, text, keyboard)

    await state.set_state(TowerStates.waiting_for_tower_amount)


@dp.callback_query(lambda call: call.data == "jaba")
async def handle_jaba(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id


    old_id = user_message_ids.get(user_id)
    if old_id:
        try:
            await callback_query.bot.delete_message(chat_id, old_id)
        except Exception:
            pass


    balances = await get_user_balance(user_id)
    balance = balances["balance"]
    shrx_balance = balances["shrx_balance"]

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    ucur = await user_currency(user_id)
    _d = {"ucur": ucur, "use_shrx": use_shrx, "use_funs": use_funs}
    _, _cur_s = _cur_emoji_sfx_ucur(use_shrx, use_funs, ucur)
    if use_funs:
        display_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        display_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        display_balance = float(balances.get("balance", 0) or 0)

    text = (
        f"<b>{EMOJI['jaba']} Жаба  — перепрыгивай по кувшинкам и доберись до другого берега, не утонув!\n\n"
        f"Введите сумму ставки, чтобы сыграть!</b>\n"
        f"<blockquote><b>{EMOJI['info']} Мин: {_amt_disp(0.1, _d)}{_cur_s} Макс: {_amt_disp(200, _d)}{_cur_s}</b></blockquote>\n\n"
        f"<b>{EMOJI['money']} Ваш баланс: {_amt_disp(display_balance, _d)} {_cur_s}</b>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            *_amt_row(use_shrx, use_funs, ucur)
        ],
        [InlineKeyboardButton(text="Назад", callback_data="back4", icon_custom_emoji_id="5258236805890710909")]
    ])

    msg = await callback_query.message.answer(text, parse_mode="HTML", reply_markup=keyboard)


    await state.update_data(
        current_mode="jaba",
        game_active=False,
        game_message_id=msg.message_id,
        game_chat_id=chat_id
    )
    await _register_main_msg(user_id, msg.message_id)
    await state.set_state(MinesStates.waiting_for_bet_amount)


@dp.callback_query(lambda call: call.data.startswith("set_mines_"))
async def handle_set_mines(callback: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    try:

        mines = int(callback.data.split("_")[-1])
    except (IndexError, ValueError):
        await callback.answer("Некорректные данные о минных полях.")
        return

    await state.update_data(mine_count=mines)

    data = await state.get_data()

    amount = data.get("mine_bet_amount")
    if amount is None:
        amount = 1.0  
        await state.update_data(mine_bet_amount=amount)

    multipliers_list = multipliers.get(mines, [])

    multipliers_str = " ➞ ".join([f"х{m:.2f}" for m in multipliers_list[1:]])

    min_buttons = []

    first_row = [InlineKeyboardButton(text="X", callback_data="ignore")]
    for num in range(2, 7):
        btn_text = f"{num} 💣" if num == mines else str(num)
        first_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(first_row)

    second_row = []
    for num in range(7, 13):
        btn_text = f"{num} 💣" if num == mines else str(num)
        second_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(second_row)

    third_row = []
    for num in range(13, 19):
        btn_text = f"{num} 💣" if num == mines else str(num)
        third_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(third_row)

    fourth_row = []
    for num in range(19, 25):
        btn_text = f"{num} 💣" if num == mines else str(num)
        fourth_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(fourth_row)

    back_button = [InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}",
                                        icon_custom_emoji_id="5258236805890710909")]
    min_buttons.append(back_button)

    keyboard = InlineKeyboardMarkup(inline_keyboard=min_buttons)

    await bot.edit_message_text(
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        text=(
            f"<b>{EMOJI['bomb']} Выберите количество\n\n"
            f"Выбрано — {mines} {EMOJI['bomb']}\n\n"
            f"{EMOJI['rocket2']} Множители:\n<blockquote><b>{multipliers_str}</b></blockquote></b>"),
        reply_markup=keyboard, parse_mode='HTML'
    )


@dp.callback_query(lambda call: call.data.startswith("set_amount_to_game:"))
async def handle_fixed_amount(callback: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    amount_str = callback.data.split(":")[-1]
    amount = float(amount_str)

    await state.update_data(tower_bet_amount=amount)

    data = await state.get_data()
    mode = data.get("current_mode", None)

    _ub = await get_user_balance(callback.from_user.id)
    if data.get("use_funs", False):
        _sel_bal = _ub.get("funs_balance", 0) or 0
    elif data.get("use_shrx", False):
        _sel_bal = _ub.get("shrx_balance", 0) or 0
    else:
        _sel_bal = _ub.get("balance", 0) or 0

    ucur = await user_currency(callback.from_user.id)
    await state.update_data(
        dice_bet_amount=amount,
        mine_bet_amount=amount,
        tower_bet_amount=amount,
        current_balance=_sel_bal,
        owner_id=callback.from_user.id,
        ucur=ucur
    )

    await callback.answer()

    if mode == "mines":
        await start_game_after_bet(callback.message, state)
    elif mode == "tower":
        await start_tower_after_bet(callback.message, state)
    elif mode == "jaba":
        await handle_bet_jaba(callback, state)
    elif mode == "dice":
        await handle_bet_type(callback, state)
    elif mode == "football":
        await handle_bet_football(callback, state)
    elif mode == "basketball":
        await handle_bet_basketball(callback, state)
    elif mode == "bowling":
        await handle_bet_bowling(callback, state)
    elif mode == "darts":
        await handle_bet_darts(callback, state)
    elif mode == "russianroulete":
        await handle_bet_russianroulete(callback, state)
    elif mode == "twist":
        await handle_bet_twist(callback, state)
    elif mode == "collector":
        await handle_bet_collector(callback, state)
    elif mode == "keno":
        await handle_bet_keno(callback, state)
    elif mode == "fishing":
        await handle_bet_fishing(callback, state)
    else:
        await callback.answer("Сессия истекла. Выберите игру заново.", show_alert=True)
        try:
            await callback.message.delete()
        except Exception:
            pass


async def start_tower_after_bet(message: types.Message, state: FSMContext):
    data = await state.get_data()
    amount = data.get("tower_bet_amount")
    game_type = data.get("game_type")
    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    jaba_bet = float(data.get("jaba_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else tower_bet

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    user_id = data.get("owner_id") or message.from_user.id
    balances = await get_user_balance(user_id)
    display_balance = _amt_ctx(use_shrx, use_funs, balances, data.get("ucur", "usdt"))[0]
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))

    tower_count = data.get("tower_count", 1)

    if tower_count not in towermultipliers:
        await message.answer(f"Ошибка: Недопустимое значение tower_count: {tower_count}")
        return


    multiplier_list = towermultipliers[tower_count]
    start_index = 0  
    num_to_show = min(5, len(multiplier_list) - start_index)
    multiplier_string = " ➞ ".join(
        [f"х{multiplier_list[i]:.2f}" for i in range(start_index, start_index + num_to_show)]
    )


    preview_text = f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx}\n\n{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{multiplier_string}</b></blockquote>\n\n{EMOJI['money']} Баланс: {display_balance} {cur_emoji}</b>"
    preview_kb = create_tower_after_bet(amount, tower_count, multiplier_list, cur_sfx)
    try:
        await message.edit_text(preview_text, reply_markup=preview_kb, parse_mode='HTML')
    except Exception:
        try:
            await message.delete()
        except Exception:
            pass
        msg = await bot.send_message(chat_id=message.chat.id, text=preview_text, reply_markup=preview_kb, parse_mode='HTML')
        await _register_main_msg(user_id, msg.message_id)


def generate_tower_grid(tower_count: int) -> list[list[str]]:
    rows = 10
    cols = 5  
    grid = []

    for _ in range(rows):
        row = ['💎'] * cols
        mine_positions = random.sample(range(cols), tower_count)
        for idx in mine_positions:
            row[idx] = '💣'
        grid.append(row)

    return grid


@dp.callback_query(lambda call: call.data.startswith("white_"))
async def handle_white_click(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():

        user_id = callback_query.from_user.id
        data = await state.get_data()

        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")


        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))




        if game_active:

            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_bonus = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus + bet_amount, funs_balance=current_funs)
            else:
                new_balance = current_balance + bet_amount
                await set_user_balance(user_id=user_id, balance=new_balance, bonusbalance=current_bonus, funs_balance=current_funs)



            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)

                except Exception as e:

                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass


                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0
                )

            await callback_query.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
            return
        else:
            await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return

    current_time = time.time()


    state_data = await state.get_data()
    last_click_time = state_data.get("last_tower_click_time", 0)

    if current_time - last_click_time < 0.8:  
        await callback_query.answer("⏳ Подождите немного перед следующим нажатием!", show_alert=False)
        return


    await state.update_data(last_tower_click_time=current_time)

    parts = callback_query.data.split("_")

    try:
        row = int(parts[1])
        col = int(parts[2]) - 1
        owner_id = int(parts[3])  
    except (ValueError, IndexError):
        pass
        return
    clicked_position = (row, col)
    user_id = callback_query.from_user.id
    data = await state.get_data()
    game_mode = data.get("game_mode", "button")  
    tower_grid = data.get("tower_grid")
    current_row = data.get("current_row", 0)
    opened_positions_raw = data.get("opened_positions", [])
    opened_positions_list = [tuple(p) for p in opened_positions_raw]
    opened_positions_set = set(opened_positions_list)
    opened_rows_raw = data.get("opened_rows", [])
    opened_rows_set = set(opened_rows_raw)


    if user_id != owner_id:
        await callback_query.answer("❌ Это не ваша игра!", show_alert=True)
        return


    if row != current_row:
        await callback_query.answer("Этот ряд сейчас недоступен.", show_alert=True)
        return
    if clicked_position in opened_positions_set:
        await callback_query.answer("Эта ячейка уже открыта.", show_alert=True)
        return


    amount = float(data.get("tower_bet_amount", 0))
    tower_count = int(data.get("tower_count", 1))
    multipliers = towermultipliers.get(tower_count, [1] * 10)
    current_multiplier = multipliers[row]


    balances = await get_user_balance(user_id)
    balance = balances['balance']
    shrx_balance = balances.get('shrx_balance', 0)
    funs_balance = float(balances.get('funs_balance', 0) or 0)
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))
    if use_funs:
        display_balance = funs_balance
    elif use_shrx:
        display_balance = shrx_balance
    else:
        display_balance = balance
    if use_funs:
        display_balance = funs_balance
    elif use_shrx:
        display_balance = shrx_balance
    else:
        display_balance = balance
    first_name, last_name = await get_user_names(user_id)

    selected_cell = tower_grid[row][col]
    is_mine = selected_cell == "💣"


    current_win = amount * current_multiplier


    async def send_to_channel(is_win_game, win_amount, is_full_win=False):
        """Отправляет результат игры в канал"""
        if not CHANNEL_ID:
            return
        try:

            diamonds_found = sum(
                1 for r, c in opened_positions_set if
                0 <= r < len(tower_grid) and 0 <= c < len(tower_grid[r]) and tower_grid[r][c] == "💎"
            )



            filtered_rows = []

            for i in range(10):  
                row_buttons = []
                for j in range(6):  
                    if j == 0:

                        text = f"х{format_large_number(multipliers[i])}" if i < len(multipliers) else " "
                        row_buttons.append(InlineKeyboardButton(text=text, callback_data="ignore"))
                    else:
                        idx = j - 1
                        pos = (i, idx)


                        cell = tower_grid[i][idx] if i < len(tower_grid) and idx < len(tower_grid[i]) else None


                        if cell == "💎":


                            emoji = "✅" if pos in opened_positions_set else "💎"

                        elif cell == "💣":

                            if pos in opened_positions_set:

                                emoji = "💥" if pos == clicked_position else "💣"
                            else:

                                emoji = "💣"
                        else:

                            emoji = "ㅤ"
                        row_buttons.append(InlineKeyboardButton(text=emoji, callback_data="ignore"))
                filtered_rows.append(row_buttons)


            filtered_rows.append([
                InlineKeyboardButton(
                    text="🎲 Сделать ставку",
                    url="https://t.me/SharkWinRobot?start=deposit"
                )
            ])
            channel_keyboard = InlineKeyboardMarkup(inline_keyboard=filtered_rows)


            row_data = await get_user_full(user_id)

            if row_data:
                balance_db, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name, last_name = row_data
                if reg_date:
                    registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                    days = (datetime.now() - registration_date).days
                else:
                    days = 0
            else:
                balance_db = bonusbalance = league = wins = games = bets = winrate = xp = 0
                first_name = last_name = None
                days = 0




            current_xp = xp
            current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
                current_xp)
            current_league_display = get_league_display_name(current_league_key)
            current_league_emoji = get_league_emoji(current_league_key)


            if first_name:
                if last_name:
                    display_name = f"{first_name} {last_name}"
                else:
                    display_name = first_name
            else:
                display_name = "Аноним"


            if is_win_game:
                if is_full_win:
                    result_line = f"💎 Победа (+{_amt_disp(win_amount, data)}{cur_sfx})"  
                else:
                    result_line = f"✅ Победа (+{_amt_disp(win_amount, data)}{cur_sfx})"  
                footer_lines = [
                    "✨ Выигрыш зачислен на счёт "
                    "<a href='https://t.me/SharkWinRobot'>SharkWin!</a>",
                    "🍀 Желаем удачи в следующих ставках!"
                ]
            else:
                result_line = f"💥 Проигрыш ({_amt_disp(amount, data)}{cur_sfx})"
                footer_lines = [
                    "🍀 Желаем удачи в следующих ставках!"
                ]


            xp_text = f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP"


            footer_text = (
                    "<blockquote><i>"
                    + "\n".join(footer_lines) +
                    "</i></blockquote>"
            )

            channel_text = (
                "<b>"
                f"👤 Игрок: {display_name}\n"
                f"<blockquote><b>⤷🏆 Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</b></blockquote>\n\n"
                f"💸 Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} ➜ {_amt_disp(win_amount, data)}{cur_sfx}\n\n"
                f"🚀 Результат игры:\n"
                f"<blockquote>"
                f"{result_line}\n"
                f"{xp_text}"
                f"</blockquote>\n\n"
                f"🏰 Башня • {tower_count} 💣 | {diamonds_found} {EMOJI['usdt']} из 10 {EMOJI['usdtt']}\n\n"
                f"{footer_text}"
                "</b>"
            )


            gif_to_send = WIN_GIF if is_win_game else LOSE_GIF

            await send_session_to_channel(
                animation=gif_to_send,
                caption=channel_text,
                reply_markup=channel_keyboard
            )
        except Exception as e:
            print(f"Ошибка при отправке результата в канал: {e}")

    if is_mine:

        opened_positions_set.add(clicked_position)
        opened_positions_to_save = [list(p) for p in opened_positions_set]


        await save_game_results(
            user_id=user_id,
            bet_amount=amount,
            is_win=False,
            bonus_used=False,
            coefficient=0,
            use_shrx=use_shrx,
            use_funs=use_funs,
            settle=False  
        )


        earned_xp = await add_user_xp(user_id, amount, first_name, last_name) if not use_shrx and not use_funs else 0
        await check_league_promotions(user_id, bot)


        await send_to_channel(is_win_game=False, win_amount=0)


        keyboard = render_tower_keyboard(
            tower_grid,
            current_row=row,
            opened_rows=list(opened_rows_set),
            clicked_position=clicked_position,
            next_row=None,
            amount=amount,
            tower_count=tower_count,
            multipliers=multipliers,
            current_win=current_win,
            game_over=True,
            opened_positions=[tuple(p) for p in opened_positions_list],
            game_mode=game_mode,
            user_id=user_id,
            cur_sfx=cur_sfx,
            ucur=await user_currency(user_id)
        )


        amount = float(data.get("tower_bet_amount", 0))
        tower_count = int(data.get("tower_count", 1))
        multipliers = towermultipliers.get(tower_count, [1] * 10)
        current_multiplier = multipliers[row]
        new_balance = display_balance  
        await callback_query.message.edit_text(
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} {EMOJI['right']} 0.00{cur_sfx}\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n<blockquote>{EMOJI['krest']} Проигрыш ({_amt_disp(amount, data)}{cur_sfx})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)}  XP</blockquote>\n\n"
            f"{EMOJI['tower']} Башня • {tower_count} {EMOJI['bomb']} | {len(opened_rows_set)} {EMOJI['usdt']} из 10 {EMOJI['usdtt']}\n\n"
            f"{EMOJI['money']} Баланс: {_amt_disp(new_balance, data)} {cur_emoji}</b>",
            reply_markup=keyboard,
            parse_mode="HTML"
        )

        await _mark_game_processed(data.get("game_id"))
        await state.update_data(
            tower_grid=None,
            current_row=None,
            opened_rows=[],
            opened_positions=[],
            game_active=False
        )
        await callback_query.answer()
        return


    opened_positions_list.append(clicked_position)
    opened_positions_set.add(clicked_position)
    if row not in opened_rows_set:
        opened_rows_set.add(row)

    next_row = row + 1 if (row + 1) < len(tower_grid) else None


    if len(opened_rows_set) >= 10:
        earned_xp = await add_user_xp(user_id, amount, first_name, last_name) if not use_shrx and not use_funs else 0
        await check_league_promotions(user_id, bot)

        new_balance = balance + current_win
        use_funs_t = data.get("use_funs", False)
        if use_funs_t:
            new_balance = funs_balance + current_win
            await set_user_balance(user_id, balance, shrx_balance, funs_balance + current_win)
        elif use_shrx:
            new_balance = shrx_balance + current_win
            await set_user_balance(user_id, balance, shrx_balance + current_win, funs_balance)
        else:
            await set_user_balance(user_id, new_balance, shrx_balance, funs_balance)

        coefficient = round(current_win / amount, 4) if current_win > amount else 0
        await save_game_results(
            user_id=user_id,
            bet_amount=amount,
            is_win=True,
            bonus_used=False,
            coefficient=coefficient,
            use_shrx=use_shrx,
            use_funs=use_funs,
            settle=False  
        )


        await send_to_channel(is_win_game=True, win_amount=current_win, is_full_win=True)


        keyboard = render_tower_keyboard(
            tower_grid,
            current_row=row,
            opened_rows=list(opened_rows_set),
            clicked_position=clicked_position,
            next_row=None,
            amount=amount,
            tower_count=tower_count,
            multipliers=multipliers,
            current_win=current_win,
            game_over=True,
            opened_positions=[tuple(p) for p in opened_positions_list],
            game_mode=game_mode,
            user_id=user_id,
            cur_sfx=cur_sfx,
            ucur=await user_currency(user_id)
        )

        await callback_query.message.edit_text(
            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} {EMOJI['right']} {_amt_disp(current_win, data)}{cur_sfx}\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n<blockquote>"
            f"{EMOJI['galka']} Победа (+{_amt_disp(current_win, data)}{cur_sfx})\n"
            f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)}  XP</blockquote>\n\n"
            f"{EMOJI['tower']} Башня • {tower_count} {EMOJI['bomb']} | {len(opened_rows_set)} {EMOJI['usdt']} из 10 {EMOJI['usdtt']}\n\n"
            f"{EMOJI['money']} Баланс: {_amt_disp(new_balance, data)} {cur_emoji}</b>",
            reply_markup=keyboard,
            parse_mode="HTML"
        )

        await _mark_game_processed(data.get("game_id"))
        await state.update_data(
            tower_grid=None,
            current_row=None,
            opened_rows=[],
            opened_positions=[],
            game_active=False
        )
        await callback_query.answer()
        return


    await state.update_data(
        current_row=next_row,
        opened_rows=list(opened_rows_set),
        opened_positions=[list(p) for p in opened_positions_list]
    )

    keyboard = render_tower_keyboard(
        tower_grid,
        current_row=row,
        opened_rows=list(opened_rows_set),
        clicked_position=clicked_position,
        next_row=next_row,
        amount=amount,
        tower_count=tower_count,
        multipliers=multipliers,
        current_win=current_win,
        game_over=False,
        opened_positions=[tuple(p) for p in opened_positions_list],
        game_mode=game_mode,
        user_id=user_id,
        cur_sfx=cur_sfx,
        ucur=await user_currency(user_id)
    )

    opened_count = len(opened_positions_list)
    await callback_query.message.edit_reply_markup(reply_markup=keyboard)
    await callback_query.message.edit_text(
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} {EMOJI['right']} {_amt_disp(current_win, data)}{cur_sfx}\n\n"
        f"{EMOJI['tower']} Башня • {tower_count} {EMOJI['bomb']} | {opened_count} {EMOJI['usdt']} из 10 {EMOJI['usdtt']}\n\n"
        f"{EMOJI['money']} Баланс: {_amt_disp(display_balance, data)} {cur_emoji}</b>",
        reply_markup=keyboard,
        parse_mode="HTML"
    )
    await callback_query.answer()


def render_tower_keyboard(grid, current_row, opened_rows, clicked_position, next_row,
                          amount, tower_count, multipliers, current_win,
                          game_over=False, opened_positions=None,
                          game_mode="button", user_id=None, cur_sfx=None, ucur="usdt"):
    if cur_sfx is None:
        cur_sfx = "$"

    def _d(v):
        return fmt_amount(v / USD_PER_STAR, False) if ucur == "stars" else _fa(v)

    ID_EMOJI_BOMB = "6001197209578639333"  
    ID_EMOJI_GEM_OPENED = "5280846677673010353"  
    ID_EMOJI_GEM_CLOSED = "5431647832748612816"  
    ID_EMOJI_EXPLODE = "5276032951342088188"  
    ID_EMOJI_ROW_AVAILABLE = "5249026407438229507"  
    ID_EMOJI_ROW_UNAVAILABLE = "5884332803016891855"  
    ID_EMOJI_EMPTY = "5260416304224936047"  


    rows = 10
    cols = 6
    keyboard_rows = []
    opened_positions = opened_positions or []

    for row in range(rows):
        row_buttons = []
        for col in range(cols):
            if col == 0:

                text = f"х{format_large_number(multipliers[row])}" if row < len(multipliers) else " "
                button = InlineKeyboardButton(text=text, callback_data='none')
            else:
                idx = col - 1
                pos = (row, idx)


                cell = grid[row][idx] if row < len(grid) and idx < len(grid[row]) else None


                if game_over:
                    callback = "none"
                elif row in opened_rows:
                    callback = "none"
                elif row == next_row:
                    callback = f"white_{row}_{col}_{user_id}"
                else:
                    callback = f"black_{row}_{col}_{user_id}"


                emoji_id = None

                if game_over or row in opened_rows:

                    if pos == clicked_position and cell == "💣":
                        emoji_id = ID_EMOJI_EXPLODE
                    elif pos in opened_positions and cell == "💎":
                        emoji_id = ID_EMOJI_GEM_OPENED
                    elif cell == "💎":
                        emoji_id = ID_EMOJI_GEM_OPENED
                    elif cell == "💣":
                        emoji_id = ID_EMOJI_BOMB
                    else:

                        emoji_id = ID_EMOJI_EMPTY

                elif row == next_row:

                    emoji_id = ID_EMOJI_ROW_AVAILABLE

                else:

                    emoji_id = ID_EMOJI_ROW_UNAVAILABLE


                button = InlineKeyboardButton(
                    text="\u200b",  
                    callback_data=callback,
                    icon_custom_emoji_id=emoji_id
                )
            row_buttons.append(button)
        keyboard_rows.append(row_buttons)

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)


    if not (game_mode == "text" and game_over):
        if game_over:
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(text='Играть', callback_data=f'start_game_tower',
                                     icon_custom_emoji_id="5258508428212445001")
            ])
        else:
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(text=f'Забрать {_d(current_win)}{cur_sfx}', callback_data=f'tower_cashout_{user_id}',
                                     style="success", icon_custom_emoji_id="5274008024585871702")
            ])
        if game_mode != "text":
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(text=f'Ставка: {_d(amount)}{cur_sfx}', callback_data=f'show_menu',
                                     icon_custom_emoji_id="5258204546391351475"),
                InlineKeyboardButton(text=f'Мины: {tower_count}', callback_data=f'change_level',
                                     icon_custom_emoji_id="5469654973308476699")
            ])
            keyboard.inline_keyboard.append([InlineKeyboardButton(text='Назад', callback_data=f'show_menu',
                                                                  icon_custom_emoji_id="5258236805890710909")])
    return keyboard


@dp.callback_query(lambda call: call.data == "show_menu")
async def handle_tower_show_menu(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():

        user_id = callback_query.from_user.id
        data = await state.get_data()

        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")


        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))




        if game_active and bet_amount > 0:

            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_bonus = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus + bet_amount, funs_balance=current_funs)
            else:
                new_balance = current_balance + bet_amount
                await set_user_balance(user_id=user_id, balance=new_balance, bonusbalance=current_bonus, funs_balance=current_funs)



            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)

                except Exception as e:

                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass


                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0
                )

            await callback_query.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
            return
        else:
            await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return

    user_id = callback_query.from_user.id
    data = await state.get_data()
    if data.get("game_active", False):
        await callback_query.answer("❗ Сначала завершите текущую игру в Башне!", show_alert=True)
        return

    await state.update_data(current_mode="tower")

    text, keyboard = await build_bet_menu("tower", user_id, state)
    msg = await callback_query.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)

    await _register_main_msg(user_id, msg.message_id)
    await state.update_data(game_message_id=None)
    await state.set_state(TowerStates.waiting_for_tower_amount)


    reset_button_states(user_id)
    await callback_query.answer()


def create_tower_after_bet(amount, tower_count, multipliers_for_rows, cur_sfx=None):
    if cur_sfx is None:
        cur_sfx = "$"
    amt_lbl = fmt_amount(amount / USD_PER_STAR, False) if cur_sfx == EMOJI["stars"] else _fa(amount)

    rows = 10
    cols = 6
    keyboard_rows = []

    for row in range(rows):
        row_buttons = []
        for col in range(cols):
            if col == 0:

                if row < len(multipliers_for_rows):
                    multiplier_value = multipliers_for_rows[row]
                else:
                    multiplier_value = 1.0
                formatted_multiplier = format_large_number(multiplier_value)
                button_text = f"х{formatted_multiplier}"
                callback_data = f"multiplier_{row}"
                button = InlineKeyboardButton(text=button_text, callback_data=callback_data)
            else:
                if row == 0:
                    button = InlineKeyboardButton(
                        text=' ',
                        callback_data=f'white_{row}_{col}', icon_custom_emoji_id="5884332803016891855"
                    )
                else:
                    button = InlineKeyboardButton(
                        text=' ',
                        callback_data=f'black_{row}_{col}', icon_custom_emoji_id="5884332803016891855"
                    )
            row_buttons.append(button)
        keyboard_rows.append(row_buttons)


    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)


    keyboard.inline_keyboard.append([InlineKeyboardButton(text='Играть', callback_data='start_game_tower',
                                                          icon_custom_emoji_id="5258508428212445001")])
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(text=f'Ставка: {amt_lbl}{cur_sfx}', callback_data='show_menu',
                             icon_custom_emoji_id="5258204546391351475"),
        InlineKeyboardButton(text=f'Мины: {tower_count}', callback_data='change_level',
                             icon_custom_emoji_id="5469654973308476699")
    ])
    keyboard.inline_keyboard.append(
        [InlineKeyboardButton(text='Назад', callback_data='show_menu', icon_custom_emoji_id="5258236805890710909")])

    return keyboard



async def start_tower_after_bett(message: types.Message, state: FSMContext):
    data = await state.get_data()
    amount = data.get("tower_bet_amount")
    if amount is None:
        await message.answer("Ошибка: ставка не найдена.")
        return

    try:
        amount = float(amount)
    except (TypeError, ValueError):
        await message.answer("Ошибка: некорректная сумма ставки.")
        return

    user_id = message.from_user.id
    chat_id = message.chat.id

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    display_balance = _amt_ctx(use_shrx, use_funs, balances, data.get("ucur", "usdt"))[0]
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))

    tower_count = int(data.get("tower_count", 1))
    multiplier_list = towermultipliers[tower_count]

    multiplier_string = " ➞ ".join(
        f"х{multiplier_list[i]}" for i in range(min(5, len(multiplier_list)))
    )

    text = (
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx}\n\n"
        f"{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{multiplier_string}</b></blockquote>\n\n"
        f"{EMOJI['money']} Баланс: {display_balance} {cur_emoji}</b>"
    )
    keyboard = create_tower_after_bet(amount, tower_count, multiplier_list, cur_sfx)

    menu_id = user_message_ids.get(user_id)
    if menu_id:
        try:
            await bot.edit_message_text(
                text=text, chat_id=chat_id, message_id=menu_id,
                reply_markup=keyboard, parse_mode="HTML"
            )
            return
        except Exception:
            pass

    try:
        await message.delete()
    except Exception:
        pass
    msg = await message.answer(
        text=text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )

    await _register_main_msg(user_id, msg.message_id)
    await state.update_data(
        game=msg.message_id,
        game_chat_id=msg.chat.id
    )


@dp.message(TowerStates.waiting_for_tower_amount)
async def process_tower_bet_input(message: types.Message, state: FSMContext):
    if not await is_bot_active():
        return
    user_id = message.from_user.id
    chat_id = message.chat.id

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    lo, hi = _cur_limits(use_shrx, use_funs)
    _, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="backk", icon_custom_emoji_id="5260342697075416641")]
        ]
    )

    amount = None
    if message.text:
        text = message.text.strip().replace(",", ".")
        text = "".join(ch for ch in text if ch.isdigit() or ch == ".")
        try:
            amount = float(text)
        except ValueError:
            amount = None

    if amount is None:
        await message.answer(
            f"<b>{EMOJI['krest']} Введите число от {lo}{cur_sfx} до {hi}{cur_sfx}</b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return

    if amount < lo or amount > hi:
        await message.answer(
            f"<b>{EMOJI['krest']} Ставка должна быть от {lo}{cur_sfx} до {hi}{cur_sfx}</b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return

    await state.update_data(tower_bet_amount=amount, dice_bet_amount=amount, mine_bet_amount=amount)

    try:
        await bot.delete_message(chat_id=message.chat.id, message_id=message.message_id)
    except Exception:
        pass



    await start_tower_after_bett(message, state)


    await state.set_state(None)


@dp.message(MinesStates.waiting_for_bet_amount)
async def process_bet_input(message: types.Message, state: FSMContext):
    if not await is_bot_active():
        return
    user_id = message.from_user.id
    chat_id = message.chat.id

    data = await state.get_data()
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    lo, hi = _cur_limits(use_shrx, use_funs)
    _, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))

    back_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отменить", callback_data="backk",
                                  icon_custom_emoji_id="5260342697075416641")]
        ]
    )

    amount = None
    if message.text:
        text = message.text.strip().replace(",", ".")
        text = "".join(ch for ch in text if ch.isdigit() or ch == ".")
        try:
            amount = float(text)
        except ValueError:
            amount = None

    if amount is None:
        await message.answer(
            f"<b>{EMOJI['krest']} Введите число от {lo}{cur_sfx} до {hi}{cur_sfx}</b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return

    if amount < lo or amount > hi:
        await message.answer(
            f"<b>{EMOJI['krest']} Ставка должна быть от {lo}{cur_sfx} до {hi}{cur_sfx}</b>",
            parse_mode="HTML",
            reply_markup=back_keyboard
        )
        return

    await state.update_data(mine_bet_amount=amount, dice_bet_amount=amount, tower_bet_amount=amount)

    try:
        await bot.delete_message(chat_id=chat_id, message_id=message.message_id)
    except Exception:
        pass

    await start_game_after_bet1(message, state)

    await state.set_state(None)


async def start_game_after_bet(message: types.Message, state: FSMContext):
    data = await state.get_data()
    chat_id = message.chat.id

    game_active = data.get("game_active", False)
    game_type = data.get("game_type")

    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    jaba_bet = float(data.get("jaba_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else (tower_bet if game_type == "tower" else jaba_bet)

    if game_active and bet_amount > 0:
        await _auto_cancel_stale_game(data.get("owner_id") or message.from_user.id, state)


    amount = data.get("mine_bet_amount")
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    user_id = data.get("owner_id") or message.from_user.id
    balances = await get_user_balance(user_id)
    display_balance = _amt_ctx(use_shrx, use_funs, balances, data.get("ucur", "usdt"))[0]
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))

    mine_count = data.get("mine_count", 3)

    if mine_count not in multipliers:
        await message.answer(f"Ошибка: Недопустимое значение mine_count: {mine_count}")
        return

    multiplier_list = multipliers[mine_count]
    start_index = 1
    num_to_show = min(5, len(multiplier_list) - start_index)
    multiplier_string = " ➞ ".join(
        [f"х{multiplier_list[i]:.2f}" for i in range(start_index, start_index + num_to_show)]
    )

    preview_text = f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx}\n\n{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{multiplier_string}</b></blockquote>\n\n{EMOJI['money']} Баланс: {display_balance} {cur_emoji}</b>"
    preview_kb = create_mine_keyboard(amount, mine_count, cur_sfx)
    try:
        await message.edit_text(preview_text, reply_markup=preview_kb, parse_mode='HTML')
    except Exception:
        try:
            await message.delete()
        except Exception:
            pass
        msg = await bot.send_message(chat_id=message.chat.id, text=preview_text, reply_markup=preview_kb, parse_mode='HTML')
        await _register_main_msg(user_id, msg.message_id)


async def handle_bet_jaba(message: types.Message, state: FSMContext):
    data = await state.get_data()


    game_active = data.get("game_active", False)
    game_type = data.get("game_type")
    game_message_id = data.get("game_message_id")

    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    jaba_bet = float(data.get("jaba_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else (tower_bet if game_type == "tower" else jaba_bet)

    if game_active and bet_amount > 0:
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )

        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"<b>{EMOJI['game']} Игра уже запущена\n\n"
                f"{EMOJI['eye']} Режим: {f'{EMOJI['bomb']} Мины' if game_type == 'mines' else f'{EMOJI['tower']} Башня'}\n\n"
                f"{EMOJI['money']} Ставка: {_amt_disp(bet_amount, data)}{_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]}\n\n"
                f"{EMOJI['voskl']} Хотите отменить игру и вернуть ставку?</b>"
            ),
            reply_to_message_id=game_message_id,
            reply_markup=cancel_keyboard,
            parse_mode='HTML'
        )
        return


    amount = data.get("jaba_bet_amount")
    balance = data.get("current_balance")  
    if balance is None:
        user_id = message.from_user.id
        user_balance = await get_user_balance(user_id)
        balance = user_balance['balance']

    jaba_count = data.get("jaba_count", 1)

    if jaba_count not in jabamultipliers:
        await message.answer(f"Ошибка: Недопустимое значение mine_count: {mine_count}")
        return

    multiplier_list = multipliers[mine_count]
    start_index = 1
    num_to_show = min(5, len(multiplier_list) - start_index)
    multiplier_string = " ➞ ".join(
        [f"х{multiplier_list[i]:.2f}" for i in range(start_index, start_index + num_to_show)]
    )

    await message.edit_text(
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]}\n\n{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{multiplier_string}</b></blockquote>\n\n{EMOJI['money']} Баланс: {_amt_disp(balance, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[0]}</b>",
        reply_markup=create_mine_keyboard(amount, mine_count, _cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]),
        parse_mode='HTML'
    )


async def start_game_after_bet1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    chat_id = message.chat.id
    data = await state.get_data()
    amount = data.get("mine_bet_amount")
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    balances = await get_user_balance(user_id)
    display_balance = _amt_ctx(use_shrx, use_funs, balances, data.get("ucur", "usdt"))[0]
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))
    mine_count = data.get("mine_count", 3) if data.get("mine_count") else 3
    if mine_count not in multipliers:
        await message.answer(f"Ошибка: Недопустимое значение mine_count: {mine_count}")
        return

    multiplier_list = multipliers[mine_count]

    start_index = 1

    num_to_show = min(5, len(multiplier_list) - start_index)
    multiplier_string = " ➞ ".join(
        [f"х{multiplier_list[i]:.2f}" for i in range(start_index, start_index + num_to_show)])

    text = (
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx}\n\n{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{multiplier_string}</b></blockquote>\n\n{EMOJI['money']} Баланс: {display_balance} {cur_emoji}</b>"
    )
    keyboard = create_mine_keyboard(amount, mine_count, cur_sfx)

    menu_id = user_message_ids.get(user_id)
    if menu_id:
        try:
            await bot.edit_message_text(
                text=text, chat_id=chat_id, message_id=menu_id,
                reply_markup=keyboard, parse_mode="HTML"
            )
            return
        except Exception:
            pass

    try:
        await message.delete()
    except Exception:
        pass
    msg = await bot.send_message(chat_id=chat_id, text=text, reply_markup=keyboard, parse_mode='HTML')
    await _register_main_msg(user_id, msg.message_id)


def create_mine_keyboard(amount, mine_count, cur_sfx=None):
    if cur_sfx is None:
        cur_sfx = "$"
    amt_lbl = fmt_amount(amount / USD_PER_STAR, False) if cur_sfx == EMOJI["stars"] else _fa(amount)
    grid_buttons = [
        [InlineKeyboardButton(text="\u200b", callback_data=f"mine_cell_{i * 5 + j}",
                              icon_custom_emoji_id="5884332803016891855") for j in range(5)]
        for i in range(5)
    ]

    row_6 = [InlineKeyboardButton(text="Играть", callback_data="start_game_mines",
                                  icon_custom_emoji_id="5258508428212445001")]
    row_7 = [
        InlineKeyboardButton(text=f"Ставка: {amt_lbl}{cur_sfx}", callback_data="show_bet",
                             icon_custom_emoji_id="5258204546391351475"),
        InlineKeyboardButton(text=f"Мины: {mine_count}", callback_data="change_mines",
                             icon_custom_emoji_id="5469654973308476699")
    ]
    row_8 = [InlineKeyboardButton(text="Назад", callback_data="show_bet", icon_custom_emoji_id="5258236805890710909")]

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            *grid_buttons,
            row_6,
            row_7,
            row_8
        ]
    )
    return keyboard


def format_large_number(num):
    if num >= 1000000:
        return f'{num / 1000000:.1f}M'
    elif num >= 1000:
        return f'{num / 1000:.1f}k'
    else:
        return str(num)




@dp.callback_query(lambda call: call.data == "change_mines")
async def handle_change_mines(callback: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        user_id = callback.from_user.id
        data = await state.get_data()

        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")

        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))

        if game_active and bet_amount > 0:
            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_bonus = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus + bet_amount, funs_balance=current_funs)
            else:
                await set_user_balance(user_id=user_id, balance=current_balance + bet_amount, bonusbalance=current_bonus, funs_balance=current_funs)

            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)
                except Exception as e:
                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass

                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0
                )

            await callback.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
        else:
            await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return

    current_state = await state.get_state()

    if current_state == MinesStates.in_game:
        await callback.answer(
            "Пожалуйста, закончите текущую игру или дождитесь ее начала, прежде чем менять количество мин.",
            show_alert=True,
        )
        return

    data = await state.get_data()
    amount = data.get("mine_bet_amount", 0)
    mine_count = data.get("mine_count", 3)

    if callback.data == "ignore":
        await callback.answer("Выберите количество мин от 2 до 24", show_alert=True)
        return

    multipliers_list = multipliers.get(mine_count, [])
    multipliers_str = " ➞ ".join([f"х{m:.2f}" for m in multipliers_list[1:]])

    message_text = (
        f"<b>{EMOJI['bomb']} Выберите количество\n\n"
        f"Выбрано — {mine_count} {EMOJI['bomb']}\n\n"
        f"{EMOJI['rocket2']} Множители:\n<blockquote>{multipliers_str}</blockquote></b>"
    )

    min_buttons = []

    first_row = [InlineKeyboardButton(text="X", callback_data="ignore")]
    for num in range(2, 7):
        btn_text = f"{num} 💣" if num == mine_count else str(num)
        first_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(first_row)

    second_row = []
    for num in range(7, 13):
        btn_text = f"{num} 💣" if num == mine_count else str(num)
        second_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(second_row)

    third_row = []
    for num in range(13, 19):
        btn_text = f"{num} 💣" if num == mine_count else str(num)
        third_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(third_row)

    fourth_row = []
    for num in range(19, 25):
        btn_text = f"{num} 💣" if num == mine_count else str(num)
        fourth_row.append(InlineKeyboardButton(text=btn_text, callback_data=f"set_mines_{num}"))
    min_buttons.append(fourth_row)

    back_button = [InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}",
                                        icon_custom_emoji_id="5258236805890710909")]
    min_buttons.append(back_button)

    keyboard = InlineKeyboardMarkup(inline_keyboard=min_buttons)

    await callback.message.edit_text(message_text, reply_markup=keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data.startswith("set_level_"))
async def handle_set_level(callback: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    data = await state.get_data()


    if data.get("tower_active", False):
        await callback.answer(
            "Пожалуйста, завершите текущую игру или дождитесь ее окончания, прежде чем менять уровень сложности!",
            show_alert=True,
        )
        return


    level_str = callback.data.rsplit("_", 1)[-1]
    try:
        selected_level = int(level_str)
    except ValueError:
        await callback.answer()  
        return


    if not (1 <= selected_level <= 4):
        await callback.answer("Недопустимый уровень.", show_alert=True)
        return


    await state.update_data(tower_count=selected_level)


    amount = float(data.get("tower_bet_amount", 0))


    multiplier_list = towermultipliers.get(selected_level, [])

    multipliers_str = " ➞ ".join(f"x{multiplier:.2f}" for multiplier in multiplier_list[1:]) if len(
        multiplier_list) > 1 else "—"


    levels_row = []
    for i in range(1, 5):
        if i == selected_level:
            button_text = f"{i} 🔥"
        else:
            button_text = str(i)
        levels_row.append(InlineKeyboardButton(text=button_text, callback_data=f"set_level_{i}"))

    back_row = [
        InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}",
                             icon_custom_emoji_id="5258236805890710909")
    ]

    markup = InlineKeyboardMarkup(inline_keyboard=[levels_row, back_row])

    await callback.message.edit_text(
        (
            f"<b>{EMOJI['bomb']} Выберите количество\n\n"
            f"Выбрано — {selected_level} {EMOJI['bomb']}\n\n"
            f"{EMOJI['rocket2']} Множители:\n<blockquote><b>{multipliers_str}</b></blockquote></b>"
        ),
        reply_markup=markup,
        parse_mode='HTML'
    )

    await callback.answer()


@dp.callback_query(lambda call: call.data == "change_level")
async def handle_change_level(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():

        user_id = callback.from_user.id
        data = await state.get_data()

        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")


        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))




        if game_active:

            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_bonus = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus + bet_amount, funs_balance=current_funs)
            else:
                new_balance = current_balance + bet_amount
                await set_user_balance(user_id=user_id, balance=new_balance, bonusbalance=current_bonus, funs_balance=current_funs)



            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)

                except Exception as e:

                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass


                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0
                )

            await callback.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
            return
        else:
            await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return

    current_state = await state.get_state()
    data = await state.get_data()


    if data.get("game_active", False):
        await callback.answer(text="❗ Сначала завершите текущую игру в Башне!", show_alert=True)
        return


    amount = float(data.get("tower_bet_amount", 0))
    tower_count = int(data.get("tower_count", 1))

    if tower_count < 1 or tower_count > 4:
        tower_count = 1


    multiplier_list = towermultipliers.get(tower_count, [])
    multipliers_str = " ➞ ".join(f"x{multiplier:.2f}" for multiplier in multiplier_list[1:]) if len(
        multiplier_list) > 1 else "—"

    message_text = (
        f"<b>{EMOJI['bomb']} Выберите уровень сложности\n\n"
        f"Выбрано — <u>{tower_count}</u> {EMOJI['bomb']}\n\n"
        f"{EMOJI['rocket2']} Множители:\n<blockquote><b>{multipliers_str}</b></blockquote>\n\n</b>"
    )


    levels_row = []
    for i in range(1, 5):

        button_text = f"{i} 🔥" if i == tower_count else str(i)
        levels_row.append(InlineKeyboardButton(text=button_text, callback_data=f"set_level_{i}"))


    back_button = [InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}",
                                        icon_custom_emoji_id="5258236805890710909")]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        levels_row,
        back_button
    ])

    await callback.message.edit_text(message_text, reply_markup=keyboard, parse_mode='HTML')
    await callback.answer()  


@dp.callback_query(F.data.startswith("show_") & ~F.data.startswith("show_menu"))
async def handle_show_game(callback_query: types.CallbackQuery, state: FSMContext):
    game = callback_query.data[len("show_"):]

    if game == "bet":
        await show_game_menu_mines(callback_query, state)
        return
    if game == "keno":
        await show_game_menu_keno(callback_query, state)
        return

    if not await is_bot_active():
        if game == "collector":
            await refund_collector_on_tech_works(callback_query, state)
        else:
            await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    builder = _SHOW_BUILDERS.get(game)
    if builder is not None:
        bet_state, extra = builder
        await state.update_data(**extra)
        await state.set_state(bet_state)
        text, keyboard = await build_bet_menu(game, callback_query.from_user.id, state)
        try:
            await callback_query.message.delete()
        except Exception:
            pass
        msg = await callback_query.message.answer(text=text, parse_mode="HTML", reply_markup=keyboard)
        await _register_main_msg(callback_query.from_user.id, msg.message_id)
        await state.update_data(previous_message_id=msg.message_id)
        return

    cfg = _SHOW_AMOUNT_GAMES.get(game)
    if cfg is None:
        await callback_query.answer()
        return

    if cfg.get("check_active"):
        data = await state.get_data()
        collector = data.get("collector")
        if collector and collector.get("active"):
            bank = calculate_collector_bank(
                collector["amount"],
                collector["shells"],
                collector["stars"],
                collector["anchors"]
            )
            if bank > 0:
                await callback_query.answer(
                    "❗ У вас есть активная игра с банком\n\nСначала закончите игру",
                    show_alert=True
                )
                return

    user_id = callback_query.from_user.id
    menu_game = "keno" if game == "kenoo" else game
    await state.set_state(cfg["state"])
    text, keyboard = await build_bet_menu(menu_game, user_id, state)
    try:
        await callback_query.message.delete()
    except Exception:
        pass
    msg = await callback_query.message.answer(text=text, parse_mode="HTML", reply_markup=keyboard)
    await _register_main_msg(user_id, msg.message_id)

    update = {"current_mode": cfg["current_mode"], "choice": None, "previous_message_id": msg.message_id}
    await state.update_data(**update)


async def show_game_menu_keno(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    data = await state.get_data()
    balances = await get_user_balance(user_id)
    amount = data.get("dice_bet_amount", 0)
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    _cur_e, _cur_s = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))
    if use_funs:
        bal = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        bal = float(balances.get("shrx_balance", 0) or 0)
    else:
        bal = float(balances.get("balance", 0))

    user_data = user_selections.get(user_id, {"numbers": [], "level": "low"})
    selected = user_data.get("numbers", [])
    num_chosen = len(selected)

    level_key = user_data.get("level", data.get("keno_level", "low"))
    level_names = {
        "low": f"Низкий {EMOJI['low']}",
        "medium": f"Средний {EMOJI['medium']}",
        "high": f"Высокий {EMOJI['high']}"
    }
    selected_level_name = level_names.get(level_key, f"Низкий {EMOJI['low']}")

    message_text = (
        f"<b>{EMOJI['keno']} Кено</b>\n\n"
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{_cur_s}</b>\n\n"
        f"Выбрано чисел — <b>{num_chosen}</b>\n"
        f"Уровень риска — <b>{selected_level_name}</b>\n\n"
    )

    if num_chosen > 0:
        chosen_text = ", ".join(map(str, selected))
        message_text += f"Числа — <b>{chosen_text}</b>\n\n"

    message_text += f"<b>{EMOJI['money']} Баланс: {_amt_disp(bal, data)}{_cur_s}</b>"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"Играть • {_amt_disp(amount, data)}{_cur_s}", callback_data=f"keno_{amount}",
                                 icon_custom_emoji_id="5258508428212445001")
        ],
        [
            InlineKeyboardButton(text="Числа", callback_data="keno_choose", icon_custom_emoji_id="5226513232549664618"),
            InlineKeyboardButton(text="Риск", callback_data="keno_level", icon_custom_emoji_id="5999357413092756455")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="show_kenoo", icon_custom_emoji_id="5258236805890710909"),
        ]
    ])

    await callback_query.message.edit_text(
        text=message_text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )


async def show_game_menu_mines(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        user_id = callback_query.from_user.id
        data = await state.get_data()
        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")

        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))

        if game_active and bet_amount > 0:
            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_bonus = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus + bet_amount, funs_balance=current_funs)
            else:
                new_balance = current_balance + bet_amount
                await set_user_balance(user_id=user_id, balance=new_balance, bonusbalance=current_bonus, funs_balance=current_funs)
            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)
                except Exception as e:
                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass

            await state.update_data(
                game_active=False,
                game_message_id=None,
                game_chat_id=None,
                owner_id=None,
                mine_bet_amount=0,
                tower_bet_amount=0,
                jaba_bet_amount=0
            )

            await callback_query.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
            return
        else:
            await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return

    current_state = await state.get_state()

    if current_state == MinesStates.in_game:
        await callback_query.answer(
            "Пожалуйста, закончите текущую игру, прежде чем менять сумму ставки.",
            show_alert=True,
        )
        return

    user_id = callback_query.from_user.id

    await state.update_data(current_mode="mines")

    text, keyboard = await build_bet_menu("mines", user_id, state)

    try:
        msg = await callback_query.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    except Exception:
        try:
            await callback_query.message.delete()
        except Exception:
            pass
        msg = await callback_query.message.answer(text, parse_mode="HTML", reply_markup=keyboard)
    await _register_main_msg(callback_query.from_user.id, msg.message_id)
    await state.update_data(game_message_id=None)
    await state.set_state(MinesStates.waiting_for_bet_amount)


async def refund_collector_on_tech_works(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    data = await state.get_data()
    collector = data.get("collector")

    bank = 0.0
    if collector and collector.get("active"):
        bank = calculate_collector_bank(
            collector["amount"],
            collector["shells"],
            collector["stars"],
            collector["anchors"]
        )

    if collector and collector.get("active") and bank > 0:
        user_data = await get_user_balance(user_id)
        current_balance = float(user_data.get('balance', 0.0))
        current_bonus = float(user_data.get('shrx_balance', 0.0))

        new_balance = current_balance + bank

        await set_user_balance(
            user_id=user_id,
            balance=new_balance,
            bonusbalance=current_bonus
        )

        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")
        if game_message_id and game_chat_id:
            try:
                await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)
            except Exception as e:
                print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                pass

        await state.update_data(
            collector=None,
            game_active=False,
            game_message_id=None,
            game_chat_id=None,
            owner_id=None,
            mine_bet_amount=0,
            tower_bet_amount=0,
            jaba_bet_amount=0
        )

        await callback_query.message.answer(
            f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bank, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
            parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                inline_keyboard=[
                    [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                icon_custom_emoji_id="5257963315258204021")]
                ]
            )
        )
        return
    else:
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return


_SHOW_BUILDERS = {
    "dice": (BetChoice.ENTERING_CUSTOM_AMOUNT, {"choice": None}),
    "football": (BetChoice.FOOTBALL_CUSTOM_AMOUNT, {"choice": None}),
    "basketball": (BetChoice.BASKETBALL_CUSTOM_AMOUNT, {"choice": None}),
    "darts": (BetChoice.DARTS_CUSTOM_AMOUNT, {"choices": []}),
    "bowling": (BetChoice.BOWLING_CUSTOM_AMOUNT, {"choices": []}),
}

_SHOW_AMOUNT_GAMES = {
    "twist": {
        "state": BetChoice.TWIST_CUSTOM_AMOUNT,
        "emoji": EMOJI["twist"],
        "title": "Твист - Собери как можно больше сердец!",
        "current_mode": "twist",
    },
    "russianroulete": {
        "state": BetChoice.RUSSIANROULETE_CUSTOM_AMOUNT,
        "emoji": EMOJI["pistolet"],
        "title": "Русская Рулетка — Проверь свою удачу в опасной игре!",
        "current_mode": "russianroulete",
    },
    "collector": {
        "state": BetChoice.COLLECTOR_CUSTOM_AMOUNT,
        "emoji": EMOJI["collector"],
        "title": "Коллектор - Собери топовую комбинацию, не проиграв!",
        "current_mode": "collector",
        "check_active": True,
    },
    "kenoo": {
        "state": BetChoice.KENO_CUSTOM_AMOUNT,
        "emoji": EMOJI["keno"],
        "title": "Кено - Угадай как можно больше чисел!",
        "current_mode": "keno",
        "use_message_id": True,
    },
    "fishing": {
        "state": BetChoice.FISHING_CUSTOM_AMOUNT,
        "emoji": EMOJI["fishing"],
        "title": "Рыбалка — Удастся ли тебе наловить дорогой рыбки?",
        "current_mode": "fishing",
        "use_message_id": True,
    },
}


@dp.callback_query(lambda call: call.data == "noop")
async def noop_callback(callback: types.CallbackQuery):
    await callback.answer()  


@dp.callback_query(lambda call: call.data.startswith("start_game"))
async def handle_start_game(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    data_parts = callback_query.data.split("_")
    if len(data_parts) < 3:
        await callback_query.answer("Некорректный вызов игры.", show_alert=True)
        return
    game_type = data_parts[-1]  

    if game_type == "mines":
        await handle_start_mines(callback_query, state)
    elif game_type == "dice":
        await handle_start_dice(callback_query, state)
    elif game_type == "tower":
        await handle_start_tower(callback_query, state)
    elif game_type == "jaba":
        await handle_start_jaba(callback_query, state)
    else:
        await callback_query.answer("Неизвестный тип игры.", show_alert=True)


async def handle_start_tower(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    amount = data.get("tower_bet_amount")
    tower_count = data.get("tower_count", 1)
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances["balance"]
    shrx_balance = balances["shrx_balance"]
    funs_balance = balances.get("funs_balance", 0) or 0

    if use_funs:
        if funs_balance < amount:
            await callback_query.answer("❌ Недостаточно средств.", show_alert=True)
            return
    elif use_shrx:
        if shrx_balance < amount:
            await callback_query.answer("❌ Недостаточно средств.", show_alert=True)
            return
    else:
        if balance < amount:
            await callback_query.answer("❌ Недостаточно средств.", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    game_active = data.get("game_active", False)
    game_type = data.get("game_type")
    game_message_id = data.get("game_message_id")
    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    jaba_bet = float(data.get("jaba_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else (tower_bet if game_type == "tower" else jaba_bet)
    if game_active and bet_amount > 0:
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )
        mode_text = f"{EMOJI['bomb']} Мины" if game_type == "mines" else f"{EMOJI['tower']} Башня"
        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"<b>{EMOJI['game']} Игра уже запущена\n\n"
                f"{EMOJI['eye']} Режим: {mode_text}\n\n"
                f"{EMOJI['money']} Ставка: {_amt_disp(bet_amount, data)}{_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]}\n\n"
                f"{EMOJI['voskl']} Хотите отменить игру и вернуть ставку?</b>"
            ),
            reply_to_message_id=game_message_id,
            reply_markup=cancel_keyboard,
            parse_mode='HTML'
        )
        return

    state_data = await play_session_core(
        game="tower",
        user_id=user_id,
        chat_id=chat_id,
        first_name=callback_query.from_user.first_name or "",
        last_name=callback_query.from_user.last_name or "",
        amount=amount,
        state=state,
        tower_count=tower_count,
        game_mode="button"
    )

    await session_start_commit(
        game="tower",
        update=callback_query,
        state=state,
        state_data=state_data,
        amount=amount,
        game_mode="button"
    )

@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("башня", "tower"))
async def handle_text_tower(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    chat_id = message.chat.id
    args = message.text.split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0].lower())
    if len(args) < 2:
        await message.reply("<b>❌ Укажите сумму ставки. Пример: <code>башня 1.5</code>\nшбашня — SHARX, фбашня — FUNS</b>", parse_mode="HTML")
        return
    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("<b>❌ Некорректная сумма ставки.</b>", parse_mode="HTML")
        return
    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
    tower_count = 1
    if len(args) >= 3:
        try:
            tower_count = max(1, min(5, int(args[2])))
        except ValueError:
            pass
    data = await state.get_data()
    balances = await get_user_balance(user_id)
    if use_funs:
        check_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        check_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        check_balance = float(balances.get("balance", 0) or 0)
    if check_balance < amount:
        _, cur_sfx = _cur_emoji_sfx(use_shrx, use_funs)
        await message.reply(f"<b>❌ Недостаточно средств для ставки.</b>", parse_mode="HTML")
        return
    if amount <= 0:
        await message.reply("<b>❌ Укажите сумму ставки.</b>", parse_mode="HTML")
        return
    await state.update_data(tower_bet_amount=amount, tower_count=tower_count, game_mode="text", owner_id=user_id, use_shrx=use_shrx, use_funs=use_funs)

    game_active = data.get("game_active", False)
    game_type = data.get("game_type")
    game_message_id = data.get("game_message_id")
    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    jaba_bet = float(data.get("jaba_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else (tower_bet if game_type == "tower" else jaba_bet)
    if game_active and bet_amount > 0:
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )
        mode_text = f"{EMOJI['bomb']} Мины" if game_type == "mines" else f"{EMOJI['tower']} Башня"
        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"<b>{EMOJI['game']} Игра уже запущена\n\n"
                f"{EMOJI['eye']} Режим: {mode_text}\n\n"
                f"{EMOJI['money']} Ставка: {_amt_disp(bet_amount, data)}{_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]}\n\n"
                f"{EMOJI['voskl']} Хотите отменить игру и вернуть ставку?</b>"
            ),
            reply_to_message_id=game_message_id,
            reply_markup=cancel_keyboard,
            parse_mode='HTML'
        )
        return

    state_data = await play_session_core(
        game="tower",
        user_id=user_id,
        chat_id=chat_id,
        first_name=message.from_user.first_name or "",
        last_name=message.from_user.last_name or "",
        amount=amount,
        state=state,
        tower_count=tower_count,
        game_mode="text"
    )

    await session_start_commit(
        game="tower",
        update=message,
        state=state,
        state_data=state_data,
        amount=amount,
        game_mode="text"
    )
async def handle_start_mines(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    data = await state.get_data()
    amount = float(data.get("mine_bet_amount", 0))
    mine_count = int(data.get("mine_count", 3))
    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)

    balances = await get_user_balance(user_id)
    balance = balances["balance"]
    shrx_balance = balances.get("shrx_balance", 0)
    funs_balance = balances.get("funs_balance", 0) or 0

    if use_funs:
        if funs_balance < amount:
            await callback_query.answer("Недостаточно средств для ставки", show_alert=True)
            return
    elif use_shrx:
        if shrx_balance < amount:
            await callback_query.answer("Недостаточно средств для ставки", show_alert=True)
            return
    else:
        if balance < amount:
            await callback_query.answer("Недостаточно средств для ставки", show_alert=True)
            return

    if amount is None or amount <= 0:
        return

    game_active = data.get("game_active", False)
    game_type = data.get("game_type")
    game_message_id = data.get("game_message_id")
    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    jaba_bet = float(data.get("jaba_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else (tower_bet if game_type == "tower" else jaba_bet)
    if game_active and bet_amount > 0:
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )
        mode_text = f"{EMOJI['bomb']} Мины" if game_type == "mines" else f"{EMOJI['tower']} Башня"
        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"<b>{EMOJI['game']} Игра уже запущена\n\n"
                f"{EMOJI['eye']} Режим: {mode_text}\n\n"
                f"{EMOJI['money']} Ставка: {_amt_disp(bet_amount, data)}{_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]}\n\n"
                f"{EMOJI['voskl']} Хотите отменить игру и вернуть ставку?</b>"
            ),
            reply_to_message_id=game_message_id,
            reply_markup=cancel_keyboard,
            parse_mode='HTML'
        )
        return

    await state.update_data(game_mode="button")

    state_data = await play_session_core(
        game="mines",
        user_id=user_id,
        chat_id=chat_id,
        first_name=callback_query.from_user.first_name or "",
        last_name=callback_query.from_user.last_name or "",
        amount=amount,
        state=state,
        mine_count=mine_count,
        game_mode="button"
    )

    await session_start_commit(
        game="mines",
        update=callback_query,
        state=state,
        state_data=state_data,
        amount=amount,
        game_mode="button"
    )

@dp.message(lambda m: m.text and parse_text_prefix(m.text.lower().split()[0])[0] in ("мины", "мин", "mines", "mine"))
async def handle_mines_regex(message: types.Message, state: FSMContext):
    if not await is_bot_active():
        await message.reply("<b>⚠️ Бот временно остановлен на тех. работы. Попробуйте позже.</b>", parse_mode="HTML")
        return
    args = message.text.split()
    game_word, use_shrx, use_funs = parse_text_prefix(args[0].lower())
    if len(args) < 2:
        await message.reply("<b>❌ Укажите сумму ставки. Пример: <code>мин 1.5</code>\nшмин — SHARX, фмин — FUNS</b>", parse_mode="HTML")
        return
    try:
        amount = float(args[1].replace(",", "."))
    except ValueError:
        await message.reply("<b>❌ Некорректная сумма ставки.</b>", parse_mode="HTML")
        return
    amount = await resolve_bet_amount(message, amount, use_shrx, use_funs)
    if amount is None:
        return
    mine_count = 3
    if len(args) >= 3:
        try:
            mine_count = max(1, min(24, int(args[2])))
        except ValueError:
            pass
    user_id = message.from_user.id
    chat_id = message.chat.id

    data = await state.get_data()
    balances = await get_user_balance(user_id)
    if use_funs:
        check_balance = float(balances.get("funs_balance", 0) or 0)
    elif use_shrx:
        check_balance = float(balances.get("shrx_balance", 0) or 0)
    else:
        check_balance = float(balances.get("balance", 0) or 0)
    if check_balance < amount:
        await message.reply("<b>❌ Недостаточно средств для ставки.</b>", parse_mode="HTML")
        return
    if amount <= 0:
        return

    await state.update_data(mine_bet_amount=amount, mine_count=mine_count, game_mode="text", owner_id=user_id, use_shrx=use_shrx, use_funs=use_funs)

    data = await state.get_data()
    game_active = data.get("game_active", False)
    game_type = data.get("game_type")
    game_message_id = data.get("game_message_id")
    mine_bet = float(data.get("mine_bet_amount", 0) or 0)
    tower_bet = float(data.get("tower_bet_amount", 0) or 0)
    jaba_bet = float(data.get("jaba_bet_amount", 0) or 0)
    bet_amount = mine_bet if game_type == "mines" else (tower_bet if game_type == "tower" else jaba_bet)
    if game_active and bet_amount > 0:
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Отменить игру и вернуть ставку", callback_data="cancel_game",
                                      icon_custom_emoji_id="5260342697075416641")]
            ]
        )
        mode_text = f"{EMOJI['bomb']} Мины" if game_type == "mines" else f"{EMOJI['tower']} Башня"
        await bot.send_message(
            chat_id=chat_id,
            text=(
                f"<b>{EMOJI['game']} Игра уже запущена\n\n"
                f"{EMOJI['eye']} Режим: {mode_text}\n\n"
                f"{EMOJI['money']} Ставка: {_amt_disp(bet_amount, data)}{_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get('ucur', 'usdt'))[1]}\n\n"
                f"{EMOJI['voskl']} Хотите отменить игру и вернуть ставку?</b>"
            ),
            reply_to_message_id=game_message_id,
            reply_markup=cancel_keyboard,
            parse_mode='HTML'
        )
        return

    state_data = await play_session_core(
        game="mines",
        user_id=user_id,
        chat_id=chat_id,
        first_name=message.from_user.first_name or "",
        last_name=message.from_user.last_name or "",
        amount=amount,
        state=state,
        mine_count=mine_count,
        game_mode="text"
    )

    await session_start_commit(
        game="mines",
        update=message,
        state=state,
        state_data=state_data,
        amount=amount,
        game_mode="text"
    )

@dp.callback_query(lambda call: call.data.startswith("mine_cell_"))
async def handle_mine_cell(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():

        user_id = callback.from_user.id
        data = await state.get_data()

        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")


        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))




        if game_active:

            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_bonus = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus + bet_amount, funs_balance=current_funs)
            else:
                new_balance = current_balance + bet_amount
                await set_user_balance(user_id=user_id, balance=new_balance, bonusbalance=current_bonus, funs_balance=current_funs)



            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)

                except Exception as e:

                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass


                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0
                )

            await callback.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
            return
        else:
            await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return


    current_time = time.time()


    state_data = await state.get_data()
    last_click_time = state_data.get("last_mine_click_time", 0)

    if current_time - last_click_time < 0.8:  
        await callback.answer("⏳ Не так быстро!", show_alert=False)
        return


    await state.update_data(last_mine_click_time=current_time)

    data = await state.get_data()
    user_id = callback.from_user.id
    owner_id = data.get("owner_id")
    game_active = data.get("game_active", False)
    game_mode = data.get("game_mode", "button")


    if not game_active:
        await callback.answer("Игра уже завершена", show_alert=True)
        return


    if owner_id and user_id != owner_id:

        await callback.answer("Это не ваша игра!", show_alert=True)
        return

    await callback.answer()  

    amount = float(data.get("mine_bet_amount", 0))
    symbols = data.get("symbols")
    message_id = data.get("game_message_id")
    message_chat_id = data.get("game_chat_id")
    mine_count = int(data.get("mine_count", 3))
    multipliers_position = int(data.get("multipliers_position", 0))
    game_mode = data.get("game_mode", "button")  


    try:
        balances = await get_user_balance(user_id)
        balance = float(balances.get("balance", 0.0))
        shrx_balance = float(balances.get("shrx_balance", 0.0))
        funs_balance = float(balances.get("funs_balance", 0) or 0)
    except Exception as e:
        print("Ошибка получения баланса пользователя:", e)
        balance = 0.0
        shrx_balance = 0.0
        funs_balance = 0.0

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))

    if use_funs:
        display_balance = funs_balance
    elif use_shrx:
        display_balance = shrx_balance
    else:
        display_balance = balance

    if not symbols:
        await callback.answer("ந��諠 �訡��. ��筨� ����� ����.", show_alert=True)
        return


    revealed = set(data.get("revealed", []) or [])
    index = int(callback.data.split("_")[-1])

    if index in revealed:
        return


    revealed.add(index)


    ID_EMOJI_BOMB = "6001197209578639333"  
    ID_EMOJI_GEM = "5431647832748612816"  
    ID_EMOJI_EMPTY = "5884332803016891855"  



    new_board = []
    for i in range(5):
        row_buttons = []
        for j in range(5):
            cell_idx = i * 5 + j



            if cell_idx == index or cell_idx in revealed:


                if symbols[cell_idx] == -1:
                    emoji_id = ID_EMOJI_BOMB
                elif symbols[cell_idx] == 1:
                    emoji_id = ID_EMOJI_GEM
                else:
                    emoji_id = ID_EMOJI_EMPTY



                button = InlineKeyboardButton(
                    text="\u200b",  
                    callback_data=f"mine_cell_{cell_idx}",
                    icon_custom_emoji_id=emoji_id
                )

            else:


                button = InlineKeyboardButton(
                    text="\u200b",
                    callback_data=f"mine_cell_{cell_idx}", icon_custom_emoji_id="5884332803016891855"
                )

            row_buttons.append(button)
        new_board.append(row_buttons)


    current_multiplier = 1.0
    current_win = amount
    earned_xp = 0
    bonus_percent = 0
    bonus_amount = 0
    diamonds_found = 0
    total_diamonds = 0
    

    async def _send_to_channel_mines(is_win_game, win_amount, is_full_win=False):
        """Отправляет результат игры в канал"""
        if not CHANNEL_ID:
            return
        try:

            total_diamonds = sum(1 for s in symbols if s == 1)
            diamonds_found = sum(1 for idx in revealed if symbols[idx] == 1)


            channel_board = []
            for i in range(5):
                row_buttons = []
                for j in range(5):
                    cell_idx = i * 5 + j
                    if symbols[cell_idx] == -1:
                        if cell_idx == index and not is_win_game:
                            text = "💥"
                        else:
                            text = "💣"
                    elif symbols[cell_idx] == 1:
                        if cell_idx in revealed:
                            text = "✅"
                        else:
                            text = "💎"
                    else:
                        text = "ㅤ"
                    row_buttons.append(InlineKeyboardButton(text=text, callback_data="ignore"))
                channel_board.append(row_buttons)


            channel_board.append([
                InlineKeyboardButton(
                    text="🎲 Сделать ставку",
                    url="https://t.me/SharkWinRobot?start=deposit"
                )
            ])
            channel_keyboard = InlineKeyboardMarkup(inline_keyboard=channel_board)


            row_data = await get_user_full(user_id)

            if row_data:
                balance_db, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name, last_name = row_data
                if reg_date:
                    registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                    days = (datetime.now() - registration_date).days
                else:
                    days = 0
            else:
                balance_db = bonusbalance = league = wins = games = bets = winrate = xp = 0
                first_name = last_name = None
                days = 0




            current_xp = xp
            current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
                current_xp)
            current_league_display = get_league_display_name(current_league_key)
            current_league_emoji = get_league_emoji(current_league_key)


            if first_name:
                if last_name:
                    display_name = f"{first_name} {last_name}"
                else:
                    display_name = first_name
            else:
                display_name = "Аноним"


            if is_win_game:
                if is_full_win:
                    result_line = f"💎 Победа (+{_amt_disp(win_amount, data)}{cur_sfx})"  
                else:
                    result_line = f"✅ Победа (+{_amt_disp(win_amount, data)}{cur_sfx})"  
                footer_lines = [
                    "✨ Выигрыш зачислен на счёт "
                    "<a href='https://t.me/SharkWinRobot'>SharkWin!</a>",
                    "🍀 Желаем удачи в следующих ставках!"
                ]
            else:
                result_line = f"💥 Проигрыш ({_amt_disp(amount, data)}{cur_sfx})"
                footer_lines = [
                    "🍀 Желаем удачи в следующих ставках!"
                ]

            xp_text = f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP"


            footer_text = (
                    "<blockquote><i>"
                    + "\n".join(footer_lines) +
                    "</i></blockquote>"
            )

            multipliers_for_mines = multipliers.get(mine_count, [])
            if multipliers_for_mines and multipliers_position < len(multipliers_for_mines):
                current_multiplier = multipliers_for_mines[multipliers_position]
            else:
                current_multiplier = multipliers_for_mines[-1] if multipliers_for_mines else 1.0

            channel_text = (
                "<b>"
                f"👤 Игрок: {display_name}\n"
                f"<blockquote><b>⤷🏆 Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</b></blockquote>\n\n"
                f"💸 Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} ➜ {_amt_disp(win_amount, data)}{cur_sfx}\n\n"
                f"🚀 Результат игры:\n"
                f"<blockquote>"
                f"{result_line}\n"
                f"{xp_text}"
                f"</blockquote>\n\n"
                f"💣 Мины • {mine_count} | {diamonds_found} {EMOJI['usdt']} из {total_diamonds} {EMOJI['usdtt']}\n\n"
                f"{footer_text}"
                "</b>"
            )


            gif_to_send = WIN_GIF if is_win_game else LOSE_GIF

            await send_session_to_channel(
                animation=gif_to_send,
                caption=channel_text,
                reply_markup=channel_keyboard
            )
        except Exception as e:
            print(f"Ошибка при отправке результата в канал: {e}")


    if symbols[index] == -1:


        ID_EMOJI_BOMB = "6001197209578639333"  
        ID_EMOJI_BOMB_OPENED = "5276032951342088188"  
        ID_EMOJI_GEM_CLOSED = "5345889288741461772"  
        ID_EMOJI_GEM_OPENED = "5431647832748612816"  
        ID_EMOJI_EMPTY = "5260416304224936047"  


        final_reveal = []
        for i in range(5):
            row = []
            for j in range(5):
                cell_idx = i * 5 + j
                emoji_id = None  

                if symbols[cell_idx] == -1:


                    if cell_idx == index:
                        emoji_id = ID_EMOJI_BOMB_OPENED  
                    else:
                        emoji_id = ID_EMOJI_BOMB  

                elif symbols[cell_idx] == 1:

                    if cell_idx in revealed:
                        emoji_id = ID_EMOJI_GEM_OPENED
                    else:
                        emoji_id = ID_EMOJI_GEM_CLOSED

                else:

                    emoji_id = ID_EMOJI_EMPTY



                button = InlineKeyboardButton(
                    text="\u200b",
                    callback_data="ignore",
                    icon_custom_emoji_id=emoji_id
                )
                row.append(button)
            final_reveal.append(row)


        final_keyboard_buttons = []
        if game_mode != "text":
            final_keyboard_buttons = [
                [InlineKeyboardButton(text="Играть", callback_data="start_game_mines",
                                      icon_custom_emoji_id="5258508428212445001")],
                [
                    InlineKeyboardButton(text=f"Ставка: {_amt_disp(amount, data)}{cur_sfx}", callback_data="show_bet",
                                         icon_custom_emoji_id="5258204546391351475"),
                    InlineKeyboardButton(text=f"Мины: {mine_count}", callback_data="change_mines",
                                         icon_custom_emoji_id="5469654973308476699")
                ],
                [InlineKeyboardButton(text="Назад", callback_data="show_bet",
                                      icon_custom_emoji_id="5258236805890710909")]
            ]
        final_keyboard = InlineKeyboardMarkup(inline_keyboard=[*final_reveal, *final_keyboard_buttons])


        try:
            await save_game_results(
                user_id=user_id,
                bet_amount=amount,
                is_win=False,
                bonus_used=False,
                coefficient=0,
                use_shrx=use_shrx,
                use_funs=use_funs,
                settle=False  
            )
        except Exception as e:
            print("Ошибка при записи поражения в БД:", e)


        first_name, last_name = await get_user_names(user_id)
        earned_xp = await add_user_xp(user_id, amount, first_name, last_name) if not use_shrx and not use_funs else 0
        await check_league_promotions(user_id, bot)


        total_diamonds = sum(1 for s in symbols if s == 1)
        diamonds_found = sum(1 for idx in revealed if symbols[idx] == 1)


        await _send_to_channel_mines(is_win_game=False, win_amount=0)
        multipliers_for_mines = multipliers.get(mine_count, [])
        if multipliers_for_mines and multipliers_position < len(multipliers_for_mines):
            current_multiplier = multipliers_for_mines[multipliers_position]
        else:
            current_multiplier = multipliers_for_mines[-1] if multipliers_for_mines else 1.0


        result_text = (
            "<b>"
            f"{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} {EMOJI['right']} 0{cur_sfx}ㅤㅤㅤㅤㅤㅤㅤ\n\n"
            f"{EMOJI['rocket2']} Результат игры:\n"
            f"<blockquote><b>{EMOJI['krest']} Проигрыш ({_amt_disp(amount, data)}{cur_sfx})\n{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)}  XP</b></blockquote>\n\n"
            f"{EMOJI['bomb']} Мины · {mine_count} | {diamonds_found} {EMOJI['usdt']} из {total_diamonds} {EMOJI['usdtt']}\n\n"
            f"{EMOJI['money']} Баланс: {_amt_disp(display_balance, data)} {cur_emoji}"
            "</b>"
        )

        try:
            if message_chat_id and message_id:
                await bot.edit_message_text(
                    text=result_text,
                    chat_id=message_chat_id,
                    message_id=message_id,
                    reply_markup=final_keyboard,
                    parse_mode='HTML'
                )
            else:
                await callback.message.edit_text(
                    text=result_text,
                    reply_markup=final_keyboard,
                    parse_mode='HTML'
                )
        except Exception as e:
            print("Ошибка при редактировании сообщения после проигрыша в минах:", e)


        await _mark_game_processed(data.get("game_id"))
        await state.update_data(revealed=[], multipliers_position=0, current_win=0, game_active=False)
        await state.set_state(None)
        return


    else:

        multipliers_position += 1
        multipliers_for_mines = multipliers.get(mine_count, [])
        if multipliers_for_mines and multipliers_position < len(multipliers_for_mines):
            current_multiplier = multipliers_for_mines[multipliers_position]
        else:
            current_multiplier = multipliers_for_mines[-1] if multipliers_for_mines else 1.0

        current_win = amount * current_multiplier


        first_name, last_name = await get_user_names(user_id)


        total_diamonds = sum(1 for s in symbols if s == 1)
        diamonds_found = sum(1 for idx in revealed if symbols[idx] == 1)


        if diamonds_found >= total_diamonds and total_diamonds > 0:


            use_shrx_w = data.get("use_shrx", False)
            use_funs_w = data.get("use_funs", False)
            if use_funs_w:
                new_balance = funs_balance + current_win
                await set_user_balance(user_id, balance, shrx_balance, funs_balance + current_win)
            elif use_shrx_w:
                new_balance = shrx_balance + current_win
                await set_user_balance(user_id, balance, shrx_balance + current_win, funs_balance)
            else:
                new_balance = balance + current_win
                await set_user_balance(user_id, new_balance, shrx_balance, funs_balance)


            try:
                coefficient = round(current_win / amount, 4) if current_win > amount else 0
                await save_game_results(
                    user_id=user_id,
                    bet_amount=amount,
                    is_win=True,
                    bonus_used=False,
                    coefficient=coefficient,
                    use_shrx=use_shrx,
                    use_funs=use_funs,
                    settle=False  
                )
            except Exception as e:
                print("Ошибка при записи выигрыша в БД:", e)


            ID_EMOJI_BOMB = "6001197209578639333"  
            ID_EMOJI_GEM_FOUND = "5431647832748612816"  
            ID_EMOJI_GEM_CLOSED = "5431647832748612816"  
            ID_EMOJI_EMPTY = "5260416304224936047"  



            final_reveal = []
            for i in range(5):
                row = []
                for j in range(5):
                    cell_idx = i * 5 + j


                    if symbols[cell_idx] == -1:

                        emoji_id = ID_EMOJI_BOMB

                    elif symbols[cell_idx] == 1:

                        if cell_idx in revealed:
                            emoji_id = ID_EMOJI_GEM_FOUND  
                        else:
                            emoji_id = ID_EMOJI_GEM_CLOSED  

                    else:

                        emoji_id = ID_EMOJI_EMPTY




                    button = InlineKeyboardButton(
                        text="\u200b",  
                        callback_data="ignore",
                        icon_custom_emoji_id=emoji_id
                    )
                    row.append(button)
                final_reveal.append(row)

            earned_xp = await add_user_xp(user_id, amount, first_name, last_name) if not use_shrx and not use_funs else 0
            await check_league_promotions(user_id, bot)


            await _send_to_channel_mines(is_win_game=True, win_amount=current_win, is_full_win=True)


            final_keyboard_buttons = []
            if game_mode != "text":
                final_keyboard_buttons = [
                    [InlineKeyboardButton(text="Играть", callback_data="start_game_mines",
                                          icon_custom_emoji_id="5258508428212445001")],
                    [
                        InlineKeyboardButton(text=f"Ставка: {_amt_disp(amount, data)}{cur_sfx}", callback_data="show_bet",
                                             icon_custom_emoji_id="5258204546391351475"),
                        InlineKeyboardButton(text=f"Мины: {mine_count}", callback_data="change_mines",
                                             icon_custom_emoji_id="5469654973308476699")
                    ],
                    [InlineKeyboardButton(text="Назад", callback_data="show_bet",
                                          icon_custom_emoji_id="5258236805890710909")]
                ]
            final_keyboard = InlineKeyboardMarkup(inline_keyboard=[*final_reveal, *final_keyboard_buttons])

            result_text = (
                "<b>"
                f"{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier} {EMOJI['right']} {_amt_disp(current_win, data)}{cur_sfx}\n\n"
                f"{EMOJI['rocket2']} Результат игры:\n"
                f"<blockquote>"
                f"{EMOJI['galka']} Победа (+{_amt_disp(current_win, data)}{cur_sfx})"
                f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP"
                f"</blockquote>\n\n"
                f"{EMOJI['bomb']} Мины · {mine_count} | {diamonds_found} {EMOJI['usdt']} из {total_diamonds} {EMOJI['usdtt']}\n\n"
                f"{EMOJI['money']} Баланс: {_amt_disp(new_balance, data)} {cur_emoji}"
                "</b>"
            )

            try:
                if message_chat_id and message_id:
                    await bot.edit_message_text(
                        text=result_text,
                        chat_id=message_chat_id,
                        message_id=message_id,
                        reply_markup=final_keyboard,
                        parse_mode='HTML'
                    )
                else:
                    await callback.message.edit_text(
                        text=result_text,
                        reply_markup=final_keyboard,
                        parse_mode='HTML'
                    )
            except Exception as e:
                print("Ошибка при редактировании сообщения после выигрыша в минах:", e)


            await _mark_game_processed(data.get("game_id"))
            await state.update_data(revealed=[], multipliers_position=0, current_win=0, game_active=False)
            await state.set_state(None)
            return


        else:

            intermediate_keyboard_buttons = [
                *new_board,
                [
                    InlineKeyboardButton(text=f"Забрать {_amt_disp(current_win, data)}{cur_sfx} (x{current_multiplier})",
                                         callback_data="mine_cashout", style="success",
                                         icon_custom_emoji_id="5274008024585871702")
                ]
            ]


            if game_mode != "text":
                intermediate_keyboard_buttons += [
                    [
                        InlineKeyboardButton(text=f"Ставка: {_amt_disp(amount, data)}{cur_sfx}", callback_data="show_bet",
                                             icon_custom_emoji_id="5258204546391351475"),
                        InlineKeyboardButton(text=f"Мины: {mine_count}", callback_data="change_mines",
                                             icon_custom_emoji_id="5469654973308476699")
                    ],
                    [InlineKeyboardButton(text="Назад", callback_data="show_bet",
                                          icon_custom_emoji_id="5258236805890710909")]
                ]

            intermediate_keyboard = InlineKeyboardMarkup(inline_keyboard=intermediate_keyboard_buttons)


            await state.update_data(
                revealed=list(revealed),
                multipliers_position=multipliers_position,
                current_win=current_win
            )


            start_index = multipliers_position + 1
            if start_index >= len(multipliers_for_mines):
                start_index = len(multipliers_for_mines) - 1
            num_to_show = min(5, len(multipliers_for_mines) - start_index)
            multiplier_string = " ➞ ".join(
                [f"х{multipliers_for_mines[i]:.2f}" for i in range(start_index, start_index + num_to_show)])


            try:
                if message_chat_id and message_id:
                    await bot.edit_message_text(
                        chat_id=message_chat_id,
                        message_id=message_id,
                        text=(
                            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier} {EMOJI['right']} {_amt_disp(current_win, data)}{cur_sfx}ㅤ\n\n"
                            f"{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{multiplier_string}</b></blockquote>\n\n"
                            f"{EMOJI['bomb']} Мины · {mine_count} | {diamonds_found} {EMOJI['usdt']} из {total_diamonds} {EMOJI['usdtt']}\n\n"
                            f"{EMOJI['money']} Баланс: {_amt_disp(display_balance, data)} {cur_emoji}</b>"
                        ),
                        reply_markup=intermediate_keyboard,
                        parse_mode='HTML'
                    )
                else:
                    await callback.message.edit_text(
                        text=(
                            f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier} {EMOJI['right']} {_amt_disp(current_win, data)}{cur_sfx}ㅤ\n\n"
                            f"{EMOJI['rocket2']} Следующий множитель:\n<blockquote><b>{multiplier_string}</b></blockquote>\n\n"
                            f"{EMOJI['bomb']} Мины · {mine_count} | {diamonds_found} {EMOJI['usdt']} из {total_diamonds} {EMOJI['usdtt']}\n\n"
                            f"{EMOJI['money']} Баланс: {_amt_disp(display_balance, data)} {cur_emoji}</b>"
                        ),
                        reply_markup=intermediate_keyboard,
                        parse_mode='HTML'
                    )
            except Exception as e:
                print("Ошибка при обновлении интерфейса мины:", e)


@dp.callback_query(lambda c: c.data == "mine_cashout")
async def handle_mine_cashout(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():

        user_id = callback.from_user.id
        data = await state.get_data()

        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")


        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))

        if game_active and bet_amount > 0:

            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_bonus = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_bonus + bet_amount, funs_balance=current_funs)
            else:
                new_balance = current_balance + bet_amount
                await set_user_balance(user_id=user_id, balance=new_balance, bonusbalance=current_bonus, funs_balance=current_funs)



            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)

                except Exception as e:

                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass


                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0
                )

            await callback.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
            return
        else:
            await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return
    await callback.answer()

    data = await state.get_data()
    user_id = callback.from_user.id

    game_id = data.get("game_id")

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("""
            UPDATE game_cashouts
            SET processed = 1
            WHERE game_id = ?
              AND processed = 0
        """, (game_id,))

        await db.commit()

        if cursor.rowcount == 0:
            await callback.answer("Уже забрано или не найдено", show_alert=True)
            return
    amount = float(data.get("mine_bet_amount", 0))
    current_win = float(data.get("current_win", 0))
    multipliers_position = int(data.get("multipliers_position", 0))
    mine_count = int(data.get("mine_count", 3))
    symbols = data.get("symbols", [])
    message_id = data.get("game_message_id")
    message_chat_id = data.get("game_chat_id")
    game_mode = data.get("game_mode", "button")  


    multipliers_for_mines = multipliers.get(mine_count, [1])
    current_multiplier = multipliers_for_mines[
        min(multipliers_position, len(multipliers_for_mines) - 1)] if multipliers_for_mines else 1.0


    balances = await get_user_balance(user_id)
    balance = float(balances.get("balance", 0.0))
    shrx_balance = float(balances.get("shrx_balance", 0.0))
    funs_balance = float(balances.get("funs_balance", 0) or 0)

    use_shrx = data.get("use_shrx", False)
    use_funs = data.get("use_funs", False)
    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx, use_funs, data.get("ucur", "usdt"))

    if use_funs:
        new_balance = funs_balance + current_win
        await set_user_balance(user_id, balance, shrx_balance, funs_balance + current_win)
    elif use_shrx:
        new_balance = shrx_balance + current_win
        await set_user_balance(user_id, balance, shrx_balance + current_win, funs_balance)
    else:
        new_balance = balance + current_win
        await set_user_balance(user_id, new_balance, shrx_balance, funs_balance)


    first_name, last_name = await get_user_names(user_id)


    bonus_percent = float(data.get("bonus_percent", 0))
    bonus_amount = float(data.get("bonus_amount", 0))


    revealed = set(data.get("revealed", []))
    diamonds_found = sum(1 for idx in revealed if symbols[idx] == 1)
    total_diamonds = sum(1 for s in symbols if s == 1)


    has_opened_cells = len(revealed) > 0

    if has_opened_cells > 0:
        await check_league_promotions(user_id, bot)
        bet_amount = float(data.get("mine_bet_amount", 0))
        earned_xp = await add_user_xp(user_id, amount, first_name, last_name) if not use_shrx and not use_funs else 0
        xp_text = f"\n{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP"
    else:
        xp_text = f"\n{EMOJI['trophy']} VIP Прогресс: +0 XP"


    ID_EMOJI_BOMB = "6001197209578639333"  
    ID_EMOJI_GEM_FOUND = "5431647832748612816"  
    ID_EMOJI_GEM_CLOSED = "5345889288741461772"  
    ID_EMOJI_EMPTY = "5260416304224936047"  



    final_board = []
    for i in range(5):
        row = []
        for j in range(5):
            idx = i * 5 + j
            emoji_id = None  

            if symbols[idx] == -1:


                emoji_id = ID_EMOJI_BOMB

            elif symbols[idx] == 1:

                if idx in revealed:
                    emoji_id = ID_EMOJI_GEM_FOUND  
                else:
                    emoji_id = ID_EMOJI_GEM_CLOSED  

            else:

                emoji_id = ID_EMOJI_EMPTY



            button = InlineKeyboardButton(
                text="\u200b",  
                callback_data="ignore",
                icon_custom_emoji_id=emoji_id
            )
            row.append(button)
        final_board.append(row)


    if game_mode != "text":
        final_board += [
            [InlineKeyboardButton(text="Играть", callback_data="start_game_mines",
                                  icon_custom_emoji_id="5258508428212445001")],
            [InlineKeyboardButton(text=f"Ставка: {_amt_disp(amount, data)}{cur_sfx}", callback_data="show_bet",
                                  icon_custom_emoji_id="5258204546391351475"),
             InlineKeyboardButton(text=f"Мины: {mine_count}", callback_data="change_mines",
                                  icon_custom_emoji_id="5469654973308476699")],
            [InlineKeyboardButton(text="Назад", callback_data="show_bet", icon_custom_emoji_id="5258236805890710909")]
        ]
    final_keyboard = InlineKeyboardMarkup(inline_keyboard=final_board)


    if has_opened_cells:
        await save_game_results(
            user_id=user_id,
            bet_amount=amount,
            is_win=current_win > 0,
            bonus_used=False,
            coefficient=current_multiplier,
            use_shrx=use_shrx,
            use_funs=use_funs,
            settle=False,
            game_type="mines"
        )


    result_text = (
        "<b>"
        f"{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier} {EMOJI['right']} {_amt_disp(current_win, data)}{cur_sfx}\n\n"
        f"{EMOJI['rocket2']} Результат игры:\n"
        f"<blockquote>"
        f"{EMOJI['galka']} Победа (+{_amt_disp(current_win, data)}{cur_sfx})"
        f"{xp_text}"
        f"</blockquote>\n\n"
        f"{EMOJI['bomb']} Мины · {mine_count} | {diamonds_found} {EMOJI['usdt']} из {total_diamonds} {EMOJI['usdtt']}\n\n"
        f"{EMOJI['money']} Баланс: {_amt_disp(new_balance, data)} {cur_emoji}"
        "</b>"
    )


    try:
        if message_chat_id and message_id:
            await bot.edit_message_text(
                text=result_text,
                chat_id=message_chat_id,
                message_id=message_id,
                reply_markup=final_keyboard,
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                text=result_text,
                reply_markup=final_keyboard,
                parse_mode="HTML"
            )
    except Exception as e:
        print("Ошибка при редактировании сообщения после забора выигрыша:", e)



    if has_opened_cells and CHANNEL_ID:
        try:

            channel_board = []
            for i in range(5):
                row = []
                for j in range(5):
                    idx = i * 5 + j
                    if symbols[idx] == -1:
                        text = "💣"
                    elif symbols[idx] == 1:
                        text = "✅" if idx in revealed else "💎"
                    else:
                        text = "ㅤ"
                    row.append(InlineKeyboardButton(text=text, callback_data="ignore"))
                channel_board.append(row)


            channel_board.append([
                InlineKeyboardButton(
                    text="🎲 Сделать ставку",
                    url="https://t.me/SharkWinRobot?start=deposit"
                )
            ])

            channel_keyboard = InlineKeyboardMarkup(inline_keyboard=channel_board)

            row = await get_user_full(user_id)

            if row:
                balance, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name, last_name = row
                if reg_date:
                    registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                    days = (datetime.now() - registration_date).days
                else:
                    days = 0
            else:
                balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
                first_name = last_name = None
                days = 0


            current_xp = xp  


            current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
                current_xp)


            current_league_display = get_league_display_name(current_league_key)
            next_league_display = get_league_display_name(next_league_key) if next_league_key else None


            current_league_emoji = get_league_emoji(current_league_key)
            next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""


            progress_percentage = calculate_progress_percentage(current_xp, current_league_xp, next_league_xp)
            progress_bar = create_progress_bar(
                current_xp=current_xp,
                current_league_xp=current_league_xp,
                next_league_xp=next_league_xp
            )


            if first_name:
                if last_name:
                    display_name = f"{first_name} {last_name}"
                else:
                    display_name = first_name
            else:
                display_name = "Аноним"


            channel_text = (
                "<b>"
                f"👤 Игрок: {display_name}\n"
                f"<blockquote><b>⤷🏆 Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</b></blockquote>\n\n"
                f"💸 Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier} ➜ {_amt_disp(current_win, data)}{cur_sfx}\n\n"
                f"🚀 Результат игры:\n"
                f"<blockquote>"
                f"✅ Победа (+{_amt_disp(current_win, data)}{cur_sfx})"
                f"{xp_text}"
                f"</blockquote>\n\n"
                f"💣 Мины · {mine_count} | {diamonds_found} {EMOJI['usdt']} из {total_diamonds} {EMOJI['usdtt']}\n\n"
                f"<blockquote><b><i>✨ Выигрыш зачислен на счёт <a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n🍀 Желаем удачи в следующий ставках!</i></b></blockquote>"
                "</b>"
            )

            if has_opened_cells and CHANNEL_ID:
                await add_to_queue({
                    "type": "single",
                    "chat_id": CHANNEL_ID,
                    "animation": WIN_GIF,
                    "caption": channel_text,
                    "reply_markup": channel_keyboard.model_dump()
                })

        except Exception as e:
            print(f"Ошибка при отправке забора выигрыша в канал: {e}")




    await state.update_data(
        revealed=[],
        multipliers_position=0,
        current_win=0,
        game_active=False,
        cashout_processed=True
    )
    await state.set_state(None)


@dp.callback_query(F.data.startswith("tower_cashout"))
async def tower_cashout(callback_query: types.CallbackQuery, state: FSMContext):
    if not await is_bot_active():

        user_id = callback_query.from_user.id
        data = await state.get_data()

        game_active = data.get("game_active", False)
        bet_amount = 0.0
        game_type = data.get("game_type")
        game_message_id = data.get("game_message_id")
        game_chat_id = data.get("game_chat_id")


        if game_type == "mines":
            bet_amount = float(data.get("mine_bet_amount", 0))
        elif game_type == "tower":
            bet_amount = float(data.get("tower_bet_amount", 0))




        if game_active:


            user_data = await get_user_balance(user_id)
            current_balance = float(user_data.get('balance', 0.0))
            current_shrx = float(user_data.get('shrx_balance', 0.0))
            current_funs = float(user_data.get('funs_balance', 0.0) or 0)

            use_shrx_r = data.get("use_shrx", False)
            use_funs_r = data.get("use_funs", False)
            if use_funs_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_shrx, funs_balance=current_funs + bet_amount)
            elif use_shrx_r:
                await set_user_balance(user_id=user_id, balance=current_balance, bonusbalance=current_shrx + bet_amount, funs_balance=current_funs)
            else:
                new_balance = current_balance + bet_amount
                await set_user_balance(user_id=user_id, balance=new_balance, bonusbalance=current_shrx, funs_balance=current_funs)



            if game_message_id and game_chat_id:
                try:
                    await bot.delete_message(chat_id=game_chat_id, message_id=game_message_id)

                except Exception as e:

                    print(f"⚠️ Ошибка при удалении сообщения: {e}. Деньги, однако, были возвращены.")
                    pass


                await state.update_data(
                    game_active=False,
                    game_message_id=None,
                    game_chat_id=None,
                    owner_id=None,
                    mine_bet_amount=0,
                    tower_bet_amount=0,
                    jaba_bet_amount=0
                )

            await callback_query.message.answer(
                f"<b>{EMOJI['setting']} Бот временно остановлен на тех. работы\n\n{EMOJI['money']} {_amt_disp(bet_amount, data)} {_cur_emoji_sfx_ucur(data.get('use_shrx', False), data.get('use_funs', False), data.get("ucur", "usdt"))[0]} возвращены на баланс</b>",
                parse_mode="HTML", reply_markup=types.InlineKeyboardMarkup(
                    inline_keyboard=[
                        [types.InlineKeyboardButton(text="Главное меню", callback_data="backk",
                                                    icon_custom_emoji_id="5257963315258204021")]
                    ]
                )
            )
            return
        else:
            await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
            return
    data = await state.get_data()
    user_id = callback_query.from_user.id
    game_id = data.get("game_id")

    print("GAME_ID:", game_id)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        cursor = await db.execute("""
            SELECT processed FROM game_cashouts
            WHERE game_id = ?
        """, (game_id,))

        row = await cursor.fetchone()

        if not row:
            await callback_query.answer("Игра не найдена", show_alert=True)
            return

        if row["processed"] == 1:
            await callback_query.answer("Уже забрано", show_alert=True)
            return

        cursor = await db.execute("""
            UPDATE game_cashouts
            SET processed = 1
            WHERE game_id = ?
              AND processed = 0
        """, (game_id,))

        await db.commit()

        print("ROWCOUNT:", cursor.rowcount)

        if cursor.rowcount == 0:
            await callback_query.answer(
                f"Ошибка game_id={game_id}",
                show_alert=True
            )
            return

    owner_id = data.get("owner_id")  


    if user_id != owner_id:
        await callback_query.answer("❌ Это не ваша игра!", show_alert=True)
        return


    game_active = data.get("game_active", False)
    if not game_active:
        await callback_query.answer("Игра уже завершена.", show_alert=True)
        return

    game_mode = data.get("game_mode", "button")


    amount = float(data.get("tower_bet_amount", 0) or 0)
    tower_count = int(data.get("tower_count", 1) or 1)
    current_win = float(data.get("current_win", 0) or 0)
    grid = data.get("tower_grid", []) or []
    opened_positions_raw = data.get("opened_positions", []) or []
    clicked_position = data.get("clicked_position")


    opened_positions_list = [tuple(p) for p in opened_positions_raw]
    opened_positions_set = set(opened_positions_list)
    opened_rows_set = set([p[0] for p in opened_positions_list])
    current_row = data.get("current_row", 0)


    has_opened_cells = len(opened_positions_list) > 0


    balances = await get_user_balance(user_id)
    balance = balances.get('balance', 0)
    shrx_balance_val = balances.get('shrx_balance', 0)
    funs_balance_val = balances.get('funs_balance', 0) or 0
    use_shrx_t = data.get("use_shrx", False)
    use_funs_t = data.get("use_funs", False)


    first_name, last_name = await get_user_names(user_id)


    multipliers = towermultipliers.get(tower_count, [1] * 10)


    current_level = len(opened_positions_list)
    current_multiplier = multipliers[min(current_level - 1, len(multipliers) - 1)] if current_level > 0 else 1
    current_win = amount * current_multiplier if current_level > 0 else amount


    is_win = current_win > amount
    coefficient = round(current_win / amount, 4) if is_win else 0


    if opened_positions_list:
        await save_game_results(
            user_id=user_id,
            bet_amount=amount,
            is_win=is_win,
            bonus_used=False,
            coefficient=coefficient,
            use_shrx=use_shrx_t,
            use_funs=use_funs_t,
            settle=False,
            game_type="tower"
        )
        if is_win:
            if not use_shrx_t and not use_funs_t:
                earned_xp = await add_user_xp(user_id, amount, first_name, last_name)
            else:
                earned_xp = 0
            await check_league_promotions(user_id, bot)
        else:
            earned_xp = 0
    else:
        earned_xp = 0  


    if use_funs_t:
        new_balance = funs_balance_val + current_win
        await set_user_balance(user_id, balance, shrx_balance_val, funs_balance_val + current_win)
    elif use_shrx_t:
        new_balance = shrx_balance_val + current_win
        await set_user_balance(user_id, balance, shrx_balance_val + current_win, funs_balance_val)
    else:
        new_balance = balance + current_win
        await set_user_balance(user_id, new_balance, shrx_balance_val, funs_balance_val)

    cur_emoji, cur_sfx = _cur_emoji_sfx_ucur(use_shrx_t, use_funs_t, data.get("ucur", "usdt"))


    diamonds_found = sum(
        1 for r, c in opened_positions_list if 0 <= r < len(grid) and 0 <= c < len(grid[r]) and grid[r][c] == "💎"
    )


    final_keyboard = render_tower_keyboard(
        grid=grid,
        current_row=current_row,
        opened_rows=list(opened_rows_set),
        clicked_position=clicked_position,
        next_row=None,
        amount=amount,
        tower_count=tower_count,
        multipliers=multipliers,
        current_win=current_win,
        game_over=True,
        opened_positions=opened_positions_list,
        game_mode=game_mode,
        user_id=user_id,
        cur_sfx=cur_sfx,
        ucur=await user_currency(user_id)
    )

    xp_text = f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)}  XP"
    result_text = (
        f"<b>{EMOJI['earn']} Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} {EMOJI['right']} {_amt_disp(current_win, data)}{cur_sfx}\n\n"
        f"{EMOJI['rocket2']} Результат игры:\n<blockquote>"
        f"{EMOJI['galka']} Победа (+{_amt_disp(current_win, data)}{cur_sfx})\n"
        f"{xp_text}</blockquote>\n\n"
        f"{EMOJI['tower']} Башня • {tower_count} {EMOJI['bomb']} | {diamonds_found} {EMOJI['usdt']} из 10 {EMOJI['usdtt']}\n\n"
        f"{EMOJI['money']} Баланс: {_amt_disp(new_balance, data)} {cur_emoji}</b>"
    )


    try:
        await callback_query.message.edit_text(result_text, reply_markup=final_keyboard, parse_mode="HTML")
    except Exception:
        await callback_query.message.reply(result_text, reply_markup=final_keyboard, parse_mode="HTML")


    if has_opened_cells and CHANNEL_ID:
        try:


            channel_board = []

            for i, row in enumerate(grid):
                channel_row = []
                for j, _ in enumerate(row):

                    cell = grid[i][j] if i < len(grid) and j < len(grid[i]) else None
                    text = "💣"  

                    if cell == "💎":

                        if (i, j) in opened_positions_set:
                            text = "✅"  
                        else:
                            text = "💎"  

                    elif cell == "💣":

                        if (i, j) in opened_positions_set:

                            if (i, j) == clicked_position:
                                text = "💥"
                            else:
                                text = "💣"

                    channel_row.append(InlineKeyboardButton(text=text, callback_data="ignore"))
                channel_board.append(channel_row)


            channel_board.append([
                InlineKeyboardButton(
                    text="🎲 Сделать ставку",
                    url="https://t.me/SharkWinRobot?start=deposit"
                )
            ])

            channel_keyboard = InlineKeyboardMarkup(inline_keyboard=channel_board)

            xpp = f"{EMOJI['trophy']} VIP Прогресс: +{fmt_xp(earned_xp)} XP"


            row = await get_user_full(user_id)

            if row:
                balance, bonusbalance, league, wins, games, bets, reg_date, winrate, xp, first_name, last_name = row
                if reg_date:
                    registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                    days = (datetime.now() - registration_date).days
                else:
                    days = 0
            else:
                balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
                first_name = last_name = None
                days = 0




            current_xp = xp  


            current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
                current_xp)


            current_league_display = get_league_display_name(current_league_key)
            next_league_display = get_league_display_name(next_league_key) if next_league_key else None


            current_league_emoji = get_league_emoji(current_league_key)
            next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""


            progress_percentage = calculate_progress_percentage(current_xp, current_league_xp, next_league_xp)
            progress_bar = create_progress_bar(
                current_xp=current_xp,
                current_league_xp=current_league_xp,
                next_league_xp=next_league_xp
            )


            if first_name:
                if last_name:
                    display_name = f"{first_name} {last_name}"
                else:
                    display_name = first_name
            else:
                display_name = "Аноним"


            channel_text = (
                "<b>"
                f"👤 Игрок: {display_name}\n"
                f"<blockquote><b>⤷🏆 Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]</b></blockquote>\n\n"
                f"💸 Ставка: {_amt_disp(amount, data)}{cur_sfx} x {current_multiplier:.2f} ➜ {_amt_disp(current_win, data)}{cur_sfx}\n\n"
                f"🚀 Результат игры:\n"
                f"<blockquote>"
                f"✅ Победа (+{_amt_disp(current_win, data)}{cur_sfx})\n"
                f"{xpp}"
                f"</blockquote>\n\n"
                f"🏰 Башня • {tower_count} 💣 | {diamonds_found} {EMOJI['usdt']} из 10 {EMOJI['usdtt']}\n\n"
                f"<blockquote><b><i>✨ Выигрыш зачислен на счёт <a href='https://t.me/SharkWinRobot'>SharkWin!</a>\n🍀 Желаем удачи в следующий ставках!</i></b></blockquote>"
                "</b>"
            )

            await send_session_to_channel(
                animation=WIN_GIF,
                caption=channel_text,
                reply_markup=channel_keyboard
            )
        except Exception as e:
            print(f"Ошибка при отправке забора выигрыша в канал: {e}")



    await state.update_data(
        tower_active=False,
        game_active=False,
        cashout_processed=True,
        in_tower=None,
        tower_grid=[],
        opened_positions=[],
        clicked_position=None,
        current_win=0,
        current_row=None
    )
    await callback_query.answer()


@dp.callback_query(F.data == 'promocode')
async def promo_pulsewins(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    caption = f'<b>{EMOJI['lucky']} АКУЛА ПРИНОСИТ УДАЧУ!\n\nБио: <code>@{PEREXODNIK} — free case every day!</code>\n\nПоставь это в свой био и получи следующие бонусы {EMOJI['strelka']}\n<blockquote><b>{EMOJI['jackpot']} Еженедельный джекпот\n{EMOJI['case']} Бесплатный кейс каждые 24ч</b></blockquote>\n\nВсё просто: измени био {EMOJI['right']} уже через день ты можешь стать одним из победителей! {EMOJI['divine']}</b>'
    back = create_pulsewins_keyboard()
    await bot.edit_message_text(
        text=caption,
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=back,
        parse_mode='HTML'
    )


@dp.callback_query(F.data == 'league')
async def promo_league(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT bets, profit, league, xp,
                   last_bonus_bets, last_bonus_profit
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

    if not user:
        return "<b>❌ Пользователь не найден</b>", 0, 0

    bets = user["bets"]
    profit = user["profit"]
    last_bonus_bets = user["last_bonus_bets"]
    last_bonus_profit = user["last_bonus_profit"]
    current_xp = user["xp"]


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""


    progress_percentage = calculate_progress_percentage(current_xp, current_league_xp, next_league_xp)
    progress_bar = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    league = current_league_key

    def league_weekly_text(league_key):
        return f"{get_weekly_bonus_amount(league_key)}%" \
            if is_weekly_available(league_key) \
            else EMOJI['lock']

    def league_monthly_text(league_key):
        return f"{get_monthly_bonus_amount(league_key)}{EMOJI['usdt']}" \
            if is_monthly_available(league_key) \
            else EMOJI['lock']

    print("DEBUG league:", repr(league))
    print("DEBUG rank:", LEAGUE_RANK.get(league))
    caption = (
        f"<b>{EMOJI['trophy']} Лиги\n\n"

        f"{EMOJI['ghost']} Ghost [0 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('ghost')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('ghost')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('ghost')} | {EMOJI['monthly']} Monthly: {league_monthly_text('ghost')}\n"
        f"{EMOJI['gift']} Награда: 0 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['skull']} Skull [100 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('skull')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('skull')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('skull')} | {EMOJI['monthly']} Monthly: {league_monthly_text('skull')}\n"
        f"{EMOJI['gift']} Награда: 0.50 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['shark']} Shark [1000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('shark')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('shark')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('shark')} | {EMOJI['monthly']} Monthly: {league_monthly_text('shark')}\n"
        f"{EMOJI['gift']} Награда: 1 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['rockstar']} Rockstar [10000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('rockstar')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('rockstar')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('rockstar')} | {EMOJI['monthly']} Monthly: {league_monthly_text('rockstar')}\n"
        f"{EMOJI['gift']} Награда: 3 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['diamond']} Diamond [50000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('diamond')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('diamond')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('diamond')} | {EMOJI['monthly']} Monthly: {league_monthly_text('diamond')}\n"
        f"{EMOJI['gift']} Награда: 5 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['champion']} Champion [100000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('champion')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('champion')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('champion')} | {EMOJI['monthly']} Monthly: {league_monthly_text('champion')}\n"
        f"{EMOJI['gift']} Награда: 10 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['unreal']} Unreal [250000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('unreal')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('unreal')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('unreal')} | {EMOJI['monthly']} Monthly: {league_monthly_text('unreal')}\n"
        f"{EMOJI['gift']} Награда: 25 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['immortal']} Immortal [500000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('immortal')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('immortal')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('immortal')} | {EMOJI['monthly']} Monthly: {league_monthly_text('immortal')}\n"
        f"{EMOJI['gift']} Награда: 50 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['godlike']} Godlike [750000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('godlike')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('godlike')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('godlike')} | {EMOJI['monthly']} Monthly: {league_monthly_text('godlike')}\n"
        f"{EMOJI['gift']} Награда: 75 {EMOJI['usdt']}</blockquote>\n\n"

        f"{EMOJI['divine']} Divine [1000000 XP]\n"
        f"<blockquote>{EMOJI['money']} Кешбек: {get_cashback_percent('divine')}% | {EMOJI['turnover']} Рейкбек: {get_bets_bonus('divine')}%\n"
        f"{EMOJI['weekly']} Weekly: {league_weekly_text('divine')} | {EMOJI['monthly']} Monthly: {league_monthly_text('divine')}\n"
        f"{EMOJI['gift']} Награда: 100 {EMOJI['usdt']}</blockquote>\n"

        f"</b>"
    )

    back = create_leagues_keyboard()
    await bot.edit_message_text(
        text=caption,
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=back,
        parse_mode='HTML'
    )


@dp.callback_query(F.data == 'ref_bonuss')
async def promo_ref_bonus(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    user_id = callback.from_user.id

    row = await get_ref_stats(user_id)

    if not row:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return

    ref_bonus, ref_bonus_earn, invited = row

    text = await get_refbonus_text(user_id)

    await callback.message.edit_text(
        text=text,
        parse_mode="HTML",
        reply_markup=create_ref_keyboard123(ref_bonus, await user_currency(user_id))
    )

    await callback.answer()


from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
import aiosqlite








@dp.callback_query(F.data == "wintdraw_ref_bonus")
async def withdraw_ref_bonus(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback.from_user.id

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT ref_bonus, ref_bonus_earn, invited, ref_withdrawn,
                   username, first_name, last_name
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

        if not user:
            await callback.answer("❌ Пользователь не найден", show_alert=True)
            return

        ref_bonus = user["ref_bonus"]
        invited = user["invited"]
        ref_withdrawn = user["ref_withdrawn"]

        available_refs = invited - ref_withdrawn

        if ref_bonus < 0.70 or available_refs < 1:
            await callback.answer(f"❌ Минимум для вывода — {fmt_cash(0.70, await user_currency(callback.from_user.id))}", show_alert=True)
            return

        amount_to_withdraw = min(ref_bonus, 0.7 * available_refs / 10)  


        await db.execute("""
            UPDATE users
            SET
                ref_bonus = ref_bonus - ?,
                ref_withdrawn = ref_withdrawn + ?
            WHERE user_id = ?
        """, (amount_to_withdraw, available_refs, user_id))
        await db.commit()


    await callback.answer(
        "✅ Запрос на вывод реферального бонуса передан в обработку",
        show_alert=True
    )


    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row


        async with db.execute("""
            SELECT user_id, username, first_name, last_name, registration_date
            FROM users
            WHERE referrer_id = ? 
            ORDER BY registration_date ASC
            LIMIT ?
        """, (user_id, available_refs)) as cursor:
            refs = await cursor.fetchall()

        if not refs:
            refs_text = "Нет новых рефералов для вывода"
        else:
            refs_text = ""
            for r in refs:
                uname = r["username"] or "none"
                fname = r["first_name"] or ""
                lname = r["last_name"] or ""
                reg = r["registration_date"] or ""
                refs_text += f"• ID: <code>{r['user_id']}</code>, @{uname}, {fname} {lname}, рег: {reg}\n"


    admin_text = (
        f"<b>{EMOJI['add']} Запрос на вывод реф-бонуса</b>\n\n"
        f"{EMOJI['user']} Пользователь: {callback.from_user.first_name} {callback.from_user.last_name or ''}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['lupa']} Username: @{callback.from_user.username or 'Неизвестен'}\n\n"
        f"{EMOJI['gift']} Сумма: {amount_to_withdraw:.2f}$\n"
        f"{EMOJI['invited']} Рефералов: {available_refs}\n\n"
        f"<b>Список рефералов:</b>\n<blockquote><b>{refs_text}</b></blockquote>"
    )

    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Одобрить",
                    callback_data=f"approve_ref:{user_id}:{amount_to_withdraw}:{available_refs}",
                    icon_custom_emoji_id="5260416304224936047"
                ),
                InlineKeyboardButton(
                    text="Отклонить",
                    callback_data=f"reject_ref:{user_id}:{amount_to_withdraw}:{available_refs}",
                    icon_custom_emoji_id="5260342697075416641"
                )
            ]
        ]
    )

    sent_msg = await bot.send_message(
        ADMIN_ID,
        admin_text,
        parse_mode="HTML",
        reply_markup=admin_keyboard
    )


    global admin_message_id
    admin_message_id = sent_msg.message_id



    row = await get_ref_stats(user_id)

    if row:
        ref_bonus_new, ref_bonus_earn, invited = row


        _ucur = await user_currency(user_id)
        caption = (
            f"<b>{EMOJI['gift']} Реферальный бонус\n\n"
            f"{EMOJI['info']} Пригласите 10 рефералов и получите {fmt_cash(0.70, _ucur)} на ваш баланс!\n\n"
            f"<blockquote><i>{EMOJI['eye']} Однако перед выплатой мы проверим рефералов на накрутку</i>\n\n"
            f"<i>{EMOJI['tg']} Если все в порядке — бонус придет в виде рассылки</i></blockquote>\n\n"
            f"{EMOJI['money']} Реф. баланс: {fmt_cash(ref_bonus_new, _ucur)}\n"
            f"{EMOJI['max_win']} Всего заработано: {fmt_cash(ref_bonus_earn, _ucur)}\n"
            f"{EMOJI['invited']} Всего приглашено: {invited} чел.</b>"
        )


        await bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
            text=caption,
            reply_markup=create_ref_keyboard123(ref_bonus_new, await user_currency(user_id)),
            parse_mode="HTML"
        )


@dp.callback_query(F.data.startswith("approve_ref:"))
async def approve_ref_bonus(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    parts = callback.data.split(":")
    if len(parts) < 4:
        await callback.answer("❌ Ошибка в данных", show_alert=True)
        return

    user_id = int(parts[1])
    amount = float(parts[2])
    available_refs = int(parts[3])

    async with aiosqlite.connect(DB_PATH) as db:

        db.row_factory = aiosqlite.Row

        await db.execute("""
            UPDATE users
            SET
                balance = balance + ?,
                wager = wager + ?,
                wager_start = wager_start + ?
            WHERE user_id = ?
        """, (
            amount,
            amount * 5,  
            amount * 5,  
            user_id
        ))

        await db.commit()


        async with db.execute("""
            SELECT username, balance, invited, ref_withdrawn
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

        if not user:
            await callback.answer("❌ Пользователь не найден", show_alert=True)
            return

        username = user["username"] or ""
        new_balance = user["balance"]  
        invited = user["invited"]
        ref_withdrawn = user["ref_withdrawn"]


    _ucur = await user_currency(user_id)
    await bot.send_message(
        user_id,
        f"{EMOJI['party']} <b>Поздравляем!\n\n"
        f"{EMOJI['gift']} Реферальный бонус {fmt_cash(amount, _ucur)} за {available_refs} рефералов "
        f"успешно зачислен!\n\n"
        f"{EMOJI['money']} Баланс: {fmt_cash(new_balance, _ucur)}</b>",
        parse_mode="HTML", reply_markup=create_close_keyboard()
    )


    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row


        async with db.execute("""
            SELECT user_id, username, first_name, last_name, registration_date
            FROM users
            WHERE referrer_id = ? 
            ORDER BY registration_date ASC
            LIMIT ?
        """, (user_id, available_refs)) as cursor:
            refs = await cursor.fetchall()

    if not refs:
        refs_text = "Нет новых рефералов для вывода"
    else:
        refs_text = ""
        for r in refs:
            uname = r["username"] or "none"
            fname = r["first_name"] or ""
            lname = r["last_name"] or ""
            reg = r["registration_date"] or ""
            refs_text += f"• ID: <code>{r['user_id']}</code>, @{uname}, {fname} {lname}, рег: {reg}\n"


    u = await get_user_profile(user_id)

    profit = round(u["amount_wins"] - u["amount_loses"], 2)

    user_info = " ".join(
        part for part in [u["first_name"] or "", u["last_name"] or ""]
        if part
    )

    if u["username"]:
        user_info += f" (@{u['username']})"


    row = await get_user_full(user_id)

    if row:
        (
            balance, bonusbalance, league, wins, games, bets,
            reg_date, winrate, xp, first_name, last_name
        ) = row
        if reg_date:
            registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
            days = (datetime.now() - registration_date).days
        else:
            days = 0
    else:
        balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
        first_name = last_name = None
        days = 0


    current_xp = xp  


    current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
        current_xp)


    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None


    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

    admin_msg = await callback.bot.send_photo(
        chat_id=FORWARD_ID,
        photo=PHOTO_WITHDRAW,  
        caption=(
            f"{EMOJI['gift']} <b>Успешный вывод реф-бонуса!\n\n"
            f"{EMOJI['user']} Игрок: {user_info}\n"
            f"⤷ {EMOJI['trophy']} Лига: {current_league_display} {current_league_emoji} [<i>{current_xp:.2f}XP</i>]\n\n{EMOJI['invited']} Приглашено рефералов: {available_refs}\n\n"
            f"{EMOJI['money']} Сумма {amount:.2f} {EMOJI['usdt']} отправлена на счёт {EMOJI['sharkwin']} SharkWin\n<blockquote><b>{EMOJI['cat']} Хорошая работа!</b></blockquote></b>"
        ),
        parse_mode="HTML"
    )

    try:
        await callback.bot.forward_message(
            chat_id=CHANNEL_ID,
            from_chat_id=FORWARD_ID,
            message_id=admin_msg.message_id
        )
    except Exception as e:
        print(f"Forward to channel error: {e}")

    request_user_name = " ".join(
        part for part in [
            u["first_name"] or "",
            u["last_name"] or ""
        ]
        if part
    )

    request_username = (
        f"@{u['username']}"
        if u["username"]
        else "Не указан"
    )

    updated_admin_text = (
        f"<b>{EMOJI['add']} Запрос на вывод реф-бонуса</b>\n\n"
        f"{EMOJI['user']} Пользователь: {request_user_name}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['lupa']} Username: {request_username}\n\n"
        f"{EMOJI['gift']} Сумма: {amount:.2f}$\n"
        f"{EMOJI['invited']} Рефералов: {available_refs}\n\n"
        f"<b>{EMOJI['yes']} Запрос одобрен</b>\n\n"
        f"<b>Список рефералов:</b>\n"
        f"<blockquote><b>{refs_text}</b></blockquote>"
    )

    await bot.edit_message_text(
        chat_id=ADMIN_ID,
        message_id=callback.message.message_id,
        text=updated_admin_text,
        parse_mode="HTML",
        reply_markup=None
    )


@dp.callback_query(F.data.startswith("reject_ref:"))
async def reject_ref_bonus(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return

    parts = callback.data.split(":")
    if len(parts) < 4:
        await callback.answer("❌ Ошибка в данных", show_alert=True)
        return

    user_id = int(parts[1])
    amount = float(parts[2])
    available_refs = int(parts[3])


    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row


        async with db.execute("""
            SELECT user_id, username, first_name, last_name, registration_date
            FROM users
            WHERE referrer_id = ? 
            ORDER BY registration_date ASC
            LIMIT ?
        """, (user_id, available_refs)) as cursor:
            refs = await cursor.fetchall()
        await db.execute("""
            UPDATE users
            SET ref_bonus_earn = ref_bonus_earn - ?
            WHERE user_id = ?
        """, (amount, user_id))

    if not refs:
        refs_text = "Нет новых рефералов для вывода"
    else:
        refs_text = ""
        for r in refs:
            uname = r["username"] or "none"
            fname = r["first_name"] or ""
            lname = r["last_name"] or ""
            reg = r["registration_date"] or ""
            refs_text += f"• ID: <code>{r['user_id']}</code>, @{uname}, {fname} {lname}, рег: {reg}\n"


    updated_admin_text = (
        f"<b>{EMOJI['add']} Запрос на вывод реф-бонуса</b>\n\n"
        f"{EMOJI['user']} Пользователь: {callback.from_user.first_name} {callback.from_user.last_name or ''}\n"
        f"{EMOJI['eye']} ID: <code>{user_id}</code>\n"
        f"{EMOJI['lupa']} Username: @{callback.from_user.username or 'Неизвестен'}\n\n"
        f"{EMOJI['gift']} Сумма: {amount:.2f}$\n"
        f"{EMOJI['invited']} Рефералов: {available_refs}\n\n"
        f"<b>{EMOJI['no']}Запрос отклонён</b>\n\n"
        f"<b>Список рефералов:</b>\n<blockquote><b>{refs_text}</b></blockquote>"
    )

    await bot.edit_message_text(
        chat_id=ADMIN_ID,
        message_id=callback.message.message_id,  
        text=updated_admin_text,
        parse_mode="HTML"
    )

    await callback.answer("❌ Запрос отклонён", show_alert=True)


@dp.callback_query(F.data == 'settings')
async def settings(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    ucur = await user_currency(callback_query.from_user.id)
    setting_keyboard = create_setting_keyboard(ucur)
    await bot.edit_message_reply_markup(chat_id=callback_query.message.chat.id,
                                        message_id=callback_query.message.message_id, reply_markup=setting_keyboard)


@dp.callback_query(F.data == 'toggle_currency')
async def toggle_currency(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id
    cur = await user_currency(user_id)
    new_cur = "usdt" if cur == "stars" else "stars"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET currency=? WHERE user_id=?", (new_cur, user_id))
        await db.commit()
    await callback_query.answer(f"Валюта: {'USDT' if new_cur == 'usdt' else 'Звёзды'}")
    await bot.edit_message_reply_markup(
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=create_setting_keyboard(new_cur)
    )


@dp.callback_query(F.data == 'back_profile')
async def back_profile(callback_query: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await state.clear()
    user_selections.pop(callback_query.from_user.id, None)
    profile_keyboard = create_profile_keyboard()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                'SELECT balance, bonusbalance, league, wins, games, bets, winrate FROM users WHERE user_id = ?',
                (callback_query.from_user.id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                balance, bonusbalance, league, wins, games, bets, winrate = row
            else:
                balance, bonusbalance, league, wins, games, bets, winrate = 0, 0, 'Bronze', 0, 0, 0, 0

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT registration_date FROM users WHERE user_id = ?',
                              (callback_query.from_user.id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                registration_date = datetime.strptime(row[0], '%Y-%m-%d %H:%M:%S')
                days = (datetime.now() - registration_date).days
            else:
                days = 0

    ucur = await user_currency(callback_query.from_user.id)
    caption = (
        f"<b><blockquote>💰 Баланс: {fmt_cash(balance, ucur)}\n"
        f"💎 SHARX: {fmt_amount(bonusbalance, True)} {EMOJI['shrx']}\n"
        f"🏆 Лига: {league}\n\n"
        f"🎰 Винрейт: {winrate:.2f}%\n"
        f"💸 Вы поставили {fmt_cash(bets, ucur)} за {games} игр\n\n"
        f"❤️‍🔥 Вы с нами {days} дней</blockquote></b>"
    )

    await bot.edit_message_media(
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        media=InputMediaPhoto(media=profile_path, caption=caption, parse_mode='HTML'),
        reply_markup=profile_keyboard
    )


@dp.callback_query(F.data == 'ref_program')
async def ref_program(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id


    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                'SELECT invited, invited_profit, wintdraw_ref, username, first_name, last_name, ref_notifications FROM users WHERE user_id = ?',
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

    if row:
        invited, invited_profit, wintdraw_ref, username, first_name, last_name, ref_notifications = row
    else:
        invited, invited_profit, wintdraw_ref = 0, 0.0, 0.0
        username, first_name, last_name = 'Нет данных', '', ''
        ref_notifications = 0


    ref = create_ref_keyboard(user_id, wintdraw_ref, ref_notifications, await user_currency(user_id))

    link = f'https://t.me/{BOT_USERNAME}?start={user_id}'
    ucur = await user_currency(user_id)
    caption = (
        f"<b>{EMOJI['earn']} Приглашай друзей и зарабатывай 100% от NGR реферала, с каждой ставки!\n\n"
        f"{EMOJI['link2']} Ваша реферальная ссылка:\n<code>{link}</code>"
        f"\n\n{EMOJI['money']} Реф. баланс: {fmt_cash(wintdraw_ref, ucur)}"
        f"\n{EMOJI['max_win']} Всего заработано: {fmt_cash(invited_profit, ucur)}"
        f"\n{EMOJI['invited']} Всего рефералов: {invited} чел."
        f"\n\n<i>{EMOJI['info']}NGR - Сумма, которая варьируется от 2% до 5% с оборота</i></b>"
    )


    try:
        await callback_query.message.delete()
    except Exception as e:
        print(f"Ошибка при удалении сообщения: {e}")



    sent_message = await bot.send_message(
        chat_id=callback_query.message.chat.id,
        text=caption,
        reply_markup=ref,
        parse_mode='HTML',
        disable_web_page_preview=True
    )


    await _register_main_msg(user_id, sent_message.message_id)


@dp.message(lambda message: message.text and message.text.lower() in {"инвайт", "invite", "реф", "ref"})
async def ref_program_text(message: types.Message):
    if not await is_bot_active():
        return
    user_id = message.from_user.id

    await save_user(message.from_user)


    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                """
                SELECT invited, invited_profit, wintdraw_ref
                FROM users WHERE user_id = ?
                """,
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

    if row:
        invited, invited_profit, wintdraw_ref = row
    else:
        invited, invited_profit, wintdraw_ref = 0, 0.0, 0.0

    link = f"https://t.me/{BOT_USERNAME}?start={user_id}"
    ucur = await user_currency(user_id)

    caption = (
        f"<b>{EMOJI['earn']} Приглашай друзей и зарабатывай 100% от NGR реферала!\n\n"
        f"{EMOJI['link2']} Ваша реферальная ссылка:\n<code>{link}</code>\n\n"
        f"{EMOJI['money']} Реф. баланс: {fmt_cash(wintdraw_ref, ucur)}\n"
        f"{EMOJI['max_win']} Всего заработано: {fmt_cash(invited_profit, ucur)}\n"
        f"{EMOJI['invited']} Всего рефералов: {invited} чел.\n\n"
        f"<i>{EMOJI['info']}NGR - Сумма, которая варьируется от 2% до 5% с оборота</i></b>"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Вывести {fmt_cash(wintdraw_ref, ucur)}",
                    callback_data=f"wintdraw_ref_text:{user_id}", style="success",
                    icon_custom_emoji_id="5258043150110301407"
                )
            ]
        ]
    )

    sent_message = await message.answer(
        text=caption,
        reply_markup=keyboard,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_to_message_id=message.message_id
    )


@dp.callback_query(lambda c: c.data.startswith("wintdraw_ref_text:"))
async def wintdraw_ref_text(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    owner_id = int(callback.data.split(":")[1])
    user_id = callback.from_user.id

    if user_id != owner_id:
        await callback.answer("❌ Эта кнопка не для вас", show_alert=True)
        return

    await callback.answer()


    await state.update_data(from_message=True)


    await withdraw_ref_balance(callback, state)


@dp.callback_query(F.data == 'ref_program_back')
async def ref_program_back(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback_query.from_user.id

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                'SELECT invited, invited_profit, wintdraw_ref, username, first_name, last_name, user_id, ref_notifications FROM users WHERE user_id = ?',
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

    if row:
        invited, invited_profit, wintdraw_ref, username, first_name, last_name, user_id_db, ref_notifications = row
    else:
        invited, invited_profit, wintdraw_ref = 0, 0.0, 0.0
        username, first_name, last_name = 'Нет данных', '', ''
        ref_notifications = 0


    ref = create_ref_keyboard(user_id, wintdraw_ref, ref_notifications, await user_currency(user_id))

    link = f'https://t.me/{BOT_USERNAME}?start={user_id}'
    ucur = await user_currency(user_id)
    caption = (
        f"<b>{EMOJI['earn']} Приглашай друзей и зарабатывай 100% от NGR реферала, с каждой ставки!\n\n"
        f"{EMOJI['link2']} Ваша реферальная ссылка:\n<code>{link}</code>"
        f"\n\n{EMOJI['money']} Реф. баланс: {fmt_cash(wintdraw_ref, ucur)}"
        f"\n{EMOJI['max_win']} Всего заработано: {fmt_cash(invited_profit, ucur)}"
        f"\n{EMOJI['invited']} Всего рефералов: {invited} чел."
        f"\n\n<i>{EMOJI['info']}NGR - Сумма, которая варьируется от 2% до 5% с оборота</i></b>"
    )

    await bot.edit_message_text(
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        text=caption,
        reply_markup=ref,
        parse_mode='HTML',
        disable_web_page_preview=True
    )


@dp.callback_query(F.data == "wintdraw_ref")
async def withdraw_ref_balance(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback.from_user.id


    data = await state.get_data()
    from_message = data.get("from_message", False)

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                "SELECT wintdraw_ref, balance, invited, invited_profit, ref_notifications FROM users WHERE user_id = ?",
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

        if row is None:
            await callback.answer("Пользователь не найден", show_alert=True)
            return

        wintdraw_ref, balance, invited, invited_profit, ref_notifications = row

        if wintdraw_ref <= 0:
            await callback.answer("Реферальный баланс пуст", show_alert=True)
            return

        new_balance = balance + wintdraw_ref
        withdrawn_amount = wintdraw_ref


        await callback.answer(
            f"{fmt_cash(withdrawn_amount, await user_currency(user_id))} зачислено на баланс",
            show_alert=True
        )


        await db.execute(
            """
            UPDATE users
            SET balance = ?, wintdraw_ref = 0
            WHERE user_id = ?
            """,
            (q2(new_balance), user_id)
        )
        await db.commit()


    link = f'https://t.me/{BOT_USERNAME}?start={user_id}'
    ucur = await user_currency(user_id)
    wintdraw_ref = 0  
    caption = (
        f"<b>{EMOJI['earn']} Приглашай друзей и зарабатывай 100% от NGR реферала, с каждой ставки!\n\n"
        f"{EMOJI['link2']} Ваша реферальная ссылка:\n{link}"
        f"\n\n{EMOJI['money']} Реф. баланс: {fmt_cash(wintdraw_ref, ucur)}"
        f"\n{EMOJI['max_win']} Всего заработано: {fmt_cash(invited_profit, ucur)}"
        f"\n{EMOJI['invited']} Всего рефералов: {invited} чел."
        f"\n\n<i>{EMOJI['info']}NGR - Сумма, которая варьируется от 2% до 5% с оборота</i></b>"
    )


    ref = create_ref_keyboard(user_id, wintdraw_ref, ref_notifications, await user_currency(user_id))

    try:

        reply_markup = None if from_message else ref

        await bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
            text=caption,
            reply_markup=reply_markup,
            parse_mode='HTML',
            disable_web_page_preview=True
        )
    except Exception as e:
        print(f"Ошибка редактирования сообщения: {e}")

    try:
        username = callback.from_user.username or "нет"
        await bot.send_message(
            ADMIN_ID,
            f"<b>{EMOJI['money']} Вывод реф-бонуса\n\n"
            f"👤 @{username} (ID: {user_id})\n"
            f"💰 Сумма: {withdrawn_amount:.2f}$\n"
            f"💼 Новый баланс: {q2(new_balance):.2f}$</b>",
            parse_mode="HTML"
        )
    except Exception:
        pass


LEAGUE_ORDER = list(LEAGUES.keys())

LEAGUE_RANK = {
    "ghost": 0,
    "skull": 1,
    "shark": 2,
    "rockstar": 3,
    "diamond": 4,
    "champion": 5,
    "unreal": 6,
    "immortal": 7,
    "godlike": 8,
    "divine": 9
}


def get_cashback_percent(league: str) -> float:
    return LEAGUE_CASHBACK.get(league, 0.25)


def get_bets_bonus(league: str) -> int:
    return LEAGUE_BETS.get(league, 1)


def is_weekly_available(league: str) -> bool:
    return LEAGUE_RANK.get(league, 0) >= LEAGUE_RANK["shark"]


def is_monthly_available(league: str) -> bool:
    return LEAGUE_RANK.get(league, 0) >= LEAGUE_RANK["rockstar"]


def get_weekly_bonus_amount(league: str) -> int:
    return LEAGUE_WEEKLY.get(league, 1)


def get_monthly_bonus_amount(league: str) -> int:
    return LEAGUE_MONTHLY.get(league, 1)





async def render_bonuses_text(user_id: int):
    """
    Формирует текстовое сообщение с информацией о бонусах пользователя.
    Вычисляет профит (profit) как (amount_wins - amount_loses) прямо в SQL-запросе.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row





        async with db.execute("""
            SELECT
                bets,
                balance,
                deposits,
                wintdraw,
                (amount_wins - amount_loses) AS profit, -- ПРОФИТ ВЫЧИСЛЯЕТСЯ ЗДЕСЬ
                league,
                xp,
                last_bonus_bets,
                last_bonus_profit
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()



    if not user:
        return "<b>❌ Пользователь не найден</b>", 0, 0

    current_xp = user["xp"] or 0


    (
        current_league_key,
        next_league_key,
        xp_to_next,
        current_league_xp,
        next_league_xp
    ) = get_xp_to_next_league(current_xp)

    current_league_display = get_league_display_name(current_league_key)
    next_league_display = get_league_display_name(next_league_key) if next_league_key else None

    current_league_emoji = get_league_emoji(current_league_key)
    next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

    progress_percentage = calculate_progress_percentage(
        current_xp,
        current_league_xp,
        next_league_xp
    )

    progress_bar = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    league = current_league_key


    weekly_available = is_weekly_available(league)
    monthly_available = is_monthly_available(league)

    weekly_bonus_value = get_weekly_bonus_amount(league)
    monthly_bonus_value = get_monthly_bonus_amount(league)

    ucur = await user_currency(user_id)
    weekly_text = f"{weekly_bonus_value}%" if weekly_available else EMOJI["lock"]
    monthly_text = fmt_cash(monthly_bonus_value, ucur) if monthly_available else EMOJI["lock"]


    if next_league_key:
        xp_text = f"{fmt_xp(current_xp)}/{fmt_xp(next_league_xp)}"
        progress_display = (
            f"{current_league_emoji} {current_league_display} {EMOJI['right']} "
            f"{next_league_emoji} {next_league_display}"
        )
    else:
        xp_text = f"{fmt_xp(current_xp)}/♾️"
        progress_display = f"{current_league_display} (Максимальная лига)"


    cashback_percent = get_cashback_percent(league)
    bet_bonus = get_bets_bonus(league)



    cashback, bets_bonus, total_bonus = await calculate_user_bonus(user)


    caption = (
        f"<b>{EMOJI['earn']} Бонусы проекта\n\n"

        f"{EMOJI['trophy']} Бонус за вашу лигу: "
        f"{current_league_emoji} {current_league_display}\n"

        f"<blockquote>"
        f"{EMOJI['money']} Кешбек: {cashback_percent}% | "
        f"{EMOJI['turnover']} Рейкбек: {bet_bonus:.1f}%\n"

        f"{EMOJI['weekly']} Weekly: {weekly_text} | "
        f"{EMOJI['monthly']} Monthly: {monthly_text}"
        f"</blockquote>\n\n"

        f"{EMOJI['lucky']} Бонус за приписку:\n"
        f"<blockquote>"
        f"{EMOJI['jackpot']} Еженедельный джекпот</blockquote>\n<blockquote>{EMOJI['case']} Бесплатный кейс каждые 24ч"
        f"</blockquote>\n\n"

        f"{EMOJI['money']} Ваш кешбек: {fmt_cash(cashback, ucur)}\n"

        f"{EMOJI['turnover']} Ваш рейкбек: {fmt_cash(bets_bonus, ucur)}\n\n"

        f"{EMOJI['gift']} Общий бонус: {fmt_cash(total_bonus, ucur)}"

        f"</b>"
    )

    return caption, bets_bonus, cashback


from datetime import datetime, timedelta


async def get_deposits_last_7_days(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT SUM(amount)
            FROM deposits_log
            WHERE user_id = ?
              AND created_at >= datetime('now', '-7 days')
        """, (user_id,)) as cur:
            row = await cur.fetchone()
    return row[0] or 0


@dp.callback_query(F.data == "bonus_info")
async def bonus_info(callback: CallbackQuery):
    kb = InlineKeyboardBuilder()
    user_id = callback.from_user.id

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT
                bets,
                profit,
                xp,
                last_bonus_bets,
                last_bonus_profit
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

    if not user:
        await callback.answer(
            "Пользователь не найден",
            show_alert=True
        )
        return

    current_xp = user["xp"]

    (
        current_league_key,
        next_league_key,
        xp_to_next,
        current_league_xp,
        next_league_xp
    ) = get_xp_to_next_league(current_xp)

    current_league_display = get_league_display_name(
        current_league_key
    )

    next_league_display = (
        get_league_display_name(next_league_key)
        if next_league_key
        else None
    )

    current_league_emoji = get_league_emoji(
        current_league_key
    )

    next_league_emoji = (
        get_league_emoji(next_league_key)
        if next_league_key
        else ""
    )

    progress_percentage = calculate_progress_percentage(
        current_xp,
        current_league_xp,
        next_league_xp
    )

    progress_bar = create_progress_bar(
        current_xp=current_xp,
        current_league_xp=current_league_xp,
        next_league_xp=next_league_xp
    )

    league = current_league_key

    if next_league_key:
        xp_text = (
            f"{fmt_xp(current_xp)}/"
            f"{fmt_xp(next_league_xp)}"
        )

        progress_display = (
            f"{current_league_emoji} "
            f"{current_league_display} "
            f"{EMOJI['right']} "
            f"{next_league_emoji} "
            f"{next_league_display}"
        )
    else:
        xp_text = f"{fmt_xp(current_xp)}/♾️"

        progress_display = (
            f"{current_league_display} "
            f"(Максимальная лига)"
        )

    cashback, bets_bonus, total_bonus = (
        await calculate_user_bonus(user))

    weekly_available = is_weekly_available(
        league)

    monthly_available = is_monthly_available(
        league)

    weekly_percent = get_weekly_bonus_amount(
        league)

    monthly_amount = get_monthly_bonus_amount(
        league)

    deposits_7d = await get_deposits_last_7_days(
        user_id)

    weekly_estimate = (
        deposits_7d * weekly_percent / 100
        if weekly_available
        else 0
    )

    monthly_profit = await get_monthly_profit(
        user_id
    )

    monthly_estimate = (
        monthly_amount
        if monthly_available
           and monthly_profit <= -monthly_amount
        else 0
    )

    kb.button(
        text="Назад",
        callback_data="back_bonuses",
        icon_custom_emoji_id="5258236805890710909"
    )

    kb.adjust(1)

    _ucur = await user_currency(user_id)
    text = (
        f"<b>{EMOJI['info']} Подробно о бонусах\n\n"

        f"{EMOJI['money']} Кешбек — процент от чистого проигрыша "
        f"за сутки. Размер кешбека зависит от вашей лиги\n"

        f"<blockquote>"
        f"• Доступен: 24/7 раз в сутки\n"
        f"• Текущая оценка: ~ "
        f"{fmt_cash(cashback, _ucur)}"
        f"</blockquote>\n\n"

        f"{EMOJI['turnover']} Рейкбек — процент от оборота "
        f"за сутки. Размер рейкбека зависит от вашей лиги\n"

        f"<blockquote>"
        f"• Доступен: 24/7 раз в сутки\n"
        f"• Текущая оценка: ~ "
        f"{fmt_cash(bets_bonus, _ucur)}"
        f"</blockquote>\n\n"

        f"{EMOJI['weekly']} Weekly Bonus — процент возврата "
        f"суммы депозитов за последние 7 дней. Размер "
        f"возврата зависит от вашей лиги\n"

        f"<blockquote>"
        f"• Начисление: каждую среду в 16:00 МСК\n"
        f"• Текущая оценка: ~ "
        f"{fmt_cash(weekly_estimate, _ucur)}"
        f"</blockquote>\n\n"

        f"{EMOJI['monthly']} Monthly Bonus — компенсация "
        f"проигрышей за последние 30 дней: если вы оказались "
        f"в минусе как минимум на сумму бонуса, начисляется "
        f"выплата в соответствии с вашей лигой\n"

        f"<blockquote>"
        f"• Начисление: 1 числа в 12:00 МСК\n"
        f"• Текущая оценка: ~ "
        f"{fmt_cash(monthly_estimate, _ucur)}"
        f"</blockquote>\n\n"

        f"{EMOJI['lucky']} Бонус за приписку\n"

        f"<blockquote>"
        f"{EMOJI['jackpot']} Еженедельный джекпот — розыгрыш "
        f"каждую неделю среди участников "
        f"с активной припиской от 24 часов\n"
        f"{EMOJI['case']} Бесплатный кейс каждые 24ч\n"
        f"Био: <code>@{PEREXODNIK} — free case every day!</code>"
        f"</blockquote>"

        f"</b>"
    )

    await callback.message.edit_text(
        text,
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )

    await callback.answer()


@dp.callback_query(F.data == "bonuses")
async def bonus(callback: CallbackQuery):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    user_id = callback.from_user.id

    await callback.message.delete()

    caption, bets_bonus, cashback = await render_bonuses_text(user_id)

    sent_message = await bot.send_message(
        chat_id=callback.message.chat.id,
        text=caption,
        reply_markup=create_bonus_keyboard(bets_bonus, cashback, await user_currency(user_id)),
        parse_mode="HTML"
    )
    await _register_main_msg(user_id, sent_message.message_id)


@dp.callback_query(F.data == "back_bonuses")
async def back_bonus(callback: CallbackQuery, state: FSMContext):
    if not await is_bot_active():
        await callback.answer("Тех. Работы\n\nПопробуйте немного позже", show_alert=True)
        return
    await state.clear()
    user_selections.pop(callback.from_user.id, None)
    user_id = callback.from_user.id

    caption, bets_bonus, cashback = await render_bonuses_text(user_id)

    await bot.edit_message_text(
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        text=caption,
        reply_markup=create_bonus_keyboard(bets_bonus, cashback, await user_currency(user_id)),
        parse_mode="HTML"
    )


async def calculate_user_bonus(user):
    bets = user["bets"] or 0
    profit = user["profit"] or 0
    current_xp = user["xp"] or 0

    last_bonus_bets = user["last_bonus_bets"] or 0
    last_bonus_profit = user["last_bonus_profit"] or 0

    league, _, _, _, _ = get_xp_to_next_league(current_xp)

    bet_bonus = get_bets_bonus(league)
    cashback_percent = get_cashback_percent(league)

    turnover_bonus = round(
        max(bets - last_bonus_bets, 0) / 100 * bet_bonus,
        2
    )

    new_profit = profit - last_bonus_profit

    cashback = (
        round(abs(new_profit) * cashback_percent / 100, 2)
        if new_profit < 0
        else 0
    )

    total_bonus = round(cashback + turnover_bonus, 2)

    print("TYPE:", type(user))
    print("VALUE:", user)

    return cashback, turnover_bonus, total_bonus


@dp.callback_query(F.data == "takebonus")
async def take_bonus(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer(
            "Тех. Работы",
            show_alert=True
        )
        return

    user_id = callback_query.from_user.id

    now = datetime.now(MOSCOW_TZ)
    today = now.strftime("%Y-%m-%d")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT
                balance,
                bets,
                profit,
                xp,
                last_bonus_bets,
                last_bonus_profit,
                daily_cashback,
                daily_rakeback,
                daily_bonus,
                last_bonus_claim_at
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

        if not user:
            await callback_query.answer(
                "❌ Пользователь не найден",
                show_alert=True
            )
            return

        last = user["last_bonus_claim_at"]

        if last:
            try:
                last_dt = datetime.fromisoformat(last)

                if now < last_dt + timedelta(hours=24):
                    remaining = (
                                        last_dt + timedelta(hours=24)
                                ) - now

                    hours = remaining.seconds // 3600
                    minutes = (
                                      remaining.seconds % 3600
                              ) // 60

                    await callback_query.answer(
                        f"⏳ Забрать бонус можно через "
                        f"{hours} ч. {minutes} мин.",
                        show_alert=True
                    )
                    return

            except Exception:
                pass

        cashback, rakeback, total_bonus = (
            await calculate_user_bonus(user)
        )

        await db.execute("""
            UPDATE users
            SET
                daily_cashback = ?,
                daily_rakeback = ?,
                daily_bonus = ?
            WHERE user_id = ?
        """, (
            cashback,
            rakeback,
            total_bonus,
            user_id
        ))

        if total_bonus <= 0:
            await db.commit()

            await callback_query.answer(
                "❌ Нет доступного бонуса",
                show_alert=True
            )
            return

        new_balance = (
                user["balance"] + total_bonus
        )

        await db.execute("""
            UPDATE users
            SET
                balance = ?,

                last_bonus_bets = bets,
                last_bonus_profit = profit,

                daily_cashback = 0,
                daily_rakeback = 0,
                daily_bonus = 0,

                last_bonus_claim_at = ?
            WHERE user_id = ?
        """, (
            q2(new_balance),
            now.isoformat(),
            user_id
        ))

        await db.execute("""
            UPDATE daily_bonus_stats
            SET
                claimed_users = claimed_users + 1,
                claimed_amount = claimed_amount + ?
            WHERE stat_date = ?
            AND bonus_type = 'daily'
        """, (
            total_bonus,
            today
        ))

        await db.commit()

    new_text, bets_bonus_ui, cashback_ui = (
        await render_bonuses_text(user_id)
    )

    from aiogram.exceptions import TelegramBadRequest

    try:
        await callback_query.message.edit_text(
            new_text,
            reply_markup=create_bonus_keyboard(
                bets_bonus_ui,
                cashback_ui,
                await user_currency(user_id)
            ),
            parse_mode="HTML"
        )
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise

    ucur = await user_currency(user_id)
    await callback_query.answer(
        f"🎁 Бонус начислен!\n\n"
        f"💸 Кешбек: {fmt_cash(cashback, ucur)}\n"
        f"🔄 Рейкбек: {fmt_cash(rakeback, ucur)}\n\n"
        f"💰 Итого: +{fmt_cash(total_bonus, ucur)}",
        show_alert=True
    )


@dp.callback_query(F.data == "takebonus_notify")
async def take_bonus_notify(callback_query: CallbackQuery):
    if not await is_bot_active():
        await callback_query.answer(
            "Тех. Работы",
            show_alert=True
        )
        return

    user_id = callback_query.from_user.id

    now = datetime.now(MOSCOW_TZ)
    today = now.strftime("%Y-%m-%d")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT
                balance,
                bets,
                profit,
                xp,
                last_bonus_bets,
                last_bonus_profit,
                daily_cashback,
                daily_rakeback,
                daily_bonus,
                last_bonus_claim_at
            FROM users
            WHERE user_id = ?
        """, (user_id,)) as cursor:
            user = await cursor.fetchone()

        if not user:
            await callback_query.answer(
                "❌ Пользователь не найден",
                show_alert=True
            )
            return

        last = user["last_bonus_claim_at"]

        if last:
            try:
                last_dt = datetime.fromisoformat(last)

                if now < last_dt + timedelta(hours=24):
                    remaining = (
                                        last_dt + timedelta(hours=24)
                                ) - now

                    hours = remaining.seconds // 3600
                    minutes = (
                                      remaining.seconds % 3600
                              ) // 60

                    await callback_query.answer(
                        f"⏳ Следующий бонус через "
                        f"{hours} ч. {minutes} мин.",
                        show_alert=True
                    )
                    return

            except Exception:
                pass

        cashback, rakeback, total_bonus = (
            await calculate_user_bonus(user)
        )

        await db.execute("""
            UPDATE users
            SET
                daily_cashback = ?,
                daily_rakeback = ?,
                daily_bonus = ?
            WHERE user_id = ?
        """, (
            cashback,
            rakeback,
            total_bonus,
            user_id
        ))

        if total_bonus <= 0:
            await db.commit()

            await callback_query.answer(
                "❌ Нет доступного бонуса",
                show_alert=True
            )
            return

        new_balance = (
                user["balance"] + total_bonus
        )

        await db.execute("""
            UPDATE users
            SET
                balance = ?,

                last_bonus_bets = bets,
                last_bonus_profit = profit,

                daily_cashback = 0,
                daily_rakeback = 0,
                daily_bonus = 0,

                last_bonus_claim_at = ?
            WHERE user_id = ?
        """, (
            q2(new_balance),
            now.isoformat(),
            user_id
        ))

        await db.execute("""
            UPDATE daily_bonus_stats
            SET
                claimed_users = claimed_users + 1,
                claimed_amount = claimed_amount + ?
            WHERE stat_date = ?
            AND bonus_type = 'daily'
        """, (
            total_bonus,
            today
        ))

        await db.commit()

    new_text, bets_bonus_ui, cashback_ui = (
        await render_bonuses_text(user_id)
    )

    ucur = await user_currency(user_id)
    await callback_query.answer(
        f"🎁 Бонус начислен!\n\n"
        f"💸 Кешбек: {fmt_cash(cashback, ucur)}\n"
        f"🔄 Рейкбек: {fmt_cash(rakeback, ucur)}\n\n"
        f"💰 Итого: +{fmt_cash(total_bonus, ucur)}",
        show_alert=True
    )

    await callback_query.message.delete()


def create_daily_bonus_keyboard(amount, ucur="usdt"):
    keyboard = [
        [InlineKeyboardButton(text=f"Забрать {fmt_cash(amount, ucur)}", callback_data="takebonus_notify", style="success",
                              icon_custom_emoji_id="5274008024585871702")]]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


from datetime import datetime, timedelta
import aiosqlite






async def notify_bonus_users():
    """
    Проверяет пользователей, которым нужно начислить ежедневный бонус.
    Отправляет уведомление только тем, у кого нет активного (неистекшего) бонуса.
    """
    now = datetime.now(MOSCOW_TZ)
    success = 0
    failed = 0


    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row


            async with db.execute("SELECT user_id, bonus_created_at FROM users") as cursor:
                users = await cursor.fetchall()


            for user in users:
                user_id = user["user_id"]
                bonus_created_at = user["bonus_created_at"]

                try:
                    is_active_bonus = False
                    if bonus_created_at:
                        try:
                            last_time = datetime.fromisoformat(bonus_created_at)
                            if now - last_time < timedelta(hours=24):
                                is_active_bonus = True
                        except ValueError:
                            pass

                    if is_active_bonus:
                        continue

                    async with db.execute("""
                        SELECT bets, profit, xp, last_bonus_bets, last_bonus_profit
                        FROM users
                        WHERE user_id = ?
                    """, (user_id,)) as cur:
                        user_data = await cur.fetchone()

                    if not user_data:
                        continue

                    cashback, rakeback, total_bonus = await calculate_user_bonus(user_data)

                    if total_bonus < DAILY_BONUS_NOTIFY_MIN:
                        continue

                    await db.execute("""
                        INSERT INTO bonus_log (user_id, bonus_type, amount, sent, claimed, expired)
                        VALUES (?, 'daily', ?, 0, 0, 0)
                    """, (user_id, total_bonus))

                    _ucur = await user_currency(user_id)
                    await bot.send_message(
                        user_id,
                        (
                            f"<b>{EMOJI['tg']} Ежедневный бонус!\n\n"
                            f"{EMOJI['money']} Кешбек: {fmt_cash(cashback, _ucur)}\n"
                            f"{EMOJI['turnover']} Рейкбек: {fmt_cash(rakeback, _ucur)}\n\n"
                            f"{EMOJI['gift']} К получению: {fmt_cash(total_bonus, _ucur)}\n\n"
                            f"{EMOJI['sutki']} Поторопитесь! Бонус активен ограниченное время</b>"
                        ),
                        reply_markup=create_daily_bonus_keyboard(total_bonus, _ucur),
                        parse_mode="HTML"
                    )

                    await db.execute("""
                        UPDATE users
                        SET
                            daily_cashback = ?,
                            daily_rakeback = ?,
                            daily_bonus = ?,
                            bonus_created_at = ?
                        WHERE user_id = ?
                    """, (
                        cashback,
                        rakeback,
                        total_bonus,
                        now.isoformat(),
                        user_id
                    ))

                    await db.execute("""
                        UPDATE bonus_log
                        SET sent = 1
                        WHERE id = (
                            SELECT id FROM bonus_log
                            WHERE user_id = ? AND bonus_type = 'daily'
                            ORDER BY id DESC LIMIT 1
                        )
                    """, (user_id,))

                    await db.commit()
                    success += 1
                except Exception as e:
                    print(f"notify_bonus_users: user {user_id} error: {e}")
                    continue

    except Exception as e:
        failed += 1
        print(f"notify_bonus_users: глобальная ошибка: {e}")

        if 'db' in locals():
            await db.rollback()

    print(f"notify_bonus_users: success={success}, failed={failed}")


import asyncio
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InputMediaPhoto, InputMediaVideo, InputMediaAnimation
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
import aiosqlite
import logging


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)



class SpamStates(StatesGroup):
    waiting_for_spam_content = State()
    waiting_for_buttons = State()
    preview_confirmation = State()



def is_admin(user_id: int) -> bool:
    return ADMIN_ID


def process_premium_emojis(text: str) -> str:
    """Обрабатывает премиум эмодзи в тексте, преобразуя их в правильный формат"""
    if not text:
        return text
    
    # Паттерн для поиска кастомных эмодзи в формате 🎁 (просто эмодзи)
    # Заменяем их на tg-emoji формат если есть соответствие в EMOJI
    import re
    
    # Находим все эмодзи в тексте
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map symbols
        "\U0001F1E0-\U0001F1FF"  # flags (iOS)
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "]+",
        flags=re.UNICODE
    )
    
    # Получаем все найденные эмодзи
    emojis = emoji_pattern.findall(text)
    
    # Если текст уже содержит tg-emoji, не обрабатываем
    if '<tg-emoji' in text:
        return text
    
    # Создаем обратное словарь EMOJI для поиска по эмодзи
    emoji_to_id = {}
    for key, value in EMOJI.items():
        # Извлекаем эмодзи из значения EMOJI
        match = re.search(r'>(\S+)<', value)
        if match:
            emoji_char = match.group(1)
            # Извлекаем emoji_id
            id_match = re.search(r'emoji-id="(\d+)"', value)
            if id_match:
                emoji_id = id_match.group(1)
                emoji_to_id[emoji_char] = emoji_id
    
    # Заменяем найденные эмодзи на tg-emoji формат
    for emoji_char in emojis:
        if emoji_char in emoji_to_id:
            text = text.replace(emoji_char, f'<tg-emoji emoji-id="{emoji_to_id[emoji_char]}">{emoji_char}</tg-emoji>')
    
    return text



@dp.message(Command("spam"))
async def spam_command(message: Message, state: FSMContext):
    """Обработчик команды /spam"""
    if not is_admin(message.from_user.id):
        pass

    await message.answer(
        f"{EMOJI['tg']} <b>Режим рассылки</b>\n\n"
        f"{EMOJI['eye']} Отправьте мне сообщение для рассылки\n\n"
        "• <code>&lt;b&gt;жирный текст&lt;/b&gt;</code>\n"
        "• <code>&lt;i&gt;курсив&lt;/i&gt;</code>\n"
        "• <code>&lt;u&gt;подчеркнутый&lt;/u&gt;</code>\n"
        "• <code>&lt;code&gt;код&lt;/code&gt;</code>\n"
        "• <code>&lt;a href='ссылка'&gt;текст ссылки&lt;/a&gt;</code>\n"
        "• <code>&lt;tg-emoji emoji-id=\"ID\"&gt;эмоция&lt;/tg-emoji&gt;</code> — премиум эмодзи\n\n"
        f"{EMOJI['krest']} Для отмены отправьте /cancel",
        parse_mode="HTML"
    )

    await state.set_state(SpamStates.waiting_for_spam_content)



@dp.message(Command("cancel"))
async def cancel_spam(message: Message, state: FSMContext):
    """Отмена рассылки"""
    current_state = await state.get_state()
    if current_state is None:
        return

    if is_admin(message.from_user.id):
        await state.clear()
        await message.answer("❌ Рассылка отменена.")



@dp.message(SpamStates.waiting_for_spam_content)
async def process_spam_content(message: Message, state: FSMContext, bot):
    """Обработка контента для рассылки"""
    if not is_admin(message.from_user.id):
        await state.clear()
        return


    original_text = message.html_text if message.html_text else message.text
    processed_text = process_premium_emojis(original_text) if original_text else original_text
    
    spam_data = {
        "text": processed_text,
        "parse_mode": "HTML" if message.html_text else None,
        "message_id": message.message_id,
        "chat_id": message.chat.id,
        "user_id": message.from_user.id
    }


    if message.photo:
        spam_data["photo"] = message.photo[-1].file_id
        original_caption = message.caption
        spam_data["caption"] = process_premium_emojis(original_caption) if original_caption else original_caption
        spam_data["caption_entities"] = message.caption_entities
        media_type = "photo"
    elif message.video:
        spam_data["video"] = message.video.file_id
        original_caption = message.caption
        spam_data["caption"] = process_premium_emojis(original_caption) if original_caption else original_caption
        spam_data["caption_entities"] = message.caption_entities
        media_type = "video"
    elif message.animation:
        spam_data["animation"] = message.animation.file_id
        original_caption = message.caption
        spam_data["caption"] = process_premium_emojis(original_caption) if original_caption else original_caption
        spam_data["caption_entities"] = message.caption_entities
        media_type = "animation"
    else:
        media_type = "text"

    spam_data["media_type"] = media_type


    await state.update_data(spam_data=spam_data)


    # Создаем клавиатуру для выбора - добавить кнопки или нет
    builder = InlineKeyboardBuilder()
    builder.button(text="Добавить кнопки", callback_data="add_buttons",
                   icon_custom_emoji_id="5258165702707125574")
    builder.button(text="Без кнопок", callback_data="no_buttons",
                   icon_custom_emoji_id="5260249440450520061")
    builder.button(text="Отменить", callback_data="cancel_spam", icon_custom_emoji_id="5260342697075416641")
    builder.adjust(2, 1)


    preview_text = (
        f"{EMOJI['eye']} <b>Предпросмотр сообщения:</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
    )

    try:
        if media_type == "photo":
            await bot.send_photo(
                chat_id=message.chat.id,
                photo=spam_data["photo"],
                caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        elif media_type == "video":
            await bot.send_video(
                chat_id=message.chat.id,
                video=spam_data["video"],
                caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        elif media_type == "animation":
            await bot.send_animation(
                chat_id=message.chat.id,
                animation=spam_data["animation"],
                caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        else:
            await message.answer(
                preview_text + spam_data["text"],
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )

        await state.set_state(SpamStates.waiting_for_buttons)

    except Exception as e:
        logger.error(f"Ошибка при создании предпросмотра: {e}")
        await message.answer(
            f"❌ Ошибка при создании предпросмотра: {str(e)}\n"
            "Проверьте правильность HTML-разметки.",
            parse_mode="HTML"
        )


# Обработчик для добавления кнопок
@dp.callback_query(SpamStates.waiting_for_buttons, F.data == "add_buttons")
async def add_buttons_handler(callback: CallbackQuery, state: FSMContext):
    """Запрос на добавление кнопок"""
    await callback.answer()
    await callback.message.edit_text(
        f"{EMOJI['plus']} <b>Добавление кнопок</b>\n\n"
        f"Формат для каждой кнопки (на новой строке):\n"
        f"<code>URL|текст|emoji_id|ссылка</code> или <code>CALLBACK|текст|emoji_id|callback_data</code>\n\n"
        f"Примеры:\n"
        f"<code>URL|Купить|5258165702707125574|https://example.com</code>\n"
        f"<code>CALLBACK|Меню|5257963315258204021|menu</code>\n\n"
        f"{EMOJI['krest']} Отправьте кнопки или нажмите 'Пропустить'",
        parse_mode="HTML"
    )
    await state.set_state(SpamStates.waiting_for_buttons)


# Обработчик для пропуска кнопок
@dp.callback_query(SpamStates.waiting_for_buttons, F.data == "no_buttons")
async def no_buttons_handler(callback: CallbackQuery, state: FSMContext):
    """Пропуск добавления кнопок"""
    await callback.answer()
    await state.update_data(buttons_data=None)
    # Переходим к предпросмотру
    data = await state.get_data()
    spam_data = data.get("spam_data")
    
    if not spam_data:
        await callback.message.edit_text(f"{EMOJI['krest']} Данные для рассылки не найдены.")
        await state.clear()
        return
    
    # Создаем клавиатуру для подтверждения
    builder = InlineKeyboardBuilder()
    builder.button(text="Подтвердить рассылку", callback_data="confirm_spam",
                   icon_custom_emoji_id="5260416304224936047")
    builder.button(text="Отменить", callback_data="cancel_spam", icon_custom_emoji_id="5260342697075416641")
    builder.adjust(1)
    
    # Отправляем предпросмотр
    preview_text = (
        f"{EMOJI['eye']} <b>Предпросмотр сообщения:</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
    )
    
    try:
        if spam_data["media_type"] == "photo":
            await callback.message.edit_media(
                media=types.InputMediaPhoto(
                    media=spam_data["photo"],
                    caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                    parse_mode="HTML"
                ),
                reply_markup=builder.as_markup()
            )
        elif spam_data["media_type"] == "video":
            await callback.message.edit_media(
                media=types.InputMediaVideo(
                    media=spam_data["video"],
                    caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                    parse_mode="HTML"
                ),
                reply_markup=builder.as_markup()
            )
        elif spam_data["media_type"] == "animation":
            await callback.message.edit_media(
                media=types.InputMediaAnimation(
                    media=spam_data["animation"],
                    caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                    parse_mode="HTML"
                ),
                reply_markup=builder.as_markup()
            )
        else:
            await callback.message.edit_text(
                preview_text + spam_data["text"],
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        
        await state.set_state(SpamStates.preview_confirmation)
    except Exception as e:
        logger.error(f"Ошибка при создании предпросмотра: {e}")
        await callback.message.edit_text(
            f"❌ Ошибка при создании предпросмотра: {str(e)}",
            parse_mode="HTML"
        )


# Обработчик для приема кнопок от пользователя
@dp.message(SpamStates.waiting_for_buttons)
async def process_buttons_input(message: Message, state: FSMContext):
    """Обработка ввода кнопок"""
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    
    text = message.text.strip()
    if not text:
        await message.answer("❌ Пустой ввод. Попробуйте снова или нажмите кнопку.")
        return
    
    buttons_data = []
    for line in text.split('\n'):
        line = line.strip()
        if not line:
            continue
        
        parts = line.split('|')
        if len(parts) < 3:
            await message.answer(f"❌ Неверный формат строки: <code>{line}</code>\nОжидается: TYPE|text|emoji_id|data")
            return
        
        button_type = parts[0].strip().upper()
        button_text = parts[1].strip()
        emoji_id = parts[2].strip()
        
        if button_type == "URL":
            if len(parts) < 4:
                await message.answer(f"❌ Для URL-кнопки нужна ссылка: <code>{line}</code>")
                return
            url = parts[3].strip()
            buttons_data.append({
                "type": "url",
                "text": button_text,
                "emoji_id": emoji_id,
                "url": url
            })
        elif button_type == "CALLBACK":
            if len(parts) < 4:
                await message.answer(f"❌ Для callback-кнопки нужен callback_data: <code>{line}</code>")
                return
            callback_data = parts[3].strip()
            buttons_data.append({
                "type": "callback",
                "text": button_text,
                "emoji_id": emoji_id,
                "callback_data": callback_data
            })
        else:
            await message.answer(f"❌ Неизвестный тип кнопки: <code>{button_type}</code>\nИспользуйте URL или CALLBACK")
            return
    
    await state.update_data(buttons_data=buttons_data)
    
    # Переходим к предпросмотру
    data = await state.get_data()
    spam_data = data.get("spam_data")
    
    if not spam_data:
        await message.answer(f"{EMOJI['krest']} Данные для рассылки не найдены.")
        await state.clear()
        return
    
    # Создаем клавиатуру с кнопками
    builder = InlineKeyboardBuilder()
    for btn in buttons_data:
        if btn["type"] == "url":
            builder.button(
                text=btn["text"],
                url=btn["url"],
                icon_custom_emoji_id=btn["emoji_id"]
            )
        elif btn["type"] == "callback":
            builder.button(
                text=btn["text"],
                callback_data=btn["callback_data"],
                icon_custom_emoji_id=btn["emoji_id"]
            )
    
    # Добавляем кнопки управления
    builder.row(
        InlineKeyboardButton(
            text="Подтвердить рассылку",
            callback_data="confirm_spam",
            icon_custom_emoji_id="5260416304224936047"
        ),
        InlineKeyboardButton(
            text="Отменить",
            callback_data="cancel_spam",
            icon_custom_emoji_id="5260342697075416641"
        )
    )
    
    # Отправляем предпросмотр
    preview_text = (
        f"{EMOJI['eye']} <b>Предпросмотр сообщения:</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
    )
    
    try:
        if spam_data["media_type"] == "photo":
            await message.answer_photo(
                photo=spam_data["photo"],
                caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        elif spam_data["media_type"] == "video":
            await message.answer_video(
                video=spam_data["video"],
                caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        elif spam_data["media_type"] == "animation":
            await message.answer_animation(
                animation=spam_data["animation"],
                caption=preview_text + (spam_data["caption"] if spam_data["caption"] else ""),
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        else:
            await message.answer(
                preview_text + spam_data["text"],
                parse_mode="HTML",
                reply_markup=builder.as_markup()
            )
        
        await state.set_state(SpamStates.preview_confirmation)
    except Exception as e:
        logger.error(f"Ошибка при создании предпросмотра: {e}")
        await message.answer(
            f"❌ Ошибка при создании предпросмотра: {str(e)}",
            parse_mode="HTML"
        )



@dp.callback_query(SpamStates.preview_confirmation, F.data == "confirm_spam")
async def confirm_spam(callback: CallbackQuery, state: FSMContext, bot):
    """Подтверждение и начало рассылки"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет прав", show_alert=True)
        return

    await callback.answer()


    data = await state.get_data()
    spam_data = data.get("spam_data")
    buttons_data = data.get("buttons_data")

    if not spam_data:
        await callback.message.edit_text(f"{EMOJI['krest']} Данные для рассылки не найдены.")
        await state.clear()
        return

    # Создаем клавиатуру если есть кнопки
    reply_markup = None
    if buttons_data:
        builder = InlineKeyboardBuilder()
        for btn in buttons_data:
            if btn["type"] == "url":
                builder.button(
                    text=btn["text"],
                    url=btn["url"],
                    icon_custom_emoji_id=btn["emoji_id"]
                )
            elif btn["type"] == "callback":
                builder.button(
                    text=btn["text"],
                    callback_data=btn["callback_data"],
                    icon_custom_emoji_id=btn["emoji_id"]
                )
        reply_markup = builder.as_markup()

    status_message = await callback.message.answer(
        f"{EMOJI['tg']} <b>Начинаю рассылку...</b>\n\n"
        f"{EMOJI['eye']} Статус: <code>0/0</code>\n\n"
        f"{EMOJI['galka']} Успешно: <code>0</code>\n"
        f"{EMOJI['krest']} Ошибок: <code>0</code>",
        parse_mode="HTML"
    )


    users = await get_all_users()
    total_users = len(users)

    if total_users == 0:
        await status_message.edit_text("❌ В базе данных нет пользователей.")
        await state.clear()
        return

    success_count = 0
    error_count = 0


    async def send_to_user(user_id: int):
        nonlocal success_count, error_count
        try:

            parse_mode = "HTML" if spam_data.get("parse_mode") == "HTML" else None

            if spam_data["media_type"] == "photo":
                await bot.send_photo(
                    chat_id=user_id,
                    photo=spam_data["photo"],
                    caption=spam_data.get("caption", ""),
                    parse_mode=parse_mode,
                    reply_markup=reply_markup
                )
            elif spam_data["media_type"] == "video":
                await bot.send_video(
                    chat_id=user_id,
                    video=spam_data["video"],
                    caption=spam_data.get("caption", ""),
                    parse_mode=parse_mode,
                    reply_markup=reply_markup
                )
            elif spam_data["media_type"] == "animation":
                await bot.send_animation(
                    chat_id=user_id,
                    animation=spam_data["animation"],
                    caption=spam_data.get("caption", ""),
                    parse_mode=parse_mode,
                    reply_markup=reply_markup
                )
            elif spam_data["media_type"] == "document":
                await bot.send_document(
                    chat_id=user_id,
                    document=spam_data["document"],
                    caption=spam_data.get("caption", ""),
                    parse_mode=parse_mode,
                    reply_markup=reply_markup
                )
            else:  
                await bot.send_message(
                    chat_id=user_id,
                    text=spam_data["text"],
                    parse_mode=parse_mode,
                    reply_markup=reply_markup
                )
            success_count += 1
            return True
        except Exception as e:
            logger.error(f"Ошибка при отправке пользователю {user_id}: {e}")
            error_count += 1
            return False


    for i, user_id in enumerate(users, 1):
        await send_to_user(user_id)


        if i % 10 == 0 or i == total_users:
            try:
                await status_message.edit_text(
                    f"<b>{EMOJI['tg']} <b>Рассылка в процессе...</b>\n\n"
                    f"{EMOJI['eye']} Статус: <code>{i}/{total_users}</code>\n\n"
                    f"{EMOJI['galka']} Успешно: <code>{success_count}</code>\n"
                    f"{EMOJI['krest']} Ошибок: <code>{error_count}</code></b>",
                    parse_mode="HTML"
                )
            except:
                pass


            await asyncio.sleep(0.1)


    await status_message.edit_text(
        f"<b>{EMOJI['tg']} <b>Рассылка завершена!</b>\n\n"
        f"{EMOJI['eye']} <b>Статистика:</b>\n"
        f"<blockquote>• {EMOJI['profile']} Всего пользователей: <code>{total_users}</code>\n"
        f"• {EMOJI['da']} Успешно отправлено: <code>{success_count}</code>\n"
        f"• {EMOJI['voskl']} Ошибок: <code>{error_count}</code>\n"
        f"• {EMOJI['winrate']} Процент успеха: <code>{(success_count / total_users * 100):.1f}%</code></blockquote></b>",
        parse_mode="HTML"
    )

    await state.clear()



@dp.callback_query(SpamStates.preview_confirmation, F.data == "cancel_spam")
async def cancel_spam_callback(callback: CallbackQuery, state: FSMContext):
    """Отмена рассылки из предпросмотра"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет прав", show_alert=True)
        return

    await callback.answer("❌ Рассылка отменена")
    await callback.message.delete()
    await state.clear()



def get_league_display_name(league_key: str) -> str:
    league_names = {
        "rockstar": "Rockstar",
        "shark": "Shark",
        "diamond": "Diamond",
        "divine": "Divine",
        "godlike": "Godlike",
        "immortal": "Immortal",
        "skull": "Skull",
        "ghost": "Ghost",
    }
    return league_names.get(league_key.lower(), league_key)


def normalize_league_name(league: str) -> str:
    """Возвращает ключ лиги без эмодзи"""

    return ''.join(c for c in league.lower() if c.isalpha())



async def get_all_users():
    """Получает список всех user_id из базы данных"""
    users = []
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute('SELECT user_id FROM users') as cursor:
                rows = await cursor.fetchall()
                users = [row[0] for row in rows if row[0]]
    except Exception as e:
        logger.error(f"Ошибка при получении пользователей из БД: {e}")
    return users



@dp.message(Command("stats"))
async def stats_command(message: Message):
    """Обработчик команды /stats - показывает полную статистику"""
    if not is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет прав для использования этой команды.")
        return


    status_msg = await message.answer(f"{EMOJI['stats']} <b>Собираю статистику...</b>", parse_mode="HTML")

    try:

        stats = await collect_all_statistics()


        stats_text = format_stats_message(stats)


        await status_msg.edit_text(stats_text, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Ошибка при сборе статистики: {e}")
        await status_msg.edit_text(
            f"{EMOJI['krest']} <b>Ошибка при сборе статистики:</b>\n<code>{str(e)}</code>",
            parse_mode="HTML"
        )


async def collect_all_statistics():
    """Собирает всю статистику из базы данных"""
    stats = {}

    async with aiosqlite.connect(DB_PATH) as db:

        cursor = await db.execute("""
            SELECT
                COUNT(*) as total_users,
                SUM(CASE WHEN deposits > 0 THEN 1 ELSE 0 END) as users_with_deposits,
                SUM(CASE WHEN wintdraw > 0 THEN 1 ELSE 0 END) as users_with_withdrawals,
                SUM(invited) as total_invited,
                SUM(balance) as total_balance,
                SUM(invited_profit) as total_invited_profit,
                SUM(ref_bonus_earn) as total_ref_bonus_earn,
                SUM(wins) as total_wins,
                SUM(loses) as total_loses,
                SUM(amount_wins) as total_amount_wins,
                SUM(amount_loses) as total_amount_loses,
                SUM(profit) as total_profit,
                SUM(xp) as total_xp,
                SUM(deposits) as total_deposits,
                SUM(wintdraw) as total_withdrawals,
                SUM(games) as total_games,
                SUM(bets) as total_bets
            FROM users
        """)
        user_stats = await cursor.fetchone()

        if user_stats:
            stats.update({
                "total_users": user_stats[0] or 0,
                "users_with_deposits": user_stats[1] or 0,
                "users_with_withdrawals": user_stats[2] or 0,
                "total_invited": user_stats[3] or 0,
                "total_balance": user_stats[4] or 0,
                "total_invited_profit": user_stats[5] or 0,
                "total_ref_bonus_earn": user_stats[6] or 0,
                "total_wins": user_stats[7] or 0,
                "total_loses": user_stats[8] or 0,
                "total_amount_wins": user_stats[9] or 0,
                "total_amount_loses": user_stats[10] or 0,
                "total_profit": user_stats[11] or 0,
                "total_xp": user_stats[12] or 0,
                "total_deposits": user_stats[13] or 0,
                "total_withdrawals": user_stats[14] or 0,
                "total_games": user_stats[15] or 0,
                "total_bets": user_stats[16] or 0,
            })


        cursor = await db.execute("""
            SELECT
                COUNT(*) as total_invoices,
                SUM(CASE WHEN status = 'paid' THEN 1 ELSE 0 END) as paid_invoices,
                SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END) as total_paid_amount
            FROM invoices
        """)
        invoice_stats = await cursor.fetchone()

        if invoice_stats:
            stats.update({
                "total_invoices": invoice_stats[0] or 0,
                "paid_invoices": invoice_stats[1] or 0,
                "total_paid_amount": invoice_stats[2] or 0,
            })


        cursor = await db.execute("""
            SELECT
                league,
                COUNT(*) as count,
                AVG(xp) as avg_xp,
                SUM(balance) as total_balance
            FROM users
            GROUP BY LOWER(TRIM(league))
            ORDER BY
                CASE league
                    WHEN '✨ Divine' THEN 1
                    WHEN '👁️ Godlike' THEN 2
                    WHEN '♾️ Immortal' THEN 3
                    WHEN '💎 Diamond' THEN 4
                    WHEN '⭐ Rockstar' THEN 5
                    WHEN '🦈 Shark' THEN 6
                    WHEN '💀 Ghost' THEN 7
                    WHEN '👻 Ghost' THEN 8
                    ELSE 9
                END
        """)
        league_stats = await cursor.fetchall()
        stats["league_stats"] = league_stats


        one_day_ago = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')


        cursor = await db.execute("""
            SELECT COUNT(*) FROM users
            WHERE registration_date >= ?
        """, (one_day_ago,))
        new_users_1d = (await cursor.fetchone())[0] or 0
        stats["new_users_1d"] = new_users_1d


        cursor = await db.execute("""
            SELECT SUM(amount) FROM invoices
            WHERE status = 'paid' AND created_at >= ?
        """, (one_day_ago,))
        deposits_1d = (await cursor.fetchone())[0] or 0
        stats["deposits_1d"] = deposits_1d


        if stats["total_users"] > 0:
            stats.update({
                "avg_balance": stats["total_balance"] / stats["total_users"],
                "avg_deposit": stats["total_deposits"] / stats["users_with_deposits"] if stats[
                                                                                             "users_with_deposits"] > 0 else 0,
                "avg_withdrawal": stats["total_withdrawals"] / stats["users_with_withdrawals"] if stats[
                                                                                                      "users_with_withdrawals"] > 0 else 0,
                "avg_games_per_user": stats["total_games"] / stats["total_users"],
                "avg_xp_per_user": stats["total_xp"] / stats["total_users"],
                "win_rate": (stats["total_wins"] / (stats["total_wins"] + stats["total_loses"])) * 100 if (stats[
                                                                                                               "total_wins"] +
                                                                                                           stats[
                                                                                                               "total_loses"]) > 0 else 0,
            })


        cursor = await db.execute("""
            SELECT user_id, username, first_name, balance, xp, league
            FROM users
            ORDER BY balance DESC
            LIMIT 10
        """)
        top_balance = await cursor.fetchall()
        stats["top_balance"] = top_balance


        cursor = await db.execute("""
            SELECT user_id, username, first_name, xp, league
            FROM users
            ORDER BY xp DESC
            LIMIT 10
        """)
        top_xp = await cursor.fetchall()
        stats["top_xp"] = top_xp


        cursor = await db.execute("""
            SELECT user_id, username, first_name, invited, invited_profit
            FROM users
            ORDER BY invited DESC
            LIMIT 10
        """)
        top_invites = await cursor.fetchall()
        stats["top_invites"] = top_invites

    return stats


def format_stats_message(stats):
    """Форматирует статистику в красивое сообщение"""

    message = f"{EMOJI['stats']} <b>СТАТИСТИКА БОТА</b>\n\n"

    message += f"{EMOJI['profile']} <b>ПОЛЬЗОВАТЕЛИ:</b>\n"
    message += f"• Всего пользователей: <code>{stats.get('total_users', 0):,}</code>\n"
    message += f"• С депозитами: <code>{stats.get('users_with_deposits', 0):,}</code>\n"
    message += f"• С выводами: <code>{stats.get('users_with_withdrawals', 0):,}</code>\n"
    message += f"• Новых за сутки: <code>{stats.get('new_users_1d', 0):,}</code>\n\n"

    message += f"{EMOJI['money']} <b>ФИНАНСЫ:</b>\n"
    message += f"• Общий баланс: <code>{stats.get("total_balance", 0):,.2f}</code> {d}\n"
    message += f"• Средний баланс: <code>{stats.get("avg_balance", 0):,.2f}</code> {d}\n"
    message += f"• Всего депозитов: <code>{stats.get("total_deposits", 0):,.2f}</code> {d}\n"
    message += f"• Всего выводов: <code>{stats.get("total_withdrawals", 0):,.2f}</code> {d}\n"


    total_deposits = stats.get('total_deposits', 0)
    total_withdrawals = stats.get('total_withdrawals', 0)
    profit = total_deposits - total_withdrawals
    message += f"• Профит: <code>{profit:,.2f}</code> {d}\n"

    message += f"• Депозиты за сутки: <code>{stats.get("deposits_1d", 0):,.2f}</code> {d}\n\n"

    message += f"{EMOJI['game']} <b>ИГРЫ:</b>\n"
    message += f"• Всего игр: <code>{stats.get('total_games', 0):,}</code>\n"
    message += f"• Всего ставок: <code>{stats.get("total_bets", 0):,.2f}</code> {d}\n"
    message += f"• Побед: <code>{stats.get('total_wins', 0):,}</code>\n"
    message += f"• Поражений: <code>{stats.get('total_loses', 0):,}</code>\n"
    message += f"• Винрейт: <code>{stats.get('win_rate', 0):.1f}%</code>\n"
    message += f"• Выиграно: <code>{stats.get("total_amount_wins", 0):,.2f}</code> {d}\n"
    message += f"• Проиграно: <code>{stats.get("total_amount_loses", 0):,.2f}</code> {d}\n"


    total_amount_wins = stats.get('total_amount_wins', 0)
    total_amount_loses = stats.get('total_amount_loses', 0)
    game_profit = total_amount_wins - total_amount_loses

    message += f"• Профит: <code>{game_profit:,.2f}</code> {d}\n"

    total_bets = stats.get('total_bets', 0)
    if total_bets > 0:
        rtp = (total_bets + total_amount_wins - total_amount_loses) / total_bets * 100
        message += f"• RTP: <code>{rtp:.1f}%</code>\n"
    message += "\n"

    message += f"{EMOJI['tg']} <b>ИНВОЙСЫ:</b>\n"
    message += f"• Всего инвойсов: <code>{stats.get('total_invoices', 0):,}</code>\n"
    message += f"• Оплачено: <code>{stats.get('paid_invoices', 0):,}</code>\n"
    message += f"• Сумма оплат: <code>{stats.get("total_paid_amount", 0):,.2f}</code> {d}\n\n"

    message += f"{EMOJI['invited']} <b>РЕФЕРАЛЬНАЯ СИСТЕМА:</b>\n"
    message += f"• Всего приглашено: <code>{stats.get('total_invited', 0):,}</code>\n"
    message += f"• Прибыль от рефералов: <code>{stats.get("total_invited_profit", 0):,.2f}</code> {d}\n"
    message += f"• Заработано бонусов: <code>{stats.get("total_ref_bonus_earn", 0):,.2f}</code> {d}\n\n"

    message += f"{EMOJI['profit']} <b>XP И ЛИГИ:</b>\n"
    message += f"• Общий XP: <code>{stats.get('total_xp', 0):,.0f}</code>\n"
    message += f"• Средний XP: <code>{stats.get('avg_xp_per_user', 0):,.0f}</code>\n\n"


    if "league_stats" in stats and stats["league_stats"]:
        message += f"{EMOJI['trophy']} <b>РАСПРЕДЕЛЕНИЕ ПО ЛИГАМ:</b>\n"
        for league, count, avg_xp, total_balance in stats["league_stats"]:
            league_key = normalize_league_name(league)
            league_display = get_league_display_name(league_key)
            league_emoji = get_league_emoji(league_key)
            percentage = (count / stats["total_users"]) * 100 if stats["total_users"] > 0 else 0
            message += f"• {league_emoji} {league_display}: <code>{count}</code> ({percentage:.1f}%)\n"
        message += "\n"


    if "top_balance" in stats and stats["top_balance"]:
        message += f"{EMOJI['money']} <b>ТОП-10 ПО БАЛАНСУ:</b>\n"
        for i, (user_id, username, first_name, balance, xp, league) in enumerate(stats["top_balance"], 1):
            name = username or first_name or f"ID: {user_id}"
            league_key = normalize_league_name(league)  
            league_display = get_league_display_name(league_key)
            league_emoji = get_league_emoji(league_key)
            message += f"{i}. {name}: <code>{balance:,.2f}</code> {d} ({league_emoji} {league_display})\n"
        message += "\n"


    if "top_xp" in stats and stats["top_xp"]:
        message += f"{EMOJI['profit']} <b>ТОП-10 ПО XP:</b>\n"
        for i, (user_id, username, first_name, xp, league) in enumerate(stats["top_xp"], 1):
            name = username or first_name or f"ID: {user_id}"
            league_key = normalize_league_name(league)  
            league_display = get_league_display_name(league_key)  
            league_emoji = get_league_emoji(league_key)  
            message += f"{i}. {name}: <code>{xp:,.0f}</code> XP ({league_emoji} {league_display})\n"
        message += "\n"


    if "top_invites" in stats and stats["top_invites"]:
        message += f"{EMOJI['invited']} <b>ТОП-10 ПО ПРИГЛАШЕНИЯМ:</b>\n"
        for i, (user_id, username, first_name, invited, invited_profit) in enumerate(stats["top_invites"], 1):
            name = username or first_name or f"ID: {user_id}"
            league_key = normalize_league_name(
                league)  
            league_display = get_league_display_name(league_key)
            league_emoji = get_league_emoji(league_key)
            total_invited_profit = stats.get('total_invited_profit', 0)
            total_ref_bonus_earn = stats.get('total_ref_bonus_earn', 0)
            message += f"{i}. {name}: <code>{invited}</code> чел. ({invited_profit:,.2f}$) ({league_emoji} {league_display})\n"


    message += f"\n{EMOJI['info']} <i>Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}</i>"

    return message



@dp.message(Command("stats_short"))
async def stats_short_command(message: Message):
    """Краткая версия статистики"""
    if not is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет прав для использования этой команды.")
        return

    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute("""
                SELECT
                    COUNT(*) as total_users,
                    SUM(deposits) as total_deposits,
                    SUM(wintdraw) as total_withdrawals,
                    SUM(games) as total_games,
                    SUM(bets) as total_bets,
                    SUM(balance) as total_balance
                FROM users
            """)
            stats = await cursor.fetchone()

            if stats:
                message_text = (
                    f"{EMOJI['stats']} <b>КРАТКАЯ СТАТИСТИКА</b>\n\n"
                    f"{EMOJI['profile']} Пользователей: <code>{stats[0] or 0:,}</code>\n"
                    f"{EMOJI['deposit']} Депозиты: <code>${stats[1] or 0:,.2f}</code>\n"
                    f"{EMOJI['wintdraw']} Выводы: <code>${stats[2] or 0:,.2f}</code>\n"
                    f"{EMOJI['game']} Игр: <code>{stats[3] or 0:,}</code>\n"
                    f"{EMOJI['turnover']} Оборот: <code>${stats[4] or 0:,.2f}</code>\n"
                    f"{EMOJI['money']} Баланс: <code>${stats[5] or 0:,.2f}</code>\n\n"
                    f"{EMOJI['info']} <i>{datetime.now().strftime('%d.%m.%Y %H:%M')}</i>"
                )
                await message.answer(message_text, parse_mode="HTML")
            else:
                await message.answer("❌ Не удалось получить статистику.")

    except Exception as e:
        logger.error(f"Ошибка при сборе краткой статистики: {e}")
        await message.answer(f"❌ Ошибка: {str(e)}")



class ChannelPostStates(StatesGroup):
    waiting_for_content = State()
    waiting_for_button = State()
    preview_sent = State()



class PostData:
    def __init__(self):
        self.text: Optional[str] = None
        self.media_type: Optional[str] = None
        self.media_id: Optional[str] = None
        self.button_text: Optional[str] = None
        self.button_url: Optional[str] = None
        self.preview_message_id: Optional[int] = None

    def reset(self):
        self.__init__()



user_posts = {}



@dp.message(Command("post"))
async def post_command(message: types.Message, state: FSMContext):
    """
    Запускает процесс создания поста для канала (только для админа)
    """
    user_id = message.from_user.id

    if not is_admin(user_id):
        pass


    user_posts[user_id] = PostData()
    await state.set_state(ChannelPostStates.waiting_for_content)

    await message.answer(
        f"{EMOJI['tg']} *Создание поста для канала*\n\n"
        "Отправьте сообщение, которое хотите опубликовать:\n\n"
        "• *Текст* - с HTML разметкой\n"
        "• *Медиа* - фото, GIF или видео (опционально)\n\n"
        "Пример текста с HTML:\n"
        "<b>Заголовок</b>\n"
        "<i>Курсивный текст</i>\n"
        "<a href='https://example.com'>Ссылка</a>\n\n"
        "Отправьте текст и/или медиафайл одним сообщением.",
        parse_mode="HTML"
    )



@dp.message(ChannelPostStates.waiting_for_content)
async def handle_content(message: types.Message, state: FSMContext):
    """
    Обрабатывает контент поста (текст и медиа)
    """
    user_id = message.from_user.id

    if user_id not in user_posts:
        await message.answer("❌ Сессия истекла. Используйте /post для начала.")
        await state.clear()
        return

    post_data = user_posts[user_id]


    if message.photo:

        post_data.media_type = "photo"
        post_data.media_id = message.photo[-1].file_id
        post_data.text = message.caption or ""

    elif message.video:

        post_data.media_type = "video"
        post_data.media_id = message.video.file_id
        post_data.text = message.caption or ""

    elif message.animation:

        post_data.media_type = "animation"
        post_data.media_id = message.animation.file_id
        post_data.text = message.caption or ""

    elif message.text:

        post_data.media_type = None
        post_data.media_id = None
        post_data.text = message.text

    else:
        await message.answer(f"{EMOJI['krest']} Неподдерживаемый тип контента. Отправьте текст, фото, видео или GIF.")
        return


    await state.set_state(ChannelPostStates.waiting_for_button)

    await message.answer(
        f"{EMOJI['galka']} *Контент получен!*\n\n"
        "Теперь укажите данные для кнопки под сообщением:\n\n"
        "1. *Текст кнопки* - что будет написано на кнопке\n"
        "2. *Ссылка* - куда будет вести кнопка\n\n"
        "Отправьте в формате:\n"
        "<code>Текст кнопки | https://example.com</code>",
        parse_mode="HTML"
    )



@dp.message(ChannelPostStates.waiting_for_button, F.text)
async def handle_button_data(message: types.Message, state: FSMContext):
    """
    Обрабатывает данные кнопки и показывает предпросмотр
    """
    user_id = message.from_user.id

    if user_id not in user_posts:
        await message.answer(f"{EMOJI['krest']} Сессия истекла. Используйте /post для начала.")
        await state.clear()
        return

    post_data = user_posts[user_id]

    try:

        button_data = message.text.strip()

        if "|" not in button_data:
            await message.answer(
                f"{EMOJI['krest']} *Неверный формат!*\n\n"
                "Используйте формат:\n"
                "<code>Текст кнопки | https://example.com</code>",
                parse_mode="HTML"
            )
            return

        button_text, button_url = button_data.split("|", 1)
        button_text = button_text.strip()
        button_url = button_url.strip()


        if not button_url.startswith(("http://", "https://")):
            button_url = "https://" + button_url


        post_data.button_text = button_text
        post_data.button_url = button_url


        preview_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="Подтвердить", callback_data="confirm_post",
                                         icon_custom_emoji_id="5260416304224936047"),
                    InlineKeyboardButton(text="Отменить", callback_data="cancel_post",
                                         icon_custom_emoji_id="5260342697075416641")
                ]
            ]
        )


        preview_message = None

        if post_data.media_type == "photo":
            preview_message = await message.answer_photo(
                photo=post_data.media_id,
                caption=f"{EMOJI['eye']} *ПРЕДПРОСМОТР ПОСТА:*\n\n{post_data.text}\n\n"
                        f"Кнопка: {button_text}\n"
                        f"Ссылка: {button_url}",
                parse_mode="HTML",
                reply_markup=preview_keyboard
            )

        elif post_data.media_type == "video":
            preview_message = await message.answer_video(
                video=post_data.media_id,
                caption=f"{EMOJI['eye']} *ПРЕДПРОСМОТР ПОСТА:*\n\n{post_data.text}\n\n"
                        f"Кнопка: {button_text}\n"
                        f"Ссылка: {button_url}",
                parse_mode="HTML",
                reply_markup=preview_keyboard
            )

        elif post_data.media_type == "animation":
            preview_message = await message.answer_animation(
                animation=post_data.media_id,
                caption=f"{EMOJI['eye']} *ПРЕДПРОСМОТР ПОСТА:*\n\n{post_data.text}\n\n"
                        f"Кнопка: {button_text}\n"
                        f"Ссылка: {button_url}",
                parse_mode="HTML",
                reply_markup=preview_keyboard
            )

        else:

            preview_message = await message.answer(
                text=f"{EMOJI['eye']} *ПРЕДПРОСМОТР ПОСТА:*\n\n{post_data.text}\n\n"
                     f"Кнопка: {button_text}\n"
                     f"Ссылка: {button_url}",
                parse_mode="HTML",
                reply_markup=preview_keyboard
            )


        if preview_message:
            post_data.preview_message_id = preview_message.message_id

        await state.set_state(ChannelPostStates.preview_sent)

    except Exception as e:
        logger.error(f"Error creating preview: {e}")
        await message.answer(
            f"{EMOJI['krest']} *Произошла ошибка при создании предпросмотра*\n\n"
            "Пожалуйста, попробуйте снова",
            parse_mode="HTML"
        )



@dp.callback_query(F.data.in_(["confirm_post", "cancel_post"]))
async def handle_preview_actions(callback: types.CallbackQuery, state: FSMContext):
    """
    Обрабатывает действия с предпросмотром (подтвердить/отменить)
    """
    user_id = callback.from_user.id

    if user_id not in user_posts:
        await callback.answer(f"{EMOJI['krest']} Сессия истекла")
        await state.clear()
        return

    post_data = user_posts[user_id]

    if callback.data == "confirm_post":

        try:

            channel_keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text=post_data.button_text, url=post_data.button_url)]
                ]
            )


            if post_data.media_type == "photo":
                await bot.send_photo(
                    chat_id=CHANNEL_NEWS,
                    photo=post_data.media_id,
                    caption=post_data.text,
                    parse_mode="HTML",
                    reply_markup=channel_keyboard
                )

            elif post_data.media_type == "video":
                await bot.send_video(
                    chat_id=CHANNEL_NEWS,
                    video=post_data.media_id,
                    caption=post_data.text,
                    parse_mode="HTML",
                    reply_markup=channel_keyboard
                )

            elif post_data.media_type == "animation":
                await bot.send_animation(
                    chat_id=CHANNEL_NEWS,
                    animation=post_data.media_id,
                    caption=post_data.text,
                    parse_mode="HTML",
                    reply_markup=channel_keyboard
                )

            else:

                await bot.send_message(
                    chat_id=CHANNEL_NEWS,
                    text=post_data.text,
                    parse_mode="HTML",
                    reply_markup=channel_keyboard
                )

            await callback.answer("✅ Пост успешно опубликован в канале!")
            await callback.message.edit_text(
                f"{EMOJI['galka']} *Пост опубликован в канале!*\n\n"
                f"Канал: {CHANNEL_NEWS}\n"
                f"Кнопка: {post_data.button_text}\n"
                f"Ссылка: {post_data.button_url}",
                parse_mode="HTML"
            )

        except Exception as e:
            logger.error(f"Error sending to channel: {e}")
            await callback.answer(f"{EMOJI['krest']} Ошибка при отправке в канал")
            await callback.message.edit_text(
                f"{EMOJI['krest']} *Ошибка при отправке в канал*\n\n"
                "Проверьте права бота в канале.",
                parse_mode="HTML"
            )

    elif callback.data == "cancel_post":

        await callback.answer(f"{EMOJI['krest']} Пост отменен")
        await callback.message.delete()


    if user_id in user_posts:
        del user_posts[user_id]

    await state.clear()



@dp.message(Command("cancell"))
async def cancel_command(message: types.Message, state: FSMContext):
    """
    Отменяет текущий процесс
    """
    user_id = message.from_user.id

    if not is_admin(user_id):
        pass


    if user_id in user_posts:
        post_data = user_posts[user_id]
        if post_data.preview_message_id:
            try:
                await bot.delete_message(
                    chat_id=message.chat.id,
                    message_id=post_data.preview_message_id
                )
            except:
                pass

        del user_posts[user_id]

    await state.clear()
    await message.answer(f"{EMOJI['krest']} Процесс создания поста отменен.")




@dp.message(lambda m: m.text and m.text.lower().startswith("дать"))
async def give_balance_message(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split()


    if len(args) not in (3, 4):
        await message.reply(
            f"{EMOJI['krest']} Неправильный формат.\n\n"
            "Используйте:\n"
            "дать <сумма> <user_id> [wager]\n\n"
            "Пример:\n"
            "дать 100 123456789\n"
            "дать 100 123456789 10",
            parse_mode="HTML"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
        user_id = int(args[2])
        wager = float(args[3].replace(",", ".")) if len(args) == 4 else 0.0
    except ValueError:
        await message.reply(
            f"{EMOJI['krest']} Ошибка: сумма, user_id и wager должны быть числами",
            parse_mode="HTML"
        )
        return

    if amount <= 0:
        await message.reply(
            f"{EMOJI['krest']} Сумма должна быть положительной",
            parse_mode="HTML"
        )
        return

    if wager < 0:
        await message.reply(
            f"{EMOJI['krest']} Вейджер не может быть отрицательным",
            parse_mode="HTML"
        )
        return

    balances = await get_user_balance(user_id)
    if balances is None:
        await message.reply(
            f"{EMOJI['krest']} Пользователь с ID {user_id} не найден",
            parse_mode="HTML"
        )
        return

    current_balance = balances["balance"]
    current_shrx_balance = balances["shrx_balance"]

    new_balance = current_balance + amount




    await set_user_balance(
        user_id=user_id,
        balance=new_balance,
        bonusbalance=current_shrx_balance
    )




    if wager > 0:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                UPDATE users
                SET wager = wager + ?,
                    wager_start = wager_start + ?
                WHERE user_id = ?
            """, (wager, wager, user_id))
            await db.commit()




    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                "SELECT first_name, last_name FROM users WHERE user_id = ?",
                (user_id,)
        ) as cursor:
            row = await cursor.fetchone()

    if row:
        first_name, last_name = row
        display_name = (
            f"{first_name} {last_name}"
            if first_name and last_name
            else first_name or "Аноним"
        )
    else:
        display_name = f"ID: {user_id}"




    await message.reply(
        f"{EMOJI['galka']} Баланс обновлен!\n\n"
        f"{EMOJI['profile']} Пользователь: {display_name}\n"
        f"{EMOJI['eye']} ID: {user_id}\n"
        f"{EMOJI['da']} Баланс: +{amount:.2f}$\n"
        f"{EMOJI['trophy']} Вейджер: +{wager:.2f}$\n\n"
        f"{EMOJI['money']} Новый баланс: {new_balance:.2f} {EMOJI['dollar']}",
        parse_mode="HTML"
    )



@dp.message(lambda m: m.text and m.text.lower().startswith("забрать"))
async def take_balance_message(message: Message):
    """
    Сообщение: забрать <сумма> <user_id>
    Вычитает указанную сумму из баланса пользователя
    """
    if message.from_user.id != ADMIN_ID:
        return  

    args = message.text.split()
    if len(args) != 3:
        await message.reply(
            f"{EMOJI['krest']} Неправильный формат. Используйте: забрать <сумма> <user_id>\n"
            "Пример: забрать 50 123456789",
            parse_mode="HTML"
        )
        return

    try:
        amount = float(args[1].replace(",", "."))
        user_id = int(args[2])
    except ValueError:
        await message.reply(
            f"{EMOJI['krest']} Ошибка: сумма должна быть числом, user_id - целым числом",
            parse_mode="HTML"
        )
        return

    if amount <= 0:
        await message.reply(
            f"{EMOJI['krest']} Сумма должна быть положительной",
            parse_mode="HTML"
        )
        return


    balances = await get_user_balance(user_id)
    if balances is None:
        await message.reply(f"{EMOJI['krest']} Пользователь с ID {user_id} не найден", parse_mode="HTML")
        return

    current_balance = balances['balance']
    current_shrx_balance = balances['shrx_balance']


    new_balance = current_balance - amount
    await set_user_balance(user_id, balance=new_balance, bonusbalance=current_shrx_balance)


    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT first_name, last_name FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
    if row:
        first_name, last_name = row
        display_name = f"{first_name} {last_name}" if first_name and last_name else first_name or "Аноним"
    else:
        display_name = f"ID: {user_id}"

    await message.reply(
        f"{EMOJI['galka']} Баланс обновлен!\n\n"
        f"{EMOJI['profile']} Пользователь: {display_name}\n"
        f"{EMOJI['eye']} ID: {user_id}\n"
        f"{EMOJI['da']} Списано: -{amount:.2f}$\n\n"
        f"{EMOJI['money']} Баланс: {new_balance:.2f} {EMOJI['dollar']}",
        parse_mode="HTML"
    )



@dp.message(lambda m: m.text and m.text.lower().startswith("/check"))
async def check_user_command(message: Message):
    if not is_admin(message.from_user.id):
        return

    args = message.text.split()
    if len(args) < 2:
        await message.reply("<b>Формат:</b> /check user_id [usdt|sharx|funs|games|transactions]", parse_mode="HTML")
        return

    try:
        uid = int(args[1])
    except ValueError:
        await message.reply("ID должен быть числом")
        return

    check_type = args[2].lower() if len(args) > 2 else "usdt"

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (uid,)) as cur:
            user = await cur.fetchone()

    if not user:
        await message.reply("Пользователь не найден")
        return

    fn = user["first_name"] or "Аноним"

    if check_type in ("usdt", "sharx", "funs"):
        if check_type == "usdt":
            bal = user["balance"] or 0
            dep = user["deposits"] or 0
            wd = user["wintdraw"] or 0
            games = user["games"] or 0
            bets = user["bets"] or 0
            wins = user["wins"] or 0
            loses = user["loses"] or 0
            wr = user["winrate"] or 0
            aw = user["amount_wins"] or 0
            al = user["amount_loses"] or 0
            mw = user["max_win"] or 0
            mk = user["max_koefficient"] or 0
            prof = aw - al
            d = EMOJI['usdt']
            text = (
                f"<b>{EMOJI.get('stats','📊')} {fn} — USDT</b>\n\n"
                f"<b><blockquote>"
                f"{EMOJI.get('deposit','💰')} Пополнений: {dep:.2f} {d}\n"
                f"{EMOJI.get('wintdraw','💸')} Выводов: {wd:.2f} {d}\n\n"
                f"{EMOJI.get('game','🎮')} Сыграно игр: {games}\n"
                f"{EMOJI.get('turnover','🔄')} Оборот: {bets:.2f} {d}\n"
                f"{EMOJI.get('winrate','📈')} Винрейт: {wr:.2f}%\n\n"
                f"{EMOJI.get('wins','✅')} Выиграно: {aw:.2f} {d}\n"
                f"{EMOJI.get('loses','❌')} Проиграно: {al:.2f} {d}\n"
                f"{EMOJI.get('profit','📊')} Профит: {prof:+.2f} {d}\n\n"
                f"{EMOJI.get('rocket2','🚀')} Макс. коэф: x{mk:.2f}\n"
                f"{EMOJI.get('max_win','🤑')} Макс. выигрыш: {mw:.2f} {d}\n"
                f"</blockquote></b>"
            )
        elif check_type == "sharx":
            shrx = user["shrx_balance"] or 0
            sg = user["shrx_games"] or 0
            sw = user["shrx_wins"] or 0
            sl = user["shrx_losses"] or 0
            sb = user["shrx_bets"] or 0
            saw = user["shrx_amount_wins"] or 0
            sal = user["shrx_amount_loses"] or 0
            smw = user["shrx_max_win"] or 0
            smk = user["shrx_max_coeff"] or 0
            swr = (sw / (sw + sl) * 100) if (sw + sl) > 0 else 0
            sp = saw - sal
            d = EMOJI.get('SHARX','💎')
            text = (
                f"<b>{EMOJI.get('stats','📊')} {fn} — SHARX</b>\n\n"
                f"<b><blockquote>"
                f"{d} Баланс: {shrx:.2f}\n\n"
                f"{EMOJI.get('game','🎮')} Игр: {sg}\n"
                f"{EMOJI.get('turnover','🔄')} Оборот: {sb:.2f} {d}\n"
                f"{EMOJI.get('winrate','📈')} Винрейт: {swr:.1f}%\n\n"
                f"{EMOJI.get('wins','✅')} Выиграно: {saw:.2f} {d}\n"
                f"{EMOJI.get('loses','❌')} Проиграно: {sal:.2f} {d}\n"
                f"{EMOJI.get('profit','📊')} Профит: {sp:+.2f} {d}\n\n"
                f"{EMOJI.get('rocket2','🚀')} Макс. коэф: x{smk:.2f}\n"
                f"{EMOJI.get('max_win','🤑')} Макс. выигрыш: {smw:.2f} {d}\n"
                f"</blockquote></b>"
            )
        else:
            fb = user["funs_balance"] or 0
            fg = user["funs_games"] or 0
            fw = user["funs_wins"] or 0
            fl = user["funs_losses"] or 0
            fbet = user["funs_bets"] or 0
            faw = user["funs_amount_wins"] or 0
            fal = user["funs_amount_loses"] or 0
            fwr = (fw / (fw + fl) * 100) if (fw + fl) > 0 else 0
            fp = faw - fal
            text = (
                f"<b>{EMOJI.get('stats','📊')} {fn} — FUNS</b>\n\n"
                f"<b><blockquote>"
                f"{EMOJI['funs']} Баланс: {fb:.0f}\n\n"
                f"{EMOJI.get('game','🎮')} Игр: {fg}\n"
                f"{EMOJI.get('turnover','🔄')} Оборот: {fbet:.0f} {EMOJI['funs']}\n"
                f"{EMOJI.get('winrate','📈')} Винрейт: {fwr:.1f}%\n\n"
                f"{EMOJI.get('wins','✅')} Выиграно: {faw:.0f} {EMOJI['funs']}\n"
                f"{EMOJI.get('loses','❌')} Проиграно: {fal:.0f} {EMOJI['funs']}\n"
                f"{EMOJI.get('profit','📊')} Профит: {fp:+.0f} {EMOJI['funs']}\n"
                f"</blockquote></b>"
            )
        await message.answer(text, parse_mode="HTML")

    elif check_type == "games":
        kb = [
            [InlineKeyboardButton(text="Кубики", callback_data=f"admg_{uid}_dice", icon_custom_emoji_id="5890885351152553528"),
             InlineKeyboardButton(text="Слоты", callback_data=f"admg_{uid}_slots", icon_custom_emoji_id="5915833712368424979")],
            [InlineKeyboardButton(text="Футбол", callback_data=f"admg_{uid}_football", icon_custom_emoji_id="5451811677706167149"),
             InlineKeyboardButton(text="Баскетбол", callback_data=f"admg_{uid}_basketball", icon_custom_emoji_id="5384088040677319401")],
            [InlineKeyboardButton(text="Боулинг", callback_data=f"admg_{uid}_bowling", icon_custom_emoji_id="5891120371762990493"),
             InlineKeyboardButton(text="Дартс", callback_data=f"admg_{uid}_darts", icon_custom_emoji_id="5891181334528789506")],
            [InlineKeyboardButton(text="Мины", callback_data=f"admg_{uid}_mines", icon_custom_emoji_id="5469654973308476699"),
             InlineKeyboardButton(text="Башня", callback_data=f"admg_{uid}_tower", icon_custom_emoji_id="5452032666658444888"),
             InlineKeyboardButton(text="Твист", callback_data=f"admg_{uid}_twist", icon_custom_emoji_id="5461126473928691442")],
            [InlineKeyboardButton(text="Рулетка", callback_data=f"admg_{uid}_roulete", icon_custom_emoji_id="6231189310960311699"),
             InlineKeyboardButton(text="Русская рулетка", callback_data=f"admg_{uid}_russianroulete", icon_custom_emoji_id="5222378729526811041")],
            [InlineKeyboardButton(text="Кено", callback_data=f"admg_{uid}_keno", icon_custom_emoji_id="5426900601101374618"),
             InlineKeyboardButton(text="Коллектор", callback_data=f"admg_{uid}_collector", icon_custom_emoji_id="5220181540222291016"),
             InlineKeyboardButton(text="Рыбалка", callback_data=f"admg_{uid}_fishing", icon_custom_emoji_id="5343609421316521960")]
        ]
        await message.answer(f"<b>🎮 Игры пользователя {fn}:</b>", parse_mode="HTML",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

    elif check_type == "transactions":
        await message.answer(f"<b>📊 Транзакции {fn}:</b>", parse_mode="HTML",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                 [InlineKeyboardButton(text="Депозиты", callback_data=f"admt_{uid}_dep"),
                                  InlineKeyboardButton(text="Выводы", callback_data=f"admt_{uid}_wd")],
                                 [InlineKeyboardButton(text="Все", callback_data=f"admt_{uid}_all")]
                             ]))
    else:
        await message.reply("<b>Формат:</b> /check user_id [usdt|sharx|funs|games|transactions]", parse_mode="HTML")


@dp.callback_query(F.data.startswith("admg_"))
async def admin_game_detail_callback(call: CallbackQuery):
    parts = call.data.split("_")
    uid = int(parts[1])
    game_type = parts[2]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT COUNT(*) as cnt, SUM(bet_amount) as total_bet,
                   SUM(amount_win) as total_won, SUM(amount_lose) as total_lost,
                   MAX(coefficient) as max_koef,
                   SUM(CASE WHEN amount_win > 0 THEN 1 ELSE 0 END) as wins,
                   SUM(CASE WHEN amount_lose > 0 THEN 1 ELSE 0 END) as losses
            FROM game_results_log WHERE user_id = ? AND game_type = ?
        """, (uid, game_type)) as cur:
            row = await cur.fetchone()

    if not row or not row["cnt"]:
        text = f"<b>🎮 {game_type}: нет данных</b>"
    else:
        cnt = row["cnt"] or 0
        tb = row["total_bet"] or 0
        tw = row["total_won"] or 0
        tl = row["total_lost"] or 0
        mk = row["max_koef"] or 0
        w = row["wins"] or 0
        l = row["losses"] or 0
        wr = (w / cnt * 100) if cnt > 0 else 0
        prof = tw - tl
        text = (
            f"<b>{EMOJI.get('stats','📊')} {game_type}</b>\n\n"
            f"<b><blockquote>"
            f"{EMOJI.get('game','🎮')} Ставок — {cnt}\n\n"
            f"{EMOJI.get('wins','✅')} Выиграно — {w}\n"
            f"{EMOJI.get('loses','❌')} Проиграно — {l}\n\n"
            f"{EMOJI.get('winrate','📈')} Процент побед — {wr:.0f}%\n\n"
            f"{EMOJI.get('rocket2','🚀')} Макс. множитель — x{mk:.2f}\n\n"
            f"{EMOJI.get('turnover','🔄')} Оборот — {tb:.2f} {EMOJI['usdt']}\n"
            f"{EMOJI.get('wins','✅')} Выиграно — {tw:.2f} {EMOJI['usdt']}\n\n"
            f"{EMOJI.get('profit','📊')} Профит — {prof:+.2f} {EMOJI['usdt']}"
            f"</blockquote></b>"
        )
    await call.message.edit_text(text, parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data.startswith("admt_"))
async def admin_tx_detail_callback(call: CallbackQuery):
    parts = call.data.split("_")
    uid = int(parts[1])
    tx_filter = parts[2]

    async with aiosqlite.connect(DB_PATH) as db:
        if tx_filter == "dep":
            async with db.execute("SELECT amount, created_at FROM deposits_log WHERE user_id = ? ORDER BY created_at DESC LIMIT 10", (uid,)) as cur:
                rows = await cur.fetchall()
            title = "Депозиты"
        elif tx_filter == "wd":
            async with db.execute("SELECT amount, created_at FROM wintdraw_log WHERE user_id = ? ORDER BY created_at DESC LIMIT 10", (uid,)) as cur:
                rows = await cur.fetchall()
            title = "Выводы"
        else:
            all_t = []
            async with db.execute("SELECT amount, created_at FROM deposits_log WHERE user_id = ?", (uid,)) as cur:
                all_t.extend([(r[0], r[1], "dep") for r in await cur.fetchall()])
            async with db.execute("SELECT amount, created_at FROM wintdraw_log WHERE user_id = ?", (uid,)) as cur:
                all_t.extend([(r[0], r[1], "wd") for r in await cur.fetchall()])
            all_t.sort(key=lambda x: x[1] or "", reverse=True)
            rows = all_t[:10]
            title = "Все транзакции"

    if not rows:
        text = f"<b>📊 {title}: нет данных</b>"
    else:
        lines = []
        for r in rows:
            amt = r[0] or 0
            dt = r[1]
            lines.append(f"<b>• {amt:.2f}</b> {EMOJI['usdt']} <b>— {dt}</b>")
        text = f"<b>📊 {title}:</b>\n\n" + "\n".join(lines)

    await call.message.edit_text(text, parse_mode="HTML")
    await call.answer()


async def channel_queue_worker(bot):
    while True:
        queue_id = None
        try:
            async with aiosqlite.connect(DB_PATH) as db:


                async with QUEUE_LOCK:
                    async with db.execute("""
                        SELECT id, payload
                        FROM channel_queue
                        WHERE status = 0
                        ORDER BY id ASC
                        LIMIT 1
                    """) as cursor:
                        row = await cursor.fetchone()

                    if not row:
                        await asyncio.sleep(1)
                        continue

                    queue_id, payload = row


                    await db.execute("""
                        UPDATE channel_queue
                        SET status = 1
                        WHERE id = ?
                    """, (queue_id,))
                    await db.commit()




            data = json.loads(payload or "{}")
            chat_id = data.get("chat_id")

            if not chat_id:
                raise ValueError("chat_id is None")

            steps = data.get("steps")




            if steps:

                for step in steps:
                    t = step.get("type")

                    try:

                        if t == "message":
                            await bot.send_message(
                                chat_id,
                                step.get("text", ""),
        parse_mode="HTML"
    )




                        elif t == "forward":
                            await bot.forward_message(
                                chat_id=chat_id,
                                from_chat_id=step["from_chat_id"],
                                message_id=step["message_id"]
                            )


                        elif t == "copy":
                            await bot.copy_message(
                                chat_id=chat_id,
                                from_chat_id=step["from_chat_id"],
                                message_id=step["message_id"]
                            )


                        elif t == "dice":
                            await bot.send_dice(
                                chat_id=chat_id,
                                emoji=step.get("emoji", "ЁЯО▓")
                            )


                        elif t == "animation":
                            kb = None
                            if step.get("reply_markup"):
                                kb = InlineKeyboardMarkup.model_validate(step["reply_markup"])

                            await bot.send_animation(
                                chat_id=chat_id,
                                animation=step["animation"],
                                caption=step.get("caption"),
                                parse_mode="HTML",
                                reply_markup=kb
                            )

                        await asyncio.sleep(step.get("delay", 2))


                    except TelegramRetryAfter as e:
                        await asyncio.sleep(e.retry_after)


                    except Exception as step_err:
                        print(f"[QUEUE STEP ERROR] {step_err}")




            else:
                kb = None
                if data.get("reply_markup"):
                    kb = InlineKeyboardMarkup.model_validate(data["reply_markup"])

                try:
                    await bot.send_animation(
                        chat_id=chat_id,
                        animation=data["animation"],
                        caption=data.get("caption"),
                        parse_mode="HTML",
                        reply_markup=kb
                    )

                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after)




            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("""
                    UPDATE channel_queue
                    SET status = 2
                    WHERE id = ?
                """, (queue_id,))
                await db.commit()

        except Exception as e:
            print("Queue worker error:", e)


            try:
                async with aiosqlite.connect(DB_PATH) as db:
                    if queue_id is not None:
                        await db.execute("""
                            UPDATE channel_queue
                            SET status = CASE
                                WHEN retries >= 5 THEN 3
                                ELSE 0
                            END,
                            retries = retries + 1
                            WHERE id = ?
                        """, (queue_id,))
                        await db.commit()
            except Exception as db_err:
                print("Queue rollback error:", db_err)

        await asyncio.sleep(1)



@dp.message(Command("stop"))

async def bonus_cleanup_worker():
    while True:
        await clear_expired_bonuses()
        await asyncio.sleep(600)

async def weekly_bonus_job():
    now = datetime.now(MOSCOW_TZ)
    today = now.strftime("%Y-%m-%d")

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR IGNORE INTO daily_bonus_stats(stat_date, bonus_type)
            VALUES (?, 'weekly')
        """, (today,))
        await db.commit()

    success = 0
    failed = 0

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT user_id, league
            FROM users
        """) as cursor:
            users = await cursor.fetchall()

        for user in users:
            user_id = user["user_id"]
            league = user["league"]

            if not is_weekly_available(league):
                continue

            deposits_7d = await get_deposits_last_7_days(user_id)
            percent = get_weekly_bonus_amount(league)

            bonus = deposits_7d * percent / 100

            if bonus <= 0:
                continue

            try:
                await db.execute("""
                    UPDATE users
                    SET
                        balance = balance + ?,
                        last_weekly_bonus_at = ?
                    WHERE user_id = ?
                """, (
                    bonus,
                    now.isoformat(),
                    user_id
                ))

                await db.execute("""
                    UPDATE daily_bonus_stats
                    SET
                        sent_success = sent_success + 1,
                        claimed_users = claimed_users + 1,
                        claimed_amount = claimed_amount + ?
                    WHERE stat_date = ? AND bonus_type = 'weekly'
                """, (
                    bonus,
                    today
                ))

                await bot.send_message(
                    user_id,
                    (
                        f"<b>{EMOJI['tg']} Еженедельный бонус!\n\n"
                        f"{EMOJI['gift']} Сумма {fmt_cash(bonus, await user_currency(user_id))} зачислена на баланс\n"
                        f"<blockquote><b>{EMOJI['cat']} Приятной игры!</b></blockquote></b>"
                    ),
                    reply_markup=create_close_keyboard(),
                    parse_mode="HTML"
                )

                success += 1

            except Exception:
                failed += 1

        await db.commit()

        await db.execute("""
            UPDATE daily_bonus_stats
            SET sent_failed = sent_failed + ?
            WHERE stat_date = ? AND bonus_type = 'weekly'
        """, (failed, today))

        await db.commit()

async def monthly_bonus_job():
    now = datetime.now(MOSCOW_TZ)
    today = now.strftime("%Y-%m-%d")

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR IGNORE INTO daily_bonus_stats(stat_date, bonus_type)
            VALUES (?, 'monthly')
        """, (today,))
        await db.commit()

    success = 0
    failed = 0

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT user_id, league
            FROM users
        """) as cursor:
            users = await cursor.fetchall()

        for user in users:
            user_id = user["user_id"]
            league = user["league"]

            if not is_monthly_available(league):
                continue

            profit = await get_monthly_profit(user_id)
            bonus_limit = get_monthly_bonus_amount(league)

            if profit > -bonus_limit:
                continue

            bonus = bonus_limit

            try:
                await db.execute("""
                    UPDATE users
                    SET
                        balance = balance + ?,
                        last_monthly_bonus_at = ?
                    WHERE user_id = ?
                """, (
                    bonus,
                    now.isoformat(),
                    user_id
                ))

                await db.execute("""
                    UPDATE daily_bonus_stats
                    SET
                        sent_success = sent_success + 1,
                        claimed_users = claimed_users + 1,
                        claimed_amount = claimed_amount + ?
                    WHERE stat_date = ? AND bonus_type = 'monthly'
                """, (
                    bonus,
                    today
                ))

                await bot.send_message(
                    user_id,
                    (
                        f"<b>{EMOJI['tg']} Ежемесячный бонус!\n\n"
                        f"{EMOJI['gift']} Сумма {fmt_cash(bonus, await user_currency(user_id))} зачислена на баланс\n"
                        f"<blockquote><b>{EMOJI['cat']} Приятной игры!</b></blockquote></b>"
                    ),
                    reply_markup=create_close_keyboard(),
                    parse_mode="HTML"
                )

                success += 1

            except Exception:
                failed += 1

        await db.commit()

        await db.execute("""
            UPDATE daily_bonus_stats
            SET sent_failed = sent_failed + ?
            WHERE stat_date = ? AND bonus_type = 'monthly'
        """, (failed, today))

        await db.commit()


@dp.message(Command("bonuses_log"))

async def run_nickname_lottery():
    now = datetime.now(MOSCOW_TZ)

    candidates = []
    winner_names = []

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT user_id, nickname_active_since
            FROM users
            WHERE nickname_active_since IS NOT NULL
        """) as cursor:
            users = await cursor.fetchall()

        for user in users:
            try:
                active_since = datetime.fromisoformat(user["nickname_active_since"])

                if now - active_since >= timedelta(hours=24):
                    candidates.append(user["user_id"])

            except Exception as e:
                print(f"Lottery candidate error {user['user_id']}: {e}")

        if not candidates:
            return

        winners = random.sample(candidates, min(5, len(candidates)))

        prize = f"1000 SHARX {EMOJI.get('SHARX', '💎')}"

        for user_id in winners:
            await db.execute("""
                UPDATE users
                SET shrx_balance = shrx_balance + 1000,
                    wager = wager + 40,
                    wager_start = wager_start + 40
                WHERE user_id = ?
            """, (user_id,))

            await db.execute("""
                INSERT INTO bonus_log (user_id, bonus_type, amount, sent, claimed, expired)
                VALUES (?, 'raffle', ?, 1, 1, 0)
            """, (user_id, 1000.0))

            try:
                chat = await bot.get_chat(user_id)

                name = f"@{chat.username}" if chat.username else chat.first_name
                winner_names.append(f"тАв {name} тАФ {prize}")

                await bot.send_message(
                    user_id,
                    (
                        f"<b>{EMOJI['cat']} Поздравляем — Вы выиграли в ежедневном розыгрыше за приписку!\n\n"
                        f"{EMOJI['gift']} Начислено: {prize}</b>"
                    ),
                    parse_mode="HTML", reply_markup=create_close_keyboard()
                )

            except Exception as e:
                print(
                    f"Lottery reward error "
                    f"{user_id}: {e}"
                )

        await db.commit()

    winners_text = "\n".join(winner_names)


    msg = await bot.send_photo(
        chat_id=ADMIN_ID,
        photo=PHOTO_GIFT,
        caption=(
            f"<b>{EMOJI['gift']} "
            f"Ежедневный розыгрыш за приписку завершён!\n\n"

            f"{EMOJI['bank']} Призовой фонд: 5000 SHARX {EMOJI.get('SHARX', '💎')}\n"
            f"{EMOJI['trophy']} Победителей: {len(winners)}\n\n"

            f"{EMOJI['invited']} Победители:\n"
            f"<blockquote><b>{winners_text}</b></blockquote>\n\n"

            f"<blockquote>"
            f"{EMOJI['cat']} Следующий розыгрыш завтра в 21:00 МСК"
            f"</blockquote></b>"
        ),
        parse_mode="HTML"
    )


    await bot.forward_message(
        chat_id=CHANNEL_ID,
        from_chat_id=ADMIN_ID,
        message_id=msg.message_id
    )

async def sync_nickname_status():
    now = datetime.now(MOSCOW_TZ)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute("""
            SELECT
                user_id,
                nickname_active_since
            FROM users
        """) as cursor:
            users = await cursor.fetchall()

        for user in users:
            user_id = user["user_id"]

            try:
                chat = await bot.get_chat(user_id)
                about = await get_user_about(bot, user_id)

                has_tag = has_duckwin_name(about)

                active_since = user["nickname_active_since"]

                if has_tag and not active_since:
                    await db.execute(
                        """
                        UPDATE users
                        SET nickname_active_since = ?, has_bio = 1, case_lock = 1
                        WHERE user_id = ?
                        """,
                        (
                            now.isoformat(),
                            user_id
                        )
                    )

                elif not has_tag and active_since:
                    await db.execute(
                        """
                        UPDATE users
                        SET nickname_active_since = NULL
                        WHERE user_id = ?
                        """,
                        (user_id,)
                    )

            except Exception as e:
                print(
                    f"[NICKNAME_SYNC] "
                    f"user={user_id} "
                    f"error={e}"
                )

        

        await db.commit()

import asyncio
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InputMediaPhoto, InputMediaVideo, InputMediaAnimation
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
import aiosqlite
import logging


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)



class SpamStates(StatesGroup):
    waiting_for_spam_content = State()
    waiting_for_buttons = State()
    preview_confirmation = State()

async def check_invoices():
    while True:
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                        'SELECT chat_id, invoice_id, amount, message_id, service FROM invoices WHERE status = "pending" AND service IN ("CryptoBot", "xRocket")'
                ) as cursor:
                    pending_invoices = await cursor.fetchall()

            for chat_id, invoice_id, amount, message_id, service in pending_invoices:
                try:

                    amount_decimal = Decimal(str(amount))

                    if service == "xRocket":
                        async with aiohttp.ClientSession() as s:
                            async with s.get(
                                "https://pay.api.xrocket.exchange/api/v1/invoice",
                                params={"invoiceId": invoice_id},
                                headers={"Authorization": f"Bearer {XROCKET_TOKEN}"},
                            ) as resp:
                                data = await resp.json()
                        if resp.status != 200:
                            print(f"xRocket invoice {invoice_id} check failed: {resp.status} {data}")
                            continue
                        status = str(data.get("status", "")).lower()
                    else:
                        invoices_list = await crypto.get_invoices(invoice_ids=str(invoice_id))
                        invoice = next((inv for inv in invoices_list if str(inv.invoice_id) == str(invoice_id)), None)

                        if not invoice:
                            print(f"Invoice {invoice_id} not found")
                            continue

                        status = invoice.status

                    if status == "paid":

                        final_amount = amount_decimal * (Decimal('1') - Decimal(str(COMMISSION)))

                        final_amount = final_amount.quantize(Decimal('0.01'), rounding=ROUND_FLOOR)


                        await update_user_balance(chat_id, float(final_amount))


                        balances = await get_user_balance(chat_id)
                        current_balance = Decimal(str(balances['balance']))


                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                "UPDATE users SET deposits = deposits + ? WHERE user_id = ?",
                                (float(amount_decimal), chat_id)
                            )

                            wager_amount = float(amount_decimal) * 3
                            await db.execute(
                                "UPDATE users SET wager = ?, wager_start = ? WHERE user_id = ?",
                                (q2(wager_amount), q2(wager_amount), chat_id)
                            )


                            await db.execute(
                                "INSERT INTO deposits_log (user_id, amount) VALUES (?, ?)",
                                (chat_id, float(amount_decimal))
                            )

                            await db.commit()


                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                'UPDATE invoices SET status = ? WHERE invoice_id = ?',
                                (status, invoice_id)
                            )
                            await db.commit()

                        success_text = (
                            f"<b>{EMOJI['eye']} ID платежа: {invoice_id}\n\n"
                            f"{EMOJI['money']} Пополнение на {fmt_cash(amount_decimal, 'usdt')}{EMOJI['strelka']}\n"
                            f"<blockquote><b>{EMOJI['galka']}<i>Счёт успешно оплачен!</i></b></blockquote></b>"
                        )


                        u = await get_user_profile(user_id)

                        profit = round(u["amount_wins"] - u["amount_loses"], 2)

                        user_info = " ".join(
                            part for part in [u["first_name"] or "", u["last_name"] or ""]
                            if part
                        )

                        if u["username"]:
                            user_info += f" (@{u['username']})"


                        row = await get_user_full(chat_id)

                        if row:
                            (
                                balance, bonusbalance, league, wins, games, bets,
                                reg_date, winrate, xp, first_name, last_name
                            ) = row
                            if reg_date:
                                registration_date = datetime.strptime(reg_date, '%Y-%m-%d %H:%M:%S')
                                days = (datetime.now() - registration_date).days
                            else:
                                days = 0
                        else:
                            balance = bonusbalance = league = wins = games = bets = winrate = xp = 0
                            first_name = last_name = None
                            days = 0


                        current_xp = xp  


                        current_league_key, next_league_key, xp_to_next, current_league_xp, next_league_xp = get_xp_to_next_league(
                            current_xp)


                        current_league_display = get_league_display_name(current_league_key)
                        next_league_display = get_league_display_name(next_league_key) if next_league_key else None


                        current_league_emoji = get_league_emoji(current_league_key)
                        next_league_emoji = get_league_emoji(next_league_key) if next_league_key else ""

                        admin_msg = await bot.send_photo(
                            chat_id=FORWARD_ID,
                            photo=PHOTO_DEPOSIT,  
                            caption=(
                                f"<b>{EMOJI['gift']} <b>Успешное пополнение!\n\n"
                                f"{EMOJI['user']} Игрок: {user_info}\n"
                                f"⤷ {EMOJI['trophy']} Лига: {current_league_emoji} {current_league_display} [<i>{current_xp:.2f}XP</i>]\n\n"
                                f"{EMOJI['money']} Депозит {amount:.2f} {EMOJI['usdt']} зачислен на счёт {EMOJI['sharkwin']} SharkWin</b>\n<blockquote><b>{EMOJI['cat']} Желаем приятной игры!</b></blockquote></b>"
                            ),
                            parse_mode="HTML"
                        )

                        try:
                            await bot.forward_message(
                                chat_id=CHANNEL_ID,
                                from_chat_id=FORWARD_ID,
                                message_id=admin_msg.message_id
                            )
                        except Exception as e:
                            print(f"Forward to channel error: {e}")

                        try:
                            await bot.edit_message_text(
                                chat_id=chat_id,
                                message_id=message_id,
                                text=success_text,
                                parse_mode="HTML",
                                reply_markup=back_keyboard()
                            )
                        except Exception as e:
                            print(f"Ошибка редактирования сообщения: {e}")

                    elif status in ['expired', 'cancelled']:

                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                'UPDATE invoices SET status = ? WHERE invoice_id = ?',
                                (status, invoice_id)
                            )
                            await db.commit()

                except Exception as e:
                    print(f"Ошибка при проверке инвойса {invoice_id}: {e}")

        except Exception as e:
            print(f"Ошибка при чтении базы данных: {e}")

        await asyncio.sleep(CHECK_INTERVAL)


async def set_commands():
    bot_commands = [BotCommand(command=cmd.lstrip('/'), description=desc) for cmd, desc in commands.items()]
    await bot.set_my_commands(bot_commands)


user_message_ids = {}


@dp.callback_query(F.data == "notifications")

async def init_invoices_table():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''
        CREATE TABLE IF NOT EXISTS invoices (
            chat_id INTEGER,
            asset TEXT,
            amount REAL,
            invoice_id TEXT PRIMARY KEY,
            status TEXT,
            order_id TEXT,
            service TEXT,
            message_id INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        await db.commit()

async def clear_expired_bonuses():
    now = datetime.now(MOSCOW_TZ)
    report_date = now.strftime("%Y-%m-%d")

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        await db.execute("""
            INSERT OR IGNORE INTO daily_bonus_stats(
                stat_date,
                bonus_type
            )
            VALUES (?, 'daily')
        """, (report_date,))

        await db.commit()

        expired_users = 0
        expired_amount = 0.0

        async with db.execute("""
            SELECT
                user_id,
                daily_cashback,
                daily_rakeback,
                bonus_created_at
            FROM users
            WHERE
                daily_cashback > 0
                OR daily_rakeback > 0
        """) as cursor:
            users = await cursor.fetchall()

        for user in users:
            created_at = user["bonus_created_at"]

            if not created_at:
                continue

            try:
                created_dt = datetime.fromisoformat(
                    created_at
                )
            except Exception:
                continue

            if now < created_dt + timedelta(hours=24):
                continue

            cashback = user["daily_cashback"] or 0
            rakeback = user["daily_rakeback"] or 0

            expired_users += 1
            expired_amount += cashback + rakeback

            await db.execute("""
                UPDATE users
                SET
                    daily_cashback = 0,
                    daily_rakeback = 0,
                    daily_bonus = 0,
                    bonus_created_at = NULL
                WHERE user_id = ?
            """, (
                user["user_id"],
            ))

        if expired_users > 0:
            await db.execute("""
                UPDATE daily_bonus_stats
                SET
                    expired_users =
                        expired_users + ?,
                    expired_amount =
                        expired_amount + ?
                WHERE stat_date = ?
                AND bonus_type = 'daily'
            """, (
                expired_users,
                expired_amount,
                report_date
            ))

        await db.commit()

        async with db.execute("""
            SELECT *
            FROM daily_bonus_stats
            WHERE stat_date = ?
            AND bonus_type = 'daily'
        """, (report_date,)) as cursor:
            stats = await cursor.fetchone()

    if not stats:
        return

    if now.hour == 23 and now.minute >= 45:
        await bot.send_message(
            ADMIN_ID,
            (
                f"<b>{EMOJI['stats']} Отчёт за последние 24 часа\n\n"

                f"{EMOJI['da']} Успешно отправлено: "
                f"{stats['sent_success']}\n"

                f"{EMOJI['no']} Ошибок отправки: "
                f"{stats['sent_failed']}\n"

                f"{EMOJI['total']} Всего рассылок: "
                f"{stats['sent_success'] + stats['sent_failed']}\n\n"

                f"{EMOJI['gift']} Получили бонус:\n"
                f"{EMOJI['invited']} "
                f"{stats['claimed_users']} чел.\n"

                f"{EMOJI['money']} "
                f"{stats['claimed_amount']:.2f} "
                f"{EMOJI['usdt']}\n\n"

                f"{EMOJI['korzina']} Сгорело бонусов:\n"
                f"{EMOJI['invited']} "
                f"{stats['expired_users']} чел.\n"

                f"{EMOJI['money']} "
                f"{stats['expired_amount']:.2f} "
                f"{EMOJI['usdt']}</b>"
            ),
            parse_mode="HTML"
        )


@dp.callback_query(lambda c: c.data.startswith("bio_check:"))
async def handle_bio_check(callback: CallbackQuery, state: FSMContext):
    uid = int(callback.data.split(":")[1])
    if callback.from_user.id != uid:
        await callback.answer("Эта кнопка не для вас", show_alert=True)
        return

    try:
        chat = await bot.get_chat(uid)
        about = chat.bio
        bio_ok = has_duckwin_name(about)
    except Exception:
        bio_ok = False

    now = int(time.time())

    if bio_ok:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET has_bio = 1, case_lock = 1, bio_penalty_ts = 0 WHERE user_id = ?",
                (uid,)
            )
            await db.commit()

        await callback.answer("Приписка восстановлена! Штраф не действует.", show_alert=True)
        try:
            await callback.message.delete()
        except Exception:
            pass
    else:
        await callback.answer("Приписка не найдена! Верните приписку.", show_alert=True)


@dp.callback_query(lambda c: c.data.startswith("bio_close:"))
async def handle_bio_close(callback: CallbackQuery, state: FSMContext):
    uid = int(callback.data.split(":")[1])
    if callback.from_user.id != uid:
        await callback.answer("Эта кнопка не для вас", show_alert=True)
        return

    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass

    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT bio_penalty_ts FROM users WHERE user_id = ?", (uid,)) as cur:
            row = await cur.fetchone()
        ts = row["bio_penalty_ts"] if row else 0

    if ts == 0:
        return

    remaining = BIO_PENALTY_GRACE - (now - ts)
    if remaining > 0:
        asyncio.create_task(_bio_penalty_delayed(uid, remaining))


async def _bio_penalty_delayed(uid: int, delay: int):
    """Через 15 минут проверяем — если приписка всё ещё нет, штраф."""
    await asyncio.sleep(delay)

    try:
        chat = await bot.get_chat(uid)
        about = chat.bio
        bio_ok = has_duckwin_name(about)
    except Exception:
        bio_ok = False

    if bio_ok:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET has_bio = 1, case_lock = 1, bio_penalty_ts = 0 WHERE user_id = ?",
                (uid,)
            )
            await db.commit()
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET case_lock = 0 WHERE user_id = ?",
            (uid,)
        )
        await db.commit()

    try:
        penalty_msg = (
            f"<b>{EMOJI['krest']} Штраф активирован!\n\n"
            f"{EMOJI['info']} Кейс и джекпот заблокированы.\n"
            f"Восстановите приписку, чтобы снять штраф.</b>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Закрыть", callback_data="ignore")]
        ])
        await bot.send_message(uid, penalty_msg, parse_mode="HTML", reply_markup=kb)
    except Exception:
        pass


async def main():
    await init_db()
    await init_invoices_table()
    scheduler.add_job(notify_bonus_users, "interval", minutes=10)
    scheduler.start()
    setup_keno_handlers(dp)
    asyncio.create_task(check_invoices())
    asyncio.create_task(channel_queue_worker(bot))
    asyncio.create_task(bonus_cleanup_worker())
    asyncio.create_task(bio_penalty_check_loop())
    asyncio.create_task(jackpot_check_loop())
    scheduler.add_job(weekly_bonus_job, "cron", day_of_week="wed", hour=16, minute=0)
    scheduler.add_job(monthly_bonus_job, "cron", day=1, hour=12, minute=0)
    scheduler.add_job(run_nickname_lottery, CronTrigger(hour=21, minute=0, timezone=MOSCOW_TZ))
    scheduler.add_job(sync_nickname_status, "interval", minutes=10, max_instances=1)
    await set_commands()
    await dp.start_polling(bot)


SESSION_CONFIG = {
    "mines": {
        "total_cells": 25,
        "default_mine_count": 3,
        "multipliers": multipliers,
        "cell_types": {"mine": -1, "diamond": 1, "empty": 0},
        "start_cb": "handle_start_mines",
        "cell_cb_prefix": "mine_cell_",
        "cashout_cb": "mine_cashout",
        "state_cls": MinesStates.in_game,
        "render": _render_mines_start,
        "text": _mines_start_text,
    },
    "tower": {
        "total_rows": 5,
        "default_count": 1,
        "multipliers": towermultipliers,
        "start_cb": "handle_start_tower",
        "cell_cb_prefix": "tower_cell_",
        "cashout_cb": "tower_cashout",
        "state_cls": TowerStates.in_tower,
        "render": _render_tower_start,
        "text": _tower_start_text,
    }
}

if __name__ == "__main__":
    asyncio.run(main())
