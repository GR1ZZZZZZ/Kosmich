import asyncio
import math
from operator import iconcat

import aiosqlite
import datetime
from datetime import datetime
from aiogram import Router, F, types
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters.command import Command
from aiogram.types import ContentType
from aiogram.types import InputFile, InputMediaPhoto
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, BotCommand
from aiogram.fsm.state import State, StatesGroup
import random
from aiogram.fsm.context import FSMContext
from random import randrange
from random import choice
from aiogram.types.input_file import FSInputFile
from aiogram.types import InputMediaAnimation

from telebot.apihelper import edit_message_text
from datetime import datetime, timedelta
import string
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiocryptopay import AioCryptoPay, Networks
from collections import Counter
import json
import time
from flyerapi import Flyer
import hashlib

FLYER_KEY = "FL-EnPMsJ-DcImlT-eLiEcU-OIqaOU"

# Создаем экземпляр сразу с ключом
flyer = Flyer(FLYER_KEY, debug=True)

# Настройка прокси
import os
PROXY_URL = os.getenv("PROXY_URL", "")

# Создаем специальную сессию с прокси
if PROXY_URL:
    session = AiohttpSession(proxy=PROXY_URL)
else:
    session = AiohttpSession()

# Теперь смотрим, какие методы доступны у рабочего объекта
print(dir(flyer))
TELEGRAM_BOT_TOKEN = '8802875092:AAG5mG2PTvRiXuLAkzaZH-TcwJvXTGv8pKM'
ADMIN_ID = 8564635772
ADMIN_USERNAME = "@HETHETHETHETHETHETHETHETHET"
BOT_USERNAME = "stars_hourly_bot"
BONUS_TEXT = "@PrismG1fts — Лучшие боты с халявой!"
Channel_Live = "https://t.me/PrismNftGiftsLive"
CHANNEL = "https://t.me/+iQy5EV_-rMg1Nzc6"
CHANNEL_ID = '-1003930565508'
QUEUE_LOCK = asyncio.Lock()
user_spin_lock = {}
CHANNELS = [
    {
        "chat_id": "-1004388579628",
        "name": "Кликни",
        "url": "https://t.me/+iQy5EV_-rMg1Nzc6",
        "check": False
    },
    {
        "chat_id": "-1003751786325",
        "name": "Кликни",
        "url": "https://t.me/SharkW1nNews",
        "check": True
    },
]

bot = Bot(token=TELEGRAM_BOT_TOKEN, session=session)
dp = Dispatcher()
DB_PATH = 'miner_users.db'

PHOTO_WITHDRAW = "AgACAgIAAxkBAAIE3GpRxQnAHPProNFTxiadCYC-uY32AAJYHmsba3eIStJhmh5nadXaAQADAgADeQADPAQ"

@dp.message(F.photo | F.video | F.animation | F.document)
async def forward_all_files_to_admin(message: types.Message):
    user_id = message.from_user.id

    # Определяем тип контента и извлекаем file_id
    if message.photo:
        file = message.photo[-1]  # Самое качественное фото
        content_type = "фотография"
    elif message.video:
        file = message.video
        content_type = "видео"
    elif message.animation:
        file = message.animation
        content_type = "гифка"
    elif message.document:
        file = message.document
        content_type = "документ"
    else:
        return

    file_id = file.file_id
    original_caption = message.caption or ""

    # Формируем информационное сообщение для админа
    admin_text = (
        f"{EMOJI['plus']} <b>Получен новый файл</b>\n\n"
        f"{EMOJI['user']} Пользователь: {message.from_user.get_mention(as_html=True)}\n"
        f"{EMOJI['eye']} ID пользователя: <code>{user_id}</code>\n\n"
        f"Тип: {content_type}\n"
        f"File ID: <code>{file_id}</code>"
    )

    if original_caption:
        admin_text += f"\nПодпись: {original_caption}"

    try:
        # Отправляем File ID текстом администратору
        await bot.send_message(
            chat_id=ADMIN_ID,
            text=admin_text,
            parse_mode="HTML",
            disable_notification=False
        )

        # Копируем сам файл администратору.
        # Если у файла была подпись, она сохранится автоматически.
        await bot.copy_message(
            chat_id=ADMIN_ID,
            from_chat_id=message.chat.id,
            message_id=message.message_id
        )
    except Exception as e:
        print(f"Ошибка пересылки от пользователя {user_id}: {e}")

EMOJI = {
    "dengi": '<tg-emoji emoji-id="5832384984593206481">⭐️</tg-emoji>',
    "bonus": '<tg-emoji emoji-id="5278467510604160626">⭐️</tg-emoji>',
    "yes": '<tg-emoji emoji-id="5260726538302660868">⭐️</tg-emoji>',
    "more": '<tg-emoji emoji-id="5841719945687208823">⭐️</tg-emoji>',
    "pluss": '<tg-emoji emoji-id="5274008024585871702">⭐️</tg-emoji>',
    "time": '<tg-emoji emoji-id="5344026935087346880">⭐️</tg-emoji>',
    "miner": '<tg-emoji emoji-id="5197371802136892976">⭐️</tg-emoji>',
    "napravo": '<tg-emoji emoji-id="4940774504365298763">⭐️</tg-emoji>',
    "krest": '<tg-emoji emoji-id="5210952531676504517">⭐️</tg-emoji>',
    "speed": '<tg-emoji emoji-id="5348386649015339472">⭐️</tg-emoji>',
    "balans": '<tg-emoji emoji-id="5325872507759124625">⭐️</tg-emoji>',
    "referals2": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
    "tasks": '<tg-emoji emoji-id="5258260149037965799">⭐️</tg-emoji>',
    "flyer": '<tg-emoji emoji-id="5472422439780629263">⭐️</tg-emoji>',
    "piarflow": '<tg-emoji emoji-id="5429351580023429904">⭐️</tg-emoji>',
    "loading": '<tg-emoji emoji-id="5256191654133516260">⭐️</tg-emoji>',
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

    "pepe": '<tg-emoji emoji-id="5384369927970910321">⭐️</tg-emoji>',
    "serdce": '<tg-emoji emoji-id="5283228279988309088">⭐️</tg-emoji>',
    "balance": '<tg-emoji emoji-id="5258204546391351475">⭐️</tg-emoji>',
    "stars": '<tg-emoji emoji-id="5463289097336405244">⭐️</tg-emoji>',
    "strelka": '<tg-emoji emoji-id="5469715085670772857">⭐️</tg-emoji>',
    "tochka": '<tg-emoji emoji-id="5398038979217989221">⭐️</tg-emoji>',
    "money1": '<tg-emoji emoji-id="5197423762651226991">⭐️</tg-emoji>',
    "money2": '<tg-emoji emoji-id="5395765764697369708">⭐️</tg-emoji>',
    "money3": '<tg-emoji emoji-id="5280922999241859582">⭐️</tg-emoji>',
    "money4": '<tg-emoji emoji-id="5280858699286471614">⭐️</tg-emoji>',
    "mishka": '<tg-emoji emoji-id="5280598054901145762">⭐️</tg-emoji>',
    "serdce": '<tg-emoji emoji-id="5283228279988309088">⭐️</tg-emoji>',
    "podarok": '<tg-emoji emoji-id="5280615440928758599">⭐️</tg-emoji>',
    "podarok1": '<tg-emoji emoji-id="5204136981218495781">⭐️</tg-emoji>',
    "roza": '<tg-emoji emoji-id="5280947338821524402">⭐️</tg-emoji>',
    "buket": '<tg-emoji emoji-id="5280774333243873175">⭐️</tg-emoji>',
    "tortik": '<tg-emoji emoji-id="5280659198055572187">⭐️</tg-emoji>',
    "bokal": '<tg-emoji emoji-id="5451905784734574339">⭐️</tg-emoji>',
    "kubok": '<tg-emoji emoji-id="5280769763398671636">⭐️</tg-emoji>',
    "raketa": '<tg-emoji emoji-id="5283080528818360566">⭐️</tg-emoji>',
    "kolco": '<tg-emoji emoji-id="5280651583078556009">⭐️</tg-emoji>',
    "almaz": '<tg-emoji emoji-id="5280922999241859582">⭐️</tg-emoji>',

    "earn": '<tg-emoji emoji-id="5427107837568360763">⭐️</tg-emoji>',
    "link": '<tg-emoji emoji-id="5260730055880876557">⭐️</tg-emoji>',
    "referals": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
    "maxwin": '<tg-emoji emoji-id="5280818098960611598">⭐️</tg-emoji>',
    "profile": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
    "ref": '<tg-emoji emoji-id="5258362837411045098">⭐️</tg-emoji>',
    "da": '<tg-emoji emoji-id="5841383031272641845">⭐️</tg-emoji>',
    "serdce1": '<tg-emoji emoji-id="5429217250626265471">⭐️</tg-emoji>',
    "serdce2": '<tg-emoji emoji-id="5258179403652801593">⭐️</tg-emoji>',
    "home": '<tg-emoji emoji-id="5257963315258204021">⭐️</tg-emoji>',
    "voskl": '<tg-emoji emoji-id="5260249440450520061">⭐️</tg-emoji>',
    "vniz": '<tg-emoji emoji-id="5197474438970363734">⭐️</tg-emoji>',
    "game": '<tg-emoji emoji-id="5258508428212445001">⭐️</tg-emoji>',
    "user": '<tg-emoji emoji-id="5258011929993026890">⭐️</tg-emoji>',
    "withdraw": '<tg-emoji emoji-id="5258043150110301407">⭐️</tg-emoji>',
    "info": '<tg-emoji emoji-id="5258503720928288433">⭐️</tg-emoji>',
    "stars1": '<tg-emoji emoji-id="5258165702707125574">⭐️</tg-emoji>',
    "refresh": '<tg-emoji emoji-id="5260687119092817530">⭐️</tg-emoji>',
    "eye": '<tg-emoji emoji-id="5253959125838090076">⭐️</tg-emoji>',
    "deposit": '<tg-emoji emoji-id="5258336354642697821">⭐️</tg-emoji>',
    "stats": '<tg-emoji emoji-id="5258330865674494479">⭐️</tg-emoji>',
    "net": '<tg-emoji emoji-id="5260342697075416641">⭐️</tg-emoji>',
    "stats1": '<tg-emoji emoji-id="5258391025281408576">⭐️</tg-emoji>',
    "total": '<tg-emoji emoji-id="5257965174979042426">⭐️</tg-emoji>',
    "win": '<tg-emoji emoji-id="5330502087367212278">⭐️</tg-emoji>',
    "loss": '<tg-emoji emoji-id="5327847754628609325">⭐️</tg-emoji>',
    "mesec": '<tg-emoji emoji-id="5258105663359294787">⭐️</tg-emoji>',
    "sutki": '<tg-emoji emoji-id="5258419835922030550">⭐️</tg-emoji>',
    "profit": '<tg-emoji emoji-id="5260221883940347555">⭐️</tg-emoji>',
    "plus": '<tg-emoji emoji-id="5258362837411045098">⭐️</tg-emoji>',
    "cat": '<tg-emoji emoji-id="5337260982911655617">⭐️</tg-emoji>'
}


from collections import Counter
from datetime import datetime, timedelta, timezone

import random


COOLDOWN = 2.5
last_click = {}




async def is_subscribed(bot: Bot, user_id: int) -> bool:
    for ch in CHANNELS:
        if not ch.get("check", True):
            continue
        try:
            member = await bot.get_chat_member(
                chat_id=ch["chat_id"],
                user_id=user_id
            )
            if member.status not in ("member", "administrator", "creator"):
                return False
        except Exception as e:
            print("Subscription check error:", e)
            return False
    return True

async def is_subscribed_one(bot: Bot, user_id: int, chat_id: str) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False


from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


async def sub_check_kb(bot: Bot, user_id: int):
    buttons = []
    channel_row = []  # Временный список для накопления кнопок каналов

    for ch in CHANNELS:
        subscribed = await is_subscribed_one(bot, user_id, ch["chat_id"])

        if not subscribed:
            button = InlineKeyboardButton(
                text=ch["name"],
                url=ch["url"],
                icon_custom_emoji_id="5274008024585871702"
            )

            channel_row.append(button)

            # Если набрали 2 кнопки - добавляем ряд и очищаем временный список
            if len(channel_row) == 2:
                buttons.append(channel_row.copy())
                channel_row.clear()

    # Если после цикла осталась одна непарная кнопка канала
    if channel_row:
        buttons.append(channel_row.copy())

    # КНОПКА ПРОВЕРКИ (всегда внизу отдельным рядом)
    buttons.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="piarflow:check",
            icon_custom_emoji_id="5841383031272641845",
            style="success"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            speed REAL DEFAULT 1,
            referals INTEGER DEFAULT 0,
            referee_id INTEGER,
            referrer_id INTEGER,
            is_active INTEGER DEFAULT 1,
            last_start TEXT,
            my_channels_subscribed INTEGER DEFAULT 0,
            my_channels_unsubscribed INTEGER DEFAULT 0,
            last_profile_bonus INTEGER DEFAULT 0,
            profile_bonus_available_ts INTEGER DEFAULT 0,
            profile_bonus_active INTEGER DEFAULT 0,
            profile_bonus_returned INTEGER DEFAULT 0,
            profile_bonus_was_removed INTEGER DEFAULT 0,
            sponsor_checked_until INTEGER DEFAULT 0,
            last_mine_ts INTEGER DEFAULT 0,
            mine_end_ts INTEGER DEFAULT 0,
            sponsors_completed_links TEXT DEFAULT '[]',
            bonus_mining_seconds INTEGER DEFAULT 0,
            total_mining_seconds INTEGER DEFAULT 0,
            first_mine INTEGER DEFAULT 0,
            miner_with_sponsors INTEGER DEFAULT 0,
            miner_without_sponsors INTEGER DEFAULT 0,
            miner_activations INTEGER DEFAULT 0,
            x2_with_sponsors INTEGER DEFAULT 0,
            x2_without_sponsors INTEGER DEFAULT 0,           
            x2_activations INTEGER DEFAULT 0,
            x2_last_activation INTEGER DEFAULT 0,
            speed_x2_until INTEGER DEFAULT 0,
            sponsors_total INTEGER DEFAULT 0,
            sponsors_active INTEGER DEFAULT 0,
            sponsors_completed INTEGER DEFAULT 0,
            sponsors_unsubscribed INTEGER DEFAULT 0,
            sponsors_returned INTEGER DEFAULT 0,
            time_sponsors TEXT,
            unsubscribed_links TEXT DEFAULT '[]',
            sponsor_message_id INTEGER DEFAULT NULL,
            sponsor_action TEXT DEFAULT NULL,
            pending_sponsor_links TEXT DEFAULT '[]',
            sponsor_links TEXT DEFAULT '[]',
            sponsor_channels TEXT DEFAULT '[]',
            piarflow_links TEXT DEFAULT '[]',
            promo_message_id INTEGER DEFAULT 0,
            balance INTEGER DEFAULT 0,
            opening INTEGER DEFAULT 0,
            total_replenishment INTEGER DEFAULT 0,
            withdrawal INTEGER DEFAULT 0,
            total_gifts_cost INTEGER DEFAULT 0,
            default_throws INTEGER DEFAULT 0,
            premium_throws INTEGER DEFAULT 0,
            free_throws INTEGER DEFAULT 0,
            nft_throws INTEGER DEFAULT 0,
            nft_premium_throws INTEGER DEFAULT 0,
            registration_date TEXT DEFAULT CURRENT_TIMESTAMP,
            active_message_id INTEGER DEFAULT 0
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS referral_bonuses (
            referrer_id INTEGER,
            referee_id INTEGER,
            created_at INTEGER DEFAULT 0,
            bonus_type TEXT, -- 'time' или 'speed'
            PRIMARY KEY (referrer_id, referee_id, bonus_type)
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS mining_stats (
            day INTEGER PRIMARY KEY,
            mined REAL DEFAULT 0,
            mining_seconds INTEGER DEFAULT 0
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS daily_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at INTEGER,

            users INTEGER,
            refs INTEGER,

            miner_users INTEGER,
            miner_launches INTEGER,
            mining_seconds INTEGER,
            mined_stars REAL,

            x2_users INTEGER,
            x2_activations INTEGER,

            profile_active INTEGER,
            profile_removed INTEGER,
            profile_returned INTEGER,

            hearts_games INTEGER,
            hearts_wins INTEGER,

            mines_games INTEGER,
            collector_games INTEGER,

            promo_stars INTEGER,
            promo_mining INTEGER
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS ads_stats (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            flyer_completed INTEGER NOT NULL DEFAULT 0,
            piarflow_completed INTEGER NOT NULL DEFAULT 0,
            flyer_income REAL NOT NULL DEFAULT 0,
            piarflow_income REAL NOT NULL DEFAULT 0,
            flyer_last_hash TEXT DEFAULT ''
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS subscription_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            action TEXT NOT NULL,
            created_at INTEGER DEFAULT 0
        );
        """)

        await db.execute("""
        INSERT OR IGNORE INTO ads_stats(id)
        VALUES (1)
        """)

        await db.commit()

        for col_def in (
            "sponsor_subscribed_at TEXT DEFAULT '{}'",
            "sponsor_penalty_notified INTEGER DEFAULT 0",
        ):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col_def}")
            except Exception:
                pass
        await db.commit()

        # Таблица для учёта бесплатных попыток (по шести бросков за раз)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS free_throws (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                used_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
        ''')



        # Индекс для ускорения запросов по времени
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_free_throws_user_time ON free_throws(user_id, used_at)
        ''')

        # Таблица для хранения промокодов
        await db.execute('''
            CREATE TABLE IF NOT EXISTS promo_codes (
                code TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                amount INTEGER NOT NULL,
                activations INTEGER,
                expires_at TEXT
            )
        ''')

        # Таблица для хранения информации о использованных промокодах
        await db.execute('''
            CREATE TABLE IF NOT EXISTS used_promo_codes (
                user_id INTEGER NOT NULL,
                code TEXT NOT NULL,
                PRIMARY KEY(user_id, code)
            )
        ''')

        await db.commit()

        await db.execute("""
            CREATE TABLE IF NOT EXISTS channel_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payload TEXT NOT NULL,
            status INTEGER DEFAULT 0,  -- 0 pending, 1 processing, 2 done, 3 failed
            retries INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)
        await db.commit()


async def add_to_queue(payload: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO channel_queue (payload, status) VALUES (?, 0)",
            (json.dumps(payload, ensure_ascii=False),)
        )
        await db.commit()

def promo_back_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="promo_back", icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ]
    )

@dp.callback_query(lambda c: c.data and c.data.startswith("toggle_nft:"))
async def toggle_nft_callback(query: CallbackQuery):
    """
    Переключает NFT режим и обновляет клавиатуру в сообщении.
    callback_data: "toggle_nft:1" -> включить NFT, "toggle_nft:0" -> выключить.
    """
    await query.answer()  # acknowledge

    try:
        _, flag = query.data.split(":", 1)
        nft_on = flag == "1"
    except Exception:
        nft_on = True  # по умолчанию включаем, если данные неверные

    new_kb = create_start_keyboard(nft=nft_on)

    try:
        if query.message:
            await query.message.edit_reply_markup(reply_markup=new_kb)
        else:
            await query.answer("Не удалось обновить клавиатуру", show_alert=True)
    except Exception:
        await query.answer("Ошибка при обновлении клавиатуры", show_alert=True)


def create_buy_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="1 ⭐️", callback_data="buy_1"),
            InlineKeyboardButton(text="10 ⭐️", callback_data="buy_10"),
            InlineKeyboardButton(text="50 ⭐️", callback_data="buy_50")
        ],
        [
            InlineKeyboardButton(text="100 ⭐️", callback_data="buy_100"),
            InlineKeyboardButton(text="250 ⭐️", callback_data="buy_250"),
            InlineKeyboardButton(text="1000 ⭐️", callback_data="buy_1000")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_withdraw_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="Назад", callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_back_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data="back")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_main_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="Главное меню", callback_data="backmain",
                                 icon_custom_emoji_id="5257963315258204021")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_backk_keyboard(user_id):
    buttons = [
        [
            InlineKeyboardButton(text="Пригласить друга",
                                 url=f"https://t.me/share/url?url=https://t.me/{BOT_USERNAME}?start={user_id}&text=Сыграешь%3F+NFT+подарки+дарят",
                                 icon_custom_emoji_id="5274008024585871702", style="success")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def create_wallet_keyboard():
    buttons = [
        [
            InlineKeyboardButton(text="Пополнить", callback_data="deposit", icon_custom_emoji_id="5258336354642697821"),
            InlineKeyboardButton(text="Вывести", callback_data="withdraw", icon_custom_emoji_id="5258043150110301407")
        ],
        [
            InlineKeyboardButton(text="Назад", callback_data="back", icon_custom_emoji_id="5258236805890710909")
        ],
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


# Функция для получения баланса пользователя
async def get_user_balance(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT balance FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return row[0]
            return 0


import asyncio
import time
import aiosqlite


def format_duration(seconds: int) -> str:
    """Преобразует секунды в строку формата ЧЧ:ММ:СС"""
    if seconds <= 0:
        return "00:00:00"

    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    # Если часов больше 24, можно выводить дни, но пока ограничимся часами
    return f"{int(hours):02d}:{int(minutes):02d}:{int(secs):02d}"



@dp.message(Command('start'))
async def cmd_start(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    username = message.from_user.username or f"user{user_id}"
    referrer_id_input = None

    await state.clear()

    # === УДАЛЕНИЕ СООБЩЕНИЯ ПОЛЬЗОВАТЕЛЯ (/start) ===
    # Это удалит само сообщение " /start", которое прислал юзер
    try:
        await bot.delete_message(chat_id=message.chat.id, message_id=message.message_id)
    except Exception as e:
        # Ошибка может возникнуть, если у бота нет прав на удаление сообщений пользователей
        print(f"Не удалось удалить сообщение юзера {user_id}: {e}")

    parts = message.text.split()
    if len(parts) > 1 and parts[1].isdigit():
        referrer_id_input = int(parts[1])

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        exists = await cur.fetchone()

        if not exists:
            await db.execute("""
                INSERT INTO users (
                    user_id, username, referrer_id, last_start, is_active, 
                    balance, speed, referals, mine_end_ts, active_message_id
                ) VALUES (?, ?, ?, datetime('now'), 0, 0.0, 1.0, 0, 0, 0)
            """, (user_id, username, referrer_id_input))

            # Начисление счетчика рефов пригласителю (общий счетчик, без проверки активности)
            if referrer_id_input:
                await db.execute("UPDATE users SET referals = referals + 1 WHERE user_id = ?", (referrer_id_input,))
        else:
            await db.execute("UPDATE users SET username = ?, last_start = datetime('now') WHERE user_id = ?",
                             (username, user_id))
        await db.commit()

    # Получаем данные пользователя
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT balance, speed, referals, is_active, mine_end_ts, active_message_id FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cur.fetchone()

    if not row:
        return

    balance, base_speed, total_referals, is_active, end_timestamp, saved_message_id = row

    now = int(time.time())
    keyboard = None

    # --- ЕДИНОРАЗОВОЕ УДАЛЕНИЕ СТАРОГО СООБЩЕНИЯ /start ---
    # Удаляем сообщение, которое бот отправлял пользователю ПРЕЖДЕ (если оно есть)
    if saved_message_id and saved_message_id != message.message_id:
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=saved_message_id)
        except Exception:
            pass
    # --------------------------------------------------------------------------

    if is_active == 1:
        remaining_seconds = max(0, end_timestamp - now)

        # Считаем ТОЛЬКО активных рефералов, исключая самого юзера (защита от self-ref)
        async with aiosqlite.connect(DB_PATH) as db:
            cur_refs = await db.execute(
                """
                SELECT COUNT(*)
                FROM users 
                WHERE referrer_id = ? 
                  AND is_active = 1 
                  AND user_id != ?
                """,
                (user_id, user_id)
            )
            user_active_refs = (await cur_refs.fetchone())[0]

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("""
                SELECT
                    balance,
                    speed,
                    referals,
                    mine_end_ts,
                    speed_x2_until
                FROM users
                WHERE user_id = ?
            """, (user_id,))
            row = await cur.fetchone()

        if not row:
            return

        balance, base_speed, referals, end_timestamp, speed_x2_until = row


        current_display_speed = base_speed + user_active_refs * 0.1

        if now < speed_x2_until:
            current_display_speed *= 2

        if remaining_seconds <= 0:
            text = (
                f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
                f"├ {EMOJI['speed']} Скорость — {current_display_speed:.1f} {EMOJI['stars']}/час\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
                f"<blockquote><i>Срок действия майнера истек. Нажмите «Запустить майнер» снова.</i></blockquote></b>"
            )
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Запустить майнер", callback_data="start_miner", style='success',
                                      icon_custom_emoji_id="5325872507759124625")]
            ])
        else:
            duration_str = format_duration(remaining_seconds)

            text = (
                f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
                f"├ {EMOJI['speed']} Скорость — {current_display_speed:.1f} {EMOJI['stars']}/час\n"
                f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n<blockquote>+ 5 минут к работе майнинга\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )
            keyboard = create_start_keyboard(is_active=True)

        sent_message = await message.answer(
            text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

        new_message_id = sent_message.message_id
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?", (new_message_id, user_id))
            await db.commit()

    else:
        # Для неактивного состояния тоже считаем только активных рефов
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                """
                SELECT COUNT(*)
                FROM users
                WHERE referrer_id = ? 
                  AND is_active = 1 
                  AND user_id != ?
                """,
                (user_id, user_id)
            )
            user_active_refs = (await cur.fetchone())[0]

        caption = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            f"├ {EMOJI['speed']} Скорость — {base_speed:.1f} {EMOJI['stars']}/час\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n<blockquote><i>Нажмите {EMOJI['napravo']} «Запустить майнер» чтобы начать майнить</i></blockquote></b>"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Запустить майнер", callback_data="start_miner", style='success',
                                  icon_custom_emoji_id="5325872507759124625")]
        ])

        sent_message = await message.answer(
            caption,
            parse_mode="HTML",
            reply_markup=keyboard
        )
        new_message_id = sent_message.message_id
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE users SET active_message_id = ? WHERE user_id = ?", (new_message_id, user_id))
            await db.commit()
from aiogram.exceptions import TelegramBadRequest

blocked_by_sponsors = False

import aiohttp

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

PIARFLOW_API_URL = "https://piarflow.com/v1"
PIARFLOW_API_KEY = "LsHLzHNUNXoRnop1QakLLPSpA6S4ug1V"

async def on_startup():
    global session
    session = aiohttp.ClientSession()

async def on_shutdown(dispatcher: Dispatcher):
    global session
    if session:
        await session.close()

import aiohttp

async def piarflow_request(
    method: str,
    path: str,
    payload: dict | None = None,
    retries: int = 3
):

    for attempt in range(retries):

        try:

            async with aiohttp.ClientSession() as session:

                async with session.request(
                    method,
                    f"{PIARFLOW_API_URL}{path}",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {PIARFLOW_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    timeout=aiohttp.ClientTimeout(
                        total=15
                    )
                ) as response:


                    data = await response.json()


                    # =====================
                    # RATE LIMIT
                    # =====================

                    if response.status == 429:

                        retry_after = (
                            int(
                                response.headers.get(
                                    "Retry-After",
                                    10
                                )
                            )
                        )


                        await asyncio.sleep(
                            retry_after
                        )

                        continue



                    # =====================
                    # NOT FOUND
                    # =====================

                    if response.status == 404:

                        return {
                            "status": "empty",
                            "sponsors": []
                        }



                    # =====================
                    # OTHER ERRORS
                    # =====================

                    if response.status != 200:

                        raise RuntimeError(
                            f"PIARFLOW HTTP ERROR {response.status}: {data}"
                        )



                    if data.get(
                        "status"
                    ) == "error":

                        return {
                            "status": "empty",
                            "sponsors": []
                        }



                    return data



        except asyncio.TimeoutError:

            if attempt == retries - 1:
                raise


            await asyncio.sleep(
                2 ** attempt
            )



    return {
        "status": "empty",
        "sponsors": []
    }

SPONSOR_HOLD_SECONDS = 86400
SPONSOR_PENALTY_CHECK_INTERVAL = 120
OWN_CHANNELS_PENALTY_KEY = "__own_channels__"

def parse_json_list(value, default=None):
    if default is None:
        default = []
    try:
        result = json.loads(value or "[]")
        return result if isinstance(result, list) else default
    except (json.JSONDecodeError, TypeError):
        return default

def parse_json_dict(value, default=None):
    if default is None:
        default = {}
    try:
        result = json.loads(value or "{}")
        return result if isinstance(result, dict) else default
    except (json.JSONDecodeError, TypeError):
        return default

async def check_piarflow_subscriptions(user_id: int, links: list) -> list:
    if not links:
        return []
    result = await piarflow_request(
        "POST",
        "/sponsors/check",
        {"user_id": user_id, "links": links},
    )
    return result.get("sponsors", [])

async def check_own_channels_subscription(bot: Bot, user_id: int) -> tuple[bool, int]:
    unsubscribed_count = 0
    for channel in CHANNELS:
        if not channel.get("check", True):
            continue
        try:
            member = await bot.get_chat_member(
                chat_id=int(channel["chat_id"]),
                user_id=user_id,
            )
            if member.status not in ("member", "administrator", "creator"):
                unsubscribed_count += 1
        except Exception as e:
            print(f"Own channel check error {channel.get('chat_id')}: {e}")
            unsubscribed_count += 1
    return unsubscribed_count == 0, unsubscribed_count

def extract_links_by_status(sponsors_data: list, statuses: set) -> list:
    return list(dict.fromkeys(
        s["link"] for s in sponsors_data
        if s.get("link") and s.get("status") in statuses
    ))

def format_subscription_stats_block(
    sponsors_total,
    sponsors_active,
    sponsors_completed,
    sponsors_unsubscribed,
    sponsors_returned,
) -> str:
    return (
        f"<b>{EMOJI['total']} Статистика подписок</b>\n"
        f"<b>├ Всего подписок: {sponsors_total}</b>\n"
        f"<b>├ Реальных подписок: {sponsors_active}</b>\n"
        f"<b>├ Выполнено заданий: {sponsors_completed}</b>\n"
        f"<b>├ Отписался со штрафом: {sponsors_unsubscribed}</b>\n"
        f"<b>└ Вернул после штрафа: {sponsors_returned}</b>"
    )

async def process_24h_completions(db, user_id: int, now: int) -> int:
    cur = await db.execute(
        """
        SELECT sponsor_links, sponsors_completed_links, sponsor_subscribed_at
        FROM users WHERE user_id = ?
        """,
        (user_id,),
    )
    row = await cur.fetchone()
    if not row:
        return 0
    active_links = parse_json_list(row[0])
    completed_links = parse_json_list(row[1])
    subscribed_at = parse_json_dict(row[2])
    newly_completed = []
    for link in active_links:
        if link in completed_links:
            continue
        ts = subscribed_at.get(link)
        if ts and now - int(ts) >= SPONSOR_HOLD_SECONDS:
            newly_completed.append(link)
    if not newly_completed:
        return 0
    updated_completed = completed_links + newly_completed
    await db.execute(
        """
        UPDATE users
        SET
            sponsors_completed = sponsors_completed + ?,
            sponsors_active = MAX(0, sponsors_active - ?),
            sponsors_completed_links = ?
        WHERE user_id = ?
        """,
        (
            len(newly_completed),
            len(newly_completed),
            json.dumps(updated_completed, ensure_ascii=False),
            user_id,
        ),
    )
    for _ in newly_completed:
        await db.execute(
            """
            INSERT INTO subscription_stats (user_id, type, action, created_at)
            VALUES (?, 'piarflow', 'completed', ?)
            """,
            (user_id, now),
        )
    return len(newly_completed)

async def detect_sponsor_violations(
    bot: Bot,
    user_id: int,
    sponsor_links_json: str,
    piarflow_links_json: str,
    known_unsubscribed_json: str,
) -> dict:
    my_ok, _ = await check_own_channels_subscription(bot, user_id)
    known_unsubscribed = parse_json_list(known_unsubscribed_json)
    known_set = set(known_unsubscribed)
    links = parse_json_list(sponsor_links_json)
    if not links:
        links = parse_json_list(piarflow_links_json)
    remaining_sponsors = []
    pf_unsubscribed = []
    if links:
        sponsors_data = await check_piarflow_subscriptions(user_id, links)
        for sponsor in sponsors_data:
            link = sponsor.get("link")
            if sponsor.get("status") == "unsubscribed" and link:
                pf_unsubscribed.append(link)
                remaining_sponsors.append({"link": link})
    new_pf_unsubs = [l for l in pf_unsubscribed if l not in known_set]
    own_new = not my_ok and OWN_CHANNELS_PENALTY_KEY not in known_set
    new_unsubscribed = new_pf_unsubs[:]
    if own_new:
        new_unsubscribed.append(OWN_CHANNELS_PENALTY_KEY)
    return {
        "has_violation": not my_ok or bool(pf_unsubscribed),
        "is_new_violation": own_new or bool(new_pf_unsubs),
        "remaining_sponsors": remaining_sponsors,
        "show_my_channels": not my_ok,
        "new_unsubscribed": new_unsubscribed,
        "all_unsubscribed": list(dict.fromkeys(
            pf_unsubscribed + ([OWN_CHANNELS_PENALTY_KEY] if not my_ok else [])
        )),
    }

PENALTY_STOP_TEXT = (
    "{krest} Вы отписались от спонсоров\n\n"
    "{miner} Майнер остановлен\n"
    "{speed} Бонус Х2 отключён\n\n"
    "{cat} Подпишитесь снова, чтобы продолжить"
)

async def notify_sponsor_penalty(
    bot: Bot,
    user_id: int,
    active_message_id: int | None,
    remaining_sponsors: list,
    show_my_channels: bool,
) -> None:
    text = (
        f"<b>{PENALTY_STOP_TEXT.format(krest=EMOJI['krest'], miner=EMOJI['miner'], speed=EMOJI['speed'], cat=EMOJI['cat'])}</b>"
    )
    keyboard = penalty_sponsors_keyboard(remaining_sponsors, show_my_channels)
    updated = False
    if active_message_id:
        try:
            await bot.edit_message_text(
                text,
                chat_id=user_id,
                message_id=active_message_id,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            updated = True
        except Exception:
            pass
    if not updated:
        try:
            msg = await bot.send_message(
                user_id,
                text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "UPDATE users SET active_message_id = ? WHERE user_id = ?",
                    (msg.message_id, user_id),
                )
                await db.commit()
        except Exception:
            pass

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def sponsors_keyboard(sponsors):
    keyboard = []
    current_row = []

    # Собираем кнопки спонсоров по 2 штуки в ряд
    for sponsor in sponsors:
        button = InlineKeyboardButton(
            text="Кликни",
            url=sponsor["link"], icon_custom_emoji_id="5274008024585871702"
        )

        current_row.append(button)

        # Как только набрали 2 кнопки — добавляем их как новый ряд и очищаем временный список
        if len(current_row) == 2:
            keyboard.append(current_row)
            current_row = []

    # Если после цикла осталась одна кнопка (при нечетном количестве спонсоров)
    if current_row:
        keyboard.append(current_row)

    # Добавляем кнопку "Проверить" отдельным последним рядом
    check_button = InlineKeyboardButton(
        # Пример добавления галочки-эмодзи прямо в текст
        text="Проверить",
        callback_data="piarflow:check", icon_custom_emoji_id="5206607081334906820", style='success'
    )

    keyboard.append([check_button])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


@dp.callback_query(F.data == "piarflow:check")
async def piarflow_check(callback: CallbackQuery):

    print("=== PIARFLOW BUTTON CLICKED ===")

    user_id = callback.from_user.id

    print("USER:", user_id)

    try:
        await callback.message.edit_text(
            f"<b><i>{EMOJI['loading']} Проверяю подписки...</i></b>",
            parse_mode="HTML"
        )

    except Exception as e:
        print("LOADER EDIT ERROR:", e)


    await check_sponsors_background(
        user_id=user_id,
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        bot=callback.bot,
        callback=callback
    )


    print("=== PIARFLOW CHECK FINISHED ===")

    await callback.answer()

async def check_channels_background(
    user_id,
    chat_id,
    message_id,
    bot,
    callback,
    action="x2"
):
    if not await is_subscribed(bot, user_id):

        if action == "x2":
            reason = "для получения Х2 скорости!"
        elif action == "start":
            reason = "для запуска майнера!"
        else:
            reason = "для продолжения работы"

        try:
            await bot.edit_message_text(
                f"<b>{EMOJI['cat']} Подпишись на спонсоров {reason}</b>",
                chat_id=chat_id,
                message_id=message_id,
                parse_mode="HTML",
                reply_markup=await sub_check_kb(bot, user_id)
            )
        except Exception:
            pass

        return


    channels = []
    for channel in CHANNELS:
        if not channel.get("check", True):
            continue
        try:
            member = await bot.get_chat_member(
                channel["chat_id"],
                user_id
            )
            if member.status in ("member", "administrator", "creator"):
                channels.append(channel["chat_id"])
        except Exception:
            pass

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE users
            SET
                sponsor_checked_until = ?,
                sponsor_channels = ?,
                is_active = 1
            WHERE user_id = ?
        """, (
            int(time.time()) + 7 * 24 * 3600,
            json.dumps(channels),
            user_id
        ))

        await db.commit()

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            SELECT
                balance,
                speed,
                mine_end_ts,
                speed_x2_until,
                active_message_id
            FROM users
            WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()

    if not row:
        return

    balance, base_speed, end_timestamp, speed_x2_until, active_message_id = row

    now = int(time.time())


    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
              AND is_active = 1
              AND user_id != ?
        """, (user_id, user_id))
        user_active_refs = (await cur.fetchone())[0]

    remaining_seconds = max(0, end_timestamp - now)

    current_display_speed = base_speed + user_active_refs * 0.1

    if now < speed_x2_until:
        current_display_speed *= 2

    if remaining_seconds > 0:
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            f"├ {EMOJI['speed']} Скорость — {current_display_speed:.1f} {EMOJI['stars']}/час\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining_seconds)}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n"
            f"<blockquote>+ 5 минут к работе майнинга\n"
            f"+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )

        keyboard = create_start_keyboard(is_active=True)

    else:
        text = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            f"├ {EMOJI['speed']} Скорость — {current_display_speed:.1f} {EMOJI['stars']}/час\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
            f"<blockquote><i>Срок действия майнера истек. Нажмите «Запустить майнер» снова.</i></blockquote></b>"
        )

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Запустить майнер",
                        callback_data="start_miner",
                        style="success",
                        icon_custom_emoji_id="5325872507759124625"
                    )
                ]
            ]
        )

    if active_message_id:
        try:
            await bot.edit_message_text(
                text,
                chat_id=chat_id,
                message_id=active_message_id,
                parse_mode="HTML",
                reply_markup=keyboard
            )
        except Exception:
            pass


    await asyncio.sleep(0.3)


async def check_sponsors_background(user_id, chat_id, message_id, bot, callback):
    try:
        import traceback
        now = int(time.time())
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("""
                SELECT active_message_id, pending_sponsor_links, sponsor_links,
                       unsubscribed_links, sponsor_subscribed_at, sponsors_completed_links,
                       sponsor_action, bonus_mining_seconds
                FROM users WHERE user_id = ?
            """, (user_id,))
            row = await cur.fetchone()
        if row:
            active_message_id = row[0] or message_id
            pending_links = parse_json_list(row[1])
            old_active_links = parse_json_list(row[2])
            old_unsubscribed_links = parse_json_list(row[3])
            subscribed_at = parse_json_dict(row[4])
            completed_links = parse_json_list(row[5])
            action = row[6]
            bonus_seconds = row[7] or 0
        else:
            active_message_id = message_id
            pending_links = []; old_active_links = []; old_unsubscribed_links = []
            subscribed_at = {}; completed_links = []; action = None; bonus_seconds = 0
        my_ok, _ = await check_own_channels_subscription(bot, user_id)
        all_links = list(dict.fromkeys(pending_links + old_active_links))
        sponsors_data = await check_piarflow_subscriptions(user_id, all_links) if all_links else []
        subscribed_links = extract_links_by_status(sponsors_data, {"subscribed"})
        not_counted_links = extract_links_by_status(sponsors_data, {"not_counted"})
        all_current = list(dict.fromkeys(subscribed_links + not_counted_links))
        old_set = set(old_active_links)
        old_unsub_set = set(old_unsubscribed_links)
        first_time = [l for l in subscribed_links if l not in old_set and l not in old_unsub_set]
        new_notc = [l for l in not_counted_links if l not in old_set]
        returned = [l for l in subscribed_links if l in old_unsub_set]
        for l in subscribed_links:
            if l in returned or l not in old_set:
                subscribed_at[l] = now
        pending_active = len([l for l in subscribed_links if l not in completed_links])
        sponsors_total_add = len(first_time) + len(new_notc)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                UPDATE users SET sponsor_links = ?, pending_sponsor_links = '[]',
                    sponsors_total = sponsors_total + ?, sponsors_active = ?,
                    sponsors_completed = sponsors_completed + ?, sponsors_returned = sponsors_returned + ?,
                    unsubscribed_links = ?, sponsor_subscribed_at = ?,
                    sponsor_penalty_notified = 0, sponsor_checked_until = ?, is_active = 1
                WHERE user_id = ?
            """, (json.dumps(all_current, ensure_ascii=False), sponsors_total_add,
                pending_active, len(new_notc), len(returned),
                json.dumps([x for x in old_unsubscribed_links if x not in returned], ensure_ascii=False),
                json.dumps(subscribed_at, ensure_ascii=False), now + SPONSOR_HOLD_SECONDS, user_id))
            mining_seconds = max(900, len(subscribed_links) * 900) + bonus_seconds
            await db.execute("""
                UPDATE users SET is_active = 1, last_mine_ts = ?, mine_end_ts = ?,
                    miner_activations = miner_activations + 1, bonus_mining_seconds = 0
                WHERE user_id = ?
            """, (now, now + mining_seconds, user_id))
            await db.commit()
        if action == "x2":
            await activate_x2(user_id)
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("UPDATE users SET sponsor_action = NULL WHERE user_id = ?", (user_id,))
                await db.commit()
        data = await get_user_miner_data(user_id, now)
        if not data: return
        balance, base_speed, end_ts, x2_until, active_refs = data
        current_speed = base_speed + active_refs * 0.1
        if now < x2_until: current_speed *= 2
        remaining = max(0, end_ts - now)
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n"
            f"<blockquote>+ 5 минут к работе майнинга\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
        await bot.edit_message_text(text, chat_id=chat_id, message_id=active_message_id,
            parse_mode="HTML", reply_markup=create_start_keyboard(is_active=True))
        await callback.answer("Запуск майнера!", show_alert=False)
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                """
                SELECT
                    active_message_id,
                    pending_sponsor_links,
                    sponsor_links,
                    unsubscribed_links,
                    sponsor_subscribed_at,
                    sponsors_completed_links
                FROM users
                WHERE user_id = ?
                """,
                (user_id,),
            )
            row = await cur.fetchone()
        if row:
            active_message_id = row[0]
            pending_links = parse_json_list(row[1])
            old_active_links = parse_json_list(row[2])
            old_unsubscribed_links = parse_json_list(row[3])
            subscribed_at = parse_json_dict(row[4])
            completed_links = parse_json_list(row[5])
        else:
            active_message_id = message_id
            pending_links = []
            old_active_links = []
            old_unsubscribed_links = []
            subscribed_at = {}
            completed_links = []
        if not active_message_id:
            active_message_id = message_id
        try:
            my_subscribed = await is_subscribed(bot, user_id)
        except Exception:
            my_subscribed = False
        sponsors_data = []
        if pending_links:
            try:
                sponsors_data = await check_piarflow_subscriptions(user_id, pending_links)
                print("PIARFLOW CHECK:", user_id, sponsors_data)
            except Exception:
                traceback.print_exc()
        remaining = [
            sponsor for sponsor in sponsors_data
            if sponsor.get("status") == "unsubscribed"
        ]
        if remaining or not my_subscribed:
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    "SELECT sponsor_action FROM users WHERE user_id = ?",
                    (user_id,),
                )
                action_row = await cur.fetchone()
            action = action_row[0] if action_row else None
            if action == "x2":
                reason = "для активации Х2!"
            elif action == "start":
                reason = "для запуска майнера!"
            else:
                reason = "для продолжения!"
            await bot.edit_message_text(
                f"<b>{EMOJI['cat']} Подпишись на спонсоров {reason}</b>",
                chat_id=chat_id,
                message_id=message_id,
                parse_mode="HTML",
                reply_markup=penalty_sponsors_keyboard(remaining, not my_subscribed),
            )
            await callback.answer()
            return
        subscribed_links = extract_links_by_status(sponsors_data, {"subscribed"})
        not_counted_links = extract_links_by_status(sponsors_data, {"not_counted"})
        all_current_links = list(dict.fromkeys(subscribed_links + not_counted_links))
        old_active_set = set(old_active_links)
        first_time_subscribed = [
            link for link in subscribed_links
            if link not in old_active_set and link not in old_unsubscribed_links
        ]
        new_not_counted = [link for link in not_counted_links if link not in old_active_set]
        returned_links = [link for link in subscribed_links if link in old_unsubscribed_links]
        for link in subscribed_links:
            if link in returned_links or link not in old_active_set:
                subscribed_at[link] = now
        pending_active = len([
            link for link in subscribed_links
            if link not in completed_links
        ])
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                UPDATE users
                SET
                    sponsor_links = ?,
                    pending_sponsor_links = '[]',
                    sponsors_total = sponsors_total + ?,
                    sponsors_active = ?,
                    sponsors_completed = sponsors_completed + ?,
                    sponsors_returned = sponsors_returned + ?,
                    unsubscribed_links = ?,
                    sponsor_subscribed_at = ?,
                    sponsor_penalty_notified = 0,
                    sponsor_checked_until = ?,
                    is_active = 1
                WHERE user_id = ?
                """,
                (
                    json.dumps(all_current_links, ensure_ascii=False),
                    len(first_time_subscribed) + len(new_not_counted),
                    pending_active,
                    len(new_not_counted),
                    len(returned_links),
                    json.dumps(
                        [x for x in old_unsubscribed_links if x not in returned_links],
                        ensure_ascii=False,
                    ),
                    json.dumps(subscribed_at, ensure_ascii=False),
                    now + SPONSOR_HOLD_SECONDS,
                    user_id,
                ),
            )
            await db.commit()





        # ============================
        # ЗАПУСК МАЙНЕРА
        # ============================


        async with aiosqlite.connect(DB_PATH) as db:

            cur = await db.execute(
                """
                SELECT
                    mine_end_ts,
                    is_active,
                    bonus_mining_seconds
                FROM users
                WHERE user_id = ?
                """,
                (user_id,)
            )

            row = await cur.fetchone()



            if row:

                old_end_ts, is_active, bonus_seconds = row

            else:

                old_end_ts = 0
                is_active = 0
                bonus_seconds = 0



            if is_active == 1 and old_end_ts > now:

                new_end_ts = old_end_ts

            else:

                new_end_ts = (
                    now
                    + 3600
                    + bonus_seconds
                )



            await db.execute(
                """
                UPDATE users
                SET

                    is_active = 1,

                    last_mine_ts = ?,

                    mine_end_ts = ?,

                    miner_activations =
                        miner_activations + 1,

                    bonus_mining_seconds = 0

                WHERE user_id = ?

                """,
                (
                    now,
                    new_end_ts,
                    user_id
                )
            )


            await db.commit()




        # ============================
        # X2
        # ============================


        async with aiosqlite.connect(DB_PATH) as db:

            cur = await db.execute(
                """
                SELECT sponsor_action
                FROM users
                WHERE user_id = ?
                """,
                (user_id,)
            )

            row = await cur.fetchone()



        action = row[0] if row else None



        if action == "x2":

            await activate_x2(
                user_id
            )


            async with aiosqlite.connect(DB_PATH) as db:

                await db.execute(
                    """
                    UPDATE users
                    SET sponsor_action = NULL
                    WHERE user_id = ?
                    """,
                    (user_id,)
                )

                await db.commit()





        # ============================
        # ОБНОВЛЕНИЕ СООБЩЕНИЯ
        # ============================


        async with aiosqlite.connect(DB_PATH) as db:

            cur = await db.execute(
                """
                SELECT
                    balance,
                    speed,
                    mine_end_ts,
                    speed_x2_until
                FROM users
                WHERE user_id = ?
                """,
                (user_id,)
            )

            data = await cur.fetchone()



        if not data:
            return



        balance, base_speed, end_timestamp, speed_x2_until = data



        async with aiosqlite.connect(DB_PATH) as db:

            cur = await db.execute(
                """
                SELECT COUNT(*)
                FROM users
                WHERE referrer_id = ?
                AND is_active = 1
                AND user_id != ?
                """,
                (
                    user_id,
                    user_id
                )
            )

            active_refs = (
                await cur.fetchone()
            )[0]



        current_speed = (
            base_speed
            + active_refs * 0.1
        )


        if now < speed_x2_until:

            current_speed *= 2



        remaining_seconds = max(
            0,
            end_timestamp - now
        )



        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining_seconds)}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n"
            f"<blockquote>+ 5 минут к работе майнинга\n"
            f"+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )


        await bot.edit_message_text(
            text,
            chat_id=chat_id,
            message_id=active_message_id,
            parse_mode="HTML",
            reply_markup=create_start_keyboard(
                is_active=True
            )
        )

        await callback.answer(
            "⛏️ Запуск майнера!",
            show_alert=False
        )

    except Exception:

        traceback.print_exc()

        try:

            await callback.answer(
                "Произошла ошибка.",
                show_alert=True
            )

        except:

            pass


processing_callbacks = set()


# Функция для создания клавиатуры с кнопкой "Закрыть"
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


# Обработчик для кнопки "Закрыть"
@dp.callback_query(lambda call: call.data == "close")
async def handle_close(callback_query: types.CallbackQuery):

    """
    Удаляет сообщение, в котором находится кнопка "Закрыть"
    """
    try:
        await callback_query.message.delete()
    except Exception as e:
        # Если сообщение уже удалено или нет прав
        await callback_query.answer("Сообщение уже удалено", show_alert=False)


async def add_mining_bonus(user_id: int, seconds: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            SELECT is_active
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )

        row = await cur.fetchone()

        if not row:
            return

        is_active = row[0]

        if is_active:
            # Майнер работает — продлеваем его
            await db.execute(
                """
                UPDATE users
                SET mine_end_ts = mine_end_ts + ?
                WHERE user_id = ?
                """,
                (seconds, user_id)
            )
        else:
            # Майнер остановлен — кладем время в запас
            await db.execute(
                """
                UPDATE users
                SET bonus_mining_seconds = bonus_mining_seconds + ?
                WHERE user_id = ?
                """,
                (seconds, user_id)
            )

        await db.commit()


@dp.callback_query(F.data == "start_miner")
async def start_miner(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    now = int(time.time())

    # 1. Получаем базовые данные пользователя
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            SELECT 
                referrer_id,
                speed,
                first_mine,
                bonus_mining_seconds
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )
        row = await cur.fetchone()

    if not row:
        await callback.answer("Ошибка.", show_alert=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            SELECT
                sponsor_penalty_notified,
                unsubscribed_links,
                sponsor_links,
                piarflow_links
            FROM users
            WHERE user_id = ?
            """,
            (user_id,),
        )
        penalty_row = await cur.fetchone()
    if penalty_row:
        penalty_notified, unsub_json, sponsor_links_json, piarflow_json = penalty_row
        if penalty_notified or parse_json_list(unsub_json):
            violation = await detect_sponsor_violations(
                bot,
                user_id,
                sponsor_links_json,
                piarflow_json,
                unsub_json,
            )
            if violation["has_violation"]:
                await callback.message.edit_text(
                    f"<b>{EMOJI['krest']} Вы отписались от спонсоров\n\n"
                    f"{EMOJI['cat']} Подпишитесь снова, чтобы запустить майнер!</b>",
                    parse_mode="HTML",
                    reply_markup=penalty_sponsors_keyboard(
                        violation["remaining_sponsors"],
                        violation["show_my_channels"],
                    ),
                )
                await callback.answer("Подпишитесь на спонсоров", show_alert=True)
                return

    (
        referrer_id,
        base_speed,
        first_mine,
        bonus_mining_seconds
    ) = row

    # 2. Бонус рефереру за запуск майнера рефералом
    if referrer_id is not None and referrer_id != user_id:
        async with aiosqlite.connect(DB_PATH) as db:
            cur_check = await db.execute(
                """
                SELECT 1
                FROM referral_bonuses
                WHERE referrer_id = ?
                  AND referee_id = ?
                  AND bonus_type = 'time'
                """,
                (referrer_id, user_id)
            )
            already_has_bonus = await cur_check.fetchone()

        time_bonus_text = ""

        if already_has_bonus is None:
            async with aiosqlite.connect(DB_PATH) as db:
                await add_mining_bonus(referrer_id, 300)

                await db.execute(
                    """
                    INSERT INTO referral_bonuses
                    (
                        referrer_id,
                        referee_id,
                        bonus_type,
                        created_at
                    )
                    VALUES (?, ?, 'time', ?)
                    """,
                    (
                        referrer_id,
                        user_id,
                        now
                    )
                )
                await db.commit()

            time_bonus_text = f"{EMOJI['pluss']} 5 минут майнинга\n"

            # Оповещение рефереру
            async with aiosqlite.connect(DB_PATH) as db:
                cur_ref_data = await db.execute(
                    """
                    SELECT mine_end_ts, bonus_mining_seconds, is_active
                    FROM users
                    WHERE user_id = ?
                    """,
                    (referrer_id,)
                )
                r_mine_end_ts, r_bonus_seconds, r_is_active = await cur_ref_data.fetchone()

                cur_active = await db.execute(
                    """
                    SELECT COUNT(*)
                    FROM users
                    WHERE referrer_id = ?
                      AND is_active = 1
                      AND user_id != ?
                    """,
                    (referrer_id, referrer_id)
                )
                active_refs_count = (await cur_active.fetchone())[0]

            effective_speed_for_msg = r_base_speed + active_refs_count * 0.1 + 0.1

            if r_is_active:
                remaining_seconds = max(0, r_mine_end_ts - now)
            else:
                remaining_seconds = r_bonus_seconds

            remaining_time_ref = format_duration(remaining_seconds)

            try:
                await bot.send_message(
                    chat_id=referrer_id,
                    parse_mode="HTML",
                    reply_markup=create_close_keyboard(),
                    text=(
                        f"<b>{EMOJI['miner']} Ваш реферал "
                        f"<code>{callback.from_user.first_name or callback.from_user.username}</code> "
                        f"запустил майнер!\n\n"
                        f"{EMOJI['podarok1']} Вы получили бонусы:\n"
                        f"<blockquote>"
                        f"{time_bonus_text}"
                        f"{EMOJI['pluss']} 0.1 {EMOJI['stars']}/час\n\n"
                        f"{EMOJI['speed']} Скорость: <code>{effective_speed_for_msg:.1f}</code> {EMOJI['stars']}/час\n"
                        f"{EMOJI['time']} Осталось: <code>{remaining_time_ref}</code>"
                        f"</blockquote></b>"
                    )
                )
            except Exception:
                pass

    # 3. Фиксируем намерение запустить майнер и обновляем счетчик первого запуска
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users
            SET sponsor_action = 'start'
            WHERE user_id = ?
            """,
            (user_id,)
        )
        await db.commit()

    if first_mine == 0:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET first_mine = 1 WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()
    else:
        # 4. Запрос спонсоров у PiarFlow
        result = await piarflow_request(
            "POST",
            "/sponsors",
            {
                "user_id": callback.from_user.id,
                "chat_id": callback.message.chat.id,
            },
        )

        sponsors = result.get("sponsors", [])

        if sponsors:
            links = [s["link"] for s in sponsors]
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    """
                    UPDATE users
                    SET
                        miner_with_sponsors = miner_with_sponsors + 1,
                        pending_sponsor_links = ?,
                        piarflow_links = ?
                    WHERE user_id = ?
                    """,
                    (
                        json.dumps(links),
                        json.dumps(links),
                        user_id
                    )
                )
                await db.commit()
            print("SAVED SPONSOR LINKS:", links)
        else:
            print("PIARFLOW RETURNED EMPTY SPONSORS - OLD LINKS KEEP")
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    """
                    UPDATE users
                    SET miner_without_sponsors = miner_without_sponsors + 1
                    WHERE user_id = ?
                    """,
                    (user_id,)
                )
                await db.commit()

        # Если нет рекламных спонсоров — проверяем свои каналы
        if not sponsors:
            if not await is_subscribed(bot, user_id):
                await callback.message.edit_text(
                    f"<b>{EMOJI['cat']} Подпишитесь на спонсоров, чтобы запустить майнер!</b>",
                    parse_mode="HTML",
                    reply_markup=await sub_check_kb(bot, user_id)
                )

                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        """
                        UPDATE users
                        SET sponsor_message_id = ?
                        WHERE user_id = ?
                        """,
                        (
                            callback.message.message_id,
                            user_id
                        )
                    )
                    await db.commit()

                return

        # Если есть рекламные спонсоры — показываем их клавиатуру
        if sponsors:
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    """
                    SELECT sponsor_message_id
                    FROM users
                    WHERE user_id = ?
                    """,
                    (user_id,)
                )
                row = await cur.fetchone()

            old_msg_id = row[0] if row else None
            if old_msg_id:
                try:
                    await bot.delete_message(callback.message.chat.id, old_msg_id)
                except:
                    pass

            await callback.message.edit_text(
                f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!</b>",
                parse_mode="HTML",
                reply_markup=sponsors_keyboard(sponsors)
            )

            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    """
                    UPDATE users
                    SET sponsor_message_id = ?
                    WHERE user_id = ?
                    """,
                    (
                        callback.message.message_id,
                        user_id
                    )
                )
                await db.commit()

            return

    # 5. Активация майнера в базе
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE users
            SET
                is_active = 1,
                last_mine_ts = ?,
                mine_end_ts = ?,
                miner_activations = miner_activations + 1,
                bonus_mining_seconds = 0
            WHERE user_id = ?
            """, (
            now,
            now + 3600 + bonus_mining_seconds,
            user_id
        ))
        await db.commit()

    # 6. Считаем активных рефералов для отображения скорости
    async with aiosqlite.connect(DB_PATH) as db:
        cur_refs = await db.execute(
            "SELECT COUNT(*) FROM users WHERE referrer_id = ? AND is_active = 1",
            (user_id,)
        )
        user_active_refs = (await cur_refs.fetchone())[0]

        cur = await db.execute("""
            SELECT balance, speed, referals, mine_end_ts, speed_x2_until
            FROM users
            WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()

    if not row:
        return

    balance, _, referals, end_timestamp, speed_x2_until = row

    remaining_seconds = max(0, end_timestamp - now)
    duration_str = format_duration(remaining_seconds)

    current_display_speed = base_speed + user_active_refs * 0.1
    if now < speed_x2_until:
        current_display_speed *= 2

    # 7. Формируем финальное сообщение пользователю
    text = (
        f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
        f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
        f"├ {EMOJI['speed']} Скорость — {current_display_speed:.1f} {EMOJI['stars']}/час\n"
        f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
        f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
        f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
        f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
        f"{EMOJI['podarok1']} Бонусы за реферала:\n<blockquote>+ 5 минут к работе майнинга\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\n\n"
        f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
    )

    keyboard = create_start_keyboard(is_active=True)

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=keyboard
    )
    await callback.answer("⛏ Майнинг запущен")

@dp.callback_query(F.data == "speed")
async def speed(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    now = int(time.time())

    # 1. Получаем базовые данные и новые счетчики статистики
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            SELECT 
                is_active,
                speed_x2_until,
                time_sponsors,
                -- Новые поля для Х2 через спонсоров
                x2_with_sponsors,
                x2_without_sponsors
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )
        row = await cur.fetchone()

    if not row:
        await callback.answer(
            "⛏ Запустите майнинг",
            show_alert=True
        )
        return

    (
        is_active,
        speed_x2_until,
        time_sponsors,
        x2_with_sponsors,
        x2_without_sponsors
    ) = row

    # Проверяем, запущен ли майнинг
    if is_active == 0:
        await callback.answer(
            "⛏ Запустите майнинг",
            show_alert=True
        )
        return

    # Проверяем активный Х2
    if speed_x2_until and speed_x2_until > now:
        await callback.answer(
            "🚀 Скорость Х2 уже активирована",
            show_alert=True
        )
        return

    # Проверяем таймер спонсоров
    try:
        sponsor_time = int(time_sponsors) if time_sponsors else 0
    except (ValueError, TypeError):
        sponsor_time = 0

    if now < sponsor_time:
        remain = format_duration(sponsor_time - now)
        await callback.answer(
            f"⏳ Вернитесь через {remain}",
            show_alert=True
        )
        return

    # Получаем спонсоров от PiarFlow
    result = await piarflow_request(
        "POST",
        "/sponsors",
        {
            "user_id": user_id,
            "chat_id": callback.message.chat.id,
        },
    )

    sponsors = result.get("sponsors", [])

    if sponsors:
        links = [s["link"] for s in sponsors]

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                UPDATE users
                SET
                    pending_sponsor_links = ?,
                    piarflow_links = ?,
                    sponsor_action = 'x2',
                    x2_with_sponsors = x2_with_sponsors + 1
                WHERE user_id = ?
                """,
                (
                    json.dumps(links),
                    json.dumps(links),
                    user_id
                )
            )
            await db.commit()

        print("SAVED SPONSOR LINKS:", links)
        print("SPONSOR ACTION SET: x2")

    else:
        print("PIARFLOW RETURNED EMPTY SPONSORS - OLD LINKS KEEP")
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                UPDATE users
                SET x2_without_sponsors = x2_without_sponsors + 1
                WHERE user_id = ?
                """,
                (user_id,)
            )
            await db.commit()

    # Если рекламных спонсоров нет — проверяем свои каналы
    if not sponsors:
        if not await is_subscribed(bot, user_id):
            await callback.message.edit_text(
                f"<b>{EMOJI['cat']} Подпишитесь на спонсоров, чтобы получить Х2 скорость!</b>",
                parse_mode="HTML",
                reply_markup=await sub_check_kb(bot, user_id)
            )

            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    """
                    UPDATE users
                    SET sponsor_message_id = ?
                    WHERE user_id = ?
                    """,
                    (
                        callback.message.message_id,
                        user_id
                    )
                )
                await db.commit()

            return

        next_time = now + 300

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                UPDATE users
                SET time_sponsors = ?
                WHERE user_id = ?
                """,
                (str(next_time), user_id)
            )
            await db.commit()

        await callback.answer(
            f"⏳ Попробуйте через {format_duration(300)}",
            show_alert=True
        )
        return

    # Показываем клавиатуру со спонсорами
    await callback.message.edit_text(
        f"{EMOJI['cat']} <b>Подпишитесь на спонсоров для получения Х2 скорости!</b>",
        parse_mode="HTML",
        reply_markup=sponsors_keyboard(sponsors)
    )

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users
            SET sponsor_message_id = ?
            WHERE user_id = ?
            """,
            (
                callback.message.message_id,
                user_id
            )
        )
        await db.commit()

    return


async def activate_x2(user_id: int):
    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            SELECT speed_x2_until
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )
        row = await cur.fetchone()

        old_until = row[0] if row else 0

        if old_until > now:
            new_until = old_until + 3600
        else:
            new_until = now + 3600

        await db.execute(
            """
            UPDATE users
            SET
                speed_x2_until = ?,
                x2_activations = x2_activations + 1,
                x2_last_activation = ?
            WHERE user_id = ?
            """,
            (
                new_until,
                now,
                user_id
            )
        )
        await db.commit()




@dp.callback_query(F.data == "refresh")
async def refresh_balance(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            SELECT
                balance,
                speed,
                referals,
                is_active,
                mine_end_ts,
                speed_x2_until
            FROM users
            WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()

        if not row:
            await callback.answer("Ошибка: пользователь не найден.", show_alert=True)
            return

        balance, base_speed, referals, is_active, mine_end_ts, speed_x2_until = row

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ? AND is_active = 1
        """, (user_id,))
        user_active_refs = (await cur.fetchone())[0]

    user_speed = base_speed + user_active_refs * 0.1

    if now < speed_x2_until:
        user_speed *= 2

    remaining_seconds = max(0, mine_end_ts - now)
    duration_str = format_duration(remaining_seconds)

    if is_active == 1:
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            f"├ {EMOJI['speed']} Скорость — {user_speed:.1f} {EMOJI['stars']}/час\n"
            f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\n<blockquote>+ 5 минут к работе майнинга\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\n\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
    else:
        text = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            f"├ {EMOJI['speed']} Скорость — {user_speed:.1f} {EMOJI['stars']}/час\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
            f"<blockquote><i>Нажмите {EMOJI['napravo']} «Запустить майнер» чтобы начать майнить</i></blockquote></b>"
        )

    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=create_start_keyboard(is_active=(is_active == 1))
    )
    await callback.answer()


def create_start_keyboard(is_active: bool = False) -> InlineKeyboardMarkup:
    buttons = []

    if is_active:
        buttons.append([
            InlineKeyboardButton(
                text="Обновить баланс",
                callback_data="refresh", icon_custom_emoji_id="5391079723449209646", style="success"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="Ускорить Х2 на 1 час",
                callback_data="speed", icon_custom_emoji_id="5348386649015339472", style="primary"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="Бонус",
                callback_data="bonus",
                icon_custom_emoji_id="5278467510604160626"
            ),
            InlineKeyboardButton(
                text="Промокод",
                callback_data="promo",
                icon_custom_emoji_id="5204136981218495781"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="Вывести",
                callback_data="withdraw", icon_custom_emoji_id="5303257091174068625"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="Пригласить друга",
                url="https://t.me/share/url?url=https%3A%2F%2Ft.me%2Fstars_hourly_bot%3Fstart%3D7837442949&text=%D0%97%D0%B0%D1%80%D0%B0%D0%B1%D0%B0%D1%82%D1%8B%D0%B2%D0%B0%D0%B9%20%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B%20%E2%AD%90%20%D0%B1%D0%B5%D1%81%D0%BF%D0%BB%D0%B0%D1%82%D0%BD%D0%BE%20%D0%B2%D0%BC%D0%B5%D1%81%D1%82%D0%B5%20%D1%81%D0%BE%20%D0%BC%D0%BD%D0%BE%D0%B9",
                icon_custom_emoji_id="5274008024585871702"
            )
        ])
    else:
        buttons.append([
            InlineKeyboardButton(text="Запустить майнер", callback_data="start_miner", style='success',
                                 icon_custom_emoji_id="5325872507759124625")
        ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def mining_loop():
    while True:
        try:
            now = int(time.time())

            async with aiosqlite.connect(DB_PATH) as db:

                cur = await db.execute("""
                    SELECT
                        user_id,
                        speed,
                        last_mine_ts,
                        mine_end_ts,
                        speed_x2_until,
                        active_message_id,
                        balance
                    FROM users
                    WHERE is_active = 1
                """)

                users = await cur.fetchall()

                if not users:
                    await asyncio.sleep(1)
                    continue


                speeds_map = {}

                # базовая скорость
                for user_id, speed, *_ in users:
                    speeds_map[user_id] = speed


                # бонус за активных рефералов
                for user_id, *_ in users:

                    cur_refs = await db.execute(
                        """
                        SELECT COUNT(*)
                        FROM users
                        WHERE referrer_id = ?
                        AND is_active = 1
                        AND user_id != ?
                        """,
                        (user_id, user_id)
                    )

                    refs = (await cur_refs.fetchone())[0]

                    speeds_map[user_id] += refs * 0.1



                expired_users = []


                for (
                    user_id,
                    base_speed,
                    last_ts,
                    end_ts,
                    speed_x2_until,
                    active_message_id,
                    balance
                ) in users:


                    if last_ts == 0:
                        last_ts = now


                    delta = now - last_ts

                    if delta <= 0:
                        continue



                    # майнер закончился
                    if now >= end_ts:


                        await db.execute(
                            """
                            UPDATE users
                            SET 
                                is_active = 0,
                                last_mine_ts = ?
                            WHERE user_id = ?
                            """,
                            (now, user_id)
                        )


                        expired_users.append(
                            (
                                user_id,
                                active_message_id,
                                balance,
                                speeds_map[user_id]
                            )
                        )

                        continue



                    current_speed = speeds_map[user_id]


                    if speed_x2_until and now < speed_x2_until:
                        current_speed *= 2

                    gain = (
                                   current_speed / 3600
                           ) * delta

                    day_start = now - (now % 86400)

                    cur = await db.execute("""
                        UPDATE mining_stats
                        SET
                            mined = mined + ?,
                            mining_seconds = mining_seconds + ?
                        WHERE day = ?
                    """, (
                        gain,
                        delta,
                        day_start
                    ))

                    if cur.rowcount == 0:
                        await db.execute("""
                            INSERT INTO mining_stats (
                                day,
                                mined,
                                mining_seconds
                            )
                            VALUES (?, ?, ?)
                        """, (
                            day_start,
                            gain,
                            delta
                        ))


                    await db.execute(
                        """
                        UPDATE users
                        SET
                            balance = balance + ?,
                            total_mining_seconds =
                            total_mining_seconds + ?
                        WHERE user_id = ?
                        """,
                        (
                            gain,
                            delta,
                            user_id
                        )
                    )



                # обновляем время всем активным
                ids = [
                    x[0]
                    for x in users
                ]

                placeholders = ",".join(
                    "?" for _ in ids
                )


                await db.execute(
                    f"""
                    UPDATE users
                    SET last_mine_ts = ?
                    WHERE user_id IN ({placeholders})
                    """,
                    (
                        now,
                        *ids
                    )
                )


                await db.commit()



            # отправка сообщений ПОСЛЕ commit
            # чтобы база уже была закрыта

            for (
                user_id,
                active_message_id,
                balance,
                speed
            ) in expired_users:


                # удаляем старое сообщение
                if active_message_id:
                    try:
                        await bot.delete_message(
                            chat_id=user_id,
                            message_id=active_message_id
                        )

                    except Exception:
                        pass

                async with aiosqlite.connect(DB_PATH) as db:
                    cur = await db.execute("""
                        SELECT COUNT(*)
                        FROM users
                        WHERE referrer_id = ?
                          AND is_active = 1
                          AND user_id != ?
                    """, (user_id, user_id))
                    user_active_refs = (await cur.fetchone())[0]

                display_speed = base_speed + user_active_refs * 0.1

                if now < speed_x2_until:
                    display_speed *= 2

                text = (
                    f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
                    f"┌ {EMOJI['balans']} Баланс — "
                    f"{balance:.4f} {EMOJI['stars']}\n"
                    f"├ {EMOJI['speed']} Скорость — "
                    f"{display_speed:.1f} {EMOJI['stars']}/час\n"
                    f"└ {EMOJI['referals2']} Активных рефералов — {user_active_refs}\n\n"
                    f"<blockquote><i>"
                    f"Срок действия майнера истек.\n"
                    f"Нажмите «Запустить майнер» снова."
                    f"</i></blockquote></b>"
                )


                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="Запустить майнер",
                                callback_data="start_miner",
                                style="success",
                                icon_custom_emoji_id="5325872507759124625"
                            )
                        ]
                    ]
                )


                try:

                    msg = await bot.send_message(
                        user_id,
                        text,
                        parse_mode="HTML",
                        reply_markup=keyboard
                    )


                    async with aiosqlite.connect(DB_PATH) as db:

                        await db.execute(
                            """
                            UPDATE users
                            SET active_message_id = ?
                            WHERE user_id = ?
                            """,
                            (
                                msg.message_id,
                                user_id
                            )
                        )

                        await db.commit()



                except Exception as e:

                    # Telegram flood control
                    if "retry after" in str(e).lower():

                        print(
                            "Telegram flood:",
                            e
                        )

                        await asyncio.sleep(10)

                    else:
                        print(
                            "Send message error:",
                            e
                        )



        except Exception as e:

            print(
                "Mining loop error:",
                e
            )


        await asyncio.sleep(1)


@dp.callback_query(F.data == "wallet")
async def check_subscription(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    balance = await get_user_balance(user_id)
    await callback.message.edit_text(
        f"<b>{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>",
        parse_mode="HTML",
        reply_markup=create_wallet_keyboard()
    )


@dp.callback_query(F.data == "check_sub")
async def check_subscription(callback: CallbackQuery):
    user_id = callback.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            SELECT sponsor_action
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )

        row = await cur.fetchone()

    action = row[0] if row else None

    # Показываем лоадер и сохраняем объект сообщения
    loading_msg = await callback.message.edit_text(
        f"<b><i>{EMOJI['loading']} Проверяю подписки...</i></b>",
        parse_mode="HTML"
    )

    # Выполняем проверку синхронно (ждем окончания)
    await check_channels_background(
        user_id=user_id,
        chat_id=callback.message.chat.id,
        message_id=loading_msg.message_id,
        bot=callback.bot,
        callback=callback,
        action=action
    )

    try:
        # Удаляем сообщение с лоадером сразу после возврата из функции
        await loading_msg.delete()
    except Exception as e:
        # Если функция выше уже отредактировала это сообщение или удалила его,
        # ловим ошибку, чтобы бот не упал.
        print("SUB CHECK DELETE ERROR:", e)

    # Вызываем ответ на колбэк в самом конце
    await callback.answer()


async def increment_opening(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE users SET opening = opening + 1 WHERE user_id = ?', (user_id,))
        await db.commit()


async def check_and_give_bonus(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT referrer_id, opening FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                referrer_id, opening = row
                if opening >= 3 and referrer_id is not None:
                    # Начисляем бонус пригласившему пользователю
                    await update_user_balance(referrer_id, 3)
                    await bot.send_message(referrer_id,
                                           f"<b><blockquote>{EMOJI['ref']} Новый реферал!\n\nВы получили +3 {EMOJI['stars']} на баланс</blockquote></b>",
                                           parse_mode='HTML')


from aiogram.types import LabeledPrice


# Обработчик нажатия на кнопку "Купить"
@dp.callback_query(lambda c: c.data.startswith('buy_'))
async def buy_stars(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    amount = int(callback_query.data.split('_')[1])  # Получаем количество звезд

    # Создаем инвойс
    prices = [LabeledPrice(label=f"{amount} звезд", amount=amount * 1)]  # Сумма в копейках

    # Отправляем инвойс
    await bot.send_invoice(
        chat_id=user_id,
        title=f"Пополнение Stars",
        description=f"Вы покупаете {amount} звёзд",
        payload="stars_payload",
        provider_token="",
        currency="XTR",
        prices=prices,
        start_parameter="stars",
        is_flexible=False
    )


# Обработчик успешной оплаты
@dp.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: types.PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


# Обработчик успешной оплаты
@dp.message(F.content_type == ContentType.SUCCESSFUL_PAYMENT)
async def process_successful_payment(message: types.Message):
    user_id = message.from_user.id
    amount = int(message.successful_payment.total_amount)  # Сумма в рублях

    async with aiosqlite.connect(DB_PATH) as db:
        # Обновляем баланс пользователя
        await db.execute(
            "UPDATE users SET balance = balance + ?, total_replenishment = total_replenishment + ? WHERE user_id = ?",
            (amount, amount, user_id))
        await db.commit()

    # Отправляем сообщение пользователю
    await bot.send_message(user_id,
                           f"<b>{EMOJI['da']} Успешное пополнение!\n\n{EMOJI['balance']} Вы получили {amount} {EMOJI['stars']} на баланс</b>",
                           parse_mode='HTML', reply_markup=create_main_keyboard())


from datetime import timedelta


def format_wait(td: timedelta) -> str:
    total_seconds = max(0, int(td.total_seconds()))
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes} мин {seconds} сек"


from datetime import datetime, timezone


def parse_utc(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def update_gifts_cost(user_id: int, cost: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE users SET total_gifts_cost = total_gifts_cost + ? WHERE user_id = ?', (cost, user_id))
        await db.commit()


async def count_invited_users(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT COUNT(*) FROM users WHERE referrer_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def count_earned_stars(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT COUNT(*) FROM users WHERE referrer_id = ? AND opening >= 3',
                              (user_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] * 3 if row else 0


# Обработчик нажатия на кнопку "Пригласить друга"
@dp.callback_query(lambda c: c.data == 'invite')
async def invite_friend(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    count = await count_invited_users(user_id)
    earn = await count_earned_stars(user_id)
    await callback_query.message.edit_text(
        f"<b>{EMOJI['earn']} Получай +3 {EMOJI['stars']} за каждого друга!\n\n{EMOJI['link']} Ваша реферальная ссылка:\n<code>https://t.me/{BOT_USERNAME}?start={user_id}</code>\n\n{EMOJI['referals']} Приглашено реф-ов: {count}\n{EMOJI['maxwin']} Заработано с реф-ов: {earn} {EMOJI['stars']}\n\n<blockquote>условие:\nдруг должен сыграть 3 раза</blockquote></b>",
        parse_mode="HTML", reply_markup=create_backk_keyboard(user_id))


async def has_profile_bonus(bot, user_id: int) -> bool:
    try:
        chat = await bot.get_chat(user_id)

        bio = chat.bio or ""

        return BONUS_TEXT.lower() in bio.lower()

    except Exception:
        return False

def bonus_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Получить бонус",
                    callback_data="claim_profile_bonus", icon_custom_emoji_id="5274008024585871702", style="success"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="back_to_promo", icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ]
    )

@dp.callback_query(F.data == "bonus")
async def profile_bonus(callback: types.CallbackQuery):

    found = await has_profile_bonus(bot, callback.from_user.id)

    status = (
        f"{EMOJI['da']} Приписка активна"
        if found else
        f"{EMOJI['krest']} Приписка не найдена"
    )

    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за приписку\n\n"
        f"{EMOJI['info']} Статус: {status}\n\n"
        f"<code>{BONUS_TEXT}</code>\n\n"
        f"{EMOJI['eye']} Добавьте этот текст в описание профиля и забирайте "
        f"+120 минут майнинга каждый день\n\n"
        f"<blockquote>"
        f"{EMOJI['dengi']} Одна приписка открывает бонусы сразу во всех наших "
        f"<a href='https://t.me/PrismG1fts'><b>проектах!</b></a>"
        f"</blockquote>\n\n{EMOJI['voskl']} Не убирайте приписку, если не хотите получить штраф</b>",
        parse_mode="HTML",
        reply_markup=bonus_keyboard()
    )

    await callback.answer()

@dp.callback_query(F.data == "claim_profile_bonus")
async def claim_profile_bonus(callback: types.CallbackQuery):

    user_id = callback.from_user.id
    now = int(time.time())

    if not await has_profile_bonus(bot, user_id):

        await callback.answer(
            "❌ Приписка не найдена",
            show_alert=True
        )
        return


    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute("""
            SELECT
                last_profile_bonus,
                profile_bonus_available_ts
            FROM users
            WHERE user_id = ?
        """, (user_id,))

        row = await cur.fetchone()


        if not row:
            await callback.answer(
                "Ошибка пользователя",
                show_alert=True
            )
            return


        last_bonus, available_ts = row


        if available_ts and now < available_ts:

            left = available_ts - now

            await callback.answer(
                f"Следующий бонус через {format_duration(left)}",
                show_alert=True
            )
            return



        await db.execute("""
            UPDATE users
            SET
                profile_bonus_active = 1,
                last_profile_bonus = ?,
                profile_bonus_available_ts = ?
            WHERE user_id = ?
        """, (
            now,
            now + 86400,
            user_id
        ))

        await db.commit()

    cur = await db.execute(
        """
        SELECT profile_bonus_was_removed
        FROM users
        WHERE user_id = ?
        """,
        (user_id,)
    )

    was_removed = (await cur.fetchone())[0]

    if was_removed == 1:
        await db.execute(
            """
            UPDATE users
            SET
                profile_bonus_returned = 1,
                profile_bonus_was_removed = 0
            WHERE user_id = ?
            """,
            (user_id,)
        )
    await add_mining_bonus(user_id, 7200)


    await callback.answer(
        "🎉 Вы получили +120 минут майнинга!",
        show_alert=True
    )

@dp.callback_query(F.data == "back_to_promo")
async def back_to_promo(callback: types.CallbackQuery, state: FSMContext):

    await state.clear()

    user_id = callback.from_user.id

    await show_miner_menu(
        user_id,
        callback.message
    )

    await callback.answer()

async def remove_profile_bonus(user_id):

    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute("""
            SELECT active_message_id
            FROM users
            WHERE user_id = ?
        """, (user_id,))

        row = await cur.fetchone()

        if not row:
            return

        active_message_id = row[0]

        await db.execute("""
        UPDATE users
        SET
            is_active = 0,
            mine_end_ts = 0,
            last_mine_ts = ?,
            bonus_mining_seconds = 0,
            profile_bonus_active = 0,
            profile_bonus_available_ts = ?,
            profile_bonus_was_removed = 1,
            profile_bonus_returned = 0
        WHERE user_id = ?
        """,
                         (
                             now,
                             now + 172800,
                             user_id
                         ))


        await db.commit()



    # удаляем старое сообщение майнера

    if active_message_id:

        try:
            await bot.delete_message(
                chat_id=user_id,
                message_id=active_message_id
            )

        except:
            pass

    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute("""
            SELECT
                balance,
                speed,
                speed_x2_until
            FROM users
            WHERE user_id = ?
        """, (user_id,))

        row = await cur.fetchone()

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE
                referrer_id = ?
                AND is_active = 1
        """, (user_id,))

        active_refs = (await cur.fetchone())[0]

    if row:

        balance, base_speed, speed_x2_until = row

        display_speed = base_speed + active_refs * 0.1

        if now < speed_x2_until:
            display_speed *= 2

        msg = await bot.send_message(
            user_id,

            f"""
        <b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН

        ┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}
        ├ {EMOJI['speed']} Скорость — {display_speed:.2f} {EMOJI['stars']}/час
        └ {EMOJI['referals2']} Активных рефералов — {active_refs}

        <blockquote>
        {EMOJI['krest']} Вы убрали приписку

        — Бонус +120 минут снят
        — Следующий бонус перенесен на 48 часов
        </blockquote>

        <i>Нажмите {EMOJI['napravo']} «Запустить майнер» чтобы начать майнить</i>
        </b>
        """,

            parse_mode="HTML",
            reply_markup=create_start_keyboard(
                is_active=False
            )
        )


        async with aiosqlite.connect(DB_PATH) as db:

            await db.execute("""
                UPDATE users
                SET active_message_id = ?
                WHERE user_id = ?
            """, (
                msg.message_id,
                user_id
            ))

            await db.commit()

async def profile_bonus_checker():

    while True:

        try:

            async with aiosqlite.connect(DB_PATH) as db:

                cur = await db.execute("""
                    SELECT user_id
                    FROM users
                    WHERE profile_bonus_active = 1
                """)

                users = await cur.fetchall()



            for (user_id,) in users:

                try:

                    if not await has_profile_bonus(bot, user_id):

                        await remove_profile_bonus(user_id)


                except Exception as e:

                    print(
                        "PROFILE BONUS USER CHECK ERROR:",
                        user_id,
                        e
                    )


        except Exception as e:

            print(
                "PROFILE BONUS CHECKER ERROR:",
                e
            )


        await asyncio.sleep(30)




@dp.callback_query(F.data == "promo")
async def promo(callback: CallbackQuery, state: FSMContext):

    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute(
            """
            UPDATE users
            SET sponsor_message_id = ?
            WHERE user_id = ?
            """,
            (
                callback.message.message_id,
                callback.from_user.id
            )
        )

        await db.commit()

    # подготовка ссылки на канал (канал в CHANNEL может быть 'mychannel', '@mychannel' или 'https://t.me/mychannel')
    if CHANNEL:
        ch = CHANNEL.lstrip("@")
        channel_url = CHANNEL if CHANNEL.startswith("http") else f"https://t.me/{ch}"
        tggifts_link = f'<a href="{channel_url}">ТЫК</a>'
    else:
        tggifts_link = "ТЫК"

    await callback.message.edit_text(
        f"<b>{EMOJI['podarok1']} Промокод\n\n{EMOJI['stars']} Введите специальный код, чтобы получить звёзды или дополнительное время майнинга!\n\n"
        f"<blockquote>{EMOJI['raketa']} Промокоды выходят в нашем канале — {tggifts_link}</blockquote></b>",
        parse_mode="HTML",
        reply_markup=promo_back_keyboard()
    )

    await state.set_state(PromoState.waiting_code)

    await callback.answer()


from aiogram import types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import aiosqlite


class PromoState(StatesGroup):
    waiting_code = State()

import random
import string


@dp.message(Command("promo"))
async def create_promo(message: Message):

    if message.from_user.id != ADMIN_ID:
        return

    args = message.text.split()

    if len(args) != 4:
        await message.answer(
            "Использование:\n"
            "/promo stars 25 100\n"
            "/promo mining 3600 50"
        )
        return

    _, type, amount, activations = args

    type = type.lower()

    if type not in ("stars", "mining"):
        await message.answer(
            "Тип должен быть:\n"
            "stars\n"
            "или\n"
            "mining"
        )
        return

    try:
        amount = int(amount)
        activations = int(activations)
    except:
        await message.answer("Сумма и активации должны быть числами.")
        return

    code = "".join(
        random.choices(
            string.ascii_uppercase + string.digits,
            k=8
        )
    )

    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute(
            """
            INSERT INTO promo_codes
            (
                code,
                type,
                amount,
                activations
            )
            VALUES
            (
                ?, ?, ?, ?
            )
            """,
            (
                code,
                type,
                amount,
                activations
            )
        )

        await db.commit()

    if type == "stars":
        text = f"{amount}</code> {EMOJI['stars']}"
    else:
        text = f"{format_duration(amount)}</code> {EMOJI['miner']}"

    await message.answer(
        f"<b>"
        f"{EMOJI['da']} Промокод <code>{code}</code> создан!\n\n"
        f"{EMOJI['eye']} Тип: <code>{type}</code>\n"
        f"{EMOJI['podarok1']} Награда: <code>{text}\n"
        f"{EMOJI['yes']} Активаций: <code>{activations}</code>"
        f"</b>",
        parse_mode="HTML"
    )


@dp.message(PromoState.waiting_code)
async def process_promo(message: Message, state: FSMContext):

    user_id = message.from_user.id
    code = message.text.strip().upper()

    try:
        await message.delete()
    except:
        pass


    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute(
            """
            SELECT active_message_id
            FROM users
            WHERE user_id = ?
            """,
            (user_id,)
        )

        row = await cur.fetchone()

        active_message_id = row[0] if row else None



        cur = await db.execute(
            """
            SELECT 1
            FROM used_promo_codes
            WHERE user_id = ?
            AND code = ?
            """,
            (
                user_id,
                code
            )
        )

        if await cur.fetchone():

            text = (
                f"<b>{EMOJI['krest']} Вы уже использовали этот промокод</b>"
            )

            await state.clear()

            await edit_active_message(
                user_id,
                active_message_id,
                text
            )

            return



        cur = await db.execute(
            """
            SELECT
                type,
                amount,
                activations
            FROM promo_codes
            WHERE code = ?
            """,
            (
                code,
            )
        )

        promo = await cur.fetchone()



        if not promo:

            text = (
                f"<b>{EMOJI['krest']} Промокод не найден</b>"
            )

            await state.clear()

            await edit_active_message(
                user_id,
                active_message_id,
                text
            )

            return



        promo_type, amount, activations = promo



        if activations <= 0:

            text = (
                f"<b>{EMOJI['sad']} Промокод закончился</b>"
            )

            await state.clear()

            await edit_active_message(
                user_id,
                active_message_id,
                text
            )

            return



        if promo_type == "stars":

            await db.execute(
                """
                UPDATE users
                SET balance = balance + ?
                WHERE user_id = ?
                """,
                (
                    amount,
                    user_id
                )
            )

            reward_text = (
                f"{amount}</code> {EMOJI['stars']}"
            )


        elif promo_type == "mining":

            cur = await db.execute(
                """
                SELECT is_active
                FROM users
                WHERE user_id = ?
                """,
                (
                    user_id,
                )
            )

            row = await cur.fetchone()

            is_active = row[0] if row else 0



            if is_active:

                await db.execute(
                    """
                    UPDATE users
                    SET mine_end_ts = mine_end_ts + ?
                    WHERE user_id = ?
                    """,
                    (
                        amount,
                        user_id
                    )
                )


            else:

                await db.execute(
                    """
                    UPDATE users
                    SET bonus_mining_seconds =
                    bonus_mining_seconds + ?
                    WHERE user_id = ?
                    """,
                    (
                        amount,
                        user_id
                    )
                )


            reward_text = (
                f"{format_duration(amount)}</code> {EMOJI['miner']}"
            )



        await db.execute(
            """
            UPDATE promo_codes
            SET activations = activations - 1
            WHERE code = ?
            """,
            (
                code,
            )
        )



        await db.execute(
            """
            INSERT INTO used_promo_codes
            (
                user_id,
                code
            )
            VALUES (?, ?)
            """,
            (
                user_id,
                code
            )
        )


        await db.commit()



    await state.clear()



    text = (
        "<b>"
        f"{EMOJI['da']} Промокод активирован!\n\n"
        f"{EMOJI['podarok1']} Получено: "
        f"<code>{reward_text}"
        "</b>"
    )


    await edit_active_message(
        user_id,
        active_message_id,
        text
    )



async def edit_active_message(
    user_id: int,
    message_id: int,
    text: str
):

    keyboard = promo_back_keyboard()


    if message_id:

        try:

            await bot.edit_message_text(
                chat_id=user_id,
                message_id=message_id,
                text=text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

            return

        except:
            pass



    msg = await bot.send_message(
        user_id,
        text,
        parse_mode="HTML",
        reply_markup=keyboard
    )


    async with aiosqlite.connect(DB_PATH) as db:

        await db.execute(
            """
            UPDATE users
            SET active_message_id = ?
            WHERE user_id = ?
            """,
            (
                msg.message_id,
                user_id
            )
        )

        await db.commit()

async def show_miner_menu(
    user_id: int,
    message: types.Message
):

    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute("""
            SELECT
                balance,
                speed,
                mine_end_ts,
                speed_x2_until
            FROM users
            WHERE user_id = ?
        """, (user_id,))

        balance, base_speed, mine_end_ts, speed_x2_until = await cur.fetchone()

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE
                referrer_id = ?
                AND is_active = 1
        """, (user_id,))

        active_refs = (await cur.fetchone())[0]

    display_speed = base_speed + active_refs * 0.1

    if now < speed_x2_until:
        display_speed *= 2

    duration_str = format_duration(
        max(0, mine_end_ts - now)
    )

    text = (
        f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
        f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
        f"├ {EMOJI['speed']} Скорость — {display_speed:.1f} {EMOJI['stars']}/час\n"
        f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
        f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\n\n"
        f"{EMOJI['link']} Ваша реферальная ссылка:\n"
        f"<blockquote>"
        f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code>"
        f"</blockquote>\n\n"
        f"{EMOJI['podarok1']} Бонусы за реферала:\n"
        f"<blockquote>"
        f"+ 5 минут к работе майнинга\n"
        f"+ 0.1 {EMOJI['stars']}/час пока его майнер активен"
        f"</blockquote>\n\n"
        f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
    )

    await message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=create_start_keyboard(True)
    )


@dp.callback_query(F.data == "promo_back")
async def promo_back(callback: CallbackQuery, state: FSMContext):
    await show_miner_menu(
        callback.from_user.id,
        callback.message
    )

    # Очищаем состояние для конкретного пользователя
    await state.clear()

    await callback.answer()

# Состояния для FSM
class PaymentStates(StatesGroup):
    waiting_for_amount = State()
    stars_for_amount = State()
    waiting_withdraw_confirm = State()


@dp.callback_query(lambda c: c.data == 'deposit')
async def invite_friend(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    balance = await get_user_balance(user_id)

    await callback_query.message.edit_text(
        f"<b>{EMOJI['stars']} Пополнение\n\n"
        f"Введите сумму пополнения:\n"
        f"<blockquote>{EMOJI['info']} Мин: 1 {EMOJI['stars1']} "
        f"Макс: 100000 {EMOJI['stars1']}</blockquote>\n\n"
        f"{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>",
        parse_mode="HTML",
        reply_markup=create_buy_keyboard()
    )

    await state.set_state(PaymentStates.stars_for_amount)


@dp.callback_query(lambda c: c.data == 'withdraw')
async def invite_friend(
        callback_query: types.CallbackQuery,
        state: FSMContext
):
    user = callback_query.from_user

    if not user.username:
        await callback_query.answer(
            "Для возможности вывода необходимо установить username в профиле",
            show_alert=True
        )
        return

    user_id = user.id
    balance = await get_user_balance(user_id)

    await callback_query.message.edit_text(
        f"<b>{EMOJI['stars']} Вывод звезд\n\n{EMOJI['podarok1']}<i> Вывод звёзд осуществляется через fragment.com</i>\n\n"
        f"Введите сумму вывода:\n"
        f"<blockquote>{EMOJI['info']} Мин: 50 {EMOJI['stars1']} "
        f"Макс: 100000 {EMOJI['stars1']}</blockquote>\n\n"
        f"{EMOJI['balance']} Баланс: {int(balance)} {EMOJI['stars']}</b>",
        parse_mode="HTML",
        reply_markup=create_withdraw_keyboard()
    )

    await state.set_state(PaymentStates.waiting_for_amount)


@dp.message(PaymentStates.waiting_for_amount)
async def process_withdraw_amount(
        message: types.Message,
        state: FSMContext
):
    try:
        amount_stars = int(message.text)
    except ValueError:
        await message.answer("Введите целое число.")
        return
    user_id = message.from_user.id
    if amount_stars < 50:
        await bot.send_message(user_id, f"<b>Минимальный вывод 50 {EMOJI['stars']}</b>", parse_mode="HTML")
        return
    balance = await get_user_balance(user_id)
    after_balance = round(balance - amount_stars, 2)

    if after_balance < 0:
        await bot.send_message(user_id, f"<b>{EMOJI['net']} Недостаточно звёзд на балансе</b>", parse_mode="HTML")
        return

    await state.update_data(
        withdraw_stars=amount_stars,
        amount_message_id=message.message_id
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Подтвердить",
                    callback_data="confirm_withdraw", icon_custom_emoji_id="5260416304224936047"
                ),
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data="cancel_withdraw", icon_custom_emoji_id="5260342697075416641"
                )
            ],
        ]
    )

    await message.answer(
        f"""{EMOJI['da']} <b>Подтверждение вывода\n\n{EMOJI['withdraw']}Сумма: {amount_stars} {EMOJI['stars']}\n\n{EMOJI['balance']} Ваш баланс: {balance} {EMOJI['stars']}\n{EMOJI['refresh']} После вывода: {after_balance} {EMOJI['stars']}\n\n{EMOJI['info']} {amount_stars} {EMOJI['stars']} будут отправлены по вашему username через fragment.com\n\n{EMOJI['voskl']} Вы действительно подтверждаете вывод?</b>""",
        parse_mode="HTML",
        reply_markup=keyboard
        )

    await state.set_state(
        PaymentStates.waiting_withdraw_confirm
    )


@dp.callback_query(F.data == "cancel_withdraw")
async def cancel_withdraw(
        callback: types.CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()

    amount_message_id = data.get("amount_message_id")

    # Удаляем сообщение подтверждения
    await callback.message.delete()

    # Удаляем сообщение пользователя с суммой
    if amount_message_id:
        try:
            await bot.delete_message(
                chat_id=callback.from_user.id,
                message_id=amount_message_id
            )
        except:
            pass

    # Возвращаем пользователя к вводу суммы
    await state.set_state(PaymentStates.waiting_for_amount)


@dp.callback_query(F.data == "confirm_withdraw")
async def confirm_withdraw(
        callback: types.CallbackQuery,
        state: FSMContext
):
    data = await state.get_data()

    amount_stars = data["withdraw_stars"]
    user_id = callback.from_user.id

    await callback.message.delete()

    await minus_user_balance(
        user_id,
        amount_stars
    )

    await bot.send_message(
        user_id,
        f"<b>{EMOJI['withdraw']} Заявка на вывод {amount_stars} {EMOJI['stars']} поставлена в очередь\n\n{EMOJI['info']} Не отписывайтесь от спонсоров в течение 7 дней! Если все это время подписки будут сохранены, звёзды автоматически поступят на ваш аккаунт</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Главное меню",
                        callback_data="backmain",
                        icon_custom_emoji_id="5257963315258204021"
                    )
                ]
            ]
        )
    )

    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute("""
            SELECT 
                COUNT(*),
                COALESCE(SUM(p.amount),0)
            FROM used_promo_codes u
            JOIN promo_codes p ON u.code = p.code
            WHERE p.type='stars'
        """)
        total_uses, stars_amount = await cur.fetchone()


        cur = await db.execute("""
            SELECT 
                COALESCE(SUM(p.amount),0)
            FROM used_promo_codes u
            JOIN promo_codes p ON u.code = p.code
            WHERE p.type='mining'
        """)
        row = await cur.fetchone()
        global_mining_seconds = row[0] if row and row[0] else 0

        cur = await db.execute("""
            SELECT
                username,
                balance,
                speed,
                miner_activations,
                total_mining_seconds,

                miner_with_sponsors,
                miner_without_sponsors,
                sponsors_unsubscribed,
                x2_with_sponsors,
                x2_without_sponsors,
                sponsors_returned,
                sponsors_total,
                sponsors_active,
                sponsors_completed,
                is_active,
                mine_end_ts,
                last_mine_ts,
                speed_x2_until

            FROM users
            WHERE user_id = ?
        """, (user_id,))

        user_row = await cur.fetchone()


        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
        """, (user_id,))
        refs_total = (await cur.fetchone())[0]


        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
              AND first_mine = 1
        """, (user_id,))
        refs_started = (await cur.fetchone())[0]


        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
              AND miner_activations > 1
        """, (user_id,))
        refs_multi = (await cur.fetchone())[0]


        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
              AND is_active = 1
        """, (user_id,))
        active_refs_now = (await cur.fetchone())[0]


        # +5 минут за каждого реферала, который хотя бы раз запустил майнер
        refs_bonus_seconds = refs_started * 300


        # Реальный заработок рефовода:
        # +0.1 звезд/час пока майнер реферала активен
        # берем только время, когда реферал реально майнил
        cur = await db.execute("""
            SELECT COALESCE(
                SUM(
                    total_mining_seconds * 0.1 / 3600
                ),
                0
            )
            FROM users
            WHERE referrer_id = ?
        """, (user_id,))

        refs_earned_stars = (await cur.fetchone())[0] or 0

    (
        username,
        current_balance,
        base_speed,
        miner_activations,
        total_mining_seconds,

        miner_with_sponsors,
        miner_without_sponsors,
        sponsors_unsubscribed,
        x2_with_sponsors,
        x2_without_sponsors,
        sponsors_returned,
        sponsors_total,
        sponsors_active,
        sponsors_completed,
        is_active,
        mine_end_ts,
        last_mine_ts,
        speed_x2_until,

    ) = user_row

    current_speed = base_speed + active_refs_now * 0.1
    if now < speed_x2_until:
        current_speed *= 2
    user_earned = (total_mining_seconds / 3600) * current_speed
    remaining_seconds = max(0, mine_end_ts - now)
    subscription_stats = format_subscription_stats_block(
        sponsors_total,
        sponsors_active,
        sponsors_completed,
        sponsors_unsubscribed,
        sponsors_returned,
    )
    admin_text = f"""
<b>{EMOJI['withdraw']} Новая заявка на вывод</b>

<b>ID:</b> <code>{user_id}</code>
<b>Username:</b> @{username or "отсутствует"}

<b>━━━━━━━━━━━━━━━</b>

<b>{EMOJI['balance']} Баланс — {current_balance:.4f} {EMOJI['stars']}</b>
<b>Запрошено к выводу:</b> {amount_stars:.4f} {EMOJI['stars']}

<b>{EMOJI['referals']} Рефералы</b>
<b>├ Всего приглашено: {refs_total}</b>
<b>├ Запустили майнер: {refs_started}</b>
<b>├ Запускали больше 1 раза: {refs_multi}</b>
<b>├ Активных сейчас: {active_refs_now}</b>
<b>├ Получено времени: {format_duration(int(refs_bonus_seconds))}</b>
<b>└ Заработано звёзд: {refs_earned_stars:.2f} {EMOJI['stars']}</b>

<b>{EMOJI['miner']} Майнер запускался — {miner_activations} раз</b>
<b> ├ Через спонсоров: {miner_with_sponsors}</b>
<b> └ Без спонсоров: {miner_without_sponsors}</b>

<b>{EMOJI['speed']} Х2 активаций — {x2_with_sponsors + x2_without_sponsors} раз</b>
<b> ├ Через спонсоров: {x2_with_sponsors}</b>
<b> └ Без спонсоров: {x2_without_sponsors}</b>

{subscription_stats}

<b>{EMOJI['time']} Майнинг</b>
<b>├ Статус: {'Активен' if is_active else 'Неактивен'}</b>
<b>├ Осталось: <code>{format_duration(int(remaining_seconds))}</code></b>
<b>├ Последняя активность: <code>{format_duration(now - last_mine_ts)} назад</code></b>
<b>├ Всего работал: <code>{format_duration(int(total_mining_seconds))}</code></b>
<b>└ Заработано: {user_earned:.2f} {EMOJI['stars']}</b>

<b>{EMOJI['podarok1']} Промокоды</b>
<b>├ Всего активаций: {total_uses}</b>
<b>├ Получено времени: {format_duration(int(global_mining_seconds))} {EMOJI['time']}</b>
<b>└ Получено звезд: {stars_amount:.0f} {EMOJI['stars']}</b>
"""


    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Подтвердить",
                    callback_data=f"admin_accept_{user_id}_{amount_stars}",
                    icon_custom_emoji_id="5260416304224936047"
                ),
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data=f"admin_decline_{user_id}_{amount_stars}",
                    icon_custom_emoji_id="5260342697075416641"
                )
            ]
        ]
    )


    await bot.send_message(
        ADMIN_ID,
        admin_text,
        parse_mode="HTML",
        reply_markup=admin_keyboard
    )

    await state.clear()

async def add_user_withdrawal(user_id, amount):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users
            SET withdrawal = withdrawal + ?
            WHERE user_id = ?
            """,
            (amount, user_id)
        )
        await db.commit()


@dp.callback_query(
    lambda c: c.data.startswith("admin_accept_")
)
async def admin_accept(
        callback: types.CallbackQuery
):
    _, _, user_id, amount = callback.data.split("_")

    user_id = int(user_id)
    amount = int(amount)

    await add_user_withdrawal(
        user_id,
        amount
    )

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users
            SET total_gifts_cost = total_gifts_cost + ?
            WHERE user_id = ?
            """,
            (amount, user_id)
        )
        await db.commit()

    text = callback.message.html_text

    await callback.message.edit_text(
        text + f"\n\n{EMOJI['da']} <b>Успешный вывод</b>",
        parse_mode="HTML"
    )

    user = await bot.get_chat(user_id)

    username = (
        f"@{user.username}"
        if user.username
        else f"<code>{user.id}</code>"
    )

    await bot.send_message(
        user_id,
        f"{EMOJI['da']} <b>Вывод {amount} {EMOJI['stars']} успешно зачислен на ваш аккаунт Telegram</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Назад",
                        callback_data="backmain",
                        icon_custom_emoji_id="5257963315258204021"
                    )
                ]
            ]
        )
    )

    channel_text = (
        f"{EMOJI['gift']} <b>Успешный вывод средств!\n\n"
        f"{EMOJI['user']} Пользователь: {username}\n"
        f"{EMOJI['balance']} Сумма: {amount} {EMOJI['stars']}\n\n"
        f"{EMOJI['money']} {amount} {EMOJI['stars']} отправлены на аккаунт пользователя "
        f"через fragment.com\n"
        f"<blockquote>{EMOJI['cat']} Хорошо поиграли!</blockquote></b>"
    )

    msg = await bot.send_photo(
        chat_id=ADMIN_ID,
        photo=PHOTO_WITHDRAW,
        caption=channel_text,
        parse_mode="HTML"
    )

    await bot.forward_message(
        chat_id=CHANNEL_ID,
        from_chat_id=ADMIN_ID,
        message_id=msg.message_id
    )

@dp.callback_query(
    lambda c: c.data.startswith("admin_decline_")
)
async def admin_decline(
        callback: types.CallbackQuery
):
    text = callback.message.html_text

    await callback.message.edit_text(
        text + f"\n\n{EMOJI['net']} <b>Вывод отменён</b>",
        parse_mode="HTML"
    )


@dp.message(PaymentStates.stars_for_amount)
async def process_payment_amount(
        message: Message,
        state: FSMContext
):
    MIN_AMOUNT = 1
    MAX_AMOUNT = 100_000

    text = message.text.strip()

    try:
        amount = int(text)

    except ValueError:
        await message.reply(
            f"{EMOJI['info']} <b><i>Введите целое число {EMOJI['stars']} (например: 10)</i></b>",
            parse_mode="HTML",
            reply_markup=create_back_keyboard()
        )
        return

        # ❌ диапазон
    if amount < MIN_AMOUNT:
        await message.reply(
            f"{EMOJI['info']} <b><i>Минимальная сумма — {MIN_AMOUNT} {EMOJI['stars']}</i></b>",
            parse_mode="HTML",
            reply_markup=create_back_keyboard()
        )
        return

    if amount > MAX_AMOUNT:
        await message.reply(
            f"{EMOJI['info']} <b><i>Максимальная сумма — {MAX_AMOUNT} {EMOJI['stars']}</i></b>",
            parse_mode="HTML",
            reply_markup=create_back_keyboard()
        )
        return

    prices = [
        LabeledPrice(
            label=f"{amount} ⭐",
            amount=amount
        )
    ]

    invoice_msg = await message.bot.send_invoice(
        chat_id=message.from_user.id,
        title="Пополнение баланса",
        description=f"Вы получите {amount} на баланс",
        payload=f"stars_{amount}",
        currency="XTR",
        prices=prices,
        start_parameter="stars"
    )

    await state.update_data(
        amount=amount,
        invoice_message_id=invoice_msg.message_id
    )

    await state.clear()


@dp.callback_query(F.data == "back_to_main")
async def backk(query: types.CallbackQuery, state: FSMContext):
    user_id = query.from_user.id

    await state.clear()

    # Получаем основные данные пользователя (баланс, статус)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT balance, speed, is_active, mine_end_ts FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cur.fetchone()

    if not row:
        await query.answer("Ошибка данных.", show_alert=True)
        return

    balance, base_speed_raw, is_active, end_timestamp = row

    # === ИСПРАВЛЕНИЕ ЗДЕСЬ ===
    # Явно приводим базовую скорость к float, чтобы избежать проблем с типами int/str из SQLite
    try:
        base_speed = float(base_speed_raw)
    except (ValueError, TypeError):
        base_speed = 0.0

    now = int(time.time())

    # Считаем количество активных рефералов ОТДЕЛЬНЫМ запросом
    async with aiosqlite.connect(DB_PATH) as db:
        cur_refs = await db.execute(
            "SELECT COUNT(*) FROM users WHERE referrer_id = ? AND is_active = 1 AND user_id != ?",
            (user_id, user_id)
        )
        active_referals_count = (await cur_refs.fetchone())[0]

    # Итоговая скорость отображения
    display_speed = base_speed + (active_referals_count * 0.1)

    keyboard = None
    message_text = ""

    if is_active == 1:
        remaining_seconds = max(0, end_timestamp - now)

        if remaining_seconds <= 0:
            message_text = (
                f"<b>{EMOJI['krest']} СРОК МАЙНИНГА ИСТЕК\n\n"
                f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
                # Форматируем до 2 знаков на всякий случай, хотя .1f тоже подойдет
                f"├ {EMOJI['speed']} Скорость — {display_speed:.2f} {EMOJI['stars']}/час\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_referals_count}\n\n"
                f"<blockquote><i>Срок действия майнера истек. Нажмите «Запустить майнер» снова.</i></blockquote></b>"
            )
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Запустить майнер", callback_data="start_miner", style='success',
                                      icon_custom_emoji_id="5325872507759124625")]
            ])
        else:
            duration_str = format_duration(remaining_seconds)
            message_text = (
                f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\n\n"
                f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
                f"├ {EMOJI['speed']} Скорость — {display_speed:.2f} {EMOJI['stars']}/час\n"
                f"├ {EMOJI['time']} Осталось — <code>{duration_str}</code>\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_referals_count}\n\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\n<blockquote>"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n"
                f"{EMOJI['podarok1']} Бонусы за реферала:\n<blockquote>+ 5 минут к работе майнинга\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\n\n"
                f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
            )
            keyboard = create_start_keyboard(is_active=True)
    else:
        message_text = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\n\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\n"
            # Здесь тоже фиксируем вывод
            f"├ {EMOJI['speed']} Скорость — {display_speed:.2f} {EMOJI['stars']}/час\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_referals_count}\n\n<blockquote><i>Нажмите {EMOJI['napravo']} «Запустить майнер» чтобы начать майнить</i></blockquote></b>"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Запустить майнер", callback_data="start_miner", style='success',
                                  icon_custom_emoji_id="5325872507759124625")]
        ])

    # Редактируем сообщение под кнопкой или отправляем новое
    try:
        await query.message.edit_text(
            message_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )
    except Exception:
        await query.message.answer(
            message_text,
            parse_mode="HTML",
            reply_markup=keyboard
        )


    await query.answer()  # Убираем часики на кнопке

# Обработчик нажатия на кнопку "Назад"
@dp.callback_query(lambda c: c.data == 'back')
async def back_to_start(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    username = callback_query.from_user.first_name
    await state.clear()

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT * FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                # Если пользователя нет, добавляем новую запись
                await db.execute('INSERT INTO users (user_id, username) VALUES (?, ?)', (user_id, username))
                await db.commit()

    # Получаем баланс пользователя
    balance = await get_user_balance(user_id)

    caption = f"<b>{EMOJI['pepe']} Подарки за сердца \n\n{EMOJI['serdce']} Собери 5 одинаковых сердец и получи крутой подарок!\n<a href='t.me/{BOT_USERNAME}?start=details'><blockquote>подробнее</blockquote></a>\n\n{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n{EMOJI['lineleft']}{''.join([TWIST_HEARTS[color] for color in rolled_colors])}{EMOJI['lineright']}\n{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n{EMOJI['strelka']} <a href='{Channel_Live}'>Live Выигрыши</a> {EMOJI['tochka']}\n\n{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
    # Редактируем текущее сообщение
    await callback_query.message.edit_text(
        caption,
        parse_mode="HTML",
        reply_markup=create_start_keyboard()
    )
    await state.clear()


async def update_user_balance(user_id, amount):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def minus_user_balance(user_id, amount):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


# Обработчик нажатия на кнопку "Назад"
@dp.callback_query(lambda c: c.data == 'backmain')
async def back_to_start(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    username = callback_query.from_user.username

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('SELECT * FROM users WHERE user_id = ?', (user_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                # Если пользователя нет, добавляем новую запись
                await db.execute('INSERT INTO users (user_id, username) VALUES (?, ?)', (user_id, username))
                await db.commit()

    # Получаем баланс пользователя
    balance = await get_user_balance(user_id)

    caption = f"<b>{EMOJI['pepe']} Подарки за сердца \n\n{EMOJI['serdce']} Собери 5 одинаковых сердец и получи крутой подарок!\n<a href='t.me/{BOT_USERNAME}?start=details'><blockquote>подробнее</blockquote></a>\n\n{EMOJI['l1up']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['centrup']}{EMOJI['lineup']}{EMOJI['lineup']}{EMOJI['l2down']}\n{EMOJI['lineleft']}{''.join([TWIST_HEARTS[color] for color in rolled_colors])}{EMOJI['lineright']}\n{EMOJI['r1up']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['centrdown']}{EMOJI['linedown']}{EMOJI['linedown']}{EMOJI['r2down']}\n\n{EMOJI['balance']} Баланс: {balance} {EMOJI['stars']}</b>"
    await bot.send_message(user_id, caption, parse_mode="HTML", reply_markup=create_start_keyboard())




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

            data = json.loads(payload)

            chat_id = data["chat_id"]
            steps = data.get("steps")

            # =========================
            # EXECUTE STEPS
            # =========================
            if steps:

                for step in steps:
                    t = step["type"]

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
                            emoji=step.get("emoji", "🎲")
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

                    await asyncio.sleep(step.get("delay", 1))

            # =========================
            # DONE
            # =========================
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("""
                    UPDATE channel_queue
                    SET status = 2
                    WHERE id = ?
                """, (queue_id,))
                await db.commit()

        except Exception as e:
            print("Queue worker error:", e)

            if queue_id is not None:
                async with aiosqlite.connect(DB_PATH) as db:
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

        await asyncio.sleep(1)

import asyncio

async def on_startup():
    asyncio.create_task(mining_loop())
    print("Mining loop started")

async def on_shutdown():
    print("Bot stopped")




from aiogram.filters import Command


@dp.message(Command("check"))
async def check_sponsors_data(message: Message):

    args = message.text.split(maxsplit=1)

    if len(args) < 2:

        await message.answer(
            "Использование:\n<code>/check USER_ID</code>",
            parse_mode="HTML"
        )

        return


    try:

        user_id = int(args[1])

    except:

        await message.answer(
            "Некорректный ID."
        )

        return



    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute(
            """
            SELECT

                username,
                balance,
                speed,

                miner_with_sponsors,
                miner_without_sponsors,

                x2_with_sponsors,
                x2_without_sponsors,

                sponsors_total,
                sponsors_active,
                sponsors_unsubscribed,
                sponsors_completed,
                sponsors_returned,

                is_active,
                mine_end_ts,
                last_mine_ts,

                total_mining_seconds,
                miner_activations,

                unsubscribed_links

            FROM users
            WHERE user_id = ?

            """,
            (user_id,)
        )
        row = await cur.fetchone()
    if not row:
        await message.answer("Пользователь не найден.")
        return
    (
        username,
        balance,
        base_speed,
        miner_with_sponsors,
        miner_without_sponsors,
        x2_with_sponsors,
        x2_without_sponsors,
        sponsors_total,
        sponsors_active,
        sponsors_unsubscribed,
        sponsors_completed,
        sponsors_returned,
        is_active,
        mine_end_ts,
        last_mine_ts,
        total_mining_seconds,
        miner_activations,
        unsubscribed_links_json,
    ) = row





    async with aiosqlite.connect(DB_PATH) as db:


        cur = await db.execute(
            """
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
            """,
            (user_id,)
        )

        refs_total = (
            await cur.fetchone()
        )[0]



        cur = await db.execute(
            """
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
            AND first_mine = 1
            """,
            (user_id,)
        )

        refs_started = (
            await cur.fetchone()
        )[0]



        cur = await db.execute(
            """
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
            AND miner_activations > 1
            """,
            (user_id,)
        )

        refs_multi = (
            await cur.fetchone()
        )[0]



        cur = await db.execute(
            """
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id = ?
            AND is_active = 1
            """,
            (user_id,)
        )

        refs_active = (
            await cur.fetchone()
        )[0]



        cur = await db.execute(
            """
            SELECT COALESCE(
                SUM(
                    total_mining_seconds / 3600.0 * 0.1
                ),
                0
            )
            FROM users
            WHERE referrer_id = ?
            """,
            (user_id,)
        )

        refs_earned = (
            await cur.fetchone()
        )[0] or 0




    async with aiosqlite.connect(DB_PATH) as db:


        cur = await db.execute(
            """
            SELECT COUNT(*)
            FROM used_promo_codes
            """
        )

        promo_total = (
            await cur.fetchone()
        )[0]



        cur = await db.execute(
            """
            SELECT COALESCE(
                SUM(p.amount),
                0
            )
            FROM used_promo_codes u
            JOIN promo_codes p
            ON u.code = p.code
            WHERE p.type='stars'
            """
        )

        promo_stars = (
            await cur.fetchone()
        )[0]



        cur = await db.execute(
            """
            SELECT COALESCE(
                SUM(p.amount),
                0
            )
            FROM used_promo_codes u
            JOIN promo_codes p
            ON u.code = p.code
            WHERE p.type='mining'
            """
        )

        promo_time = (
            await cur.fetchone()
        )[0]




    now = int(time.time())


    remaining = max(
        0,
        mine_end_ts - now
    )


    ref_bonus_seconds = refs_started * 300



    current_speed = (
        base_speed
        + refs_active * 0.1
    )



    earned = (
        total_mining_seconds / 3600
    ) * current_speed



    from textwrap import dedent



    text = dedent(
        f"""
<b>{EMOJI['user']} Информация о пользователе</b>

<b>ID:</b> <code>{user_id}</code>
<b>Username:</b> @{username or "отсутствует"}

<b>━━━━━━━━━━━━━━━</b>

<b>{EMOJI['balance']} Баланс — {balance:.4f} {EMOJI['stars']}</b>

<b>{EMOJI['referals']} Рефералы</b>
<b>├ Всего приглашено: {refs_total}</b>
<b>├ Запустили майнер: {refs_started}</b>
<b>├ Запускали больше 1 раза: {refs_multi}</b>
<b>├ Активных сейчас: {refs_active}</b>
<b>├ Получено времени: {format_duration(ref_bonus_seconds)}</b>
<b>└ Заработано звёзд: {refs_earned:.2f} {EMOJI['stars']}</b>

<b>{EMOJI['miner']} Майнер запускался — {miner_activations} раз</b>
<b>├ Через спонсоров: {miner_with_sponsors}</b>
<b>└ Без спонсоров: {miner_without_sponsors}</b>

<b>{EMOJI['speed']} Х2 активаций — {x2_with_sponsors + x2_without_sponsors} раз</b>
<b>├ Через спонсоров: {x2_with_sponsors}</b>
<b>└ Без спонсоров: {x2_without_sponsors}</b>

{format_subscription_stats_block(
    sponsors_total,
    sponsors_active,
    sponsors_completed,
    sponsors_unsubscribed,
    sponsors_returned,
)}

<b>{EMOJI['time']} Майнинг</b>
<b>├ Статус: {'Активен' if is_active else 'Неактивен'}</b>
<b>├ Осталось: <code>{format_duration(remaining)}</code></b>
<b>├ Последняя активность: <code>{format_duration(now-last_mine_ts)} назад</code></b>
<b>├ Всего работал: <code>{format_duration(int(total_mining_seconds))}</code></b>
<b>└ Заработано: {earned:.2f} {EMOJI['stars']}</b>

<b>{EMOJI['podarok1']} Промокоды</b>
<b>├ Всего активаций: {promo_total}</b>
<b>├ Получено времени: {format_duration(int(promo_time))} {EMOJI['time']}</b>
<b>└ Получено звезд: {promo_stars:.0f} {EMOJI['stars']}</b>
"""
    )



    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=create_close_keyboard()
    )

import traceback

async def sponsor_penalty_loop():
    while True:
        try:
            now = int(time.time())
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    """
                    SELECT
                        user_id,
                        sponsor_links,
                        piarflow_links,
                        active_message_id,
                        unsubscribed_links,
                        sponsor_penalty_notified,
                        sponsors_active
                    FROM users
                    WHERE
                        (is_active = 1 AND mine_end_ts > ?)
                        OR sponsor_penalty_notified = 1
                        OR sponsors_active > 0
                        OR sponsors_unsubscribed > sponsors_returned
                    """,
                    (now,),
                )
                users = await cur.fetchall()
            for (
                user_id,
                sponsor_links_json,
                piarflow_links_json,
                active_message_id,
                unsubscribed_links_json,
                penalty_notified,
                sponsors_active,
            ) in users:
                violation = await detect_sponsor_violations(
                    bot,
                    user_id,
                    sponsor_links_json,
                    piarflow_links_json,
                    unsubscribed_links_json,
                )
                if violation["has_violation"]:
                    async with aiosqlite.connect(DB_PATH) as db:
                        if violation["is_new_violation"]:
                            new_count = len(violation["new_unsubscribed"])
                            active_drop = 0
                            if violation["new_unsubscribed"]:
                                current_links = parse_json_list(sponsor_links_json)
                                pf_new = [
                                    l for l in violation["new_unsubscribed"]
                                    if l != OWN_CHANNELS_PENALTY_KEY
                                ]
                                active_drop = len([
                                    l for l in pf_new if l in current_links
                                ])
                                if OWN_CHANNELS_PENALTY_KEY in violation["new_unsubscribed"]:
                                    active_drop += 1
                            await db.execute(
                                """
                                UPDATE users
                                SET
                                    speed_x2_until = 0,
                                    is_active = 0,
                                    mine_end_ts = ?,
                                    sponsor_checked_until = 0,
                                    sponsors_unsubscribed = sponsors_unsubscribed + ?,
                                    sponsors_active = MAX(0, sponsors_active - ?),
                                    unsubscribed_links = ?
                                WHERE user_id = ?
                                """,
                                (
                                    now,
                                    new_count,
                                    active_drop,
                                    json.dumps(
                                        list(dict.fromkeys(
                                            parse_json_list(unsubscribed_links_json)
                                            + violation["new_unsubscribed"]
                                        )),
                                        ensure_ascii=False,
                                    ),
                                    user_id,
                                ),
                            )
                            for item in violation["new_unsubscribed"]:
                                stat_type = (
                                    "own"
                                    if item == OWN_CHANNELS_PENALTY_KEY
                                    else "piarflow"
                                )
                                await db.execute(
                                    """
                                    INSERT INTO subscription_stats
                                    (user_id, type, action, created_at)
                                    VALUES (?, ?, 'unsubscribed', ?)
                                    """,
                                    (user_id, stat_type, now),
                                )
                        should_notify = not penalty_notified
                        if should_notify:
                            await db.execute(
                                "UPDATE users SET sponsor_penalty_notified = 1 WHERE user_id = ?",
                                (user_id,),
                            )
                        await db.commit()
                    if should_notify:
                        await notify_sponsor_penalty(
                                bot,
                                user_id,
                                active_message_id,
                                violation["remaining_sponsors"],
                                violation["show_my_channels"],
                            )
                else:
                    async with aiosqlite.connect(DB_PATH) as db:
                        await process_24h_completions(db, user_id, now)
                        if penalty_notified:
                            await db.execute(
                                """
                                UPDATE users
                                SET
                                    sponsor_penalty_notified = 0,
                                    unsubscribed_links = '[]'
                                WHERE user_id = ?
                                """,
                                (user_id,),
                            )
                        await db.commit()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(SPONSOR_PENALTY_CHECK_INTERVAL)

def penalty_sponsors_keyboard(sponsors, show_my_channels=False):
    keyboard = []

    # Мои каналы (по 2 в ряд)
    if show_my_channels:
        row = []

        for channel in CHANNELS:
            row.append(
                InlineKeyboardButton(
                    text=channel["name"],
                    url=channel["url"], icon_custom_emoji_id="5274008024585871702"
                )
            )

            if len(row) == 2:
                keyboard.append(row)
                row = []

        if row:
            keyboard.append(row)

    # Спонсоры PiarFlow (по 2 в ряд)
    row = []

    for sponsor in sponsors:
        row.append(
            InlineKeyboardButton(
                text="Кликни",
                url=sponsor["link"], icon_custom_emoji_id="5274008024585871702"
            )
        )

        if len(row) == 2:
            keyboard.append(row)
            row = []

    if row:
        keyboard.append(row)

    # Проверить
    keyboard.append([
        InlineKeyboardButton(
            text="Проверить",
            callback_data="piarflow:check", icon_custom_emoji_id="5841383031272641845", style="success"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)

@dp.message(Command("profile_stats"))
async def profile_stats(message: types.Message):

    if message.from_user.id != ADMIN_ID:
        return


    now = int(time.time())


    async with aiosqlite.connect(DB_PATH) as db:


        # всего получили бонус хотя бы раз
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE last_profile_bonus > 0
        """)
        total_received = (await cur.fetchone())[0]


        # сейчас активна приписка
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 1
        """)
        active_bonus = (await cur.fetchone())[0]


        # сняли бонус хотя бы раз
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 0
            AND last_profile_bonus > 0
        """)
        removed_bonus = (await cur.fetchone())[0]


        # вернули приписку после снятия
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_returned = 1
        """)
        returned_bonus = (await cur.fetchone())[0]


        # приписка меньше 24 часов
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 1
            AND profile_bonus_available_ts - ? > 0
        """, (now,))
        less_24h = (await cur.fetchone())[0]


        # приписка больше 24 часов
        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 1
            AND profile_bonus_available_ts - ? <= 0
        """, (now,))
        more_24h = (await cur.fetchone())[0]



    await message.answer(
        f"""
<b>{EMOJI['stats']} СТАТИСТИКА ПРИПИСКИ
│
├ Сейчас активен:
│ {active_bonus}
│
├ Всего получили бонус:
│ {total_received}
│
├ Сняли бонус:
│ {removed_bonus}
│
├ Вернули приписку:
│ {returned_bonus}
│
├ Приписка меньше 24 часов:
│ {less_24h}
│
└ Приписка больше 24 часов:
  {more_24h}

</b>
""",
        parse_mode="HTML"
    )

@dp.message(Command("promo_stats"))
async def promo_stats(message: Message):

    if message.from_user.id != ADMIN_ID:
        return


    async with aiosqlite.connect(DB_PATH) as db:

        # все промокоды
        cur = await db.execute("""
            SELECT
                COUNT(*)
            FROM promo_codes
        """)

        total_promos = (await cur.fetchone())[0]


        # активные промокоды
        cur = await db.execute("""
            SELECT
                code,
                type,
                amount,
                activations
            FROM promo_codes
            WHERE activations > 0
            ORDER BY activations DESC
        """)

        active_promos = await cur.fetchall()



        # всего активаций
        cur = await db.execute("""
            SELECT
                COUNT(*)
            FROM used_promo_codes
        """)

        total_uses = (await cur.fetchone())[0]



        # сколько получили звезд
        cur = await db.execute("""
            SELECT
                COUNT(*),
                COALESCE(SUM(p.amount), 0)
            FROM used_promo_codes u
            JOIN promo_codes p
            ON u.code = p.code
            WHERE p.type = 'stars'
        """)

        stars_users, stars_amount = await cur.fetchone()



        # сколько получили времени
        cur = await db.execute("""
            SELECT
                COUNT(*),
                COALESCE(SUM(p.amount), 0)
            FROM used_promo_codes u
            JOIN promo_codes p
            ON u.code = p.code
            WHERE p.type = 'mining'
        """)

        mining_users, mining_seconds = await cur.fetchone()



    text = (
        f"<b>{EMOJI['stats']} СТАТИСТИКА ПРОМОКОДОВ\n\n"

        f"{EMOJI['podarok1']}  ПРОМОКОДЫ\n"
        f"├ Всего создано: {total_promos}\n"
        f"└ Всего активаций: {total_uses}\n\n"


        f"{EMOJI['stars']} ЗВЁЗДЫ\n"
        f"├ Получили: {stars_users} чел.\n"
        f"└ Выдано: {stars_amount} {EMOJI['stars']}\n\n"


        f"{EMOJI['miner']} ВРЕМЯ МАЙНИНГА\n"
        f"├ Получили: {mining_users} чел.\n"
        f"└ Выдано: {format_duration(mining_seconds)} {EMOJI['miner']}\n\n"


        f"{EMOJI['eye']} АКТИВНЫЕ ПРОМОКОДЫ\n"
    )


    if active_promos:

        for code, type, amount, activations in active_promos:

            if type == "stars":
                reward = f"{amount} {EMOJI['stars']}"

            else:
                reward = f"{format_duration(mining_seconds)} {EMOJI['miner']}"


            text += (
                f"\n<code>{code}</code>\n"
                f"├ Тип: {type}\n"
                f"├ Награда: {reward}\n"
                f"└ Осталось: {activations}\n"
            )

    else:

        text += "\nНет активных промокодов"


    text += "</b>"


    await message.answer(
        text,
        parse_mode="HTML"
    )


async def collect_old_stats():

    now = int(time.time())

    start = now - 172800
    end = now - 86400


    async with aiosqlite.connect(DB_PATH) as db:

        async def get_value(query, params=()):
            cur = await db.execute(query, params)
            result = await cur.fetchone()
            return result[0] if result and result[0] is not None else 0
    now = int(time.time())

    start = now - 172800
    end = now - 86400

    async with aiosqlite.connect(DB_PATH) as db:

        # ==========================
        # ПОЛЬЗОВАТЕЛИ
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
        """, (start, end))
        new_users = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
            AND referrer_id IS NOT NULL
        """, (start, end))
        ref_users = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
            AND referrer_id IS NULL
        """, (start, end))
        no_ref_users = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
        """)
        total_users = (await cur.fetchone())[0]

        # ==========================
        # МАЙНИНГ
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE last_mine_ts >= ?
            AND last_mine_ts < ?
        """, (start, end))
        miner_starts = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE first_mine >= ?
            AND first_mine < ?
        """, (start, end))
        new_miners = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE first_mine > 0
        """)
        total_miners = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE is_active = 1
        """)
        active_miners = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COALESCE(SUM(mined), 0)
            FROM mining_stats
            WHERE day >= ?
            AND day < ?
        """, (start, end))
        mined = (await cur.fetchone())[0] or 0

        # ==========================
        # X2
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE x2_last_activation >= ?
            AND x2_last_activation < ?
        """, (start, end))
        x2 = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT SUM(x2_activations)
            FROM users
        """)
        x2_total = (await cur.fetchone())[0] or 0

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE x2_activations > 0
        """)
        x2_users = (await cur.fetchone())[0]

        # ==========================
        # РЕФЕРАЛЫ
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
            AND referrer_id IS NOT NULL
        """, (start, end))
        new_refs = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM referral_bonuses
            WHERE created_at >= ?
            AND created_at < ?
        """, (start, end))
        ref_bonus = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM referral_bonuses
        """)
        total_ref_bonus = (await cur.fetchone())[0]

        # ==========================
        # ПРИПИСКА
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE last_profile_bonus >= ?
            AND last_profile_bonus < ?
        """, (start, end))
        profile_received = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 0
            AND last_profile_bonus >= ?
            AND last_profile_bonus < ?
        """, (start, end))
        profile_removed = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_returned = 1
            AND last_profile_bonus >= ?
            AND last_profile_bonus < ?
        """, (start, end))
        profile_returned = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 1
        """)
        profile_active = (await cur.fetchone())[0]

        now = int(time.time())

        today = now - (now % 86400)
        start = today - 172800  # позавчера 00:00
        end = today - 86400  # вчера 00:00

        old_mined = await get_value("""
            SELECT COALESCE(mined, 0)
            FROM mining_stats
            WHERE day = ?
        """, (start,))

    return {
        "new_users": new_users,
        "ref_users": ref_users,
        "no_ref_users": no_ref_users,
        "total_users": total_users,

        "miner_starts": miner_starts,
        "new_miners": new_miners,
        "total_miners": total_miners,
        "active_miners": active_miners,
        "mined": old_mined,

        "x2": x2,
        "x2_total": x2_total,
        "x2_users": x2_users,

        "new_refs": new_refs,
        "ref_bonus": ref_bonus,
        "total_ref_bonus": total_ref_bonus,

        "profile_active": profile_active,
        "profile_received": profile_received,
        "profile_removed": profile_removed,
        "profile_returned": profile_returned,
    }

async def collect_daily_stats():
    now = int(time.time())

    start = now - 172800
    end = now - 86400


    async with aiosqlite.connect(DB_PATH) as db:

        async def get_value(query, params=()):
            cur = await db.execute(query, params)
            result = await cur.fetchone()
            return result[0] if result and result[0] is not None else 0
    now = int(time.time())

    start = now - 86400
    end = now

    async with aiosqlite.connect(DB_PATH) as db:

        # ==========================
        # ПОЛЬЗОВАТЕЛИ
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
        """, (start, end))
        new_users = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
            AND referrer_id IS NOT NULL
        """, (start, end))
        ref_users = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
            AND referrer_id IS NULL
        """, (start, end))
        no_ref_users = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
        """)
        total_users = (await cur.fetchone())[0]

        # ==========================
        # МАЙНИНГ
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE last_mine_ts >= ?
            AND last_mine_ts < ?
        """, (start, end))
        miner_starts = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE first_mine >= ?
            AND first_mine < ?
        """, (start, end))
        new_miners = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE first_mine > 0
        """)
        total_miners = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE is_active = 1
        """)
        active_miners = (await cur.fetchone())[0]

        now = int(time.time())

        today = now - (now % 86400)
        start = today - 86400  # вчера 00:00
        end = today  # сегодня 00:00

        mined = await get_value("""
            SELECT COALESCE(mined, 0)
            FROM mining_stats
            WHERE day = ?
        """, (start,))

        # ==========================
        # X2
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE x2_last_activation >= ?
            AND x2_last_activation < ?
        """, (start, end))

        x2 = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT SUM(x2_activations)
            FROM users
        """)

        x2_total = (await cur.fetchone())[0] or 0

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE x2_activations > 0
        """)

        x2_users = (await cur.fetchone())[0]

        # ==========================
        # РЕФЕРАЛЫ
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= ?
            AND registration_date < ?
            AND referrer_id IS NOT NULL
        """, (start, end))
        new_refs = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM referral_bonuses
            WHERE created_at >= ?
            AND created_at < ?
        """, (start, end))
        ref_bonus = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM referral_bonuses
        """)
        total_ref_bonus = (await cur.fetchone())[0]

        # ==========================
        # ПРИПИСКА
        # ==========================

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE last_profile_bonus >= ?
            AND last_profile_bonus < ?
        """, (start, end))
        profile_received = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 0
            AND last_profile_bonus >= ?
            AND last_profile_bonus < ?
        """, (start, end))
        profile_removed = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_returned = 1
            AND last_profile_bonus >= ?
            AND last_profile_bonus < ?
        """, (start, end))
        profile_returned = (await cur.fetchone())[0]

        cur = await db.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 1
        """)
        profile_active = (await cur.fetchone())[0]

        mining_seconds = await get_value("""
            SELECT COALESCE(mining_seconds,0)
            FROM mining_stats
            WHERE day = ?
        """, (start,))



    return {
        "new_users": new_users,
        "ref_users": ref_users,
        "no_ref_users": no_ref_users,
        "total_users": total_users,

        "miner_starts": miner_starts,
        "new_miners": new_miners,
        "total_miners": total_miners,
        "active_miners": active_miners,
        "mining_seconds": mining_seconds,
        "mined": mined,

        "x2": x2,
        "x2_total": x2_total,
        "x2_users": x2_users,

        "new_refs": new_refs,
        "ref_bonus": ref_bonus,
        "total_ref_bonus": total_ref_bonus,

        "profile_active": profile_active,
        "profile_received": profile_received,
        "profile_removed": profile_removed,
        "profile_returned": profile_returned,
    }


def compare(value, old):

    if old == 0:
        return "NEW" if value > 0 else "0"

    diff = value - old
    percent = diff / old * 100

    if isinstance(value, float):
        diff_text = f"{diff:+.2f}"
    else:
        diff_text = f"{diff:+}"

    return f"{diff_text} ({percent:+.1f}%)"

async def save_daily_stats(stats):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO daily_stats (
                created_at,
                users,
                refs,
                miner_users,
                miner_launches,
                mining_seconds,
                mined_stars,
                x2_users,
                x2_activations,
                profile_active,
                profile_removed,
                profile_returned
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            int(time.time()),

            stats["total_users"],
            stats["new_refs"],

            stats["total_miners"],
            stats["miner_starts"],
            stats["mining_seconds"],
            stats["mined"],

            stats["x2_users"],
            stats["x2"],

            stats["profile_active"],
            stats["profile_removed"],
            stats["profile_returned"],
        ))

        await db.commit()


async def daily_stats_report():
    from zoneinfo import ZoneInfo

    moscow = ZoneInfo("Europe/Moscow")

    while True:
        try:
            now = datetime.now(moscow)

            # Устанавливаем целевое время на СЕГОДНЯ в 20:00
            target = now.replace(hour=20, minute=0, second=0, microsecond=0)

            # Если 20:00 уже прошло — ждем завтрашних 20:00
            if now >= target:
                target += timedelta(days=1)

            wait_seconds = (target - now).total_seconds()

            print(f"Спим до {target.strftime('%H:%M')}. Ожидание: {int(wait_seconds)} сек.")

            # ЖДЕМ НУЖНОЕ ВРЕМЯ
            await asyncio.sleep(wait_seconds)

            # === НАЧАЛО РАБОТЫ РОВНО В 20:00 ===

            send_time = datetime.now(moscow)  # Фиксируем точное время для логов и текста

            print("==============================")
            print("REPORT TICK", send_time)
            print("==============================")

            print("COLLECT TODAY START")
            today = await collect_daily_stats()
            print("TODAY OK")

            print("COLLECT OLD START")
            old = await collect_old_stats()
            print("OLD OK")

            today.setdefault("mining_seconds", 0)
            old.setdefault("mining_seconds", 0)
            today.setdefault("x2_new_users", 0)
            old.setdefault("x2_new_users", 0)

            def format_time(seconds):
                seconds = int(seconds or 0)
                days = seconds // 86400
                hours = (seconds % 86400) // 3600
                minutes = (seconds % 3600) // 60
                return f"{days}д {hours}ч {minutes}м"

            text = f"""
<b>{EMOJI['stats']} СТАТИСТИКА ЗА ПОСЛЕДНИЕ 24 ЧАСА (на {send_time.strftime('%d.%m.%Y %H:%M')})

{EMOJI['referals']} ПОЛЬЗОВАТЕЛИ
├ Новые: {today['new_users']} ({compare(today['new_users'], old['new_users'])})
├ По рефке: {today['ref_users']} ({compare(today['ref_users'], old['ref_users'])})
├ Без рефки: {today['no_ref_users']} ({compare(today['no_ref_users'], old['no_ref_users'])})
└ Всего:{today['total_users']}

{EMOJI['miner']} МАЙНЕР
├ Запусков за 24 часа: {today['miner_starts']} ({compare(today['miner_starts'], old['miner_starts'])})
├ Новых майнеров: {today['new_miners']} ({compare(today['new_miners'], old['new_miners'])})
├ Всего майнеров: {today['total_miners']}
├ Активных сейчас: {today['active_miners']}
├ Время работы: {format_time(today['mining_seconds'])}
└ Намайнено:{today['mined']:.2f} {EMOJI['stars']} ({compare(today['mined'], old['mined'])})

{EMOJI['speed']} Х2 СКОРОСТЬ
├ Новых пользователей: {today['x2_new_users']} ({compare(today['x2_new_users'], old['x2_new_users'])})
├ Активаций за 24 часа: {today['x2']} ({compare(today['x2'], old['x2'])})
└ Всего пользователей:{today['x2_users']}

{EMOJI['pluss']} РЕФЕРАЛЫ
├ Новых: {today['new_refs']} ({compare(today['new_refs'], old['new_refs'])})
└ Выдано бонусов:{today['ref_bonus']} ({compare(today['ref_bonus'], old['ref_bonus'])})

{EMOJI['bonus']} ПРИПИСКА
├ Получили: {today['profile_received']} ({compare(today['profile_received'], old['profile_received'])})
├ Сняли: {today['profile_removed']} ({compare(today['profile_removed'], old['profile_removed'])})
├ Вернули: {today['profile_returned']} ({compare(today['profile_returned'], old['profile_returned'])})
└ Активно сейчас: {today['profile_active']}
</b>
"""

            print("SAVE STATS START")
            await save_daily_stats(today)
            print("SAVE STATS OK")

            print("SEND MESSAGE START")
            await bot.send_message(
                ADMIN_ID,
                text,
                parse_mode="HTML"
            )
            print("SEND MESSAGE OK")

        except Exception as e:
            print("==============================")
            print("REPORT ERROR")
            print(type(e))
            print(e)
            print("==============================")

        # После успешной отправки спим ровно 1 секунду,
        # чтобы проверка условия 'если 20:00 прошло' сработала корректно при следующем старте скрипта
        await asyncio.sleep(1)

@dp.message(Command("stats"))
async def stats(message: types.Message):

    if message.from_user.id != ADMIN_ID:
        return

    async with aiosqlite.connect(DB_PATH) as db:

        async def get_value(query, params=()):
            cur = await db.execute(query, params)
            result = await cur.fetchone()
            return result[0] if result and result[0] is not None else 0


        # ==========================
        # ПОЛЬЗОВАТЕЛИ
        # ==========================

        total_users = await get_value("""
            SELECT COUNT(*)
            FROM users
        """)

        day_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= datetime('now','-1 day')
        """)

        month_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE registration_date >= datetime('now','-30 day')
        """)

        with_ref = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE referrer_id IS NOT NULL
        """)

        without_ref = total_users - with_ref

        ref_percent = (
            with_ref / total_users * 100
            if total_users else 0
        )

        total_refs = await get_value("""
            SELECT COALESCE(SUM(referals),0)
            FROM users
        """)


        # ==========================
        # МАЙНЕР
        # ==========================

        active_miners = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE is_active = 1
        """)

        miners_started = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE miner_activations > 0
        """)

        miner_activations = await get_value("""
            SELECT COALESCE(SUM(miner_activations),0)
            FROM users
        """)

        mining_seconds = await get_value("""
            SELECT COALESCE(SUM(total_mining_seconds),0)
            FROM users
        """)

        mined = await get_value("""
            SELECT COALESCE(SUM(balance),0)
            FROM users
        """)

        withdrawn = await get_value("""
            SELECT COALESCE(SUM(withdrawal),0)
            FROM users
        """)

        total_earned = mined + withdrawn



        # ==========================
        # Х2
        # ==========================

        x2_users = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE x2_activations > 0
        """)

        x2_total = await get_value("""
            SELECT COALESCE(SUM(x2_activations),0)
            FROM users
        """)



        # ==========================
        # ПРИПИСКА
        # ==========================

        profile_active = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 1
        """)

        profile_received = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE last_profile_bonus > 0
        """)

        profile_removed = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_active = 0
            AND last_profile_bonus > 0
        """)

        profile_returned = await get_value("""
            SELECT COUNT(*)
            FROM users
            WHERE profile_bonus_returned = 1
        """)



        # ==========================
        # ПРОМОКОДЫ
        # ==========================

        promo_activations = await get_value("""
            SELECT COUNT(*)
            FROM used_promo_codes
        """)

        promo_users = await get_value("""
            SELECT COUNT(DISTINCT user_id)
            FROM used_promo_codes
        """)

        promo_stars = await get_value("""
            SELECT COALESCE(SUM(amount),0)
            FROM promo_codes
            WHERE type = 'stars'
            AND activations > 0
        """)

        promo_mining = await get_value("""
                SELECT COALESCE(SUM(amount),0)
                FROM promo_codes
                WHERE type = 'mining'
                AND activations > 0
            """)

        # ==========================
        # СПОНСОРЫ
        # ==========================

        sponsors_total = await get_value("""
            SELECT COALESCE(SUM(sponsors_total),0)
            FROM users
        """)

        sponsors_completed = await get_value("""
            SELECT COALESCE(SUM(sponsors_completed),0)
            FROM users
        """)

        sponsors_unsubscribed = await get_value("""
            SELECT COALESCE(SUM(sponsors_unsubscribed),0)
            FROM users
        """)

        sponsors_returned = await get_value("""
            SELECT COALESCE(SUM(sponsors_returned),0)
            FROM users
        """)

        sponsors_active = await get_value("""
            SELECT COALESCE(SUM(sponsors_active),0)
            FROM users
        """)

        real_active_sponsors = sponsors_active

    days = mining_seconds // 86400
    hours = (mining_seconds % 86400) // 3600
    minutes = (mining_seconds % 3600) // 60

    promo_days = promo_mining // 86400
    promo_hours = (promo_mining % 86400) // 3600
    promo_minutes = (promo_mining % 3600) // 60


    text = (
        f"<b>{EMOJI['stats']} СТАТИСТИКА ПРОЕКТА\n\n"


        f"{EMOJI['referals']} ПОЛЬЗОВАТЕЛИ\n"
        f"├ Всего: <code>{total_users}</code>\n"
        f"├ За 24 часа: <code>{day_users}</code>\n"
        f"├ За 30 дней: <code>{month_users}</code>\n"
        f"├ По рефке: <code>{with_ref}</code>\n"
        f"├ Без рефки: <code>{without_ref}</code>\n"
        f"├ Конверсия: <code>{ref_percent:.1f}%</code>\n"
        f"└ Всего рефералов: <code>{total_refs}</code>\n\n"


        f"{EMOJI['miner']} МАЙНЕР\n"
        f"├ Активно сейчас: <code>{active_miners}</code>\n"
        f"├ Всего запускали: <code>{miners_started}</code>\n"
        f"├ Всего запусков: <code>{miner_activations}</code>\n"
        f"├ Время работы: <code>{days}д {hours}ч {minutes}м</code>\n"
        f"├ Намайнено: <code>{mined:.4f}</code> {EMOJI['stars']}\n"
        f"├ Выведено: <code>{withdrawn:.4f}</code> {EMOJI['stars']}\n"
        f"└ Общий заработок: <code>{total_earned:.4f}</code> {EMOJI['stars']}\n\n"


        f"{EMOJI['speed']} Х2 СКОРОСТЬ\n"
        f"├ Пользователей: <code>{x2_users}</code>\n"
        f"└ Всего активаций: <code>{x2_total}</code>\n\n"


        f"{EMOJI['bonus']} ПРИПИСКА\n"
        f"├ Получили всего: <code>{profile_received}</code>\n"
        f"├ Активно сейчас: <code>{profile_active}</code>\n"
        f"├ Сняли всего: <code>{profile_removed}</code>\n"
        f"└ Вернули всего: <code>{profile_returned}</code>\n\n"


        f"{EMOJI['podarok1']} ПРОМОКОДЫ\n"
        f"├ Всего активаций: <code>{promo_activations}</code>\n"
        f"├ Людей использовали: <code>{promo_users}</code>\n"
        f"├ Stars: <code>{promo_stars}</code> {EMOJI['stars']}\n"
        f"└ Miner: <code>{promo_days}д {promo_hours}ч {promo_minutes}м</code>\n\n"

        f"{EMOJI['total']} ПОДПИСКИ\n"
        f"├ Всего подписок: <code>{sponsors_total}</code>\n"
        f"├ Реальных подписок: <code>{real_active_sponsors}</code>\n"
        f"├ Выполнено заданий: <code>{sponsors_completed}</code>\n"
        f"├ Отписался со штрафом: <code>{sponsors_unsubscribed}</code>\n"
        f"└ Вернул после штрафа: <code>{sponsors_returned}</code>\n\n"
        f"</b>"
    )


    await message.answer(
        text,
        parse_mode="HTML"
    )

@dp.message(Command("id"))
async def id(message: Message):
    for channel in CHANNELS:
        try:
            chat = await bot.get_chat(int(channel["chat_id"]))
            await message.answer(
                f"OK\n"
                f"{chat.id}\n"
                f"{chat.title}"
            )
        except Exception as e:
            await message.answer(
                f"{channel['chat_id']}\n{e}"
            )

async def set_bot_commands(bot):
    commands = [
        BotCommand(command="start", description="♻️ Перезапустить бота"),
    ]

    await bot.set_my_commands(commands)

async def main():
    await init_db()
    await set_bot_commands(bot)
    asyncio.create_task(daily_stats_report())
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    asyncio.create_task(sponsor_penalty_loop())
    asyncio.create_task(channel_queue_worker(bot))
    asyncio.create_task(profile_bonus_checker())

    print("START")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())