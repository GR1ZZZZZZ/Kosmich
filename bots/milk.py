import queue
import threading
import logging
import sqlite3
from operator import invert
import requests
import random
import os
import json
from datetime import datetime, timedelta
import time
import schedule
import subprocess
import sys
import argparse
from aiogram import Bot, Dispatcher, F
from aiogram.filters.command import Command
from aiogram.fsm.storage.memory import MemoryStorage
import asyncio
from aiogram.types import CallbackQuery
from aiogram import Router
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.state import StatesGroup, State
from aiogram.filters import BaseFilter
from collections import defaultdict
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from typing import Optional
from aiogram import types
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder
import aiosqlite
from pydantic import BaseModel
import re
from itertools import zip_longest
from telebot.apihelper import edit_message_text
import urllib.parse
import html
import aiohttp
import telebot
from aiocryptopay import AioCryptoPay, Networks
from aiogram.types import BotCommand
from telebot import apihelper
router = Router()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


BOT_NICKNAME = 'MilkyWay745bot'
ADMIN_USERNAME = 'fxcklnv'
PEREXOD = 'milkeslinks'
preview_link = 't.me/+G0Zuyvx9g2s4ZWI1'
TG_CHANNEL = 't.me/+HIc4jlzGvIljOWM1'
Site = 'clck.su/OIIBe'
CONTENT_ADMIN_ID = 8622157762
ADMIN_ID = 7837442949

card_sber_number = "<code>2202 2036 7430 5430</code>"
card_vtb_number = "<code>2200 2488 7586 0792</code>"

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiocryptopay import AioCryptoPay, Networks

# Токены
TELEGRAM_BOT_TOKEN = "8880122772:AAE5Q3YStr6ZVP5LyRFjSGPdeUbyMAHp2r8"
CRYPTO_TOKEN = "551942:AA6gK7EuYw0DVkalzBOPnaBjetRLSPgcIlC"

# Настройка прокси
import os
PROXY_URL = os.getenv("PROXY_URL", "")

# Создаем специальную сессию с прокси
if PROXY_URL:
    session = AiohttpSession(proxy=PROXY_URL)
else:
    session = AiohttpSession()

# Создаем бота с привязанной сессией
bot = Bot(token=TELEGRAM_BOT_TOKEN, session=session)
dp = Dispatcher()

# Платежи идут напрямую (без прокси)
crypto = AioCryptoPay(token=CRYPTO_TOKEN, network=Networks.MAIN_NET)

DEFAULT_ASSET = "USDT"
CRYPTO_ASSETS = ["USDT", "TON", "BTC", "ETH", "BNB", "TRX", "USDC"]


CHECK_INTERVAL = 7

storage = MemoryStorage()
dp = Dispatcher(storage=storage)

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
            is_premium INTEGER DEFAULT 0,
            days INTEGER DEFAULT 0,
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
    is_premium: int = 0,
    days: int = 0,
    message_id: int = None
):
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
            is_premium INTEGER DEFAULT 0,
            days INTEGER DEFAULT 0,
            message_id INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        ''')

        await db.execute('''
        INSERT INTO invoices (
            chat_id, asset, amount, invoice_id, status, order_id,
            service, is_premium, days, message_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(invoice_id) DO UPDATE SET
            chat_id=excluded.chat_id,
            asset=excluded.asset,
            amount=excluded.amount,
            status=excluded.status,
            order_id=excluded.order_id,
            service=excluded.service,
            is_premium=excluded.is_premium,
            days=excluded.days,
            message_id=excluded.message_id
        ''',
        (
            chat_id,
            asset,
            amount,
            invoice_id,
            status,
            order_id,
            service,
            is_premium,
            days,
            message_id
        ))

        await db.commit()

async def get_user_balance(user_id: int) -> dict:
    """
    Получает баланс пользователя по его ID.
    Возвращает словарь: {"balance": float}
    """
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
                if row is None:
                    # Если пользователь не найден, возвращаем 0
                    return {"balance": 0.0}
                return {"balance": float(row[0])}
    except Exception as e:
        print(f"Ошибка при получении баланса пользователя {user_id}: {e}")
        return {"balance": 0.0}

def back_keyboard():
    """
    Возвращает InlineKeyboard с одной кнопкой "Назад"
    """
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Закрыть", callback_data='thanks_button')]
    ])
    return kb


PRICE_MAPPING = {
    100: 100,
    250: 249,
    500: 479,
    1000: 949,
    2500: 2249,
    5000: 3899
}

products_and_prices = {
    100: {'name': '100 🍼', 'price': '100'},
    250: {'name': '250 🍼', 'price': '249'},
    500: {'name': '500 🍼', 'price': '479'},
    1000: {'name': '1000 🍼', 'price': '949'},
    2500: {'name': '2500 🍼', 'price': '2249'},
    5000: {'name': '5000 🍼', 'price': '3899'}
}

premium_subscriptions = {
    '7': {'name': 'Premium (7 дней)', 'price': '389'},
    '30': {'name': 'Premium (30 дней)', 'price': '849'},
    '90': {'name': 'Premium (90 дней)', 'price': '1479'}
}

CRYPTOBOT_PRODUCTS_AND_LINKS = {
    100: {'product_name': '100 🍼', 'price_rub': 100},
    250: {'product_name': '250 🍼', 'price_rub': 249},
    500: {'product_name': '500 🍼', 'price_rub': 479},
    1000: {'product_name': '1000 🍼', 'price_rub': 949},
    2500: {'product_name': '2500 🍼', 'price_rub': 2249},
    5000: {'product_name': '5000 🍼', 'price_rub': 3899},
    7: {'product_name': 'Premium (7 дней)', 'price_rub': 389},
    30: {'product_name': 'Premium (30 дней)', 'price_rub': 849},
    90: {'product_name': 'Premium (90 дней)', 'price_rub': 1479},
}

STARS_PRODUCTS_AND_PRICES = {
    100: {'product_name': '100 🍼', 'price_stars': 100},
    250: {'product_name': '250 🍼', 'price_stars': 250},
    500: {'product_name': '500 🍼', 'price_stars': 450},
    1000: {'product_name': '1000 🍼', 'price_stars': 850},
    2500: {'product_name': '2500 🍼', 'price_stars': 1500},
    5000: {'product_name': '5000 🍼', 'price_stars': 2500},
    7: {'product_name': 'Premium (7 дней)', 'price_stars': 350},
    30: {'product_name': 'Premium (30 дней)', 'price_stars': 750},
    90: {'product_name': 'Premium (90 дней)', 'price_stars': 1250},
}


async def create_main_keyboard(language):
    button_texts = {
        'ru': {
            'info': "📝 Информация о проекте",
            'gallery': "🌅 Галерея",
            'market': "🛍 Маркет",
            'profile': "👤 Профиль",
            'task': "📋 Задания",
            'free1': "🔍 Найти бота",
            'action': "🔥 Специальные предложения"
        },
        'en': {
            'info': "📝 Information the project",
            'gallery': "🌅 Gallery",
            'market': "🛍 Market",
            'profile': "👤 Profile",
            'task': "📋 Tasks",
            'free1': "🔍 Search bot",
            'action': "🔥 Special offers"
        }
    }
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=button_texts[language]['action'], callback_data="akcion1_button")
            ],
            [
                InlineKeyboardButton(text=button_texts[language]['gallery'], callback_data="gallery_button")
            ],
            [
                InlineKeyboardButton(text=button_texts[language]['market'], callback_data="market_button"),
                InlineKeyboardButton(text=button_texts[language]['profile'], callback_data="profile_button")
            ],
            [
                InlineKeyboardButton(text=button_texts[language]['task'], callback_data="task_button")
            ],
            [
                InlineKeyboardButton(text=button_texts[language]['free1'], url=f"{Site}")
            ],
            [
                InlineKeyboardButton(text=button_texts[language]['info'], callback_data="info_button")
            ]
        ]
    )
    return keyboard


async def create_photo_keyboard(language):
    button_texts = {
        'ru': {
            'photo': "🖼 Фото",
            'back': "⬅️ Назад"
        },
        'en': {
            'photo': "🖼 Photo",
            'back': "⬅️ Back"
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['photo'], callback_data="photo_button")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="backk_button")]
        ]
    )


async def create_video_keyboard(language):
    button_texts = {
        'ru': {
            'video': "📹 Видео",
            'back': "⬅️ Назад"
        },
        'en': {
            'video': "📹 Video",
            'back': "⬅️ Back"
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['video'], callback_data="video_button")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="backk_button")]
        ]
    )


async def create_gallery_keyboard(language):
    button_texts = {
        'ru': {
            'suggestion': "💾 Предложка",
            'premium': "⚜️ Premium подписка",
            'back': "️️️⬅️ Назад",
            'photo': "🖼 Фото",
            'video': "📹 Видео"
        },
        'en': {
            'suggestion': "💾 Suggestion",
            'premium': "⚜️ Premium subscription",
            'back': "️️️⬅️ Back",
            'photo': "🖼 Photo",
            'video': "📹 Video"
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['premium'], callback_data="premium")],
            [
                InlineKeyboardButton(text=button_texts[language]['photo'], callback_data="photo_button"),
                InlineKeyboardButton(text=button_texts[language]['video'], callback_data="video_button")
            ],
            [
                InlineKeyboardButton(text=button_texts[language]['suggestion'], callback_data="suggestion_button"),
                InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")
            ]
        ]
    )


def parse_payment_callback(data: str):
    parts = data.split(':')
    if len(parts) >= 3:
        # payment:currency:product_id (и возможные лишние части — игнорируем)
        return parts[1], parts[2]
    elif len(parts) == 2:
        # payment:currency
        return parts[1], None
    else:
        return None, None


async def create_back3_keyboard(language):
    button_texts = {
        'ru': {
            'back': "⬅️ Назад",
        },
        'en': {
            'back': "⬅️ Back",
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back3_button")]
        ]
    )


async def create_pursearch_keyboard(language):
    button_texts = {
        'ru': {
            'up': "🔄 Обновить",
            'back': "⬅️ Назад",
        },
        'en': {
            'up': "🔄 Update",
            'back': "⬅️ Back",
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['up'], callback_data="update_button")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back3_button")]
        ]
    )


async def create_purch_keyboard(language):
    button_texts = {
        'ru': {
            'up': "🛒 Мои покупки",
            'back': "⬅️ Назад",
        },
        'en': {
            'up': "🛒 My purchases",
            'back': "⬅️ Back",
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['up'], callback_data="pur_button")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="market_button")]
        ]
    )

async def create_mrkt_keyboard(language):
    texts = {
        'ru': {
            'go': "✅ Я выполнил",
            'back': "⬅️ Назад",
        },
        'en': {
            'go': "✅ I Completed",
            'back': "⬅️ Back",
        }
    }

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=texts[language]['go'],
            url=f"https://t.me/{ADMIN_USERNAME}"
        )],
        [InlineKeyboardButton(
            text=texts[language]['back'],
            callback_data="market_button"
        )]
    ])

    return keyboard

async def create_purchh_keyboard(language):
    button_texts = {
        'ru': {
            'up': "🛒 Мои покупки",
            'back': "⬅️ Назад",
        },
        'en': {
            'up': "🛒 My purchases",
            'back': "⬅️ Back",
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['up'], callback_data="pur_button")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="akcion1_button")]
        ]
    )


async def create_tasks_main_keyboard(language):
    button_texts = {
        'ru': {
            'back': "⬅️ Назад",
            'task1': "Задание #3 | FREE PACK 🎁",
            'task2': "Задание #4 | FREE PACK 🎁",
            'task3': "🔥 Задание #1 | 30 🍼",
            'task4': "Задание #2 | 50 🍼",
        },
        'en': {
            'back': "⬅️ Back",
            'task1': "Task #3 | FREE PACK 🎁",
            'task2': "Task #4 | FREE PACK 🎁",
            'task3': "🔥 Task #1 | 30 🍼",
            'task4': "Task #2 | 50 🍼",
        }
    }

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['task3'], callback_data="task3_button")],
            [InlineKeyboardButton(text=button_texts[language]['task4'], callback_data="task4_button")],
            [InlineKeyboardButton(text=button_texts[language]['task1'], callback_data="task1_button")],
            [InlineKeyboardButton(text=button_texts[language]['task2'], callback_data="task2_button")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")]
        ]
    )


async def create_back_keyboard(language):
    button_texts = {
        'ru': {'back': "⬅️ Назад"},
        'en': {'back': "⬅️ Back"}
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back3_button")]
        ]
    )


async def create_backinfo_keyboard(language):
    button_texts = {
        'ru': {'back': "⬅️ Назад"},
        'en': {'back': "⬅️ Back"}
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_info")]
        ]
    )


async def create_tooclose_keyboard(language):
    button_texts = {
        'ru': {'back': "❌ Отменить"},
        'en': {'back': "❌ Close"}
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="backk_button")]
        ]
    )


async def create_backk_keyboard(language):
    button_texts = {
        'ru': {'backk': "⬅️ Назад"},
        'en': {'backk': "⬅️ Back"}
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['backk'], callback_data="backk_button")]
        ]
    )


async def create_back_keyboard(language):
    button_texts = {
        'ru': {'back': "⬅️ Назад"},
        'en': {'back': "⬅️ Back"}
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")]
        ]
    )


async def create_back5_keyboard(language):
    button_texts = {
        'ru': {'backk': "⬅️ Назад"},
        'en': {'backk': "⬅️ Back"}
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['backk'], callback_data="back5_button")]
        ]
    )


async def create_special_offers_keyboard(language, button_texts):
    # Словарь переводов для разных языков
    button_texts = {
        'ru': {
            'back': "⬅️ Назад",
        },
        'en': {
            'back': "⬅️ Back",
        }
    }

    # Получаем данные из базы данных
    cursor.execute("SELECT id, product_name FROM action")
    special_offers = cursor.fetchall()

    # Формируем список кнопок
    buttons = []
    for offer_id, product_name in special_offers:
        # Каждая кнопка содержит уникальный callback_data, состоящий из ID товара
        buttons.append(
            InlineKeyboardButton(
                text=product_name,
                callback_data=f"offer_edit_{offer_id}"

            )
        )

    # Разделение кнопок на ряды (по 2 кнопки в ряду)
    row_size = 1
    rows = [buttons[i:i + row_size] for i in range(0, len(buttons), row_size)]

    # Добавляем кнопку "Назад"
    back_button_row = [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")]
    rows.append(back_button_row)

    # Возвращаем сформированную клавиатуру
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def create_special_offerss_keyboard(language, button_texts):
    # Словарь переводов для разных языков
    button_texts = {
        'ru': {
            'back': "⬅️ Назад",
        },
        'en': {
            'back': "⬅️ Back",
        }
    }

    # Получаем данные из базы данных
    cursor.execute("SELECT id, product_name FROM action")
    special_offers = cursor.fetchall()

    # Формируем список кнопок
    buttons = []
    for offer_id, product_name in special_offers:
        # Каждая кнопка содержит уникальный callback_data, состоящий из ID товара
        buttons.append(
            InlineKeyboardButton(
                text=product_name,
                callback_data=f"offer_{offer_id}"

            )
        )

    # Разделение кнопок на ряды (по 2 кнопки в ряду)
    row_size = 1
    rows = [buttons[i:i + row_size] for i in range(0, len(buttons), row_size)]

    # Добавляем кнопку "Назад"
    back_button_row = [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")]
    rows.append(back_button_row)

    # Возвращаем сформированную клавиатуру
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def create_not_found_keyboard(language):
    button_texts = {
        'ru': {
            'deposit': "🍼 Пополнить",
            'premium': "⚜️ Premium",
            'referral': "️️️⚡️ Реферальная система",
            'task': "️️️📋 Задания",
            'back': "🏠 Главное меню",
        },
        'en': {
            'deposit': "🍼 Deposit",
            'premium': "⚜️ Premium",
            'referral': "️️️⚡️ Referral system",
            'task': "️📋 Tasks",
            'back': "🏠 Main menu",
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['referral'], callback_data="referal_button")],
            [
                InlineKeyboardButton(text=button_texts[language]['deposit'], callback_data="deposit"),
                InlineKeyboardButton(text=button_texts[language]['premium'], callback_data="premium")
            ],
            [InlineKeyboardButton(text=button_texts[language]['task'], callback_data="task_button")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")]
        ]
    )

async def create_notworking(language):
    button_texts = {
        'ru': {
            'deposit': "🛍 Магазин",
            'back': "🏠 Главное меню",
        },
        'en': {
            'deposit': "🛍 Shop",
            'back': "🏠 Main menu",
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=button_texts[language]['deposit'], callback_data="market_button")
            ],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")]
        ]
    )

async def create_profile_keyboard(language):
    button_texts = {
        'ru': {
            'deposit': "🍼 Пополнить",
            'premium': "⚜️ Premium",
            'pur': "🛒 Мои покупки",
            'bonus': "🎁 Ежедневные бонусы",
            'referral': "⚡️ Реферальная система",
            'promocode': "✅ Активировать код",
            'battlepass': "🌌 Млечный путь",
            'language': "🗣 Язык",
            'back': "⬅️ Назад"
        },
        'en': {
            'deposit': "🍼 Deposit",
            'premium': "⚜️ Premium",
            'pur': "🛒 My purchases",
            'bonus': "🎁 Daily bonuses",
            'referral': "⚡️ Referral System",
            'promocode': "✅ Activate Code",
            'battlepass': "🌌 Milky Way",
            'language': "🗣 Language",
            'back': "⬅️ Back"
        }
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=button_texts[language]['deposit'], callback_data="deposit"),
                InlineKeyboardButton(text=button_texts[language]['premium'], callback_data="premium")
            ],
            [InlineKeyboardButton(text=button_texts[language]['pur'], callback_data="pur_button")],
            [InlineKeyboardButton(text=button_texts[language]['bonus'], callback_data="bonuses")],
            [InlineKeyboardButton(text=button_texts[language]['referral'], callback_data="referal_button")],
            [InlineKeyboardButton(text=button_texts[language]['promocode'], callback_data="promocode_button")],
            [InlineKeyboardButton(text=button_texts[language]['battlepass'], callback_data="battlepass_button")],
            [
                InlineKeyboardButton(text=button_texts[language]['language'], callback_data="language_button"),
                InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")
            ]
        ]
    )

from aiogram import Bot, Dispatcher, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from aiogram.types import FSInputFile

# Награды для каждого уровня
LEVEL_REWARDS = {
    1: {"title": "💸 Баланс: 30 🍼", "type": "balance", "amount": 30, "img": "https://i.ibb.co/C5cLkZq/tree.png"},
    2: {"title": "💸 Баланс: 50 🍼", "type": "balance", "amount": 50, "img": "https://i.ibb.co/C5cLkZq/tree.png"},
    3: {"title": "💼 Кейс: 🥛 Стакан молока (x2)", "type": "case", "amount": 2, "img": "https://i.ibb.co/qjhgXXd/tree.png"},
    4: {"title": "💸 Баланс: 80 🍼", "type": "balance", "amount": 80, "img": "https://i.ibb.co/C5cLkZq/tree.png"},
    5: {"title": "⚜️ Premium: 3 дн", "type": "premium", "amount": 3, "img": "https://i.ibb.co/X73XfY4/tree.png"},
    6: {"title": "💸 Баланс: 120 🍼", "type": "balance", "amount": 120, "img": "https://i.ibb.co/C5cLkZq/tree.png"},
    7: {"title": "💼 Кейс: 🥛 Стакан молока (x3)", "type": "case", "amount": 3, "img": "https://i.ibb.co/qjhgXXd/tree.png"},
    8: {"title": "💸 Баланс: 250 🍼", "type": "balance", "amount": 250, "img": "https://i.ibb.co/C5cLkZq/tree.png"},
    9: {"title": "⚜️ Premium: 7 дн", "type": "premium", "amount": 7,"img": "https://i.ibb.co/X73XfY4/tree.png"},
    10: {"title": "💸 Баланс: 850 🍼", "type": "balance", "amount": 850, "img": "https://i.ibb.co/C5cLkZq/tree.png"},
    11: {"title": "⚜️ Premium: 15 дн", "type": "premium", "amount": 15, "img": "https://i.ibb.co/X73XfY4/tree.png"},
    12: {"title": "💸 Баланс: 1650 🍼", "type": "balance", "amount": 1650, "img": "https://i.ibb.co/C5cLkZq/tree.png"},
}

# Требования EXP для каждого уровня
LEVEL_REQUIREMENTS = {
    1: 5,  # Уровень 1 доступен сразу
    2: 15,  # Нужно 10 EXP для уровня 2
    3: 30,  # Нужно 25 EXP для уровня 3
    4: 50,  # Нужно 45 EXP для уровня 4
    5: 100,  # Нужно 70 EXP для уровня 5
    6: 150,  # Нужно 100 EXP для уровня 6
    7: 250,  # Нужно 135 EXP для уровня 7
    8: 500,  # Нужно 175 EXP для уровня 8
    9: 1000,  # Нужно 220 EXP для уровня 9
    10: 2000,  # Нужно 270 EXP для уровня 10
    11: 3500,  # Нужно 325 EXP для уровня 11
    12: 5000,  # Нужно 385 EXP для уровня 12
}


async def is_reward_claimed(user_id: int, level: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT 1 FROM claimed_rewards WHERE user_id = ? AND level = ?",
            (user_id, level)
        )
        return await cursor.fetchone() is not None

def calculate_xp(total_deposits: int) -> int:
    return total_deposits // 15

MAX_LEVEL = 12
IMG_URL = "https://i.ibb.co/vdhHT4s/tree.png"

def calculate_level(xp: int) -> int:
    level = 0
    for lvl in range(1, MAX_LEVEL + 1):
        if xp >= LEVEL_REQUIREMENTS[lvl]:
            level = lvl
        else:
            break
    return level

def get_reward(level: int):
    """Получить награду для уровня"""
    reward = LEVEL_REWARDS.get(level, {
        "title": "Пусто",
        "type": "unknown",
        "amount": 0,
        "img": "https://i.ibb.co/vdhHT4s/tree.png"  # Дефолтное изображение
    })
    return reward

async def sync_user_level(user_id: int):
    user = await get_user(user_id)

    xp = user["xp"]  # ✅ берём из БД
    level = calculate_level(xp)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET level = ? WHERE user_id = ?",
            (level, user_id)
        )
        await db.commit()

async def sync_user_xp(user_id: int):
    user = await get_user(user_id)

    xp = user["xp"]

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET xp = ? WHERE user_id = ?",
            (xp, user_id)
        )
        await db.commit()

async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT total_deposits, level, xp FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

        if row is None:
            await db.execute(
                "INSERT INTO users (user_id, total_deposits, level, xp) VALUES (?, ?, ?, ?)",
                (user_id, 0, 0, 0)
            )
            await db.commit()
            return {"user_id": user_id, "total_deposits": 0, "level": 0, "xp": 0}

        total_deposits, level, xp = row

        return {
            "user_id": user_id,
            "total_deposits": total_deposits,
            "level": level,
            "xp": xp
        }


def has_enough_exp_for_level(user: dict, level: int) -> bool:
    return user["xp"] >= LEVEL_REQUIREMENTS.get(level, 999999)

async def claim_reward(user_id: int, level: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO claimed_rewards (user_id, level) VALUES (?, ?)",
            (user_id, level)
        )
        await db.commit()

async def build_keyboard(user, selected_level=None):
    """Создать клавиатуру для боевого пропуска (3 строки по 4 кнопки)"""
    user_id = user.get("user_id", 0)
    kb = []

    # 3 строки по 4 кнопки = 12 кнопок
    rows = 3
    cols = 4

    for row_num in range(rows):
        row = []
        for col_num in range(cols):
            level = row_num * cols + col_num + 1

            if level > MAX_LEVEL:
                break

            # Определяем статус уровня
            if await is_reward_claimed(user_id, level):
                icon = "✅"  # Награда получена
            elif level <= user["level"]:
                icon = "🎁"  # Уровень достигнут, но награда не получена
            elif has_enough_exp_for_level(user, level):
                icon = "🎁"  # Достаточно EXP, можно получить награду
            else:
                icon = "🔒"  # Уровень заблокирован

            # Добавляем "-" с двух сторон, если кнопка выбрана
            if selected_level == level:
                text = f"-{level}{icon}-"
            else:
                text = f"{level}{icon}"

            row.append(InlineKeyboardButton(
                text=text,
                callback_data=f"bp_level_{level}"
            ))

        if row:  # Добавляем только непустые строки
            kb.append(row)

    # Всегда показываем кнопку получения награды
    if selected_level:
        if await is_reward_claimed(user_id, selected_level):
            # Награда уже получена
            claim_button = InlineKeyboardButton(
                text="✅ Награда получена",
                callback_data="bp_already_claimed"
            )
        elif has_enough_exp_for_level(user, selected_level):
            # Награда доступна для получения
            claim_button = InlineKeyboardButton(
                text="🎁 Забрать награду",
                callback_data=f"bp_claim_{selected_level}"
            )
        else:
            # Награда недоступна
            required_exp = LEVEL_REQUIREMENTS.get(selected_level, 0)
            user_exp = user.get("xp", 0)
            needed = required_exp - user_exp

            claim_button = InlineKeyboardButton(
                text=f"🔒 Нужно ещё {needed} EXP",
                callback_data="bp_not_enough_exp"
            )

        kb.append([claim_button])

    # Нижние кнопки
    kb.append([
        InlineKeyboardButton(text="ℹ️ Подробнее", callback_data="bp_info"),
        InlineKeyboardButton(text="⬅️ Назад", callback_data="back3_button")
    ])

    return InlineKeyboardMarkup(inline_keyboard=kb)


def build_text(user, selected_level=None):
    """Создать текст для сообщения"""
    user_id = user.get("user_id", 0)

    if selected_level:
        reward = get_reward(selected_level)
        required_exp = LEVEL_REQUIREMENTS.get(selected_level, 0)
        claimed = is_reward_claimed(user_id, selected_level)

        status_text = ""
        if claimed:
            status_text = "✅ Награда получена"
        elif user["xp"] >= required_exp:
            status_text = "🎁 Награда доступна!"
        else:
            status_text = f"🔒 Нужно {required_exp} EXP"

        return (
            f"<b>🌌 Млечный путь — Уровень {selected_level}</b>\n\n"
            f"🏵 <b>Ваш уровень: {user['level']} [{user['xp']}/{required_exp} EXP]</b>\n\n"
            f"🎁 <b>Награда: {reward['title']}</b>"
        )
    else:
        next_level = user["level"] + 1 if user["level"] < MAX_LEVEL else MAX_LEVEL
        next_required = LEVEL_REQUIREMENTS.get(next_level, 0)

        return (
            "<b>🌌 Млечный путь</b>\n\n"
            f"🏵 <b>Ваш уровень: {user['level']} [{user["xp"]} EXP]</b>"
        )


async def send_bp(callback: CallbackQuery, selected_level=None):
    """Отправить/обновить боевой пропуск"""
    user_data = await get_user(callback.from_user.id)
    user_data["user_id"] = callback.from_user.id

    text = build_text(user_data, selected_level)

    # Получаем правильное изображение для уровня
    if selected_level:
        reward = get_reward(selected_level)
        image_url = reward.get("img", "https://i.ibb.co/vdhHT4s/tree.png")
    else:
        # Для общего вида используем дефолтное изображение
        image_url = "https://i.ibb.co/vdhHT4s/tree.png"

    message_text = f'{text}<a href="{image_url}">ㅤ</a>'

    if callback.message.text:
        # Редактируем существующее сообщение
        await callback.message.edit_text(
            message_text,
            parse_mode="HTML",
            reply_markup=await build_keyboard(user_data, selected_level),
            disable_web_page_preview=False
        )
    else:
        # Отправляем новое сообщение
        await callback.message.answer(
            message_text,
            parse_mode="HTML",
            reply_markup=await build_keyboard(user_data, selected_level),
            disable_web_page_preview=False
        )


# Обработчики

@dp.callback_query(F.data == "battlepass_button")
async def battlepass_button(callback: CallbackQuery):
    """Кнопка боевого пропуска в основном меню"""
    await send_bp(callback)
    await callback.answer()


@dp.callback_query(F.data.startswith("bp_level_"))
async def level_click(callback: CallbackQuery):
    """Нажатие на уровень - меняем изображение"""
    level = int(callback.data.split("_")[-1])

    # Получаем текущее состояние пользователя
    user_data = await get_user(callback.from_user.id)
    user_data["user_id"] = callback.from_user.id

    # Получаем текущий текст сообщения
    current_text = callback.message.text or callback.message.caption or ""

    # Проверяем, если сообщение уже показывает этот уровень
    if f"Уровень {level}" in current_text:
        # Пользователь нажал на уже выбранный уровень
        # Возвращаем общий вид (без selected_level)
        await send_bp(callback, selected_level=None)
    else:
        # Показываем выбранный уровень
        await send_bp(callback, selected_level=level)


@dp.callback_query(F.data.startswith("bp_claim_"))
async def claim_reward_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    level = int(callback.data.split("_")[-1])

    user = await get_user(user_id)

    if await is_reward_claimed(user_id, level):
        await callback.answer("Вы уже получили эту награду! ✅", show_alert=True)
        return

    if not has_enough_exp_for_level(user, level):
        required = LEVEL_REQUIREMENTS.get(level, 0)
        await callback.answer(f"Недостаточно EXP! Нужно {required} EXP 🔒", show_alert=True)
        return

    reward = get_reward(level)

    await claim_reward(user_id, level)

    async with aiosqlite.connect(DB_PATH) as db:
        if reward["type"] == "balance":
            await db.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (reward["amount"], user_id)
            )

        elif reward["type"] == "case":
            await db.execute(
                "UPDATE users SET free_dice = free_dice + ? WHERE user_id = ?",
                (reward["amount"], user_id)
            )

        elif reward["type"] == "premium":
            seconds = reward["amount"] * 24 * 3600  # дни → секунды

            await db.execute(
                "UPDATE users SET premium = premium + ? WHERE user_id = ?",
                (seconds, user_id)
            )

        await db.commit()

    await callback.answer(f"🎉 Награда получена!\n\n{reward['title']}", show_alert=True)

    await send_bp(callback, selected_level=level)



@dp.callback_query(F.data == "bp_info")
async def bp_info(callback: CallbackQuery):
    """Информация о боевом пропуске"""
    info_text = (
        "<b>🌌 Млечный путь — Подробнее</b>\n\n"
        "<b><blockquote>🔥 Как это работает?</blockquote>\n"
        "• Теперь Вы будете получать EXP за действия в боте\n"
        "• Накопив достаточно EXP, открывайте новые уровни\n"
        "• Получайте награды за каждый уровень</b>\n\n"
        "<b><blockquote>🏵 Как получить EXP?</blockquote></b>\n"
        "<b>• За любые депозиты\n"
        "• За приглашение рефералов\n"
        "• За выполнение заданий\n\n"
        "✨ Повышайте свой уровень и получайте бонусы из ленты наград!</b>"
    )

    await callback.message.edit_text(
        info_text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="battlepass_button")]
        ])
    )
    await callback.answer()



async def create_bonuses_keyboard(language):
    button_texts = {
        'ru': {
            'back': "️️⬅️ Назад",
            'daily_bonus': "🎁 Ежедневный",
            'hourly_bonus': "💝 Ежечасный",
            'farm': "🌾 Ферма"
        },
        'en': {
            'back': "️️⬅️ Back",
            'daily_bonus': "🎁 Daily",
            'hourly_bonus': "💝 Hourly",
            'farm': "🌾 Farm"
        }
    }

    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=button_texts[language]['daily_bonus'], callback_data="bonus_button"),
            InlineKeyboardButton(text=button_texts[language]['hourly_bonus'], callback_data="bonus_hourly")],
            [InlineKeyboardButton(text=button_texts[language]['farm'], callback_data="bonus_farm")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back3_button")]])


async def create_thanks_keyboard(language: str):
    language = language if language in ('ru', 'en') else 'ru'
    button_texts = {
        'ru': {'thanks': "❌ Закрыть"},
        'en': {'thanks': "❌ Close"}
    }
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['thanks'], callback_data="thanks_button")]
        ]
    )


async def create_payment_buttons(amount, language):
    methods = {
        'ru': {
            'sber': "💳 Перевод на карту",
            'vtb': "🏦 Перевод (ВТБ)",
            'metod2': "🤖 CryptoBot (⚡️)",
            'metod3': "USDT TRC20",
            'metod4': "USDT TON",
            'metod5': "TON",
            'metod6': "USDe",
            'metod7': "⭐️ TG Stars / 🎁 TG Gifts",
            'metod77': "🚀 Свой способ (Steam, Gift..)",
            'back': "🏠 Главное меню"
        },
        'en': {
            'sber': "💳 Transfer to card #1",
            'vtb': "🏦 💳 Transfer to card #2",
            'metod2': "🤖 CryptoBot (⚡️)",
            'metod3': "USDT TRC20",
            'metod4': "USDT TON",
            'metod5': "TON",
            'metod6': "USDe",
            'metod7': "⭐️ TG Stars / 🎁 TG Gifts",
            'metod77': "🚀 Your way (Steam, Gift, etc)",
            'back': "🏠 Main menu"
        }
    }

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=methods[language]['sber'], callback_data=f'payment:sber')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod2'], callback_data=f'payment:CryptoBot')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod7'], callback_data=f'payment:tgstars')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod3'], callback_data=f'payment:usdttrc20'),
            InlineKeyboardButton(text=methods[language]['metod4'], callback_data=f'payment:usdtton')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod6'], callback_data=f'payment:usde'),
            InlineKeyboardButton(text=methods[language]['metod5'], callback_data=f'payment:ton')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod77'], url=f"https://t.me/{ADMIN_USERNAME}")
        ],

        [
            InlineKeyboardButton(text=methods[language]['back'], callback_data="back_button")
        ]
    ])
    return keyboard


async def create_paymentt_buttons(language: str, amount, product_id):
    methods = {
        'ru': {
            'sber': "💳 Перевод на карту",
            'vtb': "🏦 Перевод (ВТБ)",
            'metod2': "🤖 CryptoBot (⚡️)",
            'metod3': "USDT TRC20",
            'metod4': "USDT TON",
            'metod5': "TON",
            'metod6': "USDe",
            'metod7': "⭐️ TG Stars / 🎁 TG Gifts",
            'metod77': "🚀 Свой способ (Steam, Gift..)",
            'back': "🏠 Главное меню"
        },
        'en': {
            'sber': "💳 Transfer to card #1",
            'vtb': "🏦 💳 Transfer to card #2",
            'metod2': "🤖 CryptoBot (⚡️)",
            'metod3': "USDT TRC20",
            'metod4': "USDT TON",
            'metod5': "TON",
            'metod6': "USDe",
            'metod7': "⭐️ TG Stars / 🎁 TG Gifts",
            'metod77': "🚀 Your way (Steam, Gift, etc)",
            'back': "🏠 Main menu"
        }
    }

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=methods[language]['sber'], callback_data=f'payment:sber:{product_id}')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod2'], callback_data=f'payment:CryptoBot:{product_id}')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod7'], callback_data=f'payment:tgstars:{product_id}')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod3'], callback_data=f'payment:usdttrc20:{product_id}'),
            InlineKeyboardButton(text=methods[language]['metod4'], callback_data=f'payment:usdtton:{product_id}')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod6'], callback_data=f'payment:usde:{product_id}'),
            InlineKeyboardButton(text=methods[language]['metod5'], callback_data=f'payment:ton:{product_id}')
        ],
        [
            InlineKeyboardButton(text=methods[language]['metod77'], url=f"https://t.me/{ADMIN_USERNAME}")
        ],

        [
            InlineKeyboardButton(text=methods[language]['back'], callback_data="back_button")
        ]
    ])
    return keyboard


async def create_market_keyboard(language, button_texts):
    cursor.execute("SELECT id, product_name FROM products")
    products = cursor.fetchall()

    buttons = [
        InlineKeyboardButton(
            text=product_name,
            callback_data=f"product_edit_{product_id}"
        ) for product_id, product_name in products
    ]

    row_size = 2
    rows = [buttons[i:i + row_size] for i in range(0, len(buttons), row_size)]
    rows.append([InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")])

    return InlineKeyboardMarkup(inline_keyboard=rows)


# Обработчик для открытия меню
@dp.callback_query(lambda call: call.data == 'edit_market')
async def handle_edit_market(callback_query: types.CallbackQuery):
    await callback_query.answer()
    language = 'ru'
    button_texts = {
        'ru': {'back': 'Назад'},
        'en': {'back': 'Back'}
    }
    keyboard = await create_market_keyboard(language, button_texts)
    await callback_query.message.edit_text("Выберите товар для редактирования:", reply_markup=keyboard)


async def create_markett_keyboard(current_language, button_texts):
    cursor.execute("SELECT id, product_name FROM products")
    products = cursor.fetchall()

    button_texts = {
        'en': {
            'deposit': '🍼 Deposit',
            'premium': '⚜️ Premium',
            'games': '🎲 Mini-Games',
            'see': "👀 Preview",
            'task3': "🎁 FREE PACK #1",
            'task4': "🎁 FREE PACK #2",
            'back': '⬅️ Back'
        },
        'ru': {
            'deposit': '🍼 Пополнить',
            'premium': '⚜️ Премиум',
            'games': '🎲 Мини-игры',
            'see': "👀 Предпросмотр",
            'task3': "🎁 FREE PACK #1",
            'task4': "🎁 FREE PACK #2",
            'back': '⬅️ Назад'
        }
    }

    texts = button_texts.get(current_language, button_texts['en'])

    rows = []

    # Верхние кнопки
    rows.append([
        InlineKeyboardButton(text=texts['deposit'], callback_data='deposit'),
        InlineKeyboardButton(text=texts['premium'], callback_data='premium')
    ])

    rows.append([
        InlineKeyboardButton(text=texts['games'], callback_data='games_button')
    ])

    rows.append([
        InlineKeyboardButton(text=texts['see'], callback_data='preview')
    ])

    # Бесплатные паки
    rows.append([
        InlineKeyboardButton(text=texts['task3'], callback_data="mrkt1_button"),
        InlineKeyboardButton(text=texts['task4'], callback_data="mrkt2_button")
    ])

    # Товары из БД
    product_buttons = [
        InlineKeyboardButton(
            text=product_name,
            callback_data=f"product_{product_id}"
        )
        for product_id, product_name in products
    ]

    for i in range(0, len(product_buttons), 2):
        rows.append(product_buttons[i:i + 2])

    # Кнопка назад
    rows.append([
        InlineKeyboardButton(text=texts['back'], callback_data='back_button')
    ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


async def create_offer_edit_keyboard(product_id):
    # Создаем клавиатуру для редактирования полей товара
    buttons = [
        InlineKeyboardButton(text="Название", callback_data=f"offer_name_{product_id}"),
        InlineKeyboardButton(text="Описание", callback_data=f"offer_description_{product_id}"),
        InlineKeyboardButton(text="Цена", callback_data=f"offer_price_{product_id}"),
    ]
    row_size = 2
    rows = [buttons[i:i + row_size] for i in range(0, len(buttons), row_size)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def create_product_edit_keyboard(product_id):
    # Создаем клавиатуру для редактирования полей товара
    buttons = [
        InlineKeyboardButton(text="Название", callback_data=f"edit_name_{product_id}"),
        InlineKeyboardButton(text="Описание", callback_data=f"edit_description_{product_id}"),
        InlineKeyboardButton(text="Цена", callback_data=f"edit_price_{product_id}"),
        InlineKeyboardButton(text="Ссылка", callback_data=f"edit_link_{product_id}")
    ]
    row_size = 2
    rows = [buttons[i:i + row_size] for i in range(0, len(buttons), row_size)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


# Финальный автомат состояний для ввода новой информации
class EditProductStates(StatesGroup):
    enter_new_value = State()


# Обработчик для изменения названия товара
@dp.callback_query(F.data.startswith('edit_name_'))
async def handle_edit_name(callback_query: types.CallbackQuery, state: FSMContext):
    product_id = int(callback_query.data.split('_')[2])
    await state.update_data(product_id=product_id, field_to_update='product_name')
    await callback_query.message.answer("Введите новое название товара:")
    await state.set_state(EditProductStates.enter_new_value)


# Обработчик для изменения описания товара
@dp.callback_query(F.data.startswith('edit_description_'))
async def handle_edit_description(callback_query: types.CallbackQuery, state: FSMContext):
    product_id = int(callback_query.data.split('_')[2])
    await state.update_data(product_id=product_id, field_to_update='description')
    await callback_query.message.answer("Введите новое описание товара:")
    await state.set_state(EditProductStates.enter_new_value)


# Обработчик для изменения цены товара
@dp.callback_query(F.data.startswith('edit_price_'))
async def handle_edit_price(callback_query: types.CallbackQuery, state: FSMContext):
    product_id = int(callback_query.data.split('_')[2])
    await state.update_data(product_id=product_id, field_to_update='price')
    await callback_query.message.answer("Введите новую цену товара:")
    await state.set_state(EditProductStates.enter_new_value)


# Обработчик для изменения ссылки товара
@dp.callback_query(F.data.startswith('edit_link_'))
async def handle_edit_link(callback_query: types.CallbackQuery, state: FSMContext):
    product_id = int(callback_query.data.split('_')[2])
    await state.update_data(product_id=product_id, field_to_update='product_link')
    await callback_query.message.answer("Введите новую ссылку товара:")
    await state.set_state(EditProductStates.enter_new_value)


# Обработчик общего ввода нового значения
@dp.message(EditProductStates.enter_new_value)
async def handle_enter_new_value(message: Message, state: FSMContext):
    new_value = message.text.strip()
    data = await state.get_data()
    product_id = data.get('product_id')
    field_to_update = data.get('field_to_update')

    if field_to_update:
        # Обновляем запись в базе данных
        cursor.execute(f"UPDATE products SET {field_to_update}=? WHERE id=?", (new_value, product_id))
        conn.commit()
        await message.answer(f"Поле '{field_to_update}' успешно обновлено!")
    else:
        await message.answer("Не удалось распознать тип поля для обновления.")

    await state.clear()


class EditActionOfferStates(StatesGroup):
    enter_new_value = State()


# Обработчик для изменения названия товара из action
@dp.callback_query(F.data.startswith('offer_name_'))
async def handle_edit_name(callback_query: types.CallbackQuery, state: FSMContext):
    parts = callback_query.data.split('_')
    if len(parts) != 3 or not parts[2].isdigit():
        await callback_query.message.answer("Некорректный идентификатор товара.", show_alert=True)
        return
    product_id = int(parts[2])
    await state.update_data(product_id=product_id, field_to_update='product_name')
    await callback_query.message.answer("Введите новое название товара:")
    await state.set_state(EditActionOfferStates.enter_new_value)


# Обработчик для изменения описания товара из action
@dp.callback_query(F.data.startswith('offer_description_'))
async def handle_edit_description(callback_query: types.CallbackQuery, state: FSMContext):
    parts = callback_query.data.split('_')
    if len(parts) != 3 or not parts[2].isdigit():
        await callback_query.message.answer("Некорректный идентификатор товара.", show_alert=True)
        return
    product_id = int(parts[2])
    await state.update_data(product_id=product_id, field_to_update='description')
    await callback_query.message.answer("Введите новое описание товара:")
    await state.set_state(EditActionOfferStates.enter_new_value)


# Обработчик для изменения цены товара из action
@dp.callback_query(F.data.startswith('offer_price_'))
async def handle_edit_price(callback_query: types.CallbackQuery, state: FSMContext):
    parts = callback_query.data.split('_')
    if len(parts) != 3 or not parts[2].isdigit():
        await callback_query.message.answer("Некорректный идентификатор товара.", show_alert=True)
        return
    product_id = int(parts[2])
    await state.update_data(product_id=product_id, field_to_update='price')
    await callback_query.message.answer("Введите новую цену товара:")
    await state.set_state(EditActionOfferStates.enter_new_value)


# Обработчик общего ввода нового значения для action
@dp.message(EditActionOfferStates.enter_new_value)
async def handle_enter_new_value(message: Message, state: FSMContext):
    new_value = message.text.strip()
    data = await state.get_data()
    product_id = data.get('product_id')
    field_to_update = data.get('field_to_update')

    if field_to_update:
        # Обновляем запись в таблице action
        cursor.execute(f"UPDATE action SET {field_to_update}=? WHERE id=?", (new_value, product_id))
        conn.commit()
        await message.answer(f"Поле '{field_to_update}' успешно обновлено!")
    else:
        await message.answer("Не удалось распознать тип поля для обновления.")

    await state.clear()


# Обработчик для открытия списка товаров
@dp.callback_query(lambda call: call.data == 'edit_special_offer')
async def handle_edit_market(callback_query: types.CallbackQuery):
    language = 'ru'
    button_texts = {
        'ru': {'back': 'Назад'},
        'en': {'back': 'Back'}
    }
    keyboard = await create_special_offers_keyboard(language, button_texts)
    await callback_query.message.edit_text("Выберите товар для редактирования:", reply_markup=keyboard)


@dp.callback_query(lambda call: call.data.startswith('offer_edit_'))
async def handle_product_selection(callback_query: types.CallbackQuery):
    # Проверка корректности данных обратного вызова
    parts = callback_query.data.split("_")
    if len(parts) != 3 or not parts[2].isdigit():  # проверяем, что третья часть — цифра
        await callback_query.answer("Некорректные данные товара.", show_alert=True)
        return

    # Парсим ID товара
    product_id = int(parts[2])

    # Проверяем наличие товара в базе данных
    cursor.execute("SELECT * FROM action WHERE id = ?", (product_id,))
    product = cursor.fetchone()

    if not product:
        await callback_query.answer("Товар не найден.", show_alert=True)
        return

    # Распаковка данных о товаре
    product_name, product_desc, product_price, product_link = product[1], product[2], product[3], product[4]
    product_price = int(float(product_price))  # цена приведена к целому числу

    # Формирование текста сообщения
    text = f"<b>Название: {product_name}\n\nОписание: {product_desc}\n\nЦена: {product_price}₽</b>"

    # Создаём клавиатуру для редактирования
    keyboard = await create_offer_edit_keyboard(product_id)

    # Редактируем сообщение с информацией о товаре
    await callback_query.message.edit_text(text=text, reply_markup=keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data.startswith('product_edit_'))
async def handle_product_selection(callback_query: types.CallbackQuery):
    # Извлекаем ID товара из callback-data
    product_id = int(callback_query.data.split("_")[2])  # Берём третий компонент (ID товара)

    # Поиск товара по ID
    cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    product = cursor.fetchone()

    if not product:
        await callback_query.answer("Товар не найден.", show_alert=True)
        return

    # Название, описание, цена и ссылка товара
    product_name, product_desc, product_price, product_link = product[1], product[2], product[3], product[4]

    # Приводим цену к целому числу, если она представлена в виде float
    product_price = int(float(product_price))

    # Информация о товаре
    text = f"<b>Название: {product_name}\n\nОписание: {product_desc}\n\nЦена: {product_price} 🍼\n\nСсылка: {product_link}</b>"

    # Создаем клавиатуру для редактирования
    keyboard = await create_product_edit_keyboard(product_id)

    # Обновляем сообщение
    await callback_query.message.edit_text(text=text, reply_markup=keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data.startswith('product_'))
async def handle_show_product(call):
    product_id = int(call.data.split('_')[-1])
    # Получаем описание товара из базы или из словаря
    # Например:
    cursor.execute("SELECT product_name, product_link, price, description FROM products WHERE id = ?", (product_id,))
    result = cursor.fetchone()
    if not result:
        await bot.answer_callback_query(call.id, "Товар не найден", show_alert=True)
        return
    product_name, product_link, price, description = result
    price_float = float(price)  # преобразуем строку в float
    price_int = int(price_float)  # затем в int

    text = f"<b>{product_name}\n\n{description}\n\nЦена: {price_int} 🍼</b>"
    keyboard = create_purchase_keyboard(product_id, current_language='ru')  # или получайте язык пользователя

    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )


@dp.callback_query(lambda call: call.data.startswith('offer_'))
async def handle_show_product(call):
    product_id = int(call.data.split('_')[-1])
    user_id = call.from_user.id

    # Получаем данные о товаре
    cursor.execute("SELECT product_name, product_link, price, description FROM action WHERE id = ?", (product_id,))
    result = cursor.fetchone()
    if not result:
        await bot.answer_callback_query(call.id, "Товар не найден", show_alert=True)
        return
    product_name, product_link, price, description = result
    price_float = float(price)  # преобразуем строку в float

    # Получаем язык пользователя из базы данных
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    lang_result = cursor.fetchone()
    if not lang_result:
        await bot.answer_callback_query(call.id, "Язык пользователя не установлен", show_alert=True)
        return
    current_language = lang_result[0]

    # Форматируем цену в зависимости от языка пользователя
    if current_language == 'ru':
        formatted_price = f'{int(price_float)}₽'  # Оставляем цену в рублях
    else:
        usd_price = round(price_float / 75, 2)  # Конвертация в доллары
        formatted_price = f'{usd_price}$'  # Форматируем цену в долларах

    # Формирование текста сообщения
    text = f"<b>{product_name}\n\n{description}\n\nЦена: {formatted_price}</b>"

    # Создаем клавиатуру для покупки
    keyboard = create_purchasee_keyboard(product_id, current_language=current_language)

    # Редактируем сообщение с новой информацией
    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )


def create_item_keyboard(buttons_data):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=btn['text'], callback_data=btn['callback_data']) for btn in row]
            for row in buttons_data
        ]
    )


def create_purchase_keyboard(product_id, current_language):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🛍 Приобрести",
                callback_data=f"buy_{product_id}"
            )
        ],
        [
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data="market_button"
            )
        ]
    ])


def create_purchasee_keyboard(product_id, current_language):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🛍 Приобрести",
                callback_data=f"buyy_{product_id}"
            )
        ],
        [
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data="akcion1_button"
            )
        ]
    ])


DB_PATH = 'data/milkgram_users.db'
conn = sqlite3.connect('data/milkgram_users.db', check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    referrer_id INTEGER,
    username TEXT,
    invited_count INTEGER DEFAULT 0,
    balance INTEGER DEFAULT 15,
    xp INTEGER DEFAULT 0,
    level INTEGER DEFAULT 0,
    last_hourly_bonus_time DATETIME,
    last_bonus_time DATETIME,
    premium_days DATETIME,
    received_referral_bonus INTEGER DEFAULT 0,
    receive_invite_notifications BOOLEAN DEFAULT 1,
    is_anonymous BOOLEAN DEFAULT 0,
    language TEXT DEFAULT NULL,
    button_states TEXT DEFAULT '{}',
    user_state TEXT DEFAULT '{}',
    promocode_state TEXT,
    free_dice INTEGER DEFAULT 0,
    reward_claimed INTEGER DEFAULT 0,
    attempts_left INTEGER DEFAULT 10,
    max_attempts INTEGER DEFAULT 10,
    last_reset TIMESTAMP,
    total_deposits INTEGER DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
""")
conn.commit()

cursor.execute("""CREATE TABLE IF NOT EXISTS claimed_rewards (
        user_id INTEGER,
        level INTEGER,
        PRIMARY KEY (user_id, level)
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS promocodes (
    promocode TEXT PRIMARY KEY,
    max_activations INTEGER,
    current_activations INTEGER DEFAULT 0,
    bonus INTEGER,
    promocode_type TEXT)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS referrals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inviter_id INTEGER NOT NULL,
    invited_id INTEGER NOT NULL,
    invited_at DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS user_promocodes (
    user_id INTEGER,
    promocode TEXT,
    PRIMARY KEY (user_id, promocode),
    FOREIGN KEY (user_id) REFERENCES users(user_id))
    """)
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id TEXT UNIQUE)
    """)
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id TEXT UNIQUE)
    """)
conn.commit()

# Создание таблицы setting
cursor.execute('''
    CREATE TABLE IF NOT EXISTS setting (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        active BOOLEAN DEFAULT 0
    );
''')

cursor.execute("""
INSERT OR IGNORE INTO setting (id, active)
VALUES (1, 0)
""")

conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    product_id INTEGER,
    type TEXT NOT NULL DEFAULT 'product',
    purchase_time DATETIME DEFAULT CURRENT_TIMESTAMP)
    """)
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_name TEXT NOT NULL,
    description TEXT,
    price TEXT,
    product_link TEXT
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS action (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_name TEXT NOT NULL,
    description TEXT,
    price TEXT,
    reward_type TEXT,
    reward_value TEXT,
    product_link TEXT
)
""")
conn.commit()



def init_gallery_status(cursor):
    """Загружает текущее состояние галереи из базы данных."""
    global gallery_active

    cursor.execute("SELECT active FROM setting LIMIT 1")
    result = cursor.fetchone()

    if result is not None:
        # 0 -> False, 1 -> True
        gallery_active = bool(result[0])
    else:
        gallery_active = False


@dp.message(Command("active"))
async def cmd_active(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    cursor.execute("UPDATE setting SET active = 1")
    conn.commit()

    init_gallery_status(cursor)

    await message.answer(
        "Статус галереи изменён на ACTIVE. "
        "Теперь фото и видео будут отправляться всем пользователям без Premium."
    )


@dp.message(Command("inactive"))
async def cmd_inactive(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    cursor.execute("UPDATE setting SET active = 0")
    conn.commit()

    init_gallery_status(cursor)

    await message.answer(
        "Статус галереи изменён на INACTIVE. "
        "Теперь фото и видео будут отправляться только пользователям с Premium."
    )


def add_product(product_name, description, price, product_link):
    cursor.execute("""
    INSERT INTO products (product_name, description, price, product_link)
    VALUES (?, ?, ?, ?)
    """, (product_name, description, price, product_link))
    conn.commit()


def remove_product(product_id):
    cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()


def get_all_products():
    cursor.execute("SELECT * FROM products")
    return cursor.fetchall()


def remove_special_offer(product_id):
    cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()


def get_all_special_offer():
    cursor.execute("SELECT * FROM products")
    return cursor.fetchall()


# Создаем состояние для ожидания названия товара
class RemoveProductFSM(StatesGroup):
    waiting_for_name = State()


@dp.callback_query(lambda c: c.data.startswith('remove_market'))
async def cmd_remove_market(callback_query: CallbackQuery, state: FSMContext):
    await callback_query.message.answer("Пожалуйста, введите название товара для удаления:")
    await state.set_state(RemoveProductFSM.waiting_for_name)


@dp.message(RemoveProductFSM.waiting_for_name)
async def process_product_name(message: types.Message, state: FSMContext):
    product_name = message.text.strip()

    # Проверка существования товара
    cursor.execute("SELECT id FROM products WHERE product_name = ?", (product_name,))
    row = cursor.fetchone()
    if not row:
        await message.answer(f"Товар '{product_name}' не найден.")
        await state.clear()
        return

    # Удаление товара
    cursor.execute("DELETE FROM products WHERE product_name = ?", (product_name,))
    conn.commit()

    await message.answer(f"Товар '{product_name}' успешно удален.")
    await state.clear()


# Создаем состояние для ожидания названия товара
class RemoveProductspecialofferFSM(StatesGroup):
    waiting_for_name = State()


@dp.callback_query(lambda c: c.data.startswith('remove_special_offer'))
async def cmd_remove_special_offer(callback_query: CallbackQuery, state: FSMContext):
    await callback_query.message.answer("Пожалуйста, введите название товара для удаления:")
    await state.set_state(RemoveProductspecialofferFSM.waiting_for_name)


@dp.message(RemoveProductspecialofferFSM.waiting_for_name)
async def process_product_name(message: types.Message, state: FSMContext):
    product_name = message.text.strip()

    # Проверка существования товара
    cursor.execute("SELECT id FROM action WHERE product_name = ?", (product_name,))
    row = cursor.fetchone()
    if not row:
        await message.answer(f"Товар '{product_name}' не найден.")
        await state.clear()
        return

    # Удаление товара
    cursor.execute("DELETE FROM action WHERE product_name = ?", (product_name,))
    conn.commit()

    await message.answer(f"Товар '{product_name}' успешно удален.")
    await state.clear()


class AddProductSpecialOfferStates(StatesGroup):
    special_name = State()
    special_description = State()
    special_price = State()
    reward_type = State()
    reward_value = State()


@dp.callback_query(lambda c: c.data.startswith('add_product_special_offer_'))
async def start_add_product_special_offer(callback_query: CallbackQuery, state: FSMContext):
    await callback_query.message.answer("Введите название товара:")
    await state.set_state(AddProductSpecialOfferStates.special_name)
    await callback_query.answer()


@dp.message(AddProductSpecialOfferStates.special_name)
async def process_name(message: Message, state: FSMContext):
    await state.update_data(special_name=message.text)
    await message.answer("Введите описание товара:")
    await state.set_state(AddProductSpecialOfferStates.special_description)


@dp.message(AddProductSpecialOfferStates.special_description)
async def process_description(message: Message, state: FSMContext):
    await state.update_data(special_description=message.text)
    await message.answer("Введите цену товара (числом):")
    await state.set_state(AddProductSpecialOfferStates.special_price)


@dp.message(AddProductSpecialOfferStates.special_price)
async def process_price(message: Message, state: FSMContext):
    try:
        price = float(message.text)
    except ValueError:
        await message.answer("Пожалуйста, введите число для цены.")
        return

    await state.update_data(special_price=price)

    # 🔥 СРАЗУ ВЫБОР НАГРАДЫ (без ссылки)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Баланс", callback_data="reward_balance")],
        [InlineKeyboardButton(text="🌟 Премиум", callback_data="reward_premium")],
        [InlineKeyboardButton(text="🔗 Текст / ссылка", callback_data="reward_text")],
        [InlineKeyboardButton(text="🏵 EXP", callback_data="reward_exp")]
    ])

    await message.answer("Выберите, что выдать после оплаты:", reply_markup=kb)
    await state.set_state(AddProductSpecialOfferStates.reward_type)


@dp.callback_query(AddProductSpecialOfferStates.reward_type)
async def process_reward_type(callback: CallbackQuery, state: FSMContext):
    reward_type = callback.data.replace("reward_", "")
    await state.update_data(reward_type=reward_type)

    if reward_type == "balance":
        text = "Введите сумму для начисления:"
    elif reward_type == "premium":
        text = "Введите количество дней премиума:"
    elif reward_type == "exp":
        text = "Введите количество EXP"
    else:
        text = "Введите текст или ссылку, которую получит пользователь:"

    await callback.message.answer(text)
    await state.set_state(AddProductSpecialOfferStates.reward_value)


@dp.message(AddProductSpecialOfferStates.reward_value)
async def process_reward_value(message: Message, state: FSMContext):
    await state.update_data(reward_value=message.text)
    data = await state.get_data()

    add_special_offer(
        product_name=data['special_name'],
        description=data['special_description'],
        price=data['special_price'],
        reward_type=data['reward_type'],
        reward_value=data['reward_value']
    )

    await message.answer(f"✅ Товар '{data['special_name']}' добавлен!")
    await state.clear()


def add_special_offer(product_name, description, price, reward_type, reward_value):
    cursor.execute("""
    INSERT INTO action (product_name, description, price, reward_type, reward_value)
    VALUES (?, ?, ?, ?, ?)
    """, (product_name, description, price, reward_type, reward_value))
    conn.commit()


class AddProductStates(StatesGroup):
    name = State()
    description = State()
    price = State()
    link = State()


@dp.callback_query(lambda c: c.data.startswith('add_product_'))
async def start_add_product(callback_query: CallbackQuery, state: FSMContext):
    await callback_query.message.answer("Введите название товара:")
    await state.set_state(AddProductStates.name)
    await callback_query.answer()


@dp.message(AddProductStates.name)
async def process_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Введите описание товара:")
    await state.set_state(AddProductStates.description)


@dp.message(AddProductStates.description)
async def process_description(message: Message, state: FSMContext):
    raw = message.text or ""
    # Заменяем /n (в любом регистре) на реальный перенос строки.
    # Убираем варианты с пробелами вокруг, например " /n ", "/n ", " /n"
    # Также нормализуем повторяющиеся переносы в один.
    # Если хотите поддержать и \n (реальные переводы), они уже останутся.
    # Нормализация: сначала заменяем все варианты "/n" на уникальный маркер, затем маркер -> '\n'
    marker = "<__LINE_BREAK__>"
    # Учитываем только именно слэш + n, без экранирования, регистронезависимо
    import re
    tmp = re.sub(r"\s*/\s*n\s*", marker, raw, flags=re.IGNORECASE)
    # Убираем лишние пробелы по краям каждой строки
    parts = [part.strip() for part in tmp.split(marker)]
    # Сборка с одиночными переносами, убираем пустые строки в начале/в конце
    # Можно сохранить пустые строки между абзацами, если нужно — уберите фильтрацию пустот.
    # Здесь сохраняем пустые строки, но убираем множественные подряд, заменяя их одной пустой строкой
    cleaned_lines = []
    prev_was_empty = False
    for p in parts:
        is_empty = (p == "")
        if is_empty and prev_was_empty:
            continue
        cleaned_lines.append(p)
        prev_was_empty = is_empty

    description = "\n".join(cleaned_lines).strip()

    await state.update_data(description=description)
    await message.answer("Введите цену товара (числом):")
    await state.set_state(AddProductStates.price)


@dp.message(AddProductStates.price)
async def process_price(message: Message, state: FSMContext):
    try:
        price = float(message.text)
    except ValueError:
        await message.answer("Пожалуйста, введите число для цены.")
        return
    await state.update_data(price=price)
    await message.answer("Введите ссылку на товар:")
    await state.set_state(AddProductStates.link)


@dp.message(AddProductStates.link)
async def process_link(message: Message, state: FSMContext):
    await state.update_data(link=message.text)
    data = await state.get_data()

    # Вставляем товар в базу
    add_product(
        product_name=data['name'],
        description=data['description'],
        price=data['price'],
        product_link=data['link']
    )

    await message.answer(f"Товар '{data['name']}' успешно добавлен!")
    await state.clear()


async def user_can_receive_messages(user_id):
    cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    return result is not None


def get_price_by_name(name, products_dict):
    for key, info in products_dict.items():
        if info['name'] == name:
            return int(info['price'])
    return None  # если не найдено


class BalanceStates(StatesGroup):
    waiting_for_user_id = State()
    waiting_for_amount = State()


class SpamStates(StatesGroup):
    WAITING_FOR_MESSAGE = State()


from aiogram.filters.callback_data import CallbackData


class ConfirmAction(CallbackData, prefix="confirm"):
    action: str


@dp.message(Command(commands=["spam"]))
async def ask_for_spam_text(message: types.Message, state: FSMContext):
    await message.answer("Напишите текст рассылки:")
    await state.set_state(SpamStates.WAITING_FOR_MESSAGE)


@dp.message(SpamStates.WAITING_FOR_MESSAGE)
async def preview_and_confirm_spam(message: types.Message, state: FSMContext):
    spam_text = message.text.strip()
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text='Да',
                    callback_data=ConfirmAction(action='yes').pack()
                ),
                InlineKeyboardButton(
                    text='Отмена',
                    callback_data=ConfirmAction(action='no').pack()
                )
            ]
        ]
    )
    await message.reply(
        f"Предварительный просмотр:\n\n<b><blockquote>{spam_text}</blockquote></b>\n\nНажмите \"Да\", чтобы начать рассылку.",
        reply_markup=keyboard,
        disable_web_page_preview=True,
        parse_mode="HTML"
    )
    await state.update_data(spam_text=spam_text)


# Параллельная функция для рассылки
async def mass_send_message(user_ids, message, bot):
    """Параллельно отправляет сообщения каждому пользователю."""
    tasks = []
    for user_id in user_ids:
        task = asyncio.create_task(send_message_to_user(bot, user_id, message))
        tasks.append(task)
    await asyncio.gather(*tasks)


async def send_message_to_user(bot: Bot, chat_id: int, message: str):
    """Асинхронная отправка сообщения пользователю."""
    try:
        await bot.send_message(chat_id=chat_id, text=message, parse_mode="HTML", disable_web_page_preview=True)
    except Exception as e:
        print(f"Ошибка отправки сообщения пользователю {chat_id}: {e}")


import asyncio


@dp.callback_query(ConfirmAction.filter(F.action == "yes"))
async def handle_yes(callback_query: types.CallbackQuery, state: FSMContext):
    # Получаем текущее время в UTC
    now = datetime.utcnow()
    twenty_four_hours_ago = now - timedelta(hours=24)
    last_bonus_time_str = twenty_four_hours_ago.strftime('%Y-%m-%d %H:%M:%S')

    # Определяем активных пользователей
    cursor.execute("SELECT COUNT(*) FROM users WHERE balance > 0 AND last_bonus_time >= ?", (last_bonus_time_str,))
    active_users = cursor.fetchone()[0]

    if active_users <= 0:
        await callback_query.message.answer("Нет активных пользователей для рассылки.")
        return

    # Забираем ID активных пользователей
    cursor.execute("SELECT user_id FROM users WHERE balance > 0 AND last_bonus_time >= ?", (last_bonus_time_str,))
    rows = cursor.fetchall()

    # Начинаем рассылку в фоновом режиме
    data = await state.get_data()
    spam_text = data.get("spam_text")

    # Оборачиваем текст в тег <blockquote> для оформления стиля цитаты
    formatted_spam_text = f"<b><blockquote>{spam_text}</blockquote></b>"

    asyncio.create_task(mass_send_message([row[0] for row in rows], formatted_spam_text, bot))  # Создаем новую задачу

    await callback_query.message.edit_reply_markup()
    await callback_query.message.answer("Рассылка запущена!")
    await state.clear()


@dp.callback_query(ConfirmAction.filter(F.action == "no"))  # Используйте filter()
async def cancel_spam(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.message.edit_reply_markup(reply_markup=None)
    await callback_query.message.answer("Рассылка отменена.")
    await state.clear()


@dp.message(Command("clear"))
async def handle_clear(message: types.Message):
    cursor.execute("DELETE FROM photos;")
    # Удаление всех строк из таблицы videos
    cursor.execute("DELETE FROM videos;")
    conn.commit()

    # Подтверждение
    await message.answer("✅ Все фото и видео успешно удалены из бд")


@dp.message(Command("stats"))
async def handle_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    # 1. Количество всех пользователей
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]

    # 2. Количество фотографий
    cursor.execute("SELECT COUNT(*) FROM photos")
    total_photos = cursor.fetchone()[0]

    # 3. Количество видеороликов
    cursor.execute("SELECT COUNT(*) FROM videos")
    total_videos = cursor.fetchone()[0]

    # 4. Количество активных промокодов
    cursor.execute(
        "SELECT COUNT(*) FROM promocodes "
        "WHERE max_activations > current_activations"
    )
    active_promocodes = cursor.fetchone()[0]

    # 5. Общий баланс всех пользователей
    cursor.execute("SELECT SUM(balance) FROM users")
    total_balance_result = cursor.fetchone()[0]
    total_balance = total_balance_result if total_balance_result is not None else 0

    # 6. Активные пользователи за последние 24 часа
    now = datetime.utcnow()
    twenty_four_hours_ago = now - timedelta(hours=24)
    last_bonus_time_str = twenty_four_hours_ago.strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute(
        """
        SELECT COUNT(*)
        FROM users
        WHERE balance > 0
        AND last_bonus_time >= ?
        """,
        (last_bonus_time_str,)
    )
    active_users = cursor.fetchone()[0]

    # 7. Новые пользователи за последние 24 часа
    created_24h_str = twenty_four_hours_ago.strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute(
        """
        SELECT COUNT(*)
        FROM users
        WHERE created_at >= ?
        """,
        (created_24h_str,)
    )
    new_users_24h = cursor.fetchone()[0]

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="📤 Управление товаром",
                callback_data="show_items"
            )
        ],
        [
            InlineKeyboardButton(
                text="🍼 Баланс",
                callback_data="add_balance"
            ),
            InlineKeyboardButton(
                text="⚜️ Премиум",
                callback_data="add_premium"
            )
        ],
        [
            InlineKeyboardButton(
                text="📋 Задания",
                callback_data="task"
            ),
            InlineKeyboardButton(
                text="📹 Контент",
                callback_data="content"
            )
        ],
        [
            InlineKeyboardButton(
                text="🎁 Промокоды",
                callback_data="show_promocodes"
            )
        ]
    ])

    stats_message = (
        f"<b>📊 Статистика системы:</b>\n\n"
        f"<b>👥 Всего пользователей: <code>{total_users}</code></b>\n"
        f"<b>🆕 Новых за 24 часа: <code>{new_users_24h}</code></b>\n"
        f"<b>🖼️ Фотографии: <code>{total_photos}</code></b>\n"
        f"<b>📹 Видеоролики: <code>{total_videos}</code></b>\n"
        f"<b>🎁 Активных промокодов: <code>{active_promocodes}</code></b>\n"
        f"<b>💰 Общая сумма баланса: <code>{total_balance}</code></b>\n"
        f"<b>🔥 Активных пользователей: <code>{active_users}</code></b>"
    )

    await message.answer(
        stats_message,
        reply_markup=markup,
        parse_mode="HTML"
    )


@dp.callback_query(lambda c: c.data == "statss")
async def handle_stats_callback(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return

    # 1. Количество всех пользователей
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]

    # 2. Количество фотографий
    cursor.execute("SELECT COUNT(*) FROM photos")
    total_photos = cursor.fetchone()[0]

    # 3. Количество видеороликов
    cursor.execute("SELECT COUNT(*) FROM videos")
    total_videos = cursor.fetchone()[0]

    # 4. Количество активных промокодов
    cursor.execute(
        "SELECT COUNT(*) FROM promocodes "
        "WHERE max_activations > current_activations"
    )
    active_promocodes = cursor.fetchone()[0]

    # 5. Общий баланс всех пользователей
    cursor.execute("SELECT SUM(balance) FROM users")
    total_balance_result = cursor.fetchone()[0]
    total_balance = total_balance_result if total_balance_result is not None else 0

    # 6. Активные пользователи за последние 24 часа
    now = datetime.utcnow()
    twenty_four_hours_ago = now - timedelta(hours=24)
    last_bonus_time_str = twenty_four_hours_ago.strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute(
        """
        SELECT COUNT(*)
        FROM users
        WHERE balance > 0
        AND last_bonus_time >= ?
        """,
        (last_bonus_time_str,)
    )
    active_users = cursor.fetchone()[0]

    # 7. Новые пользователи за последние 24 часа
    created_24h_str = twenty_four_hours_ago.strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute(
        """
        SELECT COUNT(*)
        FROM users
        WHERE created_at >= ?
        """,
        (created_24h_str,)
    )
    new_users_24h = cursor.fetchone()[0]

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="📤 Управление товаром",
                callback_data="show_items"
            )
        ],
        [
            InlineKeyboardButton(
                text="🍼 Баланс",
                callback_data="add_balance"
            ),
            InlineKeyboardButton(
                text="⚜️ Премиум",
                callback_data="add_premium"
            )
        ],
        [
            InlineKeyboardButton(
                text="📋 Задания",
                callback_data="task"
            ),
            InlineKeyboardButton(
                text="📹 Контент",
                callback_data="content"
            )
        ],
        [
            InlineKeyboardButton(
                text="🎁 Промокоды",
                callback_data="show_promocodes"
            )
        ]
    ])

    stats_message = (
        f"<b>📊 Статистика системы:</b>\n\n"
        f"<b>👥 Всего пользователей: <code>{total_users}</code></b>\n"
        f"<b>🆕 Новых за 24 часа: <code>{new_users_24h}</code></b>\n"
        f"<b>🖼️ Фотографии: <code>{total_photos}</code></b>\n"
        f"<b>📹 Видеоролики: <code>{total_videos}</code></b>\n"
        f"<b>🎁 Активных промокодов: <code>{active_promocodes}</code></b>\n"
        f"<b>💰 Общая сумма баланса: <code>{total_balance}</code></b>\n"
        f"<b>🔥 Активных пользователей: <code>{active_users}</code></b>"
    )

    await callback.message.edit_text(
        stats_message,
        reply_markup=markup,
        parse_mode="HTML"
    )

    await callback.answer()


@dp.callback_query(lambda c: c.data == 'show_items')
async def handle_show_items(callback_query: types.CallbackQuery):
    # Создаем новую клавиатуру с добавленными кнопками
    new_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🛍 Маркет", callback_data="market_items"),
            InlineKeyboardButton(text="🔥 Спец предложения", callback_data="special_offers_items")
        ],
        [
            InlineKeyboardButton(text="🔙 Назад", callback_data="statss")
        ]
    ])

    # Отредактировать сообщение
    await callback_query.message.edit_text(
        text="Управление товаром",
        reply_markup=new_keyboard
    )

    # Ответить на callback, чтобы убрать "часики"
    await callback_query.answer()


# Обработчик для special_offers_items
@dp.callback_query(lambda c: c.data == 'special_offers_items')
async def handle_special_offers_items(callback_query: types.CallbackQuery):
    # Получение всех товаров из базы данных спецпредложений
    cursor.execute("SELECT product_name, price, product_link FROM action")  # Здесь используем таблицу action
    offers = cursor.fetchall()

    if offers:
        # Формируем список спецпредложений с целой ценой
        offer_list = "\n\n".join([
            f"<code>{name}</code> | {int(float(price))}₽"
            for name, price, link in offers
        ])
    else:
        offer_list = "Спецпредложения отсутствуют."

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="➕ Добавить", callback_data="add_product_special_offer_"),
            InlineKeyboardButton(text="❌ Удалить", callback_data="remove_special_offer")
        ],
        [
            InlineKeyboardButton(text="⚙️ Изменить", callback_data="edit_special_offer")
        ],
        [
            InlineKeyboardButton(text="🔙 Назад", callback_data="show_items")
        ]
    ])

    await callback_query.message.edit_text(
        text=f"Управление специальными предложениями:\n\n{offer_list}",
        reply_markup=keyboard, parse_mode='HTML'
    )
    await callback_query.answer()


@dp.callback_query(lambda c: c.data == 'market_items')
async def handle_special_offers_items(callback_query: types.CallbackQuery):
    # Получение всех товаров из базы данных спецпредложений
    cursor.execute("SELECT product_name, price, product_link FROM products")  # Здесь используем таблицу action
    offers = cursor.fetchall()

    # Добавляем в начало списка товар preview с фиксированной ценой и ссылкой.
    # Эти значения нужно заменить на реальные переменные или константы вашего бота.
    preview_price = "1"
    offers.insert(0, ("👀 Предпросмотр", preview_price, preview_link))

    if offers:
        offer_list = "\n\n".join([
            await get_offer_info(name, price, link)
            for name, price, link in offers
        ])
    else:
        offer_list = "😕 товары отсутствуют."

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="➕ Добавить", callback_data="add_product_"),
            InlineKeyboardButton(text="❌ Удалить", callback_data="remove_market")
        ],
        [
            InlineKeyboardButton(text="⚙️ Изменить", callback_data="edit_market")
        ],
        [
            InlineKeyboardButton(text="🔙 Назад", callback_data="show_items")
        ]
    ])

    await callback_query.message.edit_text(
        text=f"Управление маркетом:\n\n{offer_list}",
        reply_markup=keyboard,
        parse_mode='HTML'
    )
    await callback_query.answer()


async def get_offer_info(name: str, price: str, link: str) -> str:
    purchase_count = "-"

    # 🔥 Для товара Preview считаем уникальные покупки с product_id=0 И типом preview
    if name == "👀 Предпросмотр 👀":  # Используй то же название, которое ты вставляешь в список товаров!
        cursor.execute(
            """
            SELECT COUNT(DISTINCT user_id) 
            FROM purchases 
            WHERE type = ? AND product_id = ?
            """,
            ("preview", 0)  # <--- Добавляем проверку по product_id
        )
        result = cursor.fetchone()
        purchase_count = result[0] if result else 0  # Защита от None
    else:
        # 📌 Теперь мы проверяем обе таблицы: products и action
        # Сначала ищем product_id в основной таблице продуктов
        cursor.execute("SELECT id FROM products WHERE product_name = ?", (name,))
        result_product = cursor.fetchone()

        # Если не нашли — ищем во второй таблице
        if not result_product:
            cursor.execute("SELECT id FROM action WHERE product_name = ?", (name,))
            result_action = cursor.fetchone()

            # Если товар найден в action, используем его ID с типом 'action'
            if result_action:
                cursor.execute(
                    """
                    SELECT COUNT(DISTINCT user_id) 
                    FROM purchases WHERE product_id = ? AND type = 'action'
                    """,
                    (result_action[0],)
                )
                purchase_count = cursor.fetchone()[0]
        else:
            # Товар найден в products, используем его ID с типом 'product'
            cursor.execute(
                """
                SELECT COUNT(DISTINCT user_id) 
                FROM purchases WHERE product_id = ? AND type = 'product'
                """,
                (result_product[0],)
            )
            purchase_count = cursor.fetchone()[0]

    return f"<code>{name}</code> | {int(float(price))} 🍼\n{link}\nКол-во покупок: {purchase_count}"


async def create_promocode(promocode: str, max_activations: int, bonus: int, promocode_type: str):
    cursor.execute(
        "INSERT INTO promocodes (promocode, max_activations, bonus, promocode_type) VALUES (?, ?, ?, ?)",
        (promocode, max_activations, bonus, promocode_type)
    )
    conn.commit()


async def delete_promocode(promocode: str):
    cursor.execute(
        "DELETE FROM promocodes WHERE promocode = ?",
        (promocode,)
    )
    conn.commit()


# Показать доступные промокоды
@dp.callback_query(F.data == "show_promocodes")
async def handle_show_promocodes(callback: CallbackQuery):
    # Кнопки для управления промокодами
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(text="Создать промокод", callback_data="create_promocode"))
    builder.add(InlineKeyboardButton(text="Удалить промокод", callback_data="delete_promocode"))

    cursor.execute(
        "SELECT promocode, max_activations, current_activations, bonus, promocode_type "
        "FROM promocodes WHERE max_activations > current_activations"
    )
    promocodes = cursor.fetchall()

    if not promocodes:
        await callback.message.edit_text("Активных промокодов нет.", reply_markup=builder.as_markup(),
                                         parse_mode="HTML")
        await callback.answer()
        return

    # Формируем вывод для каждого промокода
    output = []
    for code, max_act, curr_act, bonus, type_id in promocodes:
        emoji = "🎲" if type_id == 2 else "🍼"
        output.append(
            f"<b>🔑 Код: </b><code>{code}</code> — Бонус: <b>{bonus} {emoji}</b>, Использовано: <b>{curr_act}/{max_act}</b>")

    await callback.message.edit_text("\n".join(output), reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()


class PromoCreateStates(StatesGroup):
    waiting_for_code = State()
    waiting_for_bonus = State()
    waiting_for_max_activations = State()
    waiting_for_type = State()  # Новое состояние для выбора типа промокода


@dp.callback_query(F.data == "create_promocode")
async def start_create_promocode(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("Введите название промокода:")
    await state.set_state(PromoCreateStates.waiting_for_code)
    await callback.answer()


@dp.message(PromoCreateStates.waiting_for_code)
async def get_code(message: types.Message, state: FSMContext):
    await state.update_data(promocode=message.text.strip())
    await message.answer("Введите бонус (число):")
    await state.set_state(PromoCreateStates.waiting_for_bonus)


@dp.message(PromoCreateStates.waiting_for_bonus)
async def get_bonus(message: types.Message, state: FSMContext):
    try:
        bonus = int(message.text.strip())
    except ValueError:
        await message.answer("Пожалуйста, введите число для бонуса.")
        return
    await state.update_data(bonus=bonus)
    await message.answer("Введите максимальное количество активаций (число):")
    await state.set_state(PromoCreateStates.waiting_for_max_activations)


@dp.message(PromoCreateStates.waiting_for_max_activations)
async def get_max_activations(message: types.Message, state: FSMContext):
    try:
        max_activations = int(message.text.strip())
    except ValueError:
        await message.answer("Пожалуйста, введите число для максимальных активаций.")
        return
    await state.update_data(max_activations=max_activations)
    await message.answer("Выберите тип промокода:\n1 — Пополнение баланса\n2 — Бесплатные вращения")
    await state.set_state(PromoCreateStates.waiting_for_type)  # Переход в новое состояние


@dp.message(PromoCreateStates.waiting_for_type)
async def get_promocode_type(message: types.Message, state: FSMContext):
    try:
        promocode_type = int(message.text.strip())
        if promocode_type not in [1, 2]:
            raise ValueError
    except ValueError:
        await message.answer("Неверный тип промокода. Выберите 1 или 2.")
        return
    await state.update_data(promocode_type=promocode_type)
    data = await state.get_data()
    promocode = data['promocode']
    bonus = data['bonus']
    max_activations = data['max_activations']
    promocode_type = str(data['promocode_type'])

    cursor.execute(
        "INSERT INTO promocodes (promocode, max_activations, bonus, promocode_type) VALUES (?, ?, ?, ?)",
        (promocode, max_activations, bonus, promocode_type)
    )
    conn.commit()

    await message.answer(
        f"Промокод '{promocode}' успешно создан!\nТип: {promocode_type}, Бонус: {bonus}, Макс. активаций: {max_activations}")
    await state.clear()


@dp.callback_query(F.data == "delete_promocode")
async def handle_delete_promocode(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("Введите название промокода для удаления:")
    await state.set_state(DeletePromoStates.waiting_for_code)
    await callback.answer()


# Создаем состояние для удаления
class DeletePromoStates(StatesGroup):
    waiting_for_code = State()


@dp.message(DeletePromoStates.waiting_for_code)
async def delete_promocode(message: types.Message, state: FSMContext):
    promocode = message.text.strip()
    cursor.execute("DELETE FROM promocodes WHERE promocode = ?", (promocode,))
    conn.commit()
    if cursor.rowcount > 0:
        await message.answer(f"Промокод '{promocode}' успешно удален.")
    else:
        await message.answer(f"Промокод '{promocode}' не найден.")
    await state.clear()


@dp.callback_query(F.data == "add_balance")
async def handle_add_balance(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Доступ запрещен.")
        return
    await callback.message.edit_text("Введите ID пользователя, которому хотите начислить баланс:")
    await state.set_state(BalanceStates.waiting_for_user_id)
    await callback.answer()


@dp.message(BalanceStates.waiting_for_user_id)
async def process_user_id(message: types.Message, state: FSMContext):
    user_id = message.text.strip()
    if not await user_can_receive_messages(user_id):
        await message.answer("Пользователь не найден или заблокировал бота.")
        await state.clear()
        return
    await state.update_data(user_id=user_id)
    await message.answer("Введите сумму (доступные суммы: 100, 250, 500, 750, 1000, 2500, 5000):")
    await state.set_state(BalanceStates.waiting_for_amount)


@dp.message(BalanceStates.waiting_for_amount)
async def process_amount(message: types.Message, state: FSMContext):
    try:
        amount = int(message.text.strip())
    except ValueError:
        await message.answer("Неверная сумма. Попробуйте снова.")
        return

    if amount == 0:
        await message.answer("Сумма не может быть нулевой. Попробуйте снова.")
        return

    data = await state.get_data()
    user_id = data['user_id']

    # Проверяем, есть ли сумма в словаре
    if abs(amount) in products_and_prices:
        price = int(products_and_prices[abs(amount)]['price'])
        use_price = True
    else:
        price = 0
        use_price = False

    # Получение текущего времени окончания премиума и языка пользователя
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    if result is None:
        await state.clear()
        return
    current_language = result

    # Обновляем баланс
    if amount > 0:
        xp = amount // 15
        cursor.execute(
            "UPDATE users SET balance = balance + ?, xp = xp + ?  WHERE user_id = ?",
            (amount, xp, user_id)
        )
        cursor.execute(
            "UPDATE users SET total_deposits = total_deposits + ? WHERE user_id = ?",
            (price, user_id)
        )
        texts = {
            'ru': f"<b>✅ Успешное пополнение!\n\nНа Ваш баланс зачислено {amount} 🍼</b>",
            'en': f"<b>✅ Successful deposit!\n\nYour balance has been credited with {amount} 🍼</b>"
        }
    else:
        cursor.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (abs(amount), user_id)
        )
        # Не меняем total_deposits при отрицательной сумме
        message_text = None  # Не отправляем сообщение о пополнении

    conn.commit()
    await sync_user_level(user_id)
    await sync_user_xp(user_id)

    # Получаем язык пользователя
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'

    # Отправляем сообщение только при пополнении
    if texts:
        await bot.send_message(user_id, texts[current_language], parse_mode='HTML',
                               reply_markup=await create_thanks_keyboard(current_language))
        await message.answer(f"Баланс успешно обновлен у пользователя {user_id}. Сумма: {amount}.")
    else:
        # При снятии баланса — сообщение не отправляем
        await message.answer(f"Баланс пользователя {user_id} успешно обновлен (снятие).")

    await state.clear()


router = Router()


class PremiumStates(StatesGroup):
    waiting_for_user_id = State()
    waiting_for_days = State()


# Проверка, есть ли пользователь в базе
async def user_can_receive_messages(user_id):
    cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    return result is not None


@dp.callback_query(F.data == "add_premium")
async def handle_add_premium(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Доступ запрещен.")
        return
    await callback.message.edit_text("Введите ID пользователя, которому хотите начислить премиум:")
    await state.set_state(PremiumStates.waiting_for_user_id)
    await callback.answer()


# Обработка ввода ID пользователя
@router.message(PremiumStates.waiting_for_user_id)
async def process_user_id_for_premium(message: types.Message, state: FSMContext):
    user_id_str = message.text.strip()
    if not user_id_str.isdigit():
        await message.answer("Введите корректный числовой ID пользователя.")
        return
    user_id = int(user_id_str)

    # Проверка, существует ли пользователь
    if not await user_can_receive_messages(user_id):
        await message.answer("Пользователь не найден или заблокировал бота.")
        await state.clear()
        return

    await state.update_data(user_id=user_id)
    await message.answer("Введите количество дней премиума")
    await state.set_state(PremiumStates.waiting_for_days)


# Обработка ввода количества дней премиума
@router.message(PremiumStates.waiting_for_days)
async def process_premium_days(message: types.Message, state: FSMContext):
    days_str = message.text.strip()
    valid_days = ['1', '7', '30', '90']  # Используем строки, поскольку ожидаем ввод строковых значений
    if days_str not in valid_days:
        await message.answer("Неверное количество дней. Выберите из доступных: 7, 30, 90.")
        return

    data = await state.get_data()
    user_id = data['user_id']
    now = datetime.now()

    # Получение текущего времени окончания премиума и языка пользователя
    cursor.execute("SELECT premium_days, language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    if result is None:
        await message.answer("Пользователь не найден.")
        await state.clear()
        return
    premium_end_str, current_language = result
    premium_end = datetime.fromisoformat(premium_end_str) if premium_end_str else None

    # Расчет нового времени окончания премиума
    if premium_end and now < premium_end:
        new_premium_end = premium_end + timedelta(days=int(days_str))  # Преобразование строки в целое число
    else:
        new_premium_end = now + timedelta(days=int(days_str))

    new_premium_end_str = new_premium_end.strftime('%Y-%m-%d %H:%M:%S')

    # Определение цены премиальной подписки
    price = int(premium_subscriptions[days_str]['price'])

    xp = price / 15
    cursor.execute(
        "UPDATE users SET xp = xp + ?  WHERE user_id = ?",
        (xp, user_id)
    )

    # Обновляем данные в базе
    cursor.execute("UPDATE users SET premium_days = ?, total_deposits = total_deposits + ?, xp = xp + ? WHERE user_id = ?",
                   (new_premium_end_str, price, xp, user_id))
    conn.commit()
    await sync_user_level(user_id)
    await sync_user_xp(user_id)

    # Отправка сообщения пользователю
    texts = {
        'ru': f"<b>✅ Успешное пополнение!\n\n⚜️ Вы получили {days_str} дней премиума</b>",
        'en': f"<b>✅ Successful Deposit!\n\n⚜️ You have received {days_str} premium days</b>"
    }
    try:
        await bot.send_message(user_id, texts[current_language], parse_mode='HTML',
                               reply_markup=await create_thanks_keyboard(current_language))
        await message.answer(
            f"Премиум дни успешно начислены пользователю {user_id}. Количество: {days_str}. Цена: {price}.")
    except Exception as e:
        await message.answer(f"Не удалось отправить сообщение пользователю: {e}")
    finally:
        await state.clear()


# Подключение роутера к диспетчеру
dp.include_router(router)


# Определяем состояния
class ContentStates(StatesGroup):
    waiting_for_user_id = State()
    waiting_for_content_amount = State()
    waiting_for_photo_count = State()
    waiting_for_video_count = State()


class TaskStates(StatesGroup):
    waiting_for_user_id = State()
    waiting_for_task_number = State()
    waiting_for_amount = State()


# Состояния
class WithdrawStates(StatesGroup):
    waiting_amount = State()
    waiting_link = State()


# Обработчик для кнопки "Начислить за контент"
@dp.callback_query(F.data == "content")
async def handle_add_content_callback(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Доступ запрещен.")
        return
    await callback.message.edit_text("Введите ID пользователя, которому хотите начислить баланс за контент:")
    await state.set_state(ContentStates.waiting_for_user_id)
    await callback.answer()


# Обработчик для кнопки "Начислить за задания"
@dp.callback_query(F.data == "task")
async def handle_add_task_callback(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Доступ запрещен.")
        return
    await callback.message.edit_text("Введите ID пользователя, которому хотите начислить за задание:")
    await state.set_state(TaskStates.waiting_for_user_id)
    await callback.answer()


# Обработка ввода ID пользователя для контента
@dp.message(ContentStates.waiting_for_user_id)
async def process_user_id_for_content(message, state: FSMContext):
    user_id = message.text
    if not await user_can_receive_messages(user_id):
        await message.answer("Пользователь не найден или заблокировал бота.")
        await state.clear()
        return
    await state.update_data(user_id=user_id)
    await message.answer("Введите сумму начисления (например, 100):")
    await state.set_state(ContentStates.waiting_for_content_amount)


# Обработка суммы за контент
@dp.message(ContentStates.waiting_for_content_amount)
async def process_content_amount(message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Неверная сумма. Попробуйте снова.")
        return
    amount = int(message.text)
    data = await state.get_data()
    user_id = data['user_id']
    await state.update_data(amount=amount)
    await message.answer("Введите количество фото:")
    await state.set_state(ContentStates.waiting_for_photo_count)


# Обработка количества фото
@dp.message(ContentStates.waiting_for_photo_count)
async def process_photo_count(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Неверное количество фото. Попробуйте снова.")
        return
    photo_count = int(message.text)
    await state.update_data(photo_count=photo_count)  # Корректно сохраняем фото
    await message.answer("Введите количество видео:")
    await state.set_state(ContentStates.waiting_for_video_count)


# Обработка количества видео
@dp.message(ContentStates.waiting_for_video_count)
async def process_video_count(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Неверное количество видео. Попробуйте снова.")
        return
    video_count = int(message.text)
    data = await state.get_data()  # Сначала получаем всё состояние
    user_id = data['user_id']  # Извлекаем необходимые данные
    amount = data['amount']
    photo_count = data['photo_count']  # Теперь фото присутствуют

    # Проверка пользователя
    if not await user_can_receive_messages(user_id):
        await message.answer("Пользователь не найден или заблокировал бота.")
        await state.finish()
        return

    # Обновляем баланс
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()

    # Получаем язык пользователя
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'

    # Формируем сообщение
    texts = {
        'ru': f"<b>✅ Мы проверили ваш контент!\n\nВам начислено {amount} 🍼 на баланс за {photo_count} фото и {video_count} видео</b>",
        'en': f"<b>✅ We have checked your content!\n\nWe have credited {amount} 🍼 to the balance for {photo_count} photos and {video_count} videos</b>"
    }
    thanks_button = await create_thanks_keyboard(current_language)
    try:
        await bot.send_message(user_id, texts[current_language], parse_mode='HTML', reply_markup=thanks_button)
    except Exception as e:
        await bot.send_message(ADMIN_ID, f"Не удалось отправить сообщение пользователю {user_id}. Ошибка: {e}")

    await message.answer(f"Баланс успешно начислен пользователю {user_id}.", reply_markup=None)
    await state.clear()


@router.message(TaskStates.waiting_for_user_id)
async def process_user_id(message: Message, state: FSMContext):
    """Проверяет введённый ID пользователя и запрашивает номер задания."""
    user_id = message.text.strip()
    if not user_id.isdigit():  # Проверка корректности ввода
        await message.answer("Некорректный ID пользователя! Пожалуйста, попробуйте ещё раз ввести числовой ID.")
        return
    await state.update_data(user_id=int(user_id))  # Сохраняем полученный ID
    await state.set_state(TaskStates.waiting_for_task_number)
    await message.answer("Введите номер задания:")


@router.message(TaskStates.waiting_for_task_number)
async def process_task_number(message: Message, state: FSMContext):
    """Получает номер задания и запрашивает сумму начисления."""
    task_number = message.text.strip()
    if not task_number.isdigit():  # Проверка корректности номера задания
        await message.answer("Некорректный номер задания! Пожалуйста, укажите число.")
        return
    await state.update_data(task_number=int(task_number))  # Сохраняем номер задания
    await state.set_state(TaskStates.waiting_for_amount)
    await message.answer("Введите сумму начисления (например, 100):")


@router.message(TaskStates.waiting_for_amount)
async def process_amount_and_finish(message: Message, state: FSMContext):
    """Заключительный этап: получение суммы и завершение начисления баланса."""
    amount_text = message.text.strip()
    if not amount_text.isdigit():  # Проверка корректности суммы
        await message.answer("Сумма должна быть числом! Укажите правильную сумму.")
        return
    amount = int(amount_text)
    data = await state.get_data()
    user_id = data.get("user_id")
    task_number = data.get("task_number")

    # Обновляем баланс
    cursor.execute("UPDATE users SET balance = balance + ?, xp = xp + 2 WHERE user_id = ?", (amount, user_id))
    conn.commit()

    # Определяем язык пользователя
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'  # По умолчанию русский язык
    thanks_button = await create_thanks_keyboard(current_language)
    # Формирование текста уведомления
    texts = {
        'ru': f"<b>✅ Задание №{task_number} выполнено!\n\nВы получили +{amount} 🍼 и +2 EXP</b>",
        'en': f"<b>✅ Task #{task_number} completed!\n\nYou received +{amount} 🍼 and +2 EXP</b>"
    }

    # Отправляем уведомление пользователю
    try:
        await bot.send_message(user_id, texts[current_language], parse_mode='HTML', reply_markup=thanks_button)
    except Exception as e:
        await message.answer(f"Не удалось отправить уведомление пользователю с ID {user_id}: ошибка {e}")
        return

    # Завершаем работу
    await state.clear()
    await message.answer(
        f"Задание №{task_number} было успешно оплачено пользователю с ID {user_id}. Баланс увеличен на {amount} 🍼.")


@dp.message(Command('dice'))
async def create_dice_promo_code(message):
    # Проверка на администраторский доступ
    if message.from_user.id != 8111703869:  # Замените ADMIN_ID на ваш ID
        await bot.send_message(message.chat.id, "У вас нет прав для использования этой команды.")
        return
    await bot.send_message(message.chat.id,
                           "Выберите тип промокода:\n1. Баланс\n2. Бесплатные открытия\nНапишите номер (1 или 2):")
    bot.register_next_step_handler(message, process_promocode_type)


async def process_promocode_type(message):
    promocode_type = message.text.strip()
    if promocode_type not in ["1", "2"]:
        await bot.send_message(message.chat.id, "Неверный выбор. Пожалуйста, выберите 1 или 2.")
        return
    await bot.send_message(message.chat.id, "Введите название промокода:")
    bot.register_next_step_handler(message, lambda msg: process_dice_promocode_name(msg, promocode_type))


async def process_dice_promocode_name(message, promocode_type):
    promocode = message.text
    await bot.send_message(message.chat.id, "Введите максимальное количество активаций:")
    bot.register_next_step_handler(message, lambda msg: process_dice_max_activations(msg, promocode, promocode_type))


async def process_dice_max_activations(message, promocode, promocode_type):
    if not message.text.isdigit():
        await bot.send_message(message.chat.id, "Неверное количество активаций. Попробуйте снова.")
        bot.register_next_step_handler(message,
                                       lambda msg: process_dice_max_activations(msg, promocode, promocode_type))
        return
    max_activations = int(message.text)
    if promocode_type == "1":
        await bot.send_message(message.chat.id, "Введите сумму пополнения баланса:")
    elif promocode_type == "2":
        await bot.send_message(message.chat.id, "Введите количество бесплатных открытий, которые нужно начислить:")
    bot.register_next_step_handler(message,
                                   lambda msg: process_bonus_amount(msg, promocode, max_activations, promocode_type))


async def process_bonus_amount(message, promocode, max_activations, promocode_type):
    if not message.text.isdigit():
        await bot.send_message(message.chat.id, "Неверная сумма. Попробуйте снова.")
        bot.register_next_step_handler(message, lambda msg: process_bonus_amount(msg, promocode, max_activations,
                                                                                 promocode_type))
        return
    bonus = int(message.text)
    current_activations = 0
    print(
        f"[DEBUG] Создание промокода: {promocode}, макс активаций: {max_activations}, бонус: {bonus}, тип: {promocode_type}")
    if await create_promocode(promocode, max_activations, current_activations, bonus, promocode_type):
        if promocode_type == "1":
            response_message = f"<b>Промокод <code>{promocode}</code> успешно создан c максимальными активациями: {max_activations} и бонусом: {bonus} 🍼</b>"
        else:
            response_message = f"<b>Промокод <code>{promocode}</code> успешно создан с максимальными активациями: {max_activations} и бонусом: {bonus} бесплатных открытий 🆓</b>"

        await bot.send_message(message.chat.id, response_message, parse_mode='HTML')
    else:
        await bot.send_message(message.chat.id, f"Промокод '{promocode}' уже существует.")


async def get_promocode_state(user_id):
    cursor.execute("SELECT promocode_state FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    return result[0] if result else None


async def update_promocode_state(user_id, state):
    cursor.execute("UPDATE users SET promocode_state = ? WHERE user_id = ?", (state, user_id))
    conn.commit()


@dp.callback_query(lambda call: call.data == 'promocode_button')
async def handle_promocode_button(call):
    user_id = call.from_user.id
    try:
        cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
        language_result = cursor.fetchone()
        current_language = language_result[0] if language_result and language_result[0] else 'ru'
        back = await create_back3_keyboard(current_language)
        if current_language == 'ru':
            text = "<b>✅ Активация кода\n\nℹ️ Пришлите промокод, который хотите активировать</b>"
        else:
            text = "<b>✅ Code activation\n\nℹ️ Send the promo code you want to activate</b>"
        await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=text,
                                    reply_markup=back, parse_mode='HTML')
        message_id = str(call.message.message_id)
        await update_promocode_state(user_id, f"msgid:{message_id}")
        await bot.answer_callback_query(call.id)
    except Exception as e:
        print(f"Error in handle_promocode_button: {e}")


class PromocodeStateFilter(BaseFilter):
    async def __call__(self, event: Message, data=None):
        state_value = await get_promocode_state(event.from_user.id)
        if state_value is not None:
            return state_value.startswith('msgid:')
        else:
            return False


@dp.message(PromocodeStateFilter())
async def activate_promocode(message):
    promocode = message.text.strip()
    user_id = message.from_user.id
    try:
        cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
        language_result = cursor.fetchone()
        current_language = language_result[0] if language_result and language_result[0] else 'ru'
        back = await create_back_keyboard(current_language)
        promocode_state = await get_promocode_state(user_id)
        message_id_to_delete = int(promocode_state[6:]) if promocode_state and promocode_state.startswith(
            "msgid:") else None
        cursor.execute(
            "SELECT max_activations, current_activations, bonus, promocode_type FROM promocodes WHERE promocode = ?",
            (promocode,))
        promocode_data = cursor.fetchone()
        if promocode_data:
            max_activations, current_activations, bonus, promocode_type = promocode_data
            if current_activations < max_activations:
                cursor.execute("SELECT promocode FROM user_promocodes WHERE user_id = ? AND promocode = ?",
                               (user_id, promocode))
                activated_promocode = cursor.fetchone()
                if activated_promocode:
                    response_message = "<b>❌ Вы уже активировали этот промокод</b>" if current_language == 'ru' else "<b>❌ You have already activated this promo code</b>"
                    await bot.send_message(message.chat.id, response_message, reply_markup=back, parse_mode='HTML')
                    await update_promocode_state(user_id, None)
                    return
                cursor.execute(
                    "UPDATE promocodes SET current_activations = current_activations + 1 WHERE promocode = ?",
                    (promocode,))
                if promocode_type == "1":
                    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bonus, user_id))
                    response_message = f"<b>✅ Промокод активирован!\n\n🎁 Вы получили: +{bonus} 🍼</b>" if current_language == 'ru' else f"<b>🎁 Promo code activated successfully!\n\nYou received: +{bonus} 🍼</b>"
                else:
                    cursor.execute("UPDATE users SET free_dice = free_dice + ? WHERE user_id = ?", (bonus, user_id))
                    response_message = f"<b>✅ Промокод активирован!\n\n🎁 Вы получили: +{bonus} бесплатных открытий 🎲\n(📦 Кейс: 🥛 Стакан молока)</b>" if current_language == 'ru' else f"<b>🎁 Promo code activated successfully!\n\n🆓 You received: +{bonus} free openings 🎲</b>"

                cursor.execute("INSERT INTO user_promocodes (user_id, promocode) VALUES (?, ?)", (user_id, promocode))
                await bot.send_message(message.chat.id, response_message, reply_markup=back, parse_mode='HTML')

            else:
                response_message = "<b>⛔️ Достигнут лимит активаций</b>" if current_language == 'ru' else "<b>⛔️ Activation limit reached</b>"
                await bot.send_message(message.chat.id, response_message, reply_markup=back, parse_mode='HTML')
        else:
            response_message = "<b>❌ Промокод не найден</b>" if current_language == 'ru' else "<b>❌ Promo code not found</b>"
            await bot.send_message(message.chat.id, response_message, reply_markup=back, parse_mode='HTML')
        await update_promocode_state(user_id, None)
    except Exception as e:
        print(f"Error in activate_promocode: {e}")
        await update_promocode_state(user_id, None)


@dp.callback_query(lambda call: call.data == 'thanks_button')
async def handle_thanks_button(call):
    try:
        await bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception as e:
        print(f"error deleting message: {e}")


async def create_connection():
    try:
        conn = await aiosqlite.connect(DB_PATH)
        return conn
    except Exception as e:
        print(f"Ошибка подключения к базе данных: {e}")
        return None


async def set_user_balance(user_id, balance):
    conn = await create_connection()
    if conn is None:
        raise RuntimeError("Не удалось подключиться к базе данных.")
    try:
        await conn.execute('UPDATE users SET balance=? WHERE user_id=?', (balance, user_id))
        await conn.commit()
    finally:
        await conn.close()


@dp.callback_query(lambda call: call.data == 'language_button')
async def handle_language_change(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    new_language = 'en' if current_language == 'ru' else 'ru'
    cursor.execute("UPDATE users SET language = ? WHERE user_id = ?", (new_language, user_id))
    conn.commit()
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    updated_language = cursor.fetchone()[0]
    assert updated_language == new_language, f"Language update failed for user {user_id}"
    cursor.execute("SELECT balance, invited_count, premium_days FROM users WHERE user_id = ?", (user_id,))
    balance, invited_count, premium_days = cursor.fetchone()
    localized_strings = {
        'ru': {
            'title': "👤 Ваш профиль -",
            'level': "🏵 Уровень —",
            'id': "🔑 ID:",
            'balance': "💸 Баланс:",
            'premium': "⚜️ Премиум:",
            'invited': "💙 Приглашено реф-ов:",
            'earned': "💰 Заработано с реф-ов:",
            'active': "Активен",
            'inactive': "Отсутствует",
        },
        'en': {
            'title': "👤 Your Profile -",
            'level': "🏵 level —",
            'id': "🔑 ID:",
            'balance': "💸 Balance:",
            'premium': "⚜️ Premium:",
            'invited': "💙 Referrals Invited:",
            'earned': "💰 Earned from Referrals:",
            'active': "Active",
            'inactive': "Inactive",
        }
    }
    lang_texts = localized_strings[new_language]
    username = call.from_user.username
    first_name = call.from_user.first_name
    profile_link = f"<a href=\"tg://user?id={user_id}\">{first_name}</a>" if username else first_name
    from datetime import datetime
    premium_active = False
    if premium_days:
        today = datetime.now().strftime("%Y-%m-%d")
        premium_active = today <= premium_days
    premium_status = lang_texts['active'] if premium_active else lang_texts['inactive']

    cursor.execute("""
        SELECT level, xp
        FROM users WHERE user_id = ?
    """, (user_id,))
    result = cursor.fetchone()

    if not result:
        return

    level, xp = result

    next_level = level + 1
    next_required_xp = LEVEL_REQUIREMENTS.get(next_level)

    if next_required_xp:
        xp_to_next = max(next_required_xp - xp, 0)
        progress_text = f"[{xp}/{next_required_xp} EXP]"
    else:
        progress_text = f"[{xp} EXP]"

    message_text = (
        f"<b>{lang_texts['title']} {profile_link}</b>\n\n"
        f"<b>{lang_texts['level']} {level} {progress_text}</b>\n\n"
        f"<b>{lang_texts['id']}</b> <code>{user_id}</code>\n"
        f"<b>{lang_texts['balance']}</b> {balance} 🍼\n"
        f"<b>{lang_texts['premium']}</b> {premium_status}\n\n"
        f"<b>{lang_texts['invited']}</b> {invited_count}\n"
        f"<b>{lang_texts['earned']}</b> {invited_count * 12} 🍼"
    )
    keyboard = await create_profile_keyboard(new_language)
    try:
        await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                    reply_markup=keyboard, parse_mode='HTML', disable_web_page_preview=True)
    except Exception as e:
        print(f"Error updating interface: {e}")


async def create_language_keyboard() -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text='🇷🇺 Русский', callback_data='language_ru'),
            InlineKeyboardButton(text='🇺🇸 English', callback_data='language_en')
        ]
    ])
    return keyboard


async def reset_button_states(user_id: int) -> None:
    cursor.execute("UPDATE users SET button_states=NULL WHERE user_id=?;", (user_id,))
    conn.commit()


@dp.message(Command('start'))
async def start(message: types.Message):
    user_id = message.from_user.id
    try:
        await reset_button_states(user_id)
        await update_promocode_state(user_id, None)
        cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        referrer_id = None
        parts = message.text.split()

        if len(parts) > 1:
            try:
                referrer_id = int(parts[1])
                if referrer_id == user_id:
                    referrer_id = None
            except ValueError:
                referrer_id = None
        if result is None:
            username = message.from_user.username or "None"

            cursor.execute(
                """
                INSERT INTO users (
                    user_id,
                    referrer_id,
                    balance,
                    username,
                    created_at
                )
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (user_id, referrer_id, 15, username)
            )
            conn.commit()

            await bot.send_message(
                message.chat.id,
                "<b>Выберите язык / Choose a language</b>",
                reply_markup=await create_language_keyboard(),
                parse_mode='HTML'
            )
        else:
            language = result[0]
            if language and language.startswith("msgid:"):
                language = None
            if language in ['en', 'ru']:
                await send_menu(language, message.chat.id, user_id)
            else:
                await bot.send_message(message.chat.id, "<b>Выберите язык / Choose a language</b>",
                                       reply_markup=await create_language_keyboard(), parse_mode='HTML')
    except Exception as e:
        logging.error(f"Ошибка в start команде: {e}")


@dp.callback_query(lambda call: call.data.startswith('language_'))
async def choose_language(call: types.CallbackQuery):
    user_id = call.from_user.id
    language_code = call.data.replace('language_', '')
    try:
        cursor.execute("UPDATE users SET language = ? WHERE user_id = ?", (language_code, user_id))
        conn.commit()
        await bot.delete_message(chat_id=call.message.chat.id, message_id=call.message.message_id)
        await call.answer("✅")
        # Проверяем, есть ли у пользователя referrer_id
        cursor.execute("SELECT referrer_id FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result and result[0]:
            referrer_id = result[0]
            # Обрабатываем реферала
            await process_referral(user_id, referrer_id)
        await send_menu(language_code, call.message.chat.id, user_id)
    except sqlite3.Error as e:
        logging.error(f"Ошибка при выборе языка: {e}")


@dp.callback_query(lambda call: call.data == 'main_menu')
async def main_menu(call: types.CallbackQuery):
    user_id = call.from_user.id
    try:
        cursor.execute("SELECT language, referrer_id FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result:
            language = result[0] if result[0] else 'ru'
            referrer_id = result[1]
        else:
            language = 'ru'
            referrer_id = None
        # Убираем вызов process_referral
        await send_menu(language, call.message.chat.id, user_id)
        try:
            await bot.delete_message(chat_id=call.message.chat.id, message_id=call.message.message_id)
        except Exception as e:
            logging.error(f"Ошибка удаления сообщения 'Let's get started': {e}")
    except sqlite3.Error as e:
        logging.error(f"Ошибка при выполнении запроса к БД: {e}")
    except Exception as e:
        logging.error(f"Ошибка в main_menu: {e}")


async def send_menu(language: str, chat_id: int, user_id: int):
    menu_texts = {
        'ru': f"<b>🏠 Главное меню\n\n🔗 TG Канал: {TG_CHANNEL}\n\n👤 Поддержка: @{ADMIN_USERNAME} ㅤㅤㅤ</b>",
        'en': f"<b>🏠 Main Menu\n\n🔗 TG Channel: {TG_CHANNEL}\n\n👤 Support: @{ADMIN_USERNAME} ㅤㅤㅤ</b>"
    }
    menu_texts_pin = {
        'ru': f"<b>❗️ ЕСЛИ БОТ ЗАБЛОКИРОВАН ❗️\n\n🔗 TG Канал: {TG_CHANNEL}</b>\n\n<b>🤖 Поддержка: @{ADMIN_USERNAME}\n\n🔍 Найти бота - {Site}\n\n📌 Актуальный бот - @{PEREXOD}</b>\n\n<b><code>⚠️ Там Вы сможете найти бота после блокировки</code></b>",
        'en': f"<b>❗️ IF THE BOT IS BLOCKED ❗️\n\n🔗 TG Channel: {TG_CHANNEL}</b>\n\n<b>🤖 Support: @{ADMIN_USERNAME}\n\n🔍 Find bot - {Site}</b>\n\n📌 Working bot - @{PEREXOD}<b>\n\n<code>⚠️ There you can find the bot after being blocked</code></b>",
    }
    try:
        msg_pin = await bot.send_message(chat_id, text=menu_texts_pin[language], parse_mode='HTML',
                                         disable_web_page_preview=True)
        await bot.pin_chat_message(chat_id, msg_pin.message_id)
    except Exception as e:
        logging.error(f"Ошибка закрепления сообщения: {e}")
    try:
        main_keyboard = await create_main_keyboard(language)
        await bot.send_message(chat_id, text=menu_texts[language], reply_markup=main_keyboard, parse_mode='HTML')
    except Exception as e:
        logging.error(f"Ошибка отправки меню: {e}")


async def setup_bot_commands():
    command_list = [types.BotCommand(command="/start", description="Перезагрузить бота")]
    await bot.set_my_commands(command_list)
    await bot.set_chat_menu_button(menu_button=types.MenuButtonCommands(type="commands"))


try:
    cursor.execute("ALTER TABLE users ADD COLUMN level INTEGER DEFAULT 0")
except:
    pass

try:
    cursor.execute("ALTER TABLE users ADD COLUMN xp INTEGER DEFAULT 0")
except:
    pass


async def process_referral(user_id: int, referrer_id: int):
    if not referrer_id or referrer_id == user_id:
        return

    async with aiosqlite.connect('data/milkgram_users.db') as conn:
        async with conn.cursor() as cursor:
            try:
                # Проверяем, не зарегистрирован ли реферал раньше
                await cursor.execute("""
                    SELECT 1 FROM referrals
                    WHERE inviter_id = ? AND invited_id = ?
                """, (referrer_id, user_id))
                if await cursor.fetchone():
                    return

                # записываем реферала
                await cursor.execute("""
                    INSERT INTO referrals (inviter_id, invited_id)
                    VALUES (?, ?)
                """, (referrer_id, user_id))

                # Обновляем баланс и статистику реферера
                await cursor.execute("""
                    UPDATE users SET
                        balance = balance + 12,
                        xp = xp + 1,
                        invited_count = invited_count + 1
                    WHERE user_id = ?
                """, (referrer_id,))

                # Извлекаем уровень и опыт приглашающего пользователя
                await cursor.execute("""
                    SELECT level, xp, language, receive_invite_notifications
                    FROM users WHERE user_id = ?
                """, (referrer_id,))
                result = await cursor.fetchone()

                if not result:
                    return

                level, xp, lang, receive_notifications = result

                if not receive_notifications:
                    return


                texts = {
                    'ru': f"<b>✅ Новый реферал!\n\n🏵 Ваш уровень — {level} [{xp} EXP]\n\nВам начислено +12 🍼 и +1 EXP</b>",
                    'en': f"<b>✅ New referral!\n\n🏵 Your level — {level} [{xp} EXP]\n\nYou've been awarded +12 🍼 and +1 EXP</b>"
                }

                thanks = await create_thanks_keyboard(lang)

                await bot.send_message(
                    referrer_id,
                    texts.get(lang, texts['ru']),
                    parse_mode='HTML',
                    reply_markup=thanks
                )

                await conn.commit()

            except Exception:
                logging.exception("Ошибка в процессе обработки реферала.")


from decimal import Decimal, InvalidOperation


def fmt_mul(value) -> str:
    """
    Форматирует число:
    - дробные: 1.80 -> "1.8", 1.234 -> "1.234"
    - целые: сохраняем все цифры, без урезания нулей (180 -> "180", 1000 -> "1000")
    """
    try:
        s = str(value)
        # Проверяем, есть ли точка
        if '.' in s:
            # дробное число
            # убираем хвостовые нули после точки
            s = s.rstrip('0').rstrip('.')
            if s == '':
                s = '0'
        return s
    except Exception:
        return '0'


async def get_user_state(user_id):
    cursor.execute("SELECT user_state FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    return result[0] if result else None


async def update_user_state(user_id, state):
    cursor.execute("UPDATE users SET user_state = ? WHERE user_id = ?", (state, user_id))
    conn.commit()


from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


@dp.callback_query(lambda c: c.data == "games_button")
async def games_button_handler(callback_query: CallbackQuery):
    # подтверждаем получение колбека (убирает "часики" у пользователя)
    await callback_query.answer()

    # создаем кнопки
    buttons = [
        [
            InlineKeyboardButton(text="📦 Кейсы", callback_data="cases_button"),
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data="market_button"),
        ]
    ]

    # создаем клавиатуру
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    # отправляем сообщение в тот же чат, откуда пришёл callback
    chat_id = callback_query.message.chat.id
    message_id = callback_query.message.message_id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (callback_query.from_user.id,))
    balance = cursor.fetchone()
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id,
                                text=f"<b>🎲 Мини-игры\n\n💸 Баланс: {balance[0]} 🍼 ㅤㅤㅤㅤ</b>", reply_markup=kb,
                                parse_mode="HTML")


class MinesStates(StatesGroup):
    waiting_for_bet_amount = State()
    in_game = State()  # Добавим состояние для активной игры


class TowerStates(StatesGroup):
    waiting_for_tower_amount = State()
    in_tower = State()  # Добавим состояние для активной игры


multipliers = {
    2: [1.00, 1.02, 1.06, 1.13, 1.24, 1.38, 1.54, 1.73, 1.96, 2.24, 2.57, 2.98, 3.4, 4.05, 5.1, 6.23, 7.79, 10.02,
        13.36, 18.7, 28.05, 46.75, 93.5, 280.5],
    3: [1.00, 1.04, 1.13, 1.28, 1.42, 1.69, 2.02, 2.34, 2.96, 3.44, 4.03, 4.91, 6.52, 8.78, 11.03, 15.92, 21.6, 38.4,
        61.44, 107.53, 215.05, 537.63, 2150.5],
    4: [1.00, 1.06, 1.34, 1.62, 1.98, 2.44, 3.05, 3.87, 4.97, 6.5, 8.66, 11.82, 16.54, 23.89, 35.84, 56.32, 93.87,
        168.97, 337.94, 788.52, 2365.55, 11827.75],
    5: [1.00, 1.11, 1.28, 1.69, 2.14, 2.89, 3.77, 4.8, 6.03, 9.37, 13.54, 21.81, 34.6, 52.72, 107.53, 197.13, 394.26,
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

towermultipliers = {
    1: [1.14, 1.26, 1.41, 1.89, 2.35, 2.94, 3.69, 4.60, 5.75, 7.19],
    2: [1.35, 1.89, 2.58, 3.96, 5.92, 11.56, 22.6, 45.2, 76.64, 128],
    3: [1.86, 2.82, 7.08, 19.16, 51.36, 188.8, 471.2, 1200, 2960, 7360],
    4: [3.83, 14.28, 82.8, 482.4, 2400, 12000, 60000, 301600, 1520000, 7520000],
}

import asyncio
import random
from aiogram import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, Message
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

# Константы (оставлены как в вашем коде)
SYMBOLS = ["🍇", "🍉", "🍋", "🍒"]
WINNING_COMBINATIONS = {
    "777": 12,
    "BAR": 6,
    "🍋🍋🍋": 3,
    "🍇🍇🍇": 4
}
WINNING_DATA_VALUE = [64, 1, 43, 22]

SLOTS_AMOUNT_BUTTONS = [
    {"text": "5 🍼", "callback_data": "slot_amount_5"},
    {"text": "10 🍼", "callback_data": "slot_amount_10"},
    {"text": "25 🍼", "callback_data": "slot_amount_25"},
    {"text": "50 🍼", "callback_data": "slot_amount_50"},
    {"text": "100 🍼", "callback_data": "slot_amount_100"},
]


class SlotCustomAmountState(StatesGroup):
    ENTERING_AMOUNT = State()


def fmt(amount: float) -> str:
    """Форматирование: если число целое — без ".0", иначе — с двумя знаками после запятой."""
    try:
        if float(amount).is_integer():
            return str(int(round(float(amount))))
    except Exception:
        pass
    return f"{float(amount):.2f}"


@dp.message(SlotCustomAmountState.ENTERING_AMOUNT)
async def handle_slot_custom_amount_input(message: Message, state: FSMContext):
    """Обработка введённой пользователем суммы ставки.
    Валидируем, показываем клавиатуру и кнопки быстрого выбора.
    """
    text = message.text.strip()
    user_id = message.from_user.id
    data = await state.get_data()
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    # Попробуем распарсить число
    try:
        amount = round(float(text.replace(',', '.')), 2)
    except ValueError:
        await message.reply("<b>Некорректный формат суммы!</b>\n\nВведите целое или дробное число", parse_mode='HTML')
        return

    if amount <= 0:
        await message.reply("<b>❌ Сумма должна быть положительной!</b>\n\nПожалуйста, попробуйте снова",
                            parse_mode='HTML')
        return

    language = await get_current_language(user_id)
    back = create_back_keyboard(language)
    if amount > round(balance, 2):
        await message.reply("<b>❌ Недостаточно средств</b>", parse_mode='HTML', reply_markup=back)
        return

    # Формируем клавиатуру — сохраняем выбранную кнопку как кастомную сумму
    # Обновляем selected_button в state на callback_data, чтобы клавиатура отражала выбор
    custom_cb = f"slot_amount_{amount}"
    await state.update_data(selected_button=custom_cb)

    # Быстрые кнопки (те же тексты, но callback_data с корректными числовыми суффиксами)
    first_row = [
        InlineKeyboardButton(text="5 🍼", callback_data="slot_amount_5"),
        InlineKeyboardButton(text="10 🍼", callback_data="slot_amount_10"),
        InlineKeyboardButton(text="25 🍼", callback_data="slot_amount_25"),
        InlineKeyboardButton(text="50 🍼", callback_data="slot_amount_50"),
        InlineKeyboardButton(text="100 🍼", callback_data="slot_amount_100"),
    ]
    third_row = [InlineKeyboardButton(text="🚀 Поставить", callback_data=f"bet_{amount}")]
    fourth_row = [
        InlineKeyboardButton(text="⬅️ Назад", callback_data="games_back")
    ]

    new_keyboard = InlineKeyboardMarkup(inline_keyboard=[third_row, first_row, fourth_row])

    profit1 = amount * WINNING_COMBINATIONS["🍋🍋🍋"]
    profit2 = amount * WINNING_COMBINATIONS["🍇🍇🍇"]
    profit3 = amount * WINNING_COMBINATIONS["BAR"]
    profit4 = amount * WINNING_COMBINATIONS["777"]

    await message.answer(
        f"<b>🚀 Cумма ставки: {fmt(amount)} 🍼\n\n<blockquote>🤑 Выигрышные комбинации:\n\n"
        f"🍋🍋🍋 - {WINNING_COMBINATIONS['🍋🍋🍋']}x | {fmt(amount)} 🍼 ➞ {fmt(profit1)} 🍼\n"
        f"🍇🍇🍇 - {WINNING_COMBINATIONS['🍇🍇🍇']}x | {fmt(amount)} 🍼 ➞ {fmt(profit2)} 🍼\n"
        f"⬛️⬛️⬛ - {WINNING_COMBINATIONS['BAR']}x | {fmt(amount)} 🍼 ➞ {fmt(profit3)} 🍼\n"
        f"🎰🎰🎰 - {WINNING_COMBINATIONS['777']}x | {fmt(amount)} 🍼 ➞ {fmt(profit4)} 🍼</blockquote>\n\n"
        f"💰 Баланс: {fmt(balance)} 🍼</b>",
        reply_markup=new_keyboard, parse_mode='HTML'
    )

    # Снимаем состояние ввода
    await state.clear()


@dp.callback_query(lambda call: call.data == "back8")
async def begin_game1_slots(callback_query: types.CallbackQuery, state: FSMContext):
    """Возврат в меню слотов (сбрасываем выделение кастомной суммы)."""
    await state.update_data(selected_button=None)
    user_id = callback_query.from_user.id

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    current_display_balance = balance

    third_row = [
        InlineKeyboardButton(text="5 🍼", callback_data="slot_amount_5"),
        InlineKeyboardButton(text="10 🍼", callback_data="slot_amount_10"),
        InlineKeyboardButton(text="25 🍼", callback_data="slot_amount_25"),
        InlineKeyboardButton(text="50 🍼", callback_data="slot_amount_50"),
        InlineKeyboardButton(text="100 🍼", callback_data="slot_amount_100")
    ]
    fourth_row = [InlineKeyboardButton(text="Назад ⬅️", callback_data="games_back")]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[third_row, fourth_row])

    await callback_query.message.answer(
        f"<b>🎰 Cлоты - испытай удачу в классических слотах!\n\n"
        f"<blockquote>🤑 Выигрышные комбинации:\n\n"
        f"🍋🍋🍋 - 3x\n🍇🍇🍇 - 4x\n⬛️⬛️⬛ - 6x\n🎰🎰🎰  12x</blockquote>\n\n"
        f"🚀 Выберите сумму для игры\n<blockquote>ℹ️ Мин: 1 🍼. Макс.: 1000 🍼</blockquote>\n\n"
        f"💰 Баланс: {fmt(current_display_balance)}$</b>",
        reply_markup=keyboard, parse_mode='HTML'
    )
    await state.set_state(SlotCustomAmountState.ENTERING_AMOUNT)
    await callback_query.answer()


@dp.callback_query(lambda call: call.data == "slots")
async def begin_game_slots(callback_query: types.CallbackQuery, state: FSMContext):
    await state.set_state(SlotCustomAmountState.ENTERING_AMOUNT)
    data = await state.get_data()
    # гарантируем, что ключи есть (можно оставить или убрать)
    await state.update_data()

    user_id = callback_query.from_user.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    # Формируем кнопки и ставим ✅ на выбранную в state
    selected_button = data.get('selected_button')
    buttons = []
    for btn in SLOTS_AMOUNT_BUTTONS:
        text = btn['text']
        cb = btn['callback_data']
        if cb == selected_button:
            text = text + ' ✅'
        buttons.append(InlineKeyboardButton(text=text, callback_data=cb))

    third_row = buttons
    fourth_row = [InlineKeyboardButton(text="Назад ⬅️", callback_data="games_back")]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[third_row, fourth_row])

    text = (
        f"<b>🎰 Cлоты - испытай удачу в классических слотах!\n\n"
        f"<blockquote>🤑 Выигрышные комбинации:\n\n"
        f"🍋🍋🍋 - 3x\n🍇🍇🍇 - 4x\n⬛️⬛️⬛ - 6x\n🎰🎰🎰 - 12x</blockquote>\n\n"
        f"🚀 Выберите сумму для игры\n<blockquote>ℹ️ Мин: 1 🍼. Макс: 1000 🍼</blockquote>\n\n"
        f"💰 Баланс: {fmt(balance)} 🍼</b>"
    )

    try:
        # Редактируем текущее сообщение вместо отправки нового
        await callback_query.message.edit_text(text, reply_markup=keyboard, parse_mode='HTML')
    except Exception:
        # Резервный вариант — отправляем новое сообщение, если редактирование недоступно
        await callback_query.message.answer(text, reply_markup=keyboard, parse_mode='HTML')

    await callback_query.answer()


@dp.callback_query(lambda call: call.data.startswith("slot_amount_"))
async def choose_slot_amount(callback_query: CallbackQuery, state: FSMContext):
    """Выбор суммы через кнопки быстрых сумм или кастомную (callback_data может быть float).
    Логика выбора/снятия выделения корректно синхронизирована с state.selected_button.
    """
    # Извлекаем всё что идёт после префикса
    raw_amount_str = callback_query.data.split("slot_amount_")[1]
    try:
        amount = float(raw_amount_str)
    except ValueError:
        # Неправильный формат — игнорируем
        await callback_query.answer()
        return

    data = await state.get_data()
    user_id = callback_query.from_user.id

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    selected_button = data.get("selected_button", None)

    was_selected = (selected_button == callback_query.data)

    buttons = []
    for btn in SLOTS_AMOUNT_BUTTONS:
        emoji = ""
        if btn["callback_data"] == callback_query.data:
            if was_selected:
                emoji = ""
                selected_button = None
            else:
                emoji = " ✅"
                selected_button = btn["callback_data"]
        elif btn["callback_data"] == selected_button:
            emoji = " ✅"
        buttons.append((btn["text"] + emoji, btn["callback_data"]))

    first_row = [InlineKeyboardButton(text=t, callback_data=c) for t, c in buttons[:6]]

    third_row = [
        InlineKeyboardButton(text="🚀 Поставить", callback_data=f"bet_{amount}")] if selected_button is not None else []

    fourth_row = [InlineKeyboardButton(text="Назад ⬅️", callback_data="games_back")]

    new_keyboard = InlineKeyboardMarkup(inline_keyboard=[third_row, first_row, fourth_row])

    profit1 = amount * WINNING_COMBINATIONS['🍋🍋🍋']
    profit2 = amount * WINNING_COMBINATIONS['🍇🍇🍇']
    profit3 = amount * WINNING_COMBINATIONS['BAR']
    profit4 = amount * WINNING_COMBINATIONS['777']

    if was_selected:
        message_text = (
            f"<b>🎰 Cлоты - испытай удачу в классических слотах!\n\n"
            f"<blockquote>🤑 Выигрышные комбинации:\n\n"
            f"🍋🍋🍋 - {WINNING_COMBINATIONS['🍋🍋🍋']}x\n"
            f"🍇🍇🍇 - {WINNING_COMBINATIONS['🍇🍇🍇']}x\n"
            f"⬛️⬛️⬛ - {WINNING_COMBINATIONS['BAR']}x\n"
            f"🎰🎰🎰 - {WINNING_COMBINATIONS['777']}x</blockquote>\n\n"
            f"🚀 Выберите сумму для игры\n<blockquote>ℹ️ Мин: 1 🍼. Макс: 1000 🍼</blockquote>\n\n"
            f"💰 Баланс: {fmt(balance)} 🍼</b>"
        )
    else:
        message_text = (
            f"<b>🚀 Сумма ставки: {fmt(amount)} 🍼\n\n"
            f"<blockquote>🤑 Выигрышные комбинации:\n\n"
            f"🍋🍋🍋 - {WINNING_COMBINATIONS['🍋🍋🍋']}x | {fmt(amount)} 🍼 → {fmt(profit1)} 🍼\n"
            f"🍇🍇🍇 - {WINNING_COMBINATIONS['🍇🍇🍇']}x | {fmt(amount)} 🍼 → {fmt(profit2)} 🍼\n"
            f"⬛️⬛️⬛ - {WINNING_COMBINATIONS['BAR']}x | {fmt(amount)} 🍼 → {fmt(profit3)} 🍼\n"
            f"🎰🎰🎰 - {WINNING_COMBINATIONS['777']}x | {fmt(amount)} 🍼 → {fmt(profit4)} 🍼</blockquote>\n\n"
            f"💰 Баланс: {fmt(balance)} 🍼</b>"
        )

    await callback_query.message.edit_text(message_text, reply_markup=new_keyboard, parse_mode='HTML')
    await callback_query.answer()

    await state.update_data(selected_button=selected_button)


@dp.callback_query(lambda call: call.data.startswith("bet_"))
async def bet_confirmed(callback_query: CallbackQuery, state: FSMContext):
    """Подтверждение ставки — проверяем баланс и запускаем игру."""
    try:
        amount = float(callback_query.data.split("bet_")[1])
    except Exception:
        await callback_query.answer()
        return

    user_id = callback_query.from_user.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    if amount > balance:
        await callback_query.answer("Недостаточно средств для этой ставки!", show_alert=True)
        return

    await start_slot_game(callback_query, amount, user_id, state)


@dp.callback_query(lambda c: c.data == "spin_again")
async def handle_spin_again(callback_query: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    previous_amount = data.get('previous_amount')
    user_id = callback_query.from_user.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    if previous_amount is None:
        await callback_query.answer("Нет данных для повторной ставки.", show_alert=True)
        return
    amount = float(previous_amount)
    if amount > balance:
        await callback_query.answer("Ваш баланс недостаточен для повторной ставки.", show_alert=True)
        return
    await start_slot_game(callback_query, amount, user_id, state)


async def start_slot_game(callback_query: types.CallbackQuery, amount: float, user_id: int, state: FSMContext):
    """Запуск самой игры: бросок, определение выигрыша и обновление баланса."""
    chat_id = callback_query.message.chat.id
    await state.update_data(previous_amount=str(amount))

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    dice_message = await bot.send_dice(chat_id=chat_id, emoji="🎰")
    await asyncio.sleep(2)
    dice_value = dice_message.dice.value

    is_win = False
    multiplier = 0
    winning_combination = None

    if dice_value in WINNING_DATA_VALUE:
        index = WINNING_DATA_VALUE.index(dice_value)
        combo = list(WINNING_COMBINATIONS.keys())[index]
        multiplier = WINNING_COMBINATIONS[combo]
        is_win = True

    if is_win:
        win_amount = amount * multiplier
        profit = win_amount
        new_balance = balance + win_amount

        if dice_value == 1:
            winning_combination = "⬛️⬛️⬛️"
        elif dice_value == 64:
            winning_combination = "🎰🎰🎰"
        elif dice_value == 43:
            winning_combination = "🍋🍋🍋"
        elif dice_value == 22:
            winning_combination = "🍇🍇🍇"

        result_msg = (
            f"<b>❤️‍🩹 | Вы выиграли!</b>\n\n"
            f"<b>🎰 Выигрышное сочетание: {winning_combination}\n\n"
            f"🚀 Результат игры:\n<blockquote>✅ Победа (+{fmt(profit)} 🍼)</blockquote></b>\n\n"
            f"<b>💰 Баланс: {fmt(new_balance)} 🍼</b>"
        )
        await set_user_balance(user_id, new_balance)
    else:
        new_balance = balance - amount
        result_msg = (
            f"<b>💔 | Вы проиграли!</b>\n\n"
            f"<b>🎰 Увы, выигрышного сочетания не вышло</b>\n\n"
            f"<b>🚀 Результат игры:\n<blockquote>❌ Проигрыш ({fmt(amount)} 🍼)</blockquote></b>\n\n"
            f"<b>💰 Баланс: {fmt(new_balance)} 🍼</b>"
        )
        await set_user_balance(user_id, new_balance)

    await callback_query.message.answer(result_msg, reply_markup=get_spin_again_keyboard(), parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(lambda call: call.data == "show_menu")
async def handle_tower(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id

    # Сначала проверяем, активна ли сейчас игра в башне — если да, не даём открыть новое меню
    data = await state.get_data()
    if data.get("tower_active"):
        await callback_query.answer(
            "❗ Сначала завершите текущую игру в Башне",
            show_alert=True
        )
        return

    # Если игры в башне нет — сбрасываем текущее состояние FSM (waiting_for_tower_amount станет None)
    await state.clear()

    # Получаем баланс
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] is not None else 0.0

    message_text = (
        "<b>🗼Башня - Спускайся по башне увеличивая свой выигрыш!\n\n"
        "Введите сумму ставки, чтобы сыграть!</b>\n"
        "<blockquote>ℹ️ Мин: 1 🍼 Макс: 1000 🍼</blockquote>\n\n"
        f"<b>💰 Ваш баланс: {fmt_mul(balance)} 🍼</b>"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="5 🍼", callback_data="set_amount_to_game:5"),
                InlineKeyboardButton(text="10 🍼", callback_data="set_amount_to_game:10"),
                InlineKeyboardButton(text="25 🍼", callback_data="set_amount_to_game:25"),
                InlineKeyboardButton(text="50 🍼", callback_data="set_amount_to_game:50"),
                InlineKeyboardButton(text="100 🍼", callback_data="set_amount_to_game:100")
            ],
            [
                InlineKeyboardButton(text="⬅️ Назад", callback_data="games_back")
            ]
        ]
    )

    msg = await callback_query.message.edit_text(message_text, parse_mode="HTML", reply_markup=keyboard)
    await state.update_data(previous_message_id=msg.message_id)
    await state.update_data(current_mode="tower")  # Устанавливаем режим

    # Устанавливаем именно нужное состояние после очистки
    await state.set_state(TowerStates.waiting_for_tower_amount)

    # Сбрасываем пользовательские флаги кнопок (если есть)
    await reset_button_states(user_id)


def get_spin_again_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎰 Ещё раз!", callback_data="spin_again")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back8")]
    ])


@dp.callback_query(lambda call: call.data == "mines")
async def handle_mines(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (callback_query.from_user.id,))
    balance = cursor.fetchone()
    data = await state.get_data()

    message_text = (
        "<b>💣 Мины - Открывай клетки избегая бомб!\n\n"
        "Введите сумму ставки, чтобы сыграть!</b>\n"
        "<blockquote>ℹ️ Мин.: 1 🍼 Макс.: 1000 🍼</blockquote>\n\n"
        f"<b>💸 Баланс: {balance[0]} 🍼</b>"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="5 🍼", callback_data="set_amount_to_game:5"),
                InlineKeyboardButton(text="10 🍼", callback_data="set_amount_to_game:10"),
                InlineKeyboardButton(text="25 🍼", callback_data="set_amount_to_game:25"),
                InlineKeyboardButton(text="50 🍼", callback_data="set_amount_to_game:50"),
                InlineKeyboardButton(text="100 🍼", callback_data="set_amount_to_game:100"),
            ],
            [
                InlineKeyboardButton(text="⬅️ Назад", callback_data="games_back")
            ]
        ]
    )

    msg = await callback_query.message.edit_text(message_text, parse_mode="HTML", reply_markup=keyboard)
    await state.update_data(previous_message_id=msg.message_id)
    await state.update_data(current_mode="mines")  # Устанавливаем режим
    await state.set_state(MinesStates.waiting_for_bet_amount)


@dp.callback_query(lambda call: call.data == "tower")
async def handle_tower(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    # извлекаем значение balance из кортежа и приводим к float (или 0.0, если записи нет)
    balance = float(row[0]) if row and row[0] is not None else 0.0
    data = await state.get_data()

    message_text = (
        "<b>🗼Башня - Спускайся по башне увеличивая свой выигрыш!\n\n"
        "Введите сумму ставки, чтобы сыграть!</b>\n"
        "<blockquote>ℹ️ Мин: 1 🍼 Макс: 1000 🍼</blockquote>\n\n"
        f"<b>💰 Ваш баланс: {fmt_mul(balance)} 🍼</b>"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="5 🍼", callback_data="set_amount_to_game:5"),
                InlineKeyboardButton(text="10 🍼", callback_data="set_amount_to_game:10"),
                InlineKeyboardButton(text="25 🍼", callback_data="set_amount_to_game:25"),
                InlineKeyboardButton(text="50 🍼", callback_data="set_amount_to_game:50"),
                InlineKeyboardButton(text="100 🍼", callback_data="set_amount_to_game:100")
            ],
            [
                InlineKeyboardButton(text="⬅️ Назад", callback_data="games_back")
            ]
        ]
    )

    msg = await callback_query.message.edit_text(message_text, parse_mode="HTML", reply_markup=keyboard)
    await state.update_data(previous_message_id=msg.message_id)
    await state.update_data(current_mode="tower")  # Устанавливаем режим
    await state.set_state(TowerStates.waiting_for_tower_amount)


@dp.callback_query(lambda c: c.data == "games_back")
async def games_button_handler(callback_query: CallbackQuery, state: FSMContext):
    # подтверждаем получение колбека (убирает "часики" у пользователя)
    await callback_query.answer()

    # Сбрасываем текущее состояние FSM (waiting_for_tower_amount станет None)
    await state.clear()

    # создаем кнопки
    buttons = [
        [
            InlineKeyboardButton(text="📦 Кейсы", callback_data="cases_button"),
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data="market_button"),
        ]
    ]

    # создаем клавиатуру
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    # отправляем сообщение в тот же чат, откуда пришёл callback
    chat_id = callback_query.message.chat.id
    message_id = callback_query.message.message_id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (callback_query.from_user.id,))
    balance = cursor.fetchone()
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id,
                                text=f"<b>🎲 Мини-игры\n\n💸 Баланс: {balance[0]} 🍼 ㅤㅤㅤㅤ</b>", reply_markup=kb,
                                parse_mode="HTML")
    await reset_button_states(callback_query.from_user.id)


@dp.callback_query(lambda call: call.data.startswith("set_mines_"))
async def handle_set_mines(callback: types.CallbackQuery, state: FSMContext):
    try:

        mines = int(callback.data.split("_")[-1])
    except (IndexError, ValueError):
        await callback.answer("Некорректные данные о минных полях.")
        return

    await state.update_data(mine_count=mines)

    data = await state.get_data()

    amount = data.get("mine_bet_amount")
    if amount is None:
        amount = 1.0  # дефолтная ставка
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

    back_button = [InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}")]
    min_buttons.append(back_button)

    keyboard = InlineKeyboardMarkup(inline_keyboard=min_buttons)

    await bot.edit_message_text(
        chat_id=callback.message.chat.id,
        message_id=callback.message.message_id,
        text=(
            f"<b>💣 Выберите количество\n\n"
            f"Выбрано — {mines} 💣\n\n"
            f"🚀 Множители:\n<blockquote>{multipliers_str}</blockquote></b>"),
        reply_markup=keyboard, parse_mode='HTML'
    )


@dp.callback_query(lambda call: call.data.startswith("set_amount_to_game:"))
async def handle_fixed_amount(callback: types.CallbackQuery, state: FSMContext):
    amount_str = callback.data.split(":")[-1]
    amount = float(amount_str)

    await state.update_data(tower_bet_amount=amount)

    data = await state.get_data()
    mode = data.get("current_mode", None)
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (callback.from_user.id,))
    balance = cursor.fetchone()
    await state.update_data(
        dice_bet_amount=amount,
        mine_bet_amount=amount,
        tower_bet_amount=amount,
        current_balance=balance
    )

    if mode == "mines":
        await start_game_after_bet(callback.message, state)
    elif mode == "tower":
        await start_tower_after_bet_cb(callback, state)
    elif mode == "dice":
        # Редактируем сообщение и показываем кнопки "more", "less" и т.д.
        await handle_bet_type(callback, state)


import random
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Any


# Зависимости (должны быть определены в вашем проекте)
# from aiogram import types
# from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
# from aiogram.dispatcher import FSMContext
# dp, bot, cursor, towermultipliers, MinesStates должны быть импортированы/определены в проекте

# ---------- Хелперы для работы с числами (целые суммы в БД) ----------
def to_decimal(v: Any) -> Decimal:
    """Безопасно привести к Decimal, принимая str/float/int/list и т.д."""
    if v is None:
        return Decimal(0)
    if isinstance(v, (list, tuple)) and len(v) == 1:
        v = v[0]
    if isinstance(v, str):
        v = v.replace(',', '.').strip()
        if v == "":
            return Decimal(0)
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(0)


def round_to_int(d: Decimal) -> int:
    """Округление по правилу ROUND_HALF_UP до целого (int)."""
    try:
        return int(d.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    except Exception:
        # fallback
        return int(d.to_integral_value(rounding=ROUND_HALF_UP))


def fmt_int(v: Any) -> str:
    """Формат отображения целого значения (строка)."""
    return str(round_to_int(to_decimal(v)))


def fmt_mul(value) -> str:
    """
    Форматирует число:
    - дробные: 1.80 -> "1.8", 1.234 -> "1.234"
    - целые: сохраняем все цифры, без урезания нулей (180 -> "180", 1000 -> "1000")
    """
    try:
        s = str(value)
        # Проверяем, есть ли точка
        if '.' in s:
            # дробное число
            # убираем хвостовые нули после точки
            s = s.rstrip('0').rstrip('.')
            if s == '':
                s = '0'
        return s
    except Exception:
        return '0'


# Небольшая резервная реализация format_large_number (если в проекте её нет)
def format_large_number(v: Any) -> str:
    # форматируем множитель компактно (если целое — без .0)
    d = to_decimal(v)
    if d == d.to_integral_value():
        return str(round_to_int(d))
    s = format(d.normalize(), 'f').rstrip('0').rstrip('.')
    return s


# ---------- Работа с БД (если в проекте есть свои, можно заменить) ----------
def get_balance_from_db(user_id: int) -> int:
    """Получить баланс пользователя как int (без дробной части)."""
    try:
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if row and row[0] is not None:
            return round_to_int(to_decimal(row[0]))
    except Exception as e:
        print("DB read error:", e)
    return 0


def set_balance_in_db(user_id: int, new_balance_int: int):
    """Установить баланс (int). Создаёт/обновляет запись. Коммитит изменения."""
    try:
        # Попробуем обновить, если строки нет — вставим (в зависимости от вашей схемы)
        cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance_int, user_id))
        if cursor.rowcount == 0:
            cursor.execute("INSERT INTO users (user_id, balance) VALUES (?, ?)", (user_id, new_balance_int))
        # commit будет зависеть от вашего движка; если нужен:
        try:
            cursor.connection.commit()
        except Exception:
            pass
    except Exception as e:
        print("DB write error:", e)


# ---------- Генерация поля башни ----------
def generate_tower_grid(tower_count: int) -> list[list[str]]:
    """Создаёт 10x5 сетку, в каждом ряду `tower_count` мин (максимум 5)."""
    rows = 10
    cols = 5
    grid = []
    k = min(max(int(tower_count), 0), cols)  # гарантия в пределах [0..cols]
    for _ in range(rows):
        row = ['💎'] * cols
        if k > 0:
            mine_positions = random.sample(range(cols), k)
            for idx in mine_positions:
                row[idx] = '💣'
        grid.append(row)
    return grid


# ---------- Отрисовка клавиатуры ----------
def render_tower_keyboard(grid, current_row, opened_rows, clicked_position, next_row,
                          amount, tower_count, multipliers, current_win,
                          game_over=False, opened_positions=None):
    rows = 10
    cols = 6  # первый столбец — множитель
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

                if game_over:
                    cell = grid[row][idx]
                    if pos == clicked_position and cell == "💣":
                        emoji = "💥"
                    elif pos in opened_positions:
                        emoji = "✅"
                    else:
                        emoji = cell  # 💎 или 💣
                    callback = "none"

                elif row in opened_rows:
                    cell = grid[row][idx]
                    if pos == clicked_position:
                        emoji = "✅" if cell == "💎" else "💥"
                    elif pos in opened_positions:
                        emoji = "✅"
                    else:
                        emoji = cell
                    callback = "none"

                elif row == next_row:
                    emoji = "◽️"
                    callback = f"white_{row}_{col}"
                else:
                    emoji = "◼️"
                    callback = f"black_{row}_{col}"

                button = InlineKeyboardButton(text=emoji, callback_data=callback)

            row_buttons.append(button)
        keyboard_rows.append(row_buttons)

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    # Добавляем строки кнопок внизу — для game_over и для продолжающейся игры
    if game_over:
        # При завершении показываем: Играть снова, Ставка, Мины, Назад
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text='🎮 Играть', callback_data='start_game_tower')
        ])
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text=f'💸 Ставка: {fmt_int(amount)} 🍼', callback_data='show_menu'),
            InlineKeyboardButton(text=f'💣 Мины: {tower_count}', callback_data='change_level')
        ])
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text='⬅️ Назад', callback_data='show_menu')
        ])
    else:
        # Во время игры — Забрать + Строка с ставкой/минами + Назад
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text=f'✅ Забрать {fmt_int(current_win)} 🍼', callback_data='tower_cashout')
        ])
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text=f'💸 Ставка: {fmt_int(amount)} 🍼', callback_data='show_menu'),
            InlineKeyboardButton(text=f'💣 Мины: {tower_count}', callback_data='change_level')
        ])
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text='⬅️ Назад', callback_data='show_menu')
        ])

    return keyboard


def create_tower_after_bet(amount, tower_count, multipliers_for_rows):
    rows = 10
    cols = 6
    keyboard_rows = []

    for row in range(rows):
        row_buttons = []
        for col in range(cols):
            if col == 0:
                multiplier_value = multipliers_for_rows[row] if row < len(multipliers_for_rows) else 1.0
                formatted_multiplier = format_large_number(multiplier_value)
                button = InlineKeyboardButton(text=f"х{formatted_multiplier}", callback_data=f"multiplier_{row}")
            else:
                if row == 0:
                    button = InlineKeyboardButton(text='◽️', callback_data=f'white_{row}_{col}')
                else:
                    button = InlineKeyboardButton(text='◼️', callback_data=f'black_{row}_{col}')
            row_buttons.append(button)
        keyboard_rows.append(row_buttons)

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)
    keyboard.inline_keyboard.append([InlineKeyboardButton(text='🎮 Играть', callback_data='start_game_tower')])
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(text=f'💸 Ставка: {fmt_int(amount)} 🍼', callback_data='show_menu'),
        InlineKeyboardButton(text=f'💣 Мины: {tower_count}', callback_data='change_level')
    ])
    keyboard.inline_keyboard.append([InlineKeyboardButton(text='⬅️ Назад', callback_data='show_menu')])
    return keyboard


def create_tower_after_bet1(amount, tower_count, multipliers_for_rows, current_win):
    rows = 10
    cols = 6
    keyboard_rows = []

    for row in range(rows):
        row_buttons = []
        for col in range(cols):
            if col == 0:
                multiplier_value = multipliers_for_rows[row] if row < len(multipliers_for_rows) else 1.0
                formatted_multiplier = format_large_number(multiplier_value)
                button = InlineKeyboardButton(text=f"х{formatted_multiplier}", callback_data=f"multiplier_{row}")
            else:
                if row == 0:
                    button = InlineKeyboardButton(text='◽️', callback_data=f'white_{row}_{col}')
                else:
                    button = InlineKeyboardButton(text='◼️', callback_data=f'black_{row}_{col}')
            row_buttons.append(button)
        keyboard_rows.append(row_buttons)

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)
    # Кнопка "Забрать"
    keyboard.inline_keyboard.append(
        [InlineKeyboardButton(text=f'✅ Забрать {fmt_int(current_win)} 🍼', callback_data='tower_cashout')])
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(text=f'💸 Ставка: {fmt_int(amount)} 🍼', callback_data='show_menu'),
        InlineKeyboardButton(text=f'💣 Мины: {tower_count}', callback_data='change_level')
    ])
    keyboard.inline_keyboard.append([InlineKeyboardButton(text='⬅️ Назад', callback_data='show_menu')])
    return keyboard


async def start_tower_after_bet_cb(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    amount = data.get("tower_bet_amount")
    if amount is None:
        await callback.message.answer("Ошибка: ставка не найдена.")
        return

    user_id = callback.from_user.id

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    tower_count = int(data.get("tower_count", 1))
    multiplier_list = towermultipliers[tower_count]

    multiplier_string = " ➞ ".join(
        f"х{fmt_mul(multiplier_list[i])}" for i in range(min(6, len(multiplier_list)))
    )

    await callback.message.edit_text(
        text=(
            f"<b>💸 Ставка: {fmt_int(amount)} 🍼\n\n"
            f"🚀 Следующий множитель:\n<blockquote>{multiplier_string}</blockquote>\n\n"
            f"💰 Баланс: {fmt_mul(balance)} 🍼</b>"
        ),
        reply_markup=create_tower_after_bet(amount, tower_count, multiplier_list),
        parse_mode="HTML"
    )


@dp.callback_query(lambda call: call.data.startswith("white_"))
async def handle_white_click(callback_query: types.CallbackQuery, state: FSMContext):
    """
    Обработчик клика по белой клетке (выбор алмаза в текущем ряду).
    Если нажатие на мину -> проигрыш.
    Если успешно прошли последний ряд -> автоматический выигрыш и зачисление.
    Все суммы — целые.
    """
    try:
        _, row_str, col_str = callback_query.data.split("_")
    except Exception:
        await callback_query.answer()
        return

    row = int(row_str)
    col = int(col_str) - 1  # в callback_data колонка передаётся с 1..6
    data = await state.get_data()

    tower_grid = data.get("tower_grid")
    if not tower_grid:
        await callback_query.answer("Игра не найдена. Начните заново.", show_alert=True)
        return

    current_row = data.get("current_row", 0)
    opened_rows = data.get("opened_rows", [])
    opened_positions = data.get("opened_positions", [])
    user_id = callback_query.from_user.id

    if row != current_row:
        await callback_query.answer("Этот ряд сейчас недоступен.", show_alert=True)
        return

    # Защита индексов
    if row < 0 or row >= len(tower_grid) or col < 0 or col >= len(tower_grid[0]):
        await callback_query.answer("Некорректная позиция.", show_alert=True)
        return

    selected_cell = tower_grid[row][col]
    is_mine = selected_cell == "💣"
    clicked_position = (row, col)

    # Нормализация чисел
    amount = to_decimal(data.get("tower_bet_amount", 0))
    amount_int = round_to_int(amount)
    amount = Decimal(amount_int)

    tower_count = int(data.get("tower_count", 1))
    multiplier_list = towermultipliers.get(tower_count, towermultipliers.get(1, [1.0] * 10))
    # Убедимся в длине списка
    if row < len(multiplier_list):
        current_multiplier = to_decimal(multiplier_list[row])
    else:
        current_multiplier = to_decimal(multiplier_list[-1])

    # Выигрыш на этом шаге (Decimal), затем округляем до int
    win_dec = amount * current_multiplier
    win_int = round_to_int(win_dec)
    current_win_int = win_int  # целое число для хранения

    if is_mine:
        # Проигрыш — показываем всё поле и сбрасываем
        keyboard = render_tower_keyboard(
            tower_grid,
            current_row=row,
            opened_rows=opened_rows,
            clicked_position=clicked_position,
            next_row=None,
            amount=amount_int,
            tower_count=tower_count,
            multipliers=multiplier_list,
            current_win=0,
            game_over=True,
            opened_positions=opened_positions
        )

        await state.update_data(tower_active=False)

        def count_diamonds(grid, positions):
            """Подсчитывает количество алмазов по указанным позициям."""
            diamonds = []
            for pos in positions:
                if isinstance(pos, tuple) and len(pos) == 2:
                    r, c = pos
                    if 0 <= r < len(grid) and 0 <= c < len(grid[r]):
                        cell_value = grid[r][c]
                        if cell_value == "💎":
                            diamonds.append((r, c))
            return len(diamonds)

        opened_count = len(opened_positions)
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        balance = int(row[0]) if row and row[0] else 0  # преобразуем в int, чтобы не было запятых

        await callback_query.message.edit_text(
            f"<b>💸 Ставка: {fmt_int(amount_int)} 🍼 x {fmt_mul(current_multiplier)} ➤ {fmt_int(0)} 🍼\n\n"
            f"🚀 Результат игры:\n<blockquote>❌ Проигрыш ({fmt_int(amount_int)} 🍼)</blockquote>\n\n"
            f"🗼 Башня • {tower_count} 💣 | 💎 {opened_count} из 10 ▪️\n\n💰 Баланс: {balance} 🍼</b>",
            reply_markup=keyboard,
            parse_mode='HTML'
        )

        # Сбрасываем state
        await state.update_data(tower_grid=None, current_row=None, opened_rows=[], opened_positions=[],
                                tower_bet_amount=amount_int, current_win=0)
        await state.set_state(None)
        return

    # Успешно открыли алмаз
    opened_rows = list(opened_rows) if isinstance(opened_rows, (list, tuple)) else []
    opened_positions = list(opened_positions) if isinstance(opened_positions, (list, tuple)) else []
    opened_rows.append(row)
    opened_positions.append((row, col))

    next_row = row + 1 if row + 1 < len(tower_grid) else None

    # Если дошли до конца (next_row is None) — игрок прошёл все 10 уровней
    if next_row is None:
        # Итоговый множитель — последний ряд (row)
        total_win_dec = amount * to_decimal(multiplier_list[row])
        total_win_int = round_to_int(total_win_dec)

        # Зачисляем на счёт (только целое)
        balance_before = get_balance_from_db(user_id)
        new_balance = balance_before + total_win_int
        set_balance_in_db(user_id, new_balance)

        # Отрисовка финальной клавиатуры (все ряды открыты)
        keyboard = render_tower_keyboard(
            tower_grid,
            current_row=row,
            opened_rows=opened_rows,
            clicked_position=clicked_position,
            next_row=None,
            amount=amount_int,
            tower_count=tower_count,
            multipliers=multiplier_list,
            current_win=total_win_int,
            game_over=True,
            opened_positions=opened_positions
        )

        await callback_query.message.edit_text(
            f"<b>💸 Ставка: {fmt_int(amount_int)} 🍼 x {fmt_mul(multiplier_list[row])} ➤ {fmt_int(total_win_int)} 🍼\n\n"
            f"🚀 Результат игры:\n<blockquote>✅ Победа! (+{fmt_int(total_win_int)} 🍼)</blockquote>\n\n"
            f"🗼 Башня • {tower_count} 💣 | 💎 {len(opened_positions)} из 10 ▪️\n\n"
            f"💰 Баланс: {fmt_int(new_balance)} 🍼</b>",
            reply_markup=keyboard,
            parse_mode='HTML'
        )

        # Сбрасываем state
        await state.update_data(tower_grid=None, current_row=None, opened_rows=[], opened_positions=[],
                                tower_bet_amount=None, current_win=0)
        await state.set_state(None)
        return

    # Иначе продолжаем игру — сохраняем прогресс
    await state.update_data(
        current_row=next_row,
        opened_rows=opened_rows,
        opened_positions=opened_positions,
        current_win=current_win_int
    )

    keyboard = render_tower_keyboard(
        tower_grid,
        current_row=row,
        opened_rows=opened_rows,
        clicked_position=clicked_position,
        next_row=next_row,
        amount=amount_int,
        tower_count=tower_count,
        multipliers=multiplier_list,
        current_win=current_win_int,
        game_over=False,
        opened_positions=opened_positions
    )

    # Отобразим обновлённую клавиатуру и текст (баланс берём из БД)
    balance_now = get_balance_from_db(user_id)
    opened_count = len(opened_positions)

    # Показываем 6 следующих множителей начиная с next_row
    start_index = next_row
    end_index = min(start_index + 6, len(multiplier_list))
    highlighted_multipliers = [f"х{fmt_mul(multiplier_list[i])}" for i in range(start_index, end_index)]
    multiplier_string = " ➞ ".join(highlighted_multipliers) if highlighted_multipliers else ""

    await callback_query.message.edit_text(
        f"<b>💸 Ставка: {fmt_int(amount_int)} 🍼 x {fmt_mul(current_multiplier)} ➤ {fmt_int(current_win_int)} 🍼\n\n"
        f"🚀 Следующий множитель:\n<blockquote>{multiplier_string}</blockquote>\n\n"
        f"🗼 Башня • {tower_count} 💣 | 💎 {opened_count} из 10 ▪️\n\n"
        f"💰 Баланс: {fmt_int(balance_now)} 🍼</b>",
        reply_markup=keyboard,
        parse_mode='HTML'
    )


async def start_tower_after_bet_msg(message: types.Message, state: FSMContext):
    data = await state.get_data()
    amount = data.get("tower_bet_amount")
    if amount is None:
        await message.answer("Ошибка: ставка не найдена.")
        return

    user_id = message.from_user.id

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] else 0.0

    tower_count = int(data.get("tower_count", 1))
    multiplier_list = towermultipliers[tower_count]

    multiplier_string = " ➞ ".join(
        f"х{fmt_mul(multiplier_list[i])}" for i in range(min(6, len(multiplier_list)))
    )

    await message.answer(
        text=(
            f"<b>💸 Ставка: {fmt_int(amount)} 🍼\n\n"
            f"🚀 Следующий множитель:\n<blockquote>{multiplier_string}</blockquote>\n\n"
            f"💰 Баланс: {fmt_mul(balance)} 🍼</b>"
        ),
        reply_markup=create_tower_after_bet(amount, tower_count, multiplier_list),
        parse_mode="HTML"
    )


@dp.message(MinesStates.waiting_for_bet_amount)
async def process_bet_input(message: types.Message, state: FSMContext):
    data = await state.get_data()
    previous_message_id = data.get("previous_message_id")
    chat_id = message.chat.id

    if previous_message_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=previous_message_id)
        except Exception:
            pass  # Игнорируем ошибки, если сообщение уже удалено или недоступно

    try:
        amount = float(message.text.replace(',', '.'))
        if amount < 0.1 or amount > 200:
            await message.answer("Некорректная сумма. Введите число от 0.1 до 200.")
            return
    except ValueError:
        await message.answer("Пожалуйста, введите числовое значение.")
        return

    await state.update_data(mine_bet_amount=amount)

    user_id = message.from_user.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    # извлекаем значение balance из кортежа и приводим к float (или 0.0, если записи нет)
    balance = float(row[0]) if row and row[0] is not None else 0.0
    data = await state.get_data()

    await bot.delete_message(chat_id=message.chat.id, message_id=message.message_id)
    await start_game_after_bet1(message, state)
    await state.set_state(None)  # сбросить состояние


@dp.message(TowerStates.waiting_for_tower_amount)
async def process_bet_input(message: types.Message, state: FSMContext):
    """
    Обработка ввода ставки: всегда сохраняем целую ставку (ROUND_HALF_UP).
    Минимальная ставка — 1, максимальная — 200 (можно поменять).
    """
    # Удаляем предыдущее сообщение-напоминание (если есть)
    data = await state.get_data()
    previous_message_id = data.get("previous_message_id")
    chat_id = message.chat.id
    if previous_message_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=previous_message_id)
        except Exception:
            pass

    text = message.text.strip()
    # Приводим ввод к Decimal
    val = to_decimal(text)
    bet_int = round_to_int(val)

    # Устанавливаем ограничения (минимум 1)
    if bet_int < 1 or bet_int > 1000:
        await message.answer("Некорректная сумма. Введите целое число от 1 до 1000.")
        return

    # Сохраняем в state как целое
    await state.update_data(tower_bet_amount=bet_int)

    # Получаем баланс для отображения (целый)
    user_id = message.from_user.id
    balance_int = get_balance_from_db(user_id)

    # Удаляем сообщение пользователя и запускаем экран после ставки
    try:
        await bot.delete_message(chat_id=message.chat.id, message_id=message.message_id)
    except Exception:
        pass

    # Создадим игровое поле и инициализируем state
    data = await state.get_data()
    tower_count = int(data.get("tower_count", 1))
    grid = generate_tower_grid(tower_count)

    await state.update_data(
        tower_grid=grid,
        current_row=0,
        opened_rows=[],
        opened_positions=[],
        tower_count=tower_count,
        tower_bet_amount=bet_int,
        current_win=0
    )

    # Отправим или отредактируем сообщение — вызываем ваш экран
    await start_tower_after_bet_msg(message, state)
    await state.set_state(None)


from decimal import Decimal, ROUND_HALF_UP

from decimal import Decimal, ROUND_HALF_UP
from typing import Any


async def start_game_after_bet(message: types.Message, state: FSMContext):
    data = await state.get_data()
    amount_raw = data.get("mine_bet_amount")
    balance_raw = data.get("current_balance")

    # helper: безопасно привести к float (поддерживает tuple/list с одним элементом и строки с запятой)
    def to_number(v: Any) -> float:
        if v is None:
            return 0.0
        if isinstance(v, (list, tuple)) and len(v) == 1:
            v = v[0]
        if isinstance(v, str):
            v = v.replace(',', '.').strip()
            if v == "":
                return 0.0
        try:
            return float(v)
        except Exception:
            return 0.0

    # округление по правилу ROUND_HALF_UP и приведение к int
    def round_half_up_to_int(v: Any) -> int:
        try:
            d = Decimal(str(v))
        except Exception:
            d = Decimal(0)
        return int(d.quantize(Decimal('1'), rounding=ROUND_HALF_UP))

    # формат для вывода: всегда целое, округлённое по математическому правилу
    def fmt_int(value: Any) -> str:
        return str(round_half_up_to_int(to_number(value)))

    # формат для отображения множителя — не округляем до целого, показываем до 2 знаков без лишних нулей
    def fmt_mul(value: Any) -> str:
        try:
            v = float(value)
        except Exception:
            v = 0.0
        if v.is_integer():
            return str(int(v))
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    # если balance не в state — берём из БД
    balance = None
    if balance_raw is not None:
        balance = to_number(balance_raw)
    else:
        user_id = message.from_user.id
        user_balance = await get_user_balance(user_id)
        balance = to_number(user_balance.get('balance', 0))

    amount = to_number(amount_raw)

    mine_count = data.get("mine_count", 3)

    if mine_count not in multipliers:
        await message.answer(f"Ошибка: Недопустимое значение mine_count: {mine_count}")
        return

    multiplier_list = multipliers[mine_count]
    start_index = 1
    if start_index >= len(multiplier_list):
        multiplier_string = ""
    else:
        num_to_show = min(6, len(multiplier_list) - start_index)
        multiplier_string = " ➞ ".join(
            [f"х{fmt_mul(multiplier_list[i])}" for i in range(start_index, start_index + num_to_show)]
        )

    await message.edit_text(
        f"<b>💸 Ставка: {fmt_int(amount)} 🍼\n\n"
        f"🚀 Следующий множитель:\n<blockquote>{multiplier_string}</blockquote>\n\n"
        f"💰 Баланс: {fmt_int(balance)} 🍼</b>",
        reply_markup=create_mine_keyboard(amount, mine_count),
        parse_mode='HTML'
    )


async def start_game_after_bet1(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    data = await state.get_data()
    amount = data.get("mine_bet_amount")
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    # извлекаем значение balance из кортежа и приводим к float (или 0.0, если записи нет)
    balance = float(row[0]) if row and row[0] is not None else 0.0
    mine_count = data.get("mine_count", 3) if data.get("mine_count") else 3
    if mine_count not in multipliers:
        await message.answer(f"Ошибка: Недопустимое значение mine_count: {mine_count}")
        return

    multiplier_list = multipliers[mine_count]

    start_index = 1

    num_to_show = min(6, len(multiplier_list) - start_index)  # Покажем не больше 5, учитывая стартовый индекс
    multiplier_string = " ➞ ".join(
        [f"х{fmt_mul(multiplier_list[i])}" for i in range(start_index, start_index + num_to_show)])

    def fmt(value):
        # value может быть int/float
        v = float(value)
        if v.is_integer():
            return str(int(v))
        # форматируем с двумя знаками и удаляем лишние нули/точку
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    await bot.send_message(
        chat_id=message.chat.id,
        text=f"<b>💸 Ставка: {fmt(amount)} 🍼\n\n🚀 Следующий множитель:\n<blockquote>{multiplier_string}</blockquote>\n\n💰 Баланс: {fmt(balance)} 🍼</b>",
        reply_markup=create_mine_keyboard(amount, mine_count),
        parse_mode='HTML'
    )


def create_mine_keyboard(amount, mine_count):
    def fmt(value):
        # value может быть int/float
        v = float(value)
        if v.is_integer():
            return str(int(v))
        # форматируем с двумя знаками и удаляем лишние нули/точку
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    grid_buttons = [
        [InlineKeyboardButton(text="◽️", callback_data=f"mine_cell_{i}_{j}") for j in range(5)]
        for i in range(5)
    ]

    row_6 = [InlineKeyboardButton(text="🎮 Играть", callback_data="start_game_mines")]
    row_7 = [
        InlineKeyboardButton(text=f"💸 Ставка: {fmt(amount)} 🍼", callback_data="show_bet"),
        InlineKeyboardButton(text=f"💣 Мины: {mine_count}", callback_data="change_mines")
    ]
    row_8 = [InlineKeyboardButton(text="⬅️ Назад", callback_data="show_bet")]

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
    current_state = await state.get_state()

    if current_state == MinesStates.in_game:
        await callback.answer(
            "Пожалуйста, закончите текущую игру или дождитесь ее начала, прежде чем менять количество мин.",
            show_alert=True,
        )
        return

    data = await state.get_data()
    amount = data.get("mine_bet_amount", 0)
    mine_count = data.get("mine_count", 3)  # По умолчанию 3, если не установлено

    if callback.data == "ignore":  # проверяем именно этот случай
        await callback.answer("Выберите количество мин от 2 до 24", show_alert=True)
        return

    multipliers_list = multipliers.get(mine_count, [])

    multipliers_str = " ➞ ".join([f"х{fmt_mul(m)}" for m in multipliers_list[1:]])

    message_text = (
        f"<b>💣 Выберите количество\n\n"
        f"Выбрано — {mine_count} 💣\n\n"
        f"🚀 Множители:\n<blockquote>{multipliers_str}</blockquote></b>"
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

    back_button = [InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}")]
    min_buttons.append(back_button)

    keyboard = InlineKeyboardMarkup(inline_keyboard=min_buttons)

    await callback.message.edit_text(message_text, reply_markup=keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data.startswith("set_level_"))
async def handle_set_mines(callback: types.CallbackQuery, state: FSMContext):
    current_state = await state.get_state()

    if current_state == TowerStates.in_tower:
        await callback.answer(
            "Пожалуйста, завершите текущую игру или дождитесь ее окончания, прежде чем менять уровень сложности!",
            show_alert=True,
        )
        return

    level_str = callback.data.split("_")[-1]
    try:
        selected_level = int(level_str)
    except ValueError:
        return  # Некорректное значение

    await state.update_data(tower_count=selected_level)

    data = await state.get_data()
    amount = data.get("tower_bet_amount", 0)

    multiplier_list = towermultipliers.get(selected_level, [])

    multipliers_str = " ➞ ".join(f"x{fmt_mul(multiplier)}" for multiplier in multiplier_list[1:])

    levels_row = []
    for i in range(1, 5):
        if i == selected_level:
            button_text = f"{i} 🔥"  # Выделение выбранного уровня
        else:
            button_text = str(i)
        levels_row.append(InlineKeyboardButton(text=button_text, callback_data=f"set_level_{i}"))

    back_button = [
        InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}")
    ]

    await callback.message.edit_text(
        f"<b>💣 Выберите количество\n\n"
        f"Выбрано — {selected_level} 💣\n\n"
        f"🚀 Множители:\n<blockquote>{multipliers_str}</blockquote></b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[levels_row, back_button]),
        parse_mode='HTML'
    )


@dp.callback_query(lambda call: call.data == "change_level")
async def handle_change_level(callback: CallbackQuery, state: FSMContext):
    current_state = await state.get_state()
    data = await state.get_data()

    if data.get("tower_active"):
        await callback.answer(  # ← здесь исправлено
            "❗ Сначала завершите текущую игру в Башне",
            show_alert=True
        )
        return
    if current_state == TowerStates.in_tower:
        await callback.answer(  # ← и здесь тоже
            "Пожалуйста, завершите текущую игру или дождитесь ее окончания, прежде чем менять уровень сложности!",
            show_alert=True,
        )
        return

    amount = data.get("tower_bet_amount", 0)
    tower_count = data.get("tower_count", 1)

    multiplier_list = towermultipliers.get(tower_count, [])
    multipliers_str = " ➞ ".join(f"x{fmt_mul(multiplier)}" for multiplier in multiplier_list[1:])

    message_text = (
        f"<b>💣 Выберите количество\n\n"
        f"Выбрано — <u>{tower_count}</u> 💣\n\n"
        f"🚀 Множители:\n<blockquote>{multipliers_str}</blockquote>\n\n</b>"
    )

    levels_row = []
    for i in range(1, 5):
        button_text = f"{i} 🔥" if i == tower_count else str(i)
        levels_row.append(InlineKeyboardButton(text=button_text, callback_data=f"set_level_{i}"))

    back_button = [InlineKeyboardButton(text="Назад", callback_data=f"set_amount_to_game:{amount}")]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        levels_row,
        back_button
    ])

    await callback.message.edit_text(message_text, reply_markup=keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == "show_bet")
async def handle_show_bet(callback_query: types.CallbackQuery, state: FSMContext):
    current_state = await state.get_state()

    if current_state == MinesStates.in_game:
        await callback_query.answer(
            "Пожалуйста, закончите текущую игру, прежде чем менять сумму ставки.",
            show_alert=True,
        )
        return

    user_id = callback_query.from_user.id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    # извлекаем значение balance из кортежа и приводим к float (или 0.0, если записи нет)
    balance = float(row[0]) if row and row[0] is not None else 0.0
    data = await state.get_data()

    message_text = (
        "<b>💣 Мины - Открывай клетки избегая бомб!\n\n"
        "Введите сумму ставки, чтобы сыграть!</b>\n"
        "<blockquote>ℹ️ Мин.: 1 🍼 Макс.: 1000 🍼</blockquote>\n\n"
        f"<b>💰 Ваш баланс: {fmt_mul(balance)} 🍼</b>"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="5 🍼", callback_data="set_amount_to_game:5"
                ),
                InlineKeyboardButton(
                    text="10 🍼", callback_data="set_amount_to_game:10"
                ),
                InlineKeyboardButton(
                    text="25 🍼", callback_data="set_amount_to_game:25"
                ),
                InlineKeyboardButton(
                    text="50 🍼", callback_data="set_amount_to_game:50"
                ),
                InlineKeyboardButton(
                    text="100 🍼", callback_data="set_amount_to_game:100"
                )
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="games_back")],
        ]
    )

    msg = await callback_query.message.edit_text(message_text, parse_mode="HTML", reply_markup=keyboard)
    await state.update_data(previous_message_id=msg.message_id)
    await state.set_state(MinesStates.waiting_for_bet_amount)
    await state.clear()


@dp.callback_query(lambda call: call.data == "noop")
async def noop_callback(callback: types.CallbackQuery):
    await callback.answer()  # Просто закрываем callback


@dp.callback_query(lambda call: call.data.startswith("start_game"))
async def handle_start_game(callback_query: types.CallbackQuery, state: FSMContext):
    data_parts = callback_query.data.split("_")
    if len(data_parts) < 3:
        await callback_query.answer("Некорректный вызов игры.", show_alert=True)
        return
    game_type = data_parts[-1]  # последний элемент: 'tower' или 'mines'

    if game_type == "mines":
        await handle_start_mines(callback_query, state)
    elif game_type == "dice":
        await handle_start_dice(callback_query, state)
    elif game_type == "tower":
        await handle_start_tower(callback_query, state)
    else:
        await callback_query.answer("Неизвестный тип игры.", show_alert=True)


async def handle_start_tower(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    data = await state.get_data()
    amount = data.get("tower_bet_amount")
    balance = data.get("current_balance")
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] is not None else 0.0

    if balance < amount:
        await callback_query.answer(
            "❌ Недостаточно средств",
            show_alert=True
        )
        return

    if balance is None:
        user_id = callback_query.from_user.id
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        balance = cursor.fetchone()

    new_balance = balance - amount
    cursor.execute(
        "UPDATE users SET balance = ? WHERE user_id = ?",
        (new_balance, user_id)
    )
    conn.commit()

    await state.update_data(
        current_win=amount,
        tower_active=True,
        balance=new_balance
    )

    tower_count = data.get("tower_count", 1)

    if tower_count not in towermultipliers:
        await message.answer(f"Ошибка: Недопустимое значение tower_count: {tower_count}")
        return

    # Получаем список множителей для текущего tower_count
    multiplier_list = towermultipliers[tower_count]
    start_index = 0  # начинаем с первого множителя
    num_to_show = min(6, len(multiplier_list) - start_index)
    multiplier_string = " ➞ ".join(
        [f"х{fmt_mul(multiplier_list[i])}" for i in range(start_index, start_index + num_to_show)]
    )

    current_win = amount

    tower_grid = generate_tower_grid(tower_count)

    await state.clear()  # если используешь — обязательно дальше обнови всё заново

    await state.update_data(
        tower_grid=tower_grid,
        current_row=0,
        opened_rows=[],
        clicked_position=None,
        tower_count=tower_count,
        tower_bet_amount=amount
    )

    reply_markup = render_tower_keyboard(
        tower_grid, current_row=0,
        opened_rows=[], clicked_position=None,
        next_row=0,
        amount=amount,
        tower_count=tower_count,
        multipliers=multiplier_list,
        current_win=current_win
    )

    await state.update_data(
        tower_active=True
    )

    # Передача списка множителей в функцию
    await callback_query.message.edit_text(
        f"<b>💸 Ставка: {fmt_int(amount)} 🍼\n\n🚀 Следующий множитель:\n<blockquote>{multiplier_string}</blockquote>\n\n💰 Баланс: {fmt_mul(new_balance)} 🍼</b>",
        reply_markup=create_tower_after_bet1(amount, tower_count, multiplier_list, current_win),
        parse_mode='HTML'
    )


async def handle_start_mines(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    # извлекаем значение balance из кортежа и приводим к float (или 0.0, если записи нет)
    balance = float(row[0]) if row and row[0] is not None else 0.0

    data = await state.get_data()
    # явно приводим ставку к числу
    amount = float(data.get("mine_bet_amount", 0))

    if balance < amount:
        await callback_query.answer("Недостаточно средств для ставки.", show_alert=True)
        return

    new_balance = balance - amount
    await set_user_balance(user_id, new_balance)
    mine_count = data.get("mine_count", 3)
    total_cells = 25  # Общее количество ячеек на поле

    diamond_count = total_cells - mine_count
    if diamond_count <= 0:
        diamond_count = 1  # Минимальное количество алмазов
        mine_count = total_cells - diamond_count  # Максимальное количество мин

    cells = [0] * total_cells
    mines_positions = random.sample(range(total_cells), mine_count)
    for pos in mines_positions:
        cells[pos] = -1
    remaining_positions = [i for i in range(total_cells) if i not in mines_positions]
    diamond_positions = random.sample(remaining_positions, diamond_count)
    for pos in diamond_positions:
        cells[pos] = 1

    await state.update_data(
        symbols=cells,
        revealed=set(),
        current_win=amount,
        first_cell_opened=False,
        mine_count=mine_count,
        diamond_count=diamond_count,
        opened_cells=0,
        mine_bet_amount=amount  # добавляем явно
    )

    def create_board(revealed, symbols):
        keyboard = []
        for row in range(5):
            row_buttons = []
            for col in range(5):
                index = row * 5 + col
                if index in revealed:
                    if symbols[index] == -1:
                        text = "💣"
                    elif symbols[index] == 1:
                        text = "💎"
                    else:
                        text = "◽️"
                else:
                    text = "◽️"  # Пустая клетка до открытия
                row_buttons.append(
                    InlineKeyboardButton(text=text, callback_data=f"mine_cell_{index}")
                )
            keyboard.append(row_buttons)
        return keyboard

    def fmt(value):
        # value может быть int/float
        v = float(value)
        if v.is_integer():
            return str(int(v))
        # форматируем с двумя знаками и удаляем лишние нули/точку
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=create_board(set(), cells)
                        + [
                            [
                                InlineKeyboardButton(
                                    text=f"✅ Забрать {fmt(amount)} 🍼", callback_data="mine_cashout"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text=f"💸 Ставка: {fmt(amount)} 🍼", callback_data="show_bet"
                                ),
                                InlineKeyboardButton(
                                    text=f"💣 Мины: {mine_count}", callback_data="change_mines"
                                ),
                            ],
                            [InlineKeyboardButton(text="⬅️ Назад", callback_data="show_bet")],
                        ]
    )

    multiplier_list = multipliers[mine_count]

    start_index = 1

    num_to_show = min(6, len(multiplier_list) - start_index)  # Покажем не больше 5, учитывая стартовый индекс
    multiplier_string = " ➞ ".join(
        [f"х{fmt_mul(multiplier_list[i])}" for i in range(start_index, start_index + num_to_show)])

    message = await callback_query.message.edit_text(
        f"<b>💸 Ставка: {fmt(amount)} 🍼ㅤ\n\n🚀 Следующий множитель:ㅤ\n<blockquote>{multiplier_string}</blockquote>\n\n💰 Баланс: {fmt(new_balance)} 🍼</b>",
        reply_markup=keyboard,
        parse_mode='HTML'
    )

    await state.update_data(
        message_id=message.message_id, message_chat_id=callback_query.message.chat.id
    )  # Сохраняем message_id

    await state.set_state(MinesStates.in_game)


from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Any


@dp.callback_query(lambda call: call.data and call.data.startswith("mine_cell_"))
async def handle_mine_cell(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    await callback.answer()

    data = await state.get_data()
    amount_raw = data.get("mine_bet_amount")
    if amount_raw is None:
        await callback.answer("Произошла ошибка. Начните новую игру.", show_alert=True)
        return

    # --- Хелперы ---
    def to_number(v: Any) -> Decimal:
        if v is None:
            return Decimal(0)
        if isinstance(v, (list, tuple)) and len(v) == 1:
            v = v[0]
        if isinstance(v, str):
            v = v.replace(',', '.').strip()
            if v == "":
                return Decimal(0)
        try:
            return Decimal(str(v))
        except (InvalidOperation, TypeError):
            return Decimal(0)

    def round_half_up_to_int_decimal(d: Decimal) -> int:
        try:
            return int(d.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        except Exception:
            return int(d.to_integral_value(rounding=ROUND_HALF_UP))

    def fmt_int(value: Any) -> str:
        return str(round_half_up_to_int_decimal(to_number(value)))

    def fmt_mul(value: Any) -> str:
        try:
            d = to_number(value)
        except Exception:
            d = Decimal(0)
        # убираем лишние нули
        s = format(d.normalize(), 'f').rstrip('0').rstrip('.')
        return s if s != '' else '0'

    # --- Нормализация входных данных ---
    amount_dec = to_number(amount_raw)  # Decimal
    # убедимся, что ставка рассматривается как целая сумма (на случай, если в state попало дробное)
    amount_int = round_half_up_to_int_decimal(amount_dec)
    amount_dec = Decimal(amount_int)  # работа дальше только с целой ставкой

    symbols = data.get("symbols")
    if not symbols or not isinstance(symbols, (list, tuple)):
        await callback.answer("Произошла ошибка. Начните новую игру.", show_alert=True)
        return
    symbols = list(symbols)

    message_id = data.get("message_id")
    message_chat_id = data.get("message_chat_id")
    mine_count = int(data.get("mine_count", 3))

    multipliers_position = int(data.get("multipliers_position", 0))

    # Получаем баланс пользователя из БД как Decimal (но в БД у вас может быть int/float)
    try:
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        balance_dec = to_number(row[0]) if row and row[0] is not None else Decimal(0)
        # приводим баланс к целому (на случай, если в БД уже есть дробное)
        balance_int = round_half_up_to_int_decimal(balance_dec)
        balance_dec = Decimal(balance_int)
    except Exception:
        balance_dec = Decimal(0)
        balance_int = 0

    # индекс клетки
    try:
        index = int(callback.data.split("_")[-1])
    except Exception:
        await callback.answer()
        return

    revealed_raw = data.get("revealed", [])
    if isinstance(revealed_raw, (set, list, tuple)):
        revealed = set(revealed_raw)
    else:
        revealed = set()

    if index in revealed:
        await callback.answer()
        return

    revealed.add(index)

    # строим клавиатуру поля
    new_board = []
    for i in range(5):
        row_buttons = []
        for j in range(5):
            cell_idx = i * 5 + j
            if cell_idx == index or cell_idx in revealed:
                if symbols[cell_idx] == -1:
                    text = "💣"
                elif symbols[cell_idx] == 1:
                    text = "💎"
                else:
                    text = "◽️"
            else:
                text = "◽️"

            button = InlineKeyboardButton(text=text, callback_data=f"mine_cell_{cell_idx}")
            row_buttons.append(button)
        new_board.append(row_buttons)

    # если попали на мину — проигрыш, показываем полное раскрытие
    if symbols[index] == -1:
        full_reveal = []
        for i in range(5):
            row = []
            for j in range(5):
                cell_idx = i * 5 + j
                if cell_idx == index:
                    text = "💥"
                elif symbols[cell_idx] == -1:
                    text = "💣"
                elif symbols[cell_idx] == 1:
                    if cell_idx in revealed:
                        text = "✅"
                    else:
                        text = "💎"
                else:
                    text = "ㅤ"
                row.append(InlineKeyboardButton(text=text, callback_data="noop"))
            full_reveal.append(row)

        final_keyboard = InlineKeyboardMarkup(inline_keyboard=[
            *full_reveal,
            [
                InlineKeyboardButton(text="🎮 Играть", callback_data="start_game_mines")
            ],
            [
                InlineKeyboardButton(text=f"💸 Ставка: {fmt_int(amount_dec)} 🍼", callback_data="show_bet"),
                InlineKeyboardButton(text=f"💣 Мины: {mine_count}", callback_data="change_mines")
            ],
            [
                InlineKeyboardButton(text="⬅️ Назад", callback_data="show_bet")
            ]
        ])

        total_diamonds = sum(1 for s in symbols if s == 1)
        diamonds_found = sum(1 for idx in revealed if 0 <= idx < len(symbols) and symbols[idx] == 1)

        try:
            await state.update_data(revealed=[], multipliers_position=0, current_win=0)
            await state.set_state(None)
            result_text = (
                "<b>"
                f"💸 Ставка: {fmt_int(amount_dec)} 🍼 ➤ 0 🍼ㅤㅤㅤㅤㅤ\n\n"
                f"🚀 Результат игры:\n"
                f"<blockquote>❌ Проигрыш ({fmt_int(amount_dec)} 🍼)</blockquote>\n\n"
                f"💣 Мины · {mine_count} | 💎 {diamonds_found} из ◽️ {total_diamonds}\n\n"
                f"💰 Баланс: {fmt_int(balance_dec)} 🍼"
                "</b>"
            )

            await bot.edit_message_text(
                text=result_text,
                chat_id=message_chat_id,
                message_id=message_id,
                reply_markup=final_keyboard,
                parse_mode='HTML'
            )
        except Exception as e:
            print(f"Ошибка при изменении сообщения: {e}")

        return

    # если не мина — продвигаем позицию множителя и считаем выигрыш
    multipliers_position += 1

    multipliers_for_mines = multipliers.get(mine_count, [1.0]) if isinstance(multipliers, dict) else [1.0]
    if not multipliers_for_mines:
        multipliers_for_mines = [1.0]

    # безопасный выбор current_multiplier (Decimal)
    if multipliers_position < len(multipliers_for_mines):
        current_multiplier = to_number(multipliers_for_mines[multipliers_position])
    else:
        current_multiplier = to_number(multipliers_for_mines[-1])

    # вычисляем выигрыш в Decimal, затем округляем к целому для сохранения/показа
    win_dec = (amount_dec * current_multiplier)
    win_int = round_half_up_to_int_decimal(win_dec)
    current_win = Decimal(win_int)  # для state и отображения используем целое

    # формируем строку следующих множителей (не округляем множитель до целого)
    start_index = multipliers_position + 1
    if start_index >= len(multipliers_for_mines):
        start_index = len(multipliers_for_mines) - 1
    num_to_show = min(6, len(multipliers_for_mines) - start_index)
    if num_to_show <= 0:
        multiplier_string = ""
    else:
        multiplier_string = " ➞ ".join([
            f"х{fmt_mul(multipliers_for_mines[i])}" for i in range(start_index, start_index + num_to_show)
        ])

    intermediate_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        *new_board,
        [
            InlineKeyboardButton(
                text=f"✅ Забрать {fmt_int(current_win)} 🍼 (x{fmt_mul(current_multiplier)})",
                callback_data="mine_cashout"
            )
        ],
        [
            InlineKeyboardButton(text=f"💸 Ставка: {fmt_int(amount_dec)} 🍼", callback_data="show_bet"),
            InlineKeyboardButton(text=f"💣 Мины: {mine_count}", callback_data="change_mines")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data="show_bet")
        ]
    ])

    total_diamonds = sum(1 for s in symbols if s == 1)
    diamonds_found = sum(1 for idx in revealed if 0 <= idx < len(symbols) and symbols[idx] == 1)

    try:
        await bot.edit_message_text(
            chat_id=message_chat_id,
            message_id=message_id,
            text=(
                f"<b>💸 Ставка: {fmt_int(amount_dec)} 🍼 x {fmt_mul(current_multiplier)} ➤ {fmt_int(current_win)} 🍼ㅤ\n\n"
                f"🚀 Следующий множитель:\n<blockquote>{multiplier_string}</blockquote>\n\n"
                f"💣 Мины · {mine_count} | 💎 {diamonds_found} из ◽️ {total_diamonds}\n\n"
                f"💰 Баланс: {fmt_int(balance_dec)} 🍼</b>"
            ),
            reply_markup=intermediate_keyboard,
            parse_mode='HTML'
        )
    except Exception as e:
        print(f"Ошибка при изменении сообщения: {e}")

    # сохраняем revealed как список и current_win как целое число
    await state.update_data(
        revealed=list(revealed),
        multipliers_position=multipliers_position,
        current_win=int(current_win)
    )


from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Any


@dp.callback_query(lambda call: call.data == "mine_cashout")
async def handle_cashout(callback_query: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    amount_raw = data.get("mine_bet_amount", 0)
    mine_count = int(data.get("mine_count", 3))
    # current_win в state теперь должен быть целым (int), но на всякий случай нормализуем
    current_win_state = data.get("current_win", 0)
    multipliers_position = int(data.get("multipliers_position", 0))
    symbols = data.get("symbols", [])
    revealed_raw = data.get("revealed", [])
    user_id = callback_query.from_user.id

    # --- Хелперы ---
    def to_number_dec(v: Any) -> Decimal:
        if v is None:
            return Decimal(0)
        if isinstance(v, (list, tuple)) and len(v) == 1:
            v = v[0]
        if isinstance(v, str):
            v = v.replace(',', '.').strip()
            if v == "":
                return Decimal(0)
        try:
            return Decimal(str(v))
        except (InvalidOperation, TypeError):
            return Decimal(0)

    def round_half_up_to_int_decimal(d: Decimal) -> int:
        try:
            return int(d.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        except Exception:
            return int(d.to_integral_value(rounding=ROUND_HALF_UP))

    def fmt_int(value: Any) -> str:
        return str(round_half_up_to_int_decimal(to_number_dec(value)))

    def fmt_mul(value: Any) -> str:
        try:
            d = to_number_dec(value)
        except Exception:
            d = Decimal(0)
        s = format(d.normalize(), 'f').rstrip('0').rstrip('.')
        return s if s != '' else '0'

    # --- Нормализация ---
    amount_dec = to_number_dec(amount_raw)
    amount_int = round_half_up_to_int_decimal(amount_dec)
    amount_dec = Decimal(amount_int)

    if isinstance(revealed_raw, (list, tuple, set)):
        revealed = set(revealed_raw)
    else:
        revealed = set()

    # Получаем баланс из БД как Decimal и приводим к целому
    try:
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        balance_dec = to_number_dec(row[0]) if row and row[0] is not None else Decimal(0)
        balance_int = round_half_up_to_int_decimal(balance_dec)
        balance_dec = Decimal(balance_int)
    except Exception:
        balance_dec = Decimal(0)

    # multipliers
    multipliers_for_mines = multipliers.get(mine_count) if isinstance(multipliers, dict) else None
    if not multipliers_for_mines:
        multipliers_for_mines = [1.0]

    if 0 <= multipliers_position < len(multipliers_for_mines):
        current_multiplier = to_number_dec(multipliers_for_mines[multipliers_position])
    else:
        current_multiplier = to_number_dec(multipliers_for_mines[-1])

    # Вычисляем текущий выигрыш как Decimal и округляем до целого перед зачислением
    win_dec = amount_dec * current_multiplier
    win_int = round_half_up_to_int_decimal(win_dec)
    current_win = Decimal(win_int)

    # Зачисляем ТОЛЬКО целое значение на баланс
    if win_int > 0:
        new_balance_int = int(balance_dec) + win_int
        # предполагается, что set_user_balance принимает числовой тип (int/Decimal)
        await set_user_balance(user_id, new_balance_int)
        balance_dec = Decimal(new_balance_int)

    await callback_query.answer()

    # --- Финальное раскрытие поля ---
    final_reveal = []
    for i in range(5):
        row = []
        for j in range(5):
            cell_idx = i * 5 + j
            if cell_idx < 0 or cell_idx >= len(symbols):
                text = "ㅤ"
            else:
                if symbols[cell_idx] == -1:
                    text = "💣"
                elif symbols[cell_idx] == 1:
                    text = "✅" if cell_idx in revealed else "💎"
                else:
                    text = "ㅤ"
            row.append(InlineKeyboardButton(text=text, callback_data="noop"))
        final_reveal.append(row)

    final_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        *final_reveal,
        [
            InlineKeyboardButton(text="🎮 Играть", callback_data="start_game_mines")
        ],
        [
            InlineKeyboardButton(text=f"💸 Ставка: {fmt_int(amount_dec)} 🍼", callback_data="show_bet"),
            InlineKeyboardButton(text=f"💣 Мины: {mine_count}", callback_data="change_mines")
        ],
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data="show_bet")
        ]
    ])

    total_diamonds = sum(1 for s in symbols if s == 1)
    diamonds_found = sum(1 for idx in revealed if 0 <= idx < len(symbols) and symbols[idx] == 1)

    balanced = balance_dec

    result_text = (
        "<b>"
        f"💸 Ставка: {fmt_int(amount_dec)} 🍼 x {fmt_mul(current_multiplier)} ➤ {fmt_int(current_win)} 🍼ㅤㅤ\n\n"
        f"🚀 Результат игры:\n"
        f"<blockquote>✅ Победа (+{fmt_int(current_win)} 🍼) </blockquote>\n\n"
        f"💣 Мины · {mine_count} | 💎 {diamonds_found} из ◽️ {total_diamonds}\n\n"
        f"💰 Баланс: {fmt_int(balanced)} 🍼"
        "</b>"
    )

    await bot.edit_message_text(
        text=result_text,
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=final_keyboard,
        parse_mode='HTML'
    )

    # Сбрасываем state (храним revealed как пустой список и current_win как 0)
    await state.update_data(
        revealed=[],
        multipliers_position=0,
        current_win=0
    )
    await state.set_state(None)


@dp.callback_query(lambda call: call.data == "tower_cashout")
async def tower_cashout(callback_query: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()

    # Получаем базовые данные игры
    amount = data.get("tower_bet_amount", 0)
    tower_count = data.get("tower_count", 1)
    current_win = data.get("current_win", amount)  # Если игрок сразу забрал — ставку считаем выигрышем
    grid = data.get("tower_grid", [])
    opened_positions = data.get("opened_positions", [])  # <--- важно!
    clicked_position = data.get("clicked_position")
    multipliers = towermultipliers.get(tower_count, [1] * 10)
    user_id = callback_query.from_user.id

    # Получаем баланс пользователя
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    balance = float(row[0]) if row and row[0] is not None else 0.0

    # Если игрок сразу забрал — current_win = amount
    if current_win < amount:
        current_win = amount

    # Начисляем выигрыш
    new_balance = balance + current_win
    await set_user_balance(user_id, new_balance)
    balance = new_balance

    diamonds_found = 0
    for pos in opened_positions:
        if isinstance(pos, tuple) and len(pos) == 2:
            r, c = pos
            if 0 <= r < len(grid) and 0 <= c < len(grid[r]) and grid[r][c] == "💎":
                diamonds_found += 1

    # Финальная клавиатура
    final_keyboard = render_tower_keyboard(
        grid=grid,
        current_row=0,
        opened_rows=[],
        clicked_position=clicked_position,
        next_row=0,
        amount=amount,
        tower_count=tower_count,
        multipliers=multipliers,
        current_win=current_win,
        game_over=True,
        opened_positions=opened_positions
    )

    def count_diamonds(grid, positions):
        """Подсчитывает количество алмазов по указанным позициям."""
        diamonds = []
        for pos in positions:
            if isinstance(pos, tuple) and len(pos) == 2:
                r, c = pos
                if 0 <= r < len(grid) and 0 <= c < len(grid[r]):
                    cell_value = grid[r][c]
                    if cell_value == "💎":
                        diamonds.append((r, c))
        return len(diamonds)

    # Здесь применяем новую функцию для точного подсчёта алмазов
    diamonds_found = count_diamonds(grid, opened_positions)

    # Далее формируем финальное сообщение с правильным количеством алмазов
    result_text = (
        f"<b>💸 Ставка: {fmt_int(amount)} 🍼 x {current_win / amount if amount else 1:.2f} ➤ {fmt_mul(current_win)} 🍼\n\n"
        f"🚀 Результат игры:\n"
        f"<blockquote>✅ Победа (+{fmt_mul(current_win)} 🍼)</blockquote>\n\n"
        f"🗼 Башня · {tower_count} 💣 | 💎 {diamonds_found} из 10 ▪️\n\n"
        f"💰 Баланс: {fmt_mul(balance)} 🍼</b>"
    )

    # Отправляем сообщение с финальной клавиатурой
    await bot.edit_message_text(
        text=result_text,
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        reply_markup=final_keyboard,
        parse_mode="HTML"
    )

    # Сбрасываем состояние игры
    await state.update_data(
        tower_active=False,
        tower_grid=[],
        opened_rows=[],
        clicked_position=None
    )


@dp.callback_query(lambda call: call.data == "cancel_game")
async def handle_cancel_game(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.message.edit_text(
        "<b>Игра отменена.</b>",
        parse_mode='HTML'
    )
    await state.update_data(game_active=False)


@dp.callback_query(lambda c: c.data == "games_back")
async def games_button_handler(callback_query: CallbackQuery):
    # подтверждаем получение колбека (убирает "часики" у пользователя)
    await callback_query.answer()

    # создаем кнопки
    buttons = [
        [
            InlineKeyboardButton(text="🎰 Слоты", callback_data="slots"),
        ],
        [
            InlineKeyboardButton(text="💣 Мины", callback_data="mines"),
            InlineKeyboardButton(text="🗼 Башня", callback_data="tower")],
        [InlineKeyboardButton(text="📦 Кейсы", callback_data="cases_button"),
         ],
        [
            InlineKeyboardButton(text="⬅️ Назад", callback_data="market_button"),
        ]
    ]

    # создаем клавиатуру
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    # отправляем сообщение в тот же чат, откуда пришёл callback
    chat_id = callback_query.message.chat.id
    message_id = callback_query.message.message_id
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (callback_query.from_user.id,))
    balance = cursor.fetchone()
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id,
                                text=f"<b>🎲 Мини-игры\n\n💸 Баланс: {balance[0]} 🍼 ㅤㅤㅤㅤ</b>", reply_markup=kb,
                                parse_mode="HTML")


@dp.callback_query(lambda call: call.data == 'suggestion_button')
async def handle_suggestion_button(call: CallbackQuery):
    user_id = call.from_user.id
    await update_user_state(user_id, 'awaiting_content')  # предполагаем наличие такой функции
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    texts = {
        'ru': {
            'title': "💾 Предложка",
            'info': "Отправьте фото, видео или ссылку на облако в ответ на это сообщение\n\nНаграды за загруженный контент:\n\n🖼 Фото: +2 🍼\n📹 Видео: +3 🍼\n\n🔹 Награду Вы получите после проверки контента"
        },
        'en': {
            'title': "💾 Suggestion",
            'info': "Send a photo, video, or link to the cloud in response to this message\n\nRewards for uploaded content:\n\n🖼 Photo: +2 🍼\n📹 Video: +3 🍼\n\n🔹 You will receive the reward after the content review"
        }
    }
    back_button_text = "⬅️ Назад" if current_language == 'ru' else "⬅️ Back"
    back_button = InlineKeyboardButton(text=back_button_text, callback_data="back4_button")
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[back_button]])
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=f"<b>{texts[current_language]['title']}\n\n{texts[current_language]['info']}</b>",
                                reply_markup=keyboard, parse_mode='HTML')


async def get_current_language(user_id):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    if result is not None:
        return result[0]
    else:
        return 'en'


TRUSTED_USER_ID = CONTENT_ADMIN_ID


async def add_photo_to_db(file_id):
    try:
        cursor.execute("INSERT OR IGNORE INTO photos (file_id) VALUES (?)", (file_id,))
        conn.commit()
        return True
    except Exception as e:
        print(f"Ошибка добавления фото: {e}")
        return False


async def add_video_to_db(file_id):
    try:
        cursor.execute("INSERT OR IGNORE INTO videos (file_id) VALUES (?)", (file_id,))
        conn.commit()
        return True
    except Exception as e:
        print(f"Ошибка добавления видео: {e}")
        return False


LANGUAGES = {
    'ru': {
        'content_sent': "<b>⏳ Контент отправлен на проверку\n\n🔹 Продолжайте отправку контента или возвращайтесь назад</b>",
        'content_error': "<b>❌ Контент не отправлен на проверку\n\n🔹 Для стабильной работы, отправляйте по одному медиафайлу за раз</b>",
    },
    'en': {
        'content_sent': "<b>⏳ Content submitted for review\n\n🔹 Continue sending content or go back</b>",
        'content_error': "<b>❌ The content was not sent for verification\n\n🔹 For stable operation, send media files one at a time</b>",
    }
}


@dp.message(F.photo)
async def handle_photo(message: Message):
    user_id = message.from_user.id
    current_language = await get_current_language(user_id)
    backk = await create_backk_keyboard(current_language)
    username = message.from_user.username
    if not username:
        username = message.from_user.first_name
    if user_id == CONTENT_ADMIN_ID:
        file_id = message.photo[-1].file_id
        success = await add_photo_to_db(file_id)
    elif await get_user_state(user_id) == 'awaiting_content':
        file_id = message.photo[-1].file_id
        await bot.send_photo(ADMIN_ID, file_id, caption=f"Предложенное фото от @{username}\nID:{user_id}")
        await message.reply(LANGUAGES[current_language]['content_sent'], parse_mode='HTML', reply_markup=backk)


@dp.message(F.video)
async def handle_video(message: Message):
    user_id = message.from_user.id
    current_language = await get_current_language(user_id)
    backk = await create_backk_keyboard(current_language)
    username = message.from_user.username
    if not username:
        username = message.from_user.first_name
    if user_id == CONTENT_ADMIN_ID:
        file_id = message.video.file_id
        success = await add_video_to_db(file_id)
    elif await get_user_state(user_id) == 'awaiting_content':
        file_id = message.video.file_id
        await bot.send_video(ADMIN_ID, file_id, caption=f"Предложенное видео от @{username}\nID:{user_id}")
        await message.reply(message, LANGUAGES[current_language]['content_sent'], parse_mode='HTML', reply_markup=backk)


@dp.callback_query(lambda call: call.data == 'back_button')
async def handle_back_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    main_keyboard = await create_main_keyboard(current_language)
    menu_texts = {
        'ru': f"<b>🏠 Главное меню\n\n📢 TG Канал: {TG_CHANNEL}\n\n👤 Поддержка: @{ADMIN_USERNAME} ㅤㅤㅤ</b>",
        'en': f"<b>🏠 Main Menu\n\n📢 TG Channel: {TG_CHANNEL}\n\n👤 Support: @{ADMIN_USERNAME} ㅤㅤㅤ</b>"
    }
    menu_text = menu_texts[current_language]
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=menu_text,
                                reply_markup=main_keyboard, parse_mode='HTML')
    await update_user_state(user_id, None)
    await reset_button_states(user_id, )
    await update_promocode_state(user_id, None)

async def create_purch_keyboard1(language: str) -> InlineKeyboardMarkup:
    button_texts = {
        'ru': {
            'buy_preview': '🛍 Приобрести',
            'market_button': '⬅️ Назад'
        },
        'en': {
            'buy_preview': '🛍 Buy',
            'market_button': '⬅️ Back'
        }
    }

    buy_preview_button = InlineKeyboardButton(
        text=button_texts[language]['buy_preview'],
        callback_data='buy_preview'
    )

    market_button = InlineKeyboardButton(
        text=button_texts[language]['market_button'],
        callback_data='market_button'
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [buy_preview_button],
            [market_button]
        ]
    )

    return keyboard

@dp.callback_query(lambda call: call.data == 'preview')
async def handle_back_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    menu_texts = {
        'ru': f"<b>👀 Предпросмотр\n\n📝 16 файлов, 0.41 GB 👁\n\nДeтcкоe порнo, г3й, мамa и cын, пaпа и дoчь, прuнуждение, изнoс, uнцест\n\nЦена: 1 🍼</b>",
        'en': f"<b>👀 Preview\n\n📝 16 files, 0.41 GB 👁\n\nСhild pоrn, gаy, mоm and sоn, dаd аnd dаughtеr, coеrсion, аbusе, inсеst\n\nPrice: 1 🍼</b>"
    }
    menu_text = menu_texts[current_language]
    keyboard = await create_purch_keyboard1(current_language)

    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=menu_text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )


@dp.callback_query(lambda call: call.data == 'buy_preview')
async def handle_buy_preview(call: CallbackQuery):
    user_id = call.from_user.id

    # Получаем текущий баланс пользователя 💰
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    if not row:
        await bot.answer_callback_query(
            callback_query_id=call.id,
            text="Пользователь не найден",
            show_alert=True
        )
        return

    current_balance = float(row[0])  # Преобразуем к числу, чтобы избежать ошибок сравнения

    # Проверяем достаточно ли средств
    price = 1  # Жестко заданная цена за просмотр превью
    if current_balance >= price:
        new_balance = current_balance - price

        # Списываем средства ✅
        cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?",
                       (new_balance, user_id))
        conn.commit()  # Не забывай сохранять изменения!

        # Определяем язык пользователя 🇷🇺/🇬🇧
        cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
        current_language = cursor.fetchone()[0]

        cursor.execute(
            "INSERT INTO purchases (user_id, product_id, type) VALUES (?, ?, ?)",
            (user_id, 0, 'preview')
        )
        conn.commit()

        # Формируем текст сообщения
        menu_texts = {
            'ru': f"<b>❤️ Спасибо за покупку!\n\n{preview_link}</b>",
            'en': f"<b>❤️ Thank you for your purchase!\n\n{preview_link}</b>"
        }
        menu_text = menu_texts[current_language]

        # Создаем новую клавиатуру после списания
        main_keyboard = await create_purch_keyboard(current_language)

        # Обновляем сообщение
        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=menu_text,
            reply_markup=main_keyboard,
            parse_mode='HTML'
        )
    else:
        # Баланса недостаточно 😔
        await bot.answer_callback_query(
            callback_query_id=call.id,
            text="❌ Недостаточно средств",
            show_alert=True
        )

@dp.callback_query(lambda call: call.data == 'backk_button')
async def handle_backk_button(call, state: FSMContext):
    user_id = call.from_user.id

    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]

    main_keyboard = await create_main_keyboard(current_language)

    menu_texts = {
        'ru': f"<b>🏠 Главное меню\n\n📢 TG Канал: {TG_CHANNEL}\n\n👤 Поддержка: @{ADMIN_USERNAME} ㅤㅤㅤ</b>",
        'en': f"<b>🏠 Main Menu\n\n📢 TG Channel: {TG_CHANNEL}\n\n👤 Support: @{ADMIN_USERNAME} ㅤㅤㅤ</b>"
    }

    await bot.send_message(
        call.message.chat.id,
        text=menu_texts[current_language],
        reply_markup=main_keyboard,
        parse_mode='HTML'
    )

    await update_user_state(user_id, None)
    await update_promocode_state(user_id, None)

    await state.clear()


@dp.callback_query(lambda call: call.data == 'back1_button')
async def handle_market_button(call):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (call.from_user.id,))
    balance = cursor.fetchone()
    texts = {
        'ru': f"<b>🛍 Маркет\n\n💸 Баланс: {balance[0]} 🍼</b>",
        'en': f"<b>🛍 Market\n\n💸 Balance: {balance[0]} 🍼</b>"
    }

    button_texts = {
        'ru': {
            'back': "⬅️ Назад"
        },
        'en': {
            'back': "⬅️ Back"
        }
    }

    message_text = texts.get(current_language)
    kontent = await create_markett_keyboard(current_language, button_texts)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=kontent, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'back2_button')
async def handle_back2_button(call):
    user_id = call.from_user.id
    try:
        cursor.execute("SELECT language, balance FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result:
            current_language = result[0]
            balance = result[1]
        else:
            logging.warning(f"User not found in database: {user_id}")
            return
    except sqlite3.Error as e:
        logging.error(f"Database error in back2_button: {e}")
        return
    texts = {
        'ru': f"<b>🔥 Специальные предложения</b>",
        'en': f"<b>🔥 Special offers</b>",
    }
    offers_keyboard = await create_special_offers_keyboard(current_language)
    try:
        await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                    text=texts[current_language], reply_markup=offers_keyboard, parse_mode='HTML',
                                    disable_web_page_preview=True)
        await update_user_state(user_id, None)
        await update_promocode_state(user_id, None)
    except telebot.apihelper.ApiTelegramException as e:
        logging.error(f"Telegram API error in back2_button: {e}")


@dp.callback_query(lambda call: call.data == 'back3_button')
async def handle_back3_button(call):
    user_id = call.from_user.id

    try:
        await reset_button_states(user_id)

        cursor.execute(
            "SELECT language, premium_days, balance, invited_count FROM users WHERE user_id = ?",
            (user_id,)
        )
        user_data = cursor.fetchone()

        if user_data:
            current_language = user_data[0]
            premium_days = user_data[1]
            balance = user_data[2]
            invited_count = user_data[3]
        else:
            logging.warning(f"User not found in database: {user_id}")
            return

    except sqlite3.Error as e:
        logging.error(f"Database error in back3_button: {e}")
        return

    if premium_days is not None and isinstance(premium_days, (int, float)) and premium_days > 0:
        premium_status = "Активен" if current_language == "ru" else "Active"
        premium_end_date = (datetime.now() + timedelta(days=premium_days)).strftime("%Y-%m-%d")
    else:
        premium_status = "Отсутствует" if current_language == "ru" else "Inactive"
        premium_end_date = None
    texts = {
        'ru': {
            'title': "👤 Ваш профиль —",
            'level': "🏵 Уровень —",
            'id': "🔑 ID:",
            'balance': "💸 Баланс:",
            'premium': "⚜️ Premium:",
            'invited': "💙 Приглашено реф-ов:",
            'earned': "💰 Заработано с реф-ов:",
            'active': "Активен",
            'inactive': "Отсутствует",
        },
        'en': {
            'title': "👤 Your Profile —",
            'level': "🏵 level —",
            'id': "🔑 ID:",
            'balance': "💸 Balance:",
            'premium': "⚜️ Premium:",
            'invited': "💙 Referrals Invited:",
            'earned': "💰 Earned from Referrals:",
            'active': "Available",
            'inactive': "Not Available",
        }
    }
    lang_texts = texts.get(current_language, texts['en'])  # async default to English if language is not found
    username = call.from_user.username
    first_name = call.from_user.first_name
    if username:
        profile_link = f"<a href=\"https://t.me/{username}\">{first_name}</a>"
    else:
        profile_link = first_name
    cursor.execute("""
        SELECT level, xp
        FROM users WHERE user_id = ?
    """, (user_id,))
    result = cursor.fetchone()

    if not result:
        return

    level, xp = result

    next_level = level + 1
    next_required_xp = LEVEL_REQUIREMENTS.get(next_level)

    if next_required_xp:
        xp_to_next = max(next_required_xp - xp, 0)
        progress_text = f"[{xp}/{next_required_xp} EXP]"
    else:
        progress_text = f"[{xp} EXP]"

    message_text = (
        f"<b>{lang_texts['title']} {profile_link}</b>\n\n"
        f"<b>{lang_texts['level']} {level} {progress_text}</b>\n\n"
        f"<b>{lang_texts['id']}</b> <code>{user_id}</code>\n"
        f"<b>{lang_texts['balance']}</b> {balance} 🍼\n"
        f"<b>{lang_texts['premium']}</b> {premium_status}\n\n"
        f"<b>{lang_texts['invited']}</b> {invited_count}\n"
        f"<b>{lang_texts['earned']}</b> {invited_count * 12} 🍼"
    )
    profile_keyboard = await create_profile_keyboard(current_language)
    try:
        await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                    reply_markup=profile_keyboard, parse_mode='HTML', disable_web_page_preview=True)
        await update_user_state(user_id, None)
        await update_promocode_state(user_id, None)
    except telebot.apihelper.ApiTelegramException as e:
        logging.error(f"Telegram API error in back3_button: {e}")


@dp.callback_query(lambda call: call.data == 'back4_button')
async def handle_back4_button(call):
    user_id = call.from_user.id  # Получаем ID пользователя
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    menu_texts = {
        'ru': "<b>🌅 Галерея\n\n🖼 Фото: 2 🍼\n📹 Видео: 3 🍼\n\nПри наличии ⚜️ Premium подписки: 0 🍼\n<code>+ постоянный доступ к галерее</code>\n<code>+ возможность скачивать, сохранять и пересылать контент</code></b>",
        'en': "<b>🌅 Gallery\n\n🖼 Photo: 2 🍼\n📹 Video: 3 🍼\n\nWith ⚜️ Premium subscription: 0 🍼\n<code>+ constant access to the gallery</code>\n<code>+ ability to download, save, and forward content</code></b>"
    }
    gallery_keyboard = await create_gallery_keyboard(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=menu_texts[current_language], reply_markup=gallery_keyboard, parse_mode='HTML')
    await update_user_state(user_id, None)
    await update_promocode_state(user_id, None)


@dp.callback_query(lambda call: call.data == 'back5_button')
async def handle_back_button(call):
    try:
        user_id = call.from_user.id
        cursor.execute("SELECT receive_invite_notifications, language FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result is None:
            await bot.send_message(call.message.chat.id, "Пользователь не найден.")
            return
        receive_invite_notifications = result[0]
        current_language = result[1]
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        balance_result = cursor.fetchone()
        balance = balance_result[0] if balance_result else 0  # Обработка случая, если balance None
        cursor.execute("SELECT invited_count FROM users WHERE user_id = ?", (user_id,))
        invited_count_result = cursor.fetchone()
        invited_count = invited_count_result[
            0] if invited_count_result else 0  # Обработка случая, если invited_count None
        earn = invited_count * 12
        invited = invited_count

        # helper: форматирование — если целое, без .0, иначе до 2 знаков, без лишних нулей
        def fmt(value):
            # value может быть int/float
            v = float(value)
            if v.is_integer():
                return str(int(v))
            # форматируем с двумя знаками и удаляем лишние нули/точку
            return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

        rub = fmt(earn / 10)
        rubb = fmt(balance / 10)
        dollar = fmt(earn / 100)
        dollarr = fmt(balance / 100)

        texts = {
            'ru': {
                'title': "⚡️ Реферальная система",
                'description': f"<b>Чтобы пользователь стал вашим рефералом, он должен перейти по Вашей реферальной ссылке и зайти в главное меню\n\nВаша реферальная ссылка:\n<code>https://t.me/{BOT_NICKNAME}?start={user_id}</code>\n\nБаланс: {balance} 🍼 ≈ {rubb}₽\nЗаработано с реф-ов: {earn} ≈ {rub}₽\n\nПолучай: +12 🍼 и +1 EXP за каждого нового реферала!</b>"
            },
            'en': {
                'title': "⚡️ Referral System",
                'description': f"<b>For a user to become your referral, they must follow your referral link and enter the main menu\n\nYour referral link:\n<code>https://t.me/{BOT_NICKNAME}?start={user_id}</code>\n\nBalance: {balance} 🍼 ≈ {rubb}₽\nRefs invited: {invited}\nRefs earned: {earn} 🍼 ≈ {dollar}$\n\nEarn: +12 🍼 and +1 EXP for each new referral!</b>"
            }
        }
        referal_system = await generate_referal_system(user_id, receive_invite_notifications)
        await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                    text=f"<b>{texts[current_language]['title']}\n\n{texts[current_language]['description']}</b>",
                                    reply_markup=referal_system, parse_mode='HTML')
    except Exception as e:
        pass
    await update_user_state(user_id, None)
    await update_promocode_state(user_id, None)


@dp.callback_query(lambda call: call.data == 'back7_button')
async def handle_cases_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance, free_dice FROM users WHERE user_id = ?", (user_id,))
    user_record = cursor.fetchone()
    if user_record is None:
        await bot.answer_callback_query(call.id, text="Пользователь не найден.")
        return
    balance, free_dice = user_record
    texts = {
        'ru': f'<b>💼 Выберите кейс\n\n💸 Баланс: {balance} 🍼\n🆓 Бесплатные открытия: {free_dice}</b>',
        'en': f'<b>💼 Choose case\n\n💸 Balance: {balance} 🍼\n🆓 Free openings: {free_dice}</b>'
    }

    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=await create_cases_keyboard(current_language), parse_mode='HTML')


async def generate_referal_system(user_id, receive_invite_notifications):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'
    texts = {
        'ru': {
            'top': "🚀 Топ-лист",
            'notification_on': "🔔 Оповещения",
            'notification_off': "🔕 Оповещения",
            'manuals': "📖 Мануалы",
            'viv': "💸 Вывод",
            'back_button': "⬅️ Назад"
        },
        'en': {
            'top': "🚀 Top",
            'notification_on': "🔔 Notifications",
            'notification_off': "🔕 Notifications",
            'manuals': "📖 Manuals",
            'viv': "💸 Withdraw",
            'back_button': "⬅️ Back"
        }
    }
    if receive_invite_notifications:
        notification_text = texts[current_language]['notification_on']
        toggle_data = f"toggle_notifications_{user_id}_off"
    else:
        notification_text = texts[current_language]['notification_off']
        toggle_data = f"toggle_notifications_{user_id}_on"

    referal_system = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=texts[current_language]['top'], callback_data="top_button")
        ],
        [
            InlineKeyboardButton(text=texts[current_language]['manuals'], callback_data="manuals_button"),
            InlineKeyboardButton(text=notification_text, callback_data=toggle_data)
        ],
        [
            InlineKeyboardButton(text=texts[current_language]['viv'], callback_data="withdraw"),
            InlineKeyboardButton(text=texts[current_language]['back_button'], callback_data="back3_button")
        ]
    ])
    return referal_system


# Обработчик нажатия кнопки "withdraw"
@dp.callback_query(F.data == "withdraw")
async def withdraw_callback(callback_query: CallbackQuery, state: FSMContext):
    user = callback_query.from_user
    user_id = user.id
    await callback_query.answer()
    # Баланс и количество приглашённых того же пользователя
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance_result = cursor.fetchone()
    balance = balance_result[0] if balance_result else 0

    cursor.execute("SELECT invited_count FROM users WHERE user_id = ?", (user_id,))
    invited_count_result = cursor.fetchone()
    invited_count = invited_count_result[0] if invited_count_result else 0

    earn = invited_count * 12
    invited = invited_count

    # helper: форматирование — если целое, без .0, иначе до 2 знаков, без лишних нулей
    def fmt(value):
        # value может быть int/float
        v = float(value)
        if v.is_integer():
            return str(int(v))
        # форматируем с двумя знаками и удаляем лишние нули/точку
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    rub = fmt(earn / 10)
    rubb = fmt(balance / 10)
    dollar = fmt(earn / 100)
    dollarr = fmt(balance / 100)

    text = (
        "<b>💸 Введите сумму вывода (в 🍼):\n\nВывод осуществлется через @CryptoBot\n\n"
        f"💰 Баланс: {balance} 🍼 ≈ {rubb}₽</b>"
    )
    cancel_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back5_button")]
        ]
    )

    # Редактируем текущее сообщение или отправляем новое пользователю
    if callback_query.message:
        await callback_query.message.edit_text(text, reply_markup=cancel_kb, parse_mode='HTML')
    else:
        # если нет исходного сообщения — отправим личное сообщение пользователю
        await bot.send_message(user.id, text, reply_markup=cancel_kb, parse_mode='HTML')

    # переводим в состояние ожидания суммы
    await state.set_state(WithdrawStates.waiting_amount)


# Обработчик отмены (только в состоянии ожидания суммы)
@dp.callback_query(F.data == "cancel_withdraw", WithdrawStates.waiting_amount)
async def cancel_withdraw(callback_query: CallbackQuery, state: FSMContext):
    await callback_query.answer("Вывод отменён", show_alert=False)
    # снимаем состояние
    await state.clear()
    # можно восстановить стартовую клавиатуру/текст, если нужно:
    # if callback_query.message:
    #     await callback_query.message.edit_text("...", reply_markup=create_start_keyboard(...))


async def decrease_balance(user_id: int, amount: float) -> bool:
    """
    Списывает указанную сумму с баланса пользователя.

    :param user_id: ID пользователя
    :param amount: Сумма для списания
    :return: True, если операция успешна, False в противном случае
    """
    try:
        # Получаем текущий баланс пользователя
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        balance_result = cursor.fetchone()
        if balance_result is None:
            return False  # Пользователь не найден

        current_balance = balance_result[0]
        if current_balance < amount:
            return False  # Недостаточно средств

        # Списываем сумму
        new_balance = current_balance - amount
        cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, user_id))
        conn.commit()  # Не забудьте подключить базу данных и использовать conn.commit()
        return True
    except Exception as e:
        print(f"Ошибка при списании баланса: {e}")
        return False


# create_withdraw_request — добавляем username в callback_data (защищаем от ':')
async def create_withdraw_request(user_id: int, amount: float, username: str, state: FSMContext) -> None:
    def fmt(value):
        v = float(value)
        if v.is_integer():
            return str(int(v))
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    amount_str = fmt(amount)
    username_for_admin = f"{username}" if username else str(user_id)
    admin_text = f"<b>{username_for_admin} поставил на вывод {amount_str} 🍼 ≈ {int(float(amount_str) / 10)}₽</b>"

    admin_message = await bot.send_message(ADMIN_ID, admin_text,
                                           parse_mode="HTML")  # сначала отправляем, чтобы получить message_id

    # безопасно положим username в callback_data (убираем двоеточия, если они вдруг есть)
    username_safe = (username or "").replace(":", "")

    # Теперь формируем клавиатуру и включаем admin_message.message_id и username_safe в callback_data
    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Одобрить",
                    callback_data=f"approve_withdraw:{user_id}:{amount_str}:{admin_message.message_id}:{username_safe}"
                ),
                InlineKeyboardButton(
                    text="Отклонить",
                    callback_data=f"reject_withdraw:{user_id}:{amount_str}:{admin_message.message_id}:{username_safe}"
                )
            ]
        ]
    )

    # Обновляем сообщение админу, чтобы прикрепить клавиатуру
    await bot.edit_message_reply_markup(chat_id=ADMIN_ID, message_id=admin_message.message_id, reply_markup=admin_kb)

    # (опционально) сохраняем в state заявки, если нужно
    await state.update_data({
        "request_admin_message_id": admin_message.message_id,
        "request_admin_chat_id": ADMIN_ID
    })


# approve_withdraw — парсим username (если есть) и сохраняем в state
@dp.callback_query(F.data.startswith("approve_withdraw"))
async def approve_withdraw(callback_query: CallbackQuery, state: FSMContext):
    data = callback_query.data.split(":")
    user_id = int(data[1])
    amount = float(data[2])
    admin_message_id = int(data[3]) if len(data) > 3 and data[3] else None
    username = data[4] if len(data) > 4 and data[4] != "" else None

    # Спрашиваем у админа ссылку
    await bot.send_message(callback_query.from_user.id, "Введите ссылку для пользователя:")

    # Сохраняем данные в state админа, включая admin_message_id и username
    await state.update_data(user_id=user_id, amount=amount, admin_message_id=admin_message_id, username=username)

    # Устанавливаем состояние ожидания ссылки
    await state.set_state(WithdrawStates.waiting_link)
    await callback_query.answer()


commands = {
    '/start': '♻️ Перезапустить бота'
}


async def set_commands():
    bot_commands = [BotCommand(command=cmd.lstrip('/'), description=desc) for cmd, desc in commands.items()]
    await bot.set_my_commands(bot_commands)


# reject_withdraw — убираем аргумент username из сигнатуры, читаем из callback_data
@dp.callback_query(F.data.startswith("reject_withdraw"))
async def reject_withdraw(callback_query: CallbackQuery, state: FSMContext):
    data = callback_query.data.split(":")
    user_id = int(data[1])
    amount = float(data[2])
    admin_message_id = int(data[3]) if len(data) > 3 and data[3] else None
    username = data[4] if len(data) > 4 and data[4] != "" else None

    # Возвращаем сумму на баланс пользователя
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()

    def fmt(value):
        v = float(value)
        if v.is_integer():
            return str(int(v))
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    cursor.execute("SELECT language FROM users WHERE user_id = ?", (callback_query.from_user.id,))
    current_language = cursor.fetchone()[0]
    backk = await create_mm_keyboard(current_language)

    # Уведомляем пользователя
    await bot.send_message(user_id,
                           f"<b>❌ Ваш запрос на вывод {fmt(amount)} 🍼 был отклонен\n\n💸 Сумма возвращена на ваш баланс</b>",
                           parse_mode='HTML', reply_markup=backk)
    amount_str = fmt(amount)
    username_for_admin = f"{username}" if username else str(user_id)
    if admin_message_id:
        rub = amount / 10
        await bot.edit_message_text(
            chat_id=ADMIN_ID,
            message_id=admin_message_id,
            text=f"<b>{username_for_admin} поставил на вывод {amount_str} 🍼 ≈ {int(float(amount_str) / 10)}₽\n\n❌ Отклонено</b>",
            reply_markup=None, parse_mode='HTML'
        )

    await callback_query.answer()


# process_link — убираем параметр username, берём username из state
@dp.message(WithdrawStates.waiting_link)
async def process_link(message: Message, state: FSMContext):
    data = await state.get_data()
    user_id = data.get("user_id")
    amount = data.get("amount")
    admin_message_id = data.get("admin_message_id")
    username = data.get("username")  # может быть None

    # ... ваша логика формирования url и отправки пользователю ...
    raw_url = message.text or ""
    if raw_url and not raw_url.startswith(("http://", "https://")):
        raw_url = "https://" + raw_url

    url_button = InlineKeyboardButton(text="💸 Активировать чек", url=raw_url)
    main_button = InlineKeyboardButton(text="🏠 Главное меню", callback_data="backk_button")
    url_kb = InlineKeyboardMarkup(inline_keyboard=[[url_button], [main_button]])

    rub = amount / 10

    def fmt(value):
        v = float(value)
        if v.is_integer():
            return str(int(v))
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    await bot.send_message(
        chat_id=user_id,
        text=f"<b>✅ Ваш запрос на вывод {fmt(rub)}₽ одобрен\n\n🎁 Чек: {html.escape(message.text or '')}</b>",
        reply_markup=url_kb,
        parse_mode="HTML"
    )
    amount_str = fmt(amount)
    username_for_admin = f"{username}" if username else str(user_id)
    if admin_message_id:
        rub = amount / 10
        await bot.edit_message_text(
            chat_id=ADMIN_ID,
            message_id=admin_message_id,
            text=f"<b>{username_for_admin} поставил на вывод {amount_str} 🍼 ≈ {int(float(amount_str) / 10)}₽\n\n✅ Одобрено</b>",
            reply_markup=None, parse_mode='HTML'
        )
    await state.clear()


# Обработчик ввода суммы (в состоянии ожидания)
@dp.message(WithdrawStates.waiting_amount)
async def process_withdraw_amount(message: Message, state: FSMContext):
    user = message.from_user
    user_id = user.id
    text = message.text.strip()
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (message.from_user.id,))
    current_language = cursor.fetchone()[0]
    backk = await create_tq_keyboard(current_language)
    # Парсим сумму (поддерживаем целые и дробные с запятой)
    try:
        amount = float(text.replace(",", "."))
    except ValueError:
        await bot.send_message(message.chat.id, "<b>❌ Неверный формат суммы</b>",
                               parse_mode="HTML", reply_to_message_id=message.message_id, reply_markup=backk)
        return
    rub = amount / 10
    if amount < 200:
        # Исправлена опечатка parse_mode="HTML"
        await bot.send_message(message.chat.id, "<b>❌ Сумма вывода должна быть не менее 200 🍼</b>",
                               parse_mode="HTML", reply_to_message_id=message.message_id, reply_markup=backk)
        return

    # Получаем текущий баланс пользователя
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance_result = cursor.fetchone()
    balance = balance_result[0] if balance_result else 0

    if balance is None:
        await bot.send_message(message.chat.id, "Пользователь не найден в БД.",
                               parse_mode="HTML", reply_to_message_id=message.message_id)
        await state.clear()
        return
    if amount > balance:
        await bot.send_message(message.chat.id, "<b>❌ Недостаточно средств</b>",
                               parse_mode="HTML", reply_to_message_id=message.message_id, reply_markup=backk)
        return

    # Пытаемся списать средства (лучше делать это в транзакции)
    success = await decrease_balance(user_id, amount)
    if not success:
        await bot.send_message(message.chat.id, "Ошибка списания средств. Попробуйте позже.",
                               parse_mode="HTML", reply_to_message_id=message.message_id)
        await state.clear()
        return

    # Отправляем сообщение админу о новой заявке на вывод
    # если хотите username с @, используйте так:
    username_for_admin = f"@{user.username}" if user.username else (user.first_name or str(user.id))
    await create_withdraw_request(user_id, amount, username_for_admin, state)

    # helper: форматирование — если целое, без .0, иначе до 2 знаков, без лишних нулей
    def fmt(value):
        # value может быть int/float
        v = float(value)
        if v.is_integer():
            return str(int(v))
        # форматируем с двумя знаками и удаляем лишние нули/точку
        return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

    amount = fmt(amount)
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (message.from_user.id,))
    current_language = cursor.fetchone()[0]
    backk = await create_mm_keyboard(current_language)
    await bot.send_message(message.chat.id,
                           "<b>✅ Ваша заявка на вывод принята и передана в обработку\n\n"
                           f"🎁 Вам придет чек от саппорта, который нужно будет активировать чтобы получить {int(float(amount) / 10)}₽ в @CryptoBot</b>",
                           parse_mode="HTML", reply_to_message_id=message.message_id, reply_markup=backk)

    # снимаем состояние
    await state.clear()


# -*- coding: utf-8 -*-
"""
Надёжный модуль начисления бонусов за топ-3 по приглашениям.

Особенности и улучшения:
- Таблица `awarded_periods` с UNIQUE(mode, period_start, period_end) и статусом предотвращает повторное начисление
  и гонки при параллельных запусках. При необходимости применяется дедлок/«стэйл»-таймаут для зомби-задач.
- Транзакция на обновление балансов и запись awarded_bonuses. Уведомления отправляются ПОСЛЕ коммита.
- Подробное логирование, устойчивость к ошибкам при отправке сообщений.
- Полная совместимость с предположениями вашего окружения (conn, cursor, bot, create_thanks_keyboard, tg_exceptions).

Примечание: при интеграции замените/передайте реальные объекты conn, cursor, bot, create_thanks_keyboard, tg_exceptions.
"""

import asyncio
import logging
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
from typing import Optional, List, Tuple

# Конфигурация бонусов
DAILY_BONUSES = [150, 100, 50]
MONTHLY_BONUSES = [500, 250, 100]

# Считать "застрявшей" попытку начислений, если она начата раньше, чем STALE_SECONDS назад
STALE_SECONDS = 60 * 60  # 1 час


# ------------------ Вспомогательные функции и инициализация таблиц ------------------

def _to_utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo("UTC"))
    utc = dt.astimezone(ZoneInfo("UTC"))
    return utc.replace(tzinfo=None).isoformat(sep=' ', timespec='seconds')


def init_tables(conn, cursor):
    """Создаёт необходимые таблицы, если их ещё нет."""
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS awarded_periods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mode TEXT NOT NULL,
            period_start TEXT NOT NULL,
            period_end TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            finished_at TEXT,
            UNIQUE(mode, period_start, period_end)
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS awarded_bonuses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            place INTEGER NOT NULL,
            mode TEXT NOT NULL,
            period_start TEXT,
            period_end TEXT,
            awarded_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def compute_period(run_dt: datetime, tz: ZoneInfo, period_type: str, mode: str) -> Tuple[datetime, datetime]:
    if mode == 'daily':
        if period_type == 'last_24h':
            end = run_dt.astimezone(ZoneInfo("UTC"))
            start = (run_dt - timedelta(days=1)).astimezone(ZoneInfo("UTC"))
            return start, end
        elif period_type == 'yesterday':
            local_date = run_dt.astimezone(tz).date()
            start_local = datetime.combine(local_date - timedelta(days=1), time(0, 0), tzinfo=tz)
            end_local = datetime.combine(local_date, time(0, 0), tzinfo=tz)
            return start_local.astimezone(ZoneInfo("UTC")), end_local.astimezone(ZoneInfo("UTC"))
        else:
            raise ValueError("Unknown period_type for daily: use 'last_24h' or 'yesterday'.")

    elif mode == 'monthly':
        if period_type == 'last_30d':
            end = run_dt.astimezone(ZoneInfo("UTC"))
            start = (run_dt - timedelta(days=30)).astimezone(ZoneInfo("UTC"))
            return start, end
        elif period_type == 'calendar_month':
            local_now = run_dt.astimezone(tz)
            first_of_this_month = datetime.combine(local_now.replace(day=1).date(), time(0, 0), tzinfo=tz)
            if first_of_this_month.month == 1:
                prev_month = 12
                prev_year = first_of_this_month.year - 1
            else:
                prev_month = first_of_this_month.month - 1
                prev_year = first_of_this_month.year
            start_local = datetime(prev_year, prev_month, 1, 0, 0, tzinfo=tz)
            end_local = first_of_this_month
            return start_local.astimezone(ZoneInfo("UTC")), end_local.astimezone(ZoneInfo("UTC"))
        else:
            raise ValueError("Unknown period_type for monthly: use 'last_30d' or 'calendar_month'.")

    else:
        raise ValueError("mode must be 'daily' or 'monthly'")


# ------------------ Фиксация периода (reserve) и логика предотвращения дублей ------------------

def try_reserve_period(conn, cursor, mode: str, period_start_iso: str, period_end_iso: str,
                       stale_seconds: int = STALE_SECONDS) -> bool:
    """Пытается зарезервировать период для начисления.

    Возвращает True, если текущий процесс получил исключительное право начислять для этого периода.
    Возвращает False, если период уже обработан (status='done') или другой процесс уже выполняет начисление
    и его время создания не устарело.

    Механика:
    - Попытка INSERT OR IGNORE записи со status='in_progress'.
    - Чтение существующей записи. Если status='done' => отказ.
    - Если status='in_progress' и created_at старше stale_seconds => считаем её мёртвой и перезаписываем created_at => берем право.
    - Если we inserted ourselves (created_at == now) => берем право.
    - Иначе => отказ (кто-то другой уже работает).
    """
    now_iso = _to_utc_iso(datetime.now(ZoneInfo('UTC')))
    try:
        # Попытка вставки; если запись уже есть, она останется прежней
        cursor.execute(
            "INSERT OR IGNORE INTO awarded_periods (mode, period_start, period_end, status, created_at) VALUES (?, ?, ?, 'in_progress', ?)",
            (mode, period_start_iso, period_end_iso, now_iso),
        )
        conn.commit()

        # Читаем запись — чтобы понять, кто владеет
        cursor.execute(
            "SELECT id, status, created_at FROM awarded_periods WHERE mode = ? AND period_start = ? AND period_end = ?",
            (mode, period_start_iso, period_end_iso),
        )
        row = cursor.fetchone()
        if not row:
            # Ничего не вставлено и не найдено — странная ситуация, отказ
            logging.warning("try_reserve_period: запись не найдена после INSERT OR IGNORE: %s %s %s", mode,
                            period_start_iso, period_end_iso)
            return False

        rec_id, status, created_at = row[0], row[1], row[2]

        if status == 'done':
            logging.info("Период уже обработан (done): %s %s %s", mode, period_start_iso, period_end_iso)
            return False

        # Если это наша свежая запись — мы получили право
        if created_at == now_iso and status == 'in_progress':
            logging.info("Успешно зарезервирован период (новая запись) %s %s %s", mode, period_start_iso,
                         period_end_iso)
            return True

        # Иначе — запись уже существовала. Проверим время создания
        try:
            created_dt = datetime.fromisoformat(created_at)
        except Exception:
            # Невалидный формат — считаем за старую и забираем
            created_dt = datetime(1970, 1, 1)

        age = (datetime.now() - created_dt).total_seconds()
        if status == 'in_progress' and age > stale_seconds:
            # Считаем предыдущую попытку мертвой, перезаписываем created_at и берем право
            cursor.execute(
                "UPDATE awarded_periods SET created_at = ?, status = 'in_progress' WHERE id = ?",
                (now_iso, rec_id),
            )
            conn.commit()
            logging.warning("Застрявшая запись перехвачена и перезаписана: %s (age=%.0f s)", rec_id, age)
            return True

        # Иначе кто-то другой недавно начал обработку
        logging.info("Период уже в процессе начисления другим процессом: %s %s %s", mode, period_start_iso,
                     period_end_iso)
        return False

    except Exception:
        logging.exception("Ошибка при попытке зарезервировать период для начислений")
        try:
            conn.rollback()
        except Exception:
            logging.exception("Ошибка при rollback в try_reserve_period")
        return False


def mark_period_done(conn, cursor, mode: str, period_start_iso: str, period_end_iso: str):
    finished_at = _to_utc_iso(datetime.now(ZoneInfo('UTC')))
    try:
        cursor.execute(
            "UPDATE awarded_periods SET status = 'done', finished_at = ? WHERE mode = ? AND period_start = ? AND period_end = ?",
            (finished_at, mode, period_start_iso, period_end_iso),
        )
        conn.commit()
    except Exception:
        logging.exception("Не удалось пометить период как done")
        try:
            conn.rollback()
        except Exception:
            logging.exception("Ошибка при rollback в mark_period_done")


# ------------------ Основная функция начисления ------------------

async def award_top_bonuses(
        conn,
        cursor,
        bot,
        create_thanks_keyboard,
        tg_exceptions,
        mode: str = 'daily',
        period_type: str = 'last_24h',
        run_dt: Optional[datetime] = None,
        tz_str: str = 'UTC',
):
    tz = ZoneInfo(tz_str)

    try:
        if run_dt is None:
            now_local = datetime.now(tz)
        else:
            if run_dt.tzinfo is None:
                run_dt = run_dt.replace(tzinfo=tz)
            now_local = run_dt.astimezone(tz)

        init_tables(conn, cursor)

        if mode not in ('daily', 'monthly'):
            raise ValueError("mode must be 'daily' or 'monthly'")
        if mode == 'monthly' and period_type not in ('last_30d', 'calendar_month'):
            raise ValueError("Для mode='monthly' используйте period_type='last_30d' или 'calendar_month'")
        if mode == 'daily' and period_type not in ('last_24h', 'yesterday'):
            raise ValueError("Для mode='daily' используйте period_type='last_24h' или 'yesterday'")

        start_utc_dt, end_utc_dt = compute_period(now_local, tz, period_type, mode)
        period_start_iso = _to_utc_iso(start_utc_dt)
        period_end_iso = _to_utc_iso(end_utc_dt)

        logging.info("Попытка начисления бонусов mode=%s period_start=%s period_end=%s", mode, period_start_iso,
                     period_end_iso)

        # Резервируем период — атомарная защита от дублей/гонок
        reserved = try_reserve_period(conn, cursor, mode, period_start_iso, period_end_iso)
        if not reserved:
            logging.info("Отмена: период уже обрабатывается или уже обработан")
            return

        # Получаем топ-3 по referrals за период
        cursor.execute(
            "SELECT inviter_id, COUNT(*) AS cnt FROM referrals WHERE invited_at >= ? AND invited_at < ? GROUP BY inviter_id ORDER BY cnt DESC LIMIT 3",
            (period_start_iso, period_end_iso),
        )
        rows = cursor.fetchall()

        logging.debug("rows from referrals query: %s", rows)

        if not rows:
            logging.info("Нет пользователей в топе для mode=%s period=%s", mode, period_start_iso)
            # Помечаем период как обработанный, чтобы не пытаться снова
            mark_period_done(conn, cursor, mode, period_start_iso, period_end_iso)
            return

        bonuses = DAILY_BONUSES if mode == 'daily' else MONTHLY_BONUSES

        inviter_ids: List[int] = []
        for r in rows:
            try:
                inviter_ids.append(int(r[0]))
            except Exception:
                logging.exception("Некорректный inviter_id в таблице referrals: %s", r[0])

        # Получаем языки и флаг уведомлений для всех победителей
        placeholders = ','.join('?' for _ in inviter_ids)
        cursor.execute(
            f"SELECT user_id, language, receive_invite_notifications FROM users WHERE user_id IN ({placeholders})",
            tuple(inviter_ids) if inviter_ids else (),
        )
        users_map = {r[0]: (r[1] or 'ru', bool(r[2])) for r in cursor.fetchall()} if inviter_ids else {}

        # Транзакция: обновляем балансы и записываем awarded_bonuses
        try:
            conn.execute('BEGIN')
            for idx, r in enumerate(rows):
                try:
                    inviter_id_int = int(r[0])
                except Exception:
                    logging.exception("inviter_id не является целым числом: %s", r[0])
                    continue

                place = idx + 1
                bonus = bonuses[idx] if idx < len(bonuses) else 0

                try:
                    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bonus, inviter_id_int))
                except Exception:
                    logging.exception("Не удалось обновить баланс для user %s", inviter_id_int)

                try:
                    cursor.execute(
                        "INSERT INTO awarded_bonuses (user_id, amount, place, mode, period_start, period_end, awarded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            inviter_id_int,
                            bonus,
                            place,
                            mode,
                            period_start_iso,
                            period_end_iso,
                            _to_utc_iso(datetime.now(ZoneInfo('UTC'))),
                        ),
                    )
                except Exception:
                    logging.exception("Не удалось записать awarded_bonuses для user %s", inviter_id_int)

            conn.commit()
        except Exception:
            logging.exception("Ошибка при транзакции обновления балансов/awarded_bonuses — откат")
            try:
                conn.rollback()
            except Exception:
                logging.exception("Ошибка при rollback транзакции")
            # Сбрасываем маркер (или помечаем как failed) — чтобы не блокировать период навсегда.
            try:
                cursor.execute(
                    "UPDATE awarded_periods SET status = 'failed', finished_at = ? WHERE mode = ? AND period_start = ? AND period_end = ?",
                    (_to_utc_iso(datetime.now(ZoneInfo('UTC'))), mode, period_start_iso, period_end_iso),
                )
                conn.commit()
            except Exception:
                logging.exception("Не удалось пометить awarded_periods как failed")
            return

        # Помечаем период как обработанный
        mark_period_done(conn, cursor, mode, period_start_iso, period_end_iso)

        logging.info("Успешно начислены бонусы (mode=%s, period=%s)", mode, period_start_iso)

        # Отправляем уведомления победителям (вне транзакции)
        for idx, r in enumerate(rows):
            try:
                inviter_id_int = int(r[0])
            except Exception:
                continue

            place = idx + 1
            bonus = bonuses[idx] if idx < len(bonuses) else 0
            lang, notify = users_map.get(inviter_id_int, ('ru', True))
            if lang not in ('ru', 'en'):
                lang = 'ru'

            if not notify:
                logging.debug("Пользователь %s отключил уведомления", inviter_id_int)
                continue

            texts = {
                'ru': f"🏆 Поздравляем!\n\n🚀 Вы заняли #{place} место по приглашениям за период и получили +{bonus} 🍼 на баланс",
                'en': f"🏆 Congrats!\n\n🚀 You ranked #{place} by referrals for the period and received +{bonus} 🍼",
            }
            try:
                markup = await create_thanks_keyboard(lang)
                await bot.send_message(inviter_id_int, texts[lang], parse_mode='HTML', reply_markup=markup)
            except (tg_exceptions.BotBlocked, tg_exceptions.ChatNotFound):
                logging.info("Не могу отправить сообщение пользователю %s — заблокирован или не найден", inviter_id_int)
            except tg_exceptions.TelegramBadRequest as e:
                logging.exception("BadRequest при отправке пользователю %s: %s", inviter_id_int, e)
            except Exception:
                logging.exception("Не удалось уведомить user %s", inviter_id_int)

    except Exception:
        logging.exception("Ошибка при начислении бонусов")


# ------------------ Планировщики (как в вашем примере) ------------------

async def schedule_daily_at(hour: int, minute: int = 0, tz_str: str = 'UTC', mode: str = 'daily',
                            period_type: str = 'yesterday', **kwargs):
    tz = ZoneInfo(tz_str)
    while True:
        now = datetime.now(tz)
        today_target = datetime.combine(now.date(), time(hour, minute), tzinfo=tz)
        if today_target <= now:
            today_target = today_target + timedelta(days=1)
        wait_seconds = (today_target - now).total_seconds()
        logging.info("Следующее начисление запланировано на %s (в %s) через %.0f секунд", today_target.isoformat(),
                     tz_str, wait_seconds)
        await asyncio.sleep(wait_seconds)
        try:
            await award_top_bonuses(conn, cursor, bot, create_thanks_keyboard, tg_exceptions, mode=mode,
                                    period_type=period_type, run_dt=today_target, tz_str=tz_str)
        except Exception:
            logging.exception("Ошибка при выполнении ежедневного начисления")


def _last_day_of_month(year: int, month: int) -> int:
    if month == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month + 1, 1)
    return (next_month - timedelta(days=1)).day


async def schedule_monthly_on(day: int = 1, hour: int = 0, minute: int = 5, tz_str: str = 'UTC',
                              period_type: str = 'calendar_month', **kwargs):
    tz = ZoneInfo(tz_str)
    while True:
        now = datetime.now(tz)
        target_year = now.year
        target_month = now.month
        day_for_this_month = min(day, _last_day_of_month(target_year, target_month))
        target_dt = datetime(target_year, target_month, day_for_this_month, hour, minute, tzinfo=tz)
        if target_dt <= now:
            if target_month == 12:
                target_month = 1
                target_year += 1
            else:
                target_month += 1
            day_for_next = min(day, _last_day_of_month(target_year, target_month))
            target_dt = datetime(target_year, target_month, day_for_next, hour, minute, tzinfo=tz)

        wait_seconds = (target_dt - now).total_seconds()
        logging.info("Следующее ежемесячное начисление запланировано на %s (в %s)", target_dt.isoformat(), tz_str)
        await asyncio.sleep(wait_seconds)
        try:
            await award_top_bonuses(conn, cursor, bot, create_thanks_keyboard, tg_exceptions, mode='monthly',
                                    period_type=period_type, run_dt=target_dt, tz_str=tz_str)
        except Exception:
            logging.exception("Ошибка при выполнении ежемесячного начисления")


@dp.callback_query(lambda call: call.data == 'manuals_button')
async def handle_manuals_button(call):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    current_language = cursor.fetchone()[0]
    texts = {
        'ru': {
            'description': f"<b>📖 Мануалы по привлечению рефералов\n\n🤍 Привлечение трафика через тт\n<a href=\"https://telegra.ph/Sposob-trafika-iz-TikTok-02-14\">└Обычный способ пиара</a>\n<a href=\"https://telegra.ph/Uluchshennyj-sposob-trafika-s-TikTok-02-14\">└Улучшенный способ пиара</a>\n\n🩶 Легкий трафик через ботов\n<a href=\"https://telegra.ph/Sposob-po-polucheniyu-referalov-02-14\">└Бот кринжастер</a>\n<a href=\"https://telegra.ph/Sposob-piara-refki-cherez-bota-Bibinto-02-14\">└Бибинто бот</a>\n<a href=\"https://telegra.ph/Piar-cherez-mywape-02-14\">└Mywape бот</a>\n\n🖤 Способ пиара через спам\n<a href=\"https://telegra.ph/Piar-po-spam-chatam-02-14\">└Cпособ спама по чатам тг</a>\n<a href=\"https://telegra.ph/Spam-v-vk-pablikah-02-14\">└Cпособ спама в комментах вк</a>\n\n<code>После блокировки бота ваша реферальная ссылка изменяется\n\nЧтобы не потерять трафик, советуем вовремя менять ссылку</code></b>"
        },
        'en': {
            'description': f"<b>📖 Manuals on attracting referrals\n\n🤍 Attracting traffic through tt\n<a href=\"https://telegra.ph/Sposob-trafika-iz-TikTok-02-14 \">└The usual way of PR</a>\n<a href=\"https://telegra.ph/Uluchshennyj-sposob-trafika-s-TikTok-02-14 \">└Improved PR method</a>\n\n🩶 Light traffic via bots\n<a href=\"https://telegra.ph/Sposob-po-polucheniyu-referalov-02-14 \">└Cringaster bot</a>\n<a href=\"https://telegra.ph/Sposob-piara-refki-cherez-bota-Bibinto-02-14 \">└Bibinto bot</a>\n<a href=\"https://telegra.ph/Piar-cherez-mywape-02-14 \">└Mywape bot</a>\n\n🖤 PR method by spam\n<a href=\"https://telegra.ph/Piar-po-spam-chatam-02-14 \">└The way of spam by tg chats</a>\n<a href=\"https://telegra.ph/Spam-v-vk-pablikah-02-14 \">└The way to spam vk comments</a>\n\n<code>After blocking the bot, your referral link changes\n\nto avoid losing traffic, we recommend changing the link in time</code></b>"
        }
    }
    back5 = await create_back5_keyboard(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=texts[current_language]['description'], reply_markup=back5,
                                disable_web_page_preview=True, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'referal_button')
async def handle_referal_button(call: CallbackQuery):
    try:
        user = call.from_user
        user_id = user.id

        # Получаем настройки пользователя
        cursor.execute(
            "SELECT receive_invite_notifications, language FROM users WHERE user_id = ?",
            (user_id,)
        )
        result = cursor.fetchone()
        if result is None:
            await bot.send_message(call.message.chat.id, "Пользователь не найден.")
            return

        receive_invite_notifications = result[0]
        current_language = result[1] or 'ru'  # fallback на 'ru', если в БД NULL

        # Баланс и количество приглашённых того же пользователя
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        balance_result = cursor.fetchone()
        balance = balance_result[0] if balance_result else 0

        cursor.execute("SELECT invited_count FROM users WHERE user_id = ?", (user_id,))
        invited_count_result = cursor.fetchone()
        invited_count = invited_count_result[0] if invited_count_result else 0

        earn = invited_count * 12
        invited = invited_count

        # helper: форматирование — если целое, без .0, иначе до 2 знаков, без лишних нулей
        def fmt(value):
            # value может быть int/float
            v = float(value)
            if v.is_integer():
                return str(int(v))
            # форматируем с двумя знаками и удаляем лишние нули/точку
            return ("{:.2f}".format(v)).rstrip('0').rstrip('.')

        rub = fmt(earn / 10)
        rubb = fmt(balance / 10)
        dollar = fmt(earn / 100)
        dollarr = fmt(balance / 100)

        texts = {
            'ru': {
                'title': "⚡️ Реферальная система",
                'description': (
                    f"<b>Чтобы пользователь стал вашим рефералом, он должен перейти по Вашей реферальной ссылке и зайти в главное меню\n\n"
                    f"Ваша реферальная ссылка:\n<code>https://t.me/{BOT_NICKNAME}?start={user_id}</code>\n\nБаланс: {balance} 🍼 ≈ {rubb}₽\nЗаработано с реф-ов: {earn} 🍼 ≈ {rub}₽\n\n"
                    f"Получай: +12 🍼 и +1 EXP за каждого нового реферала!\n\n"
                    f"</b>"
                )
            },
            'en': {
                'title': "⚡️ Referral System",
                'description': (
                    f"<b>For a user to become your referral, they must follow your referral link and enter the main menu\n\n"
                    f"Your referral link:\n<code>https://t.me/{BOT_NICKNAME}?start={user_id}</code>\n\nBalance: {balance} 🍼 ≈ {rubb}₽\nRefs earned: {earn} ≈ {dollar}$\n\n"
                    f"Earn: +12 🍼 and +1 EXP for each new referral!\n\n"
                    f"</b>"
                )
            }
        }

        # Генерируем клавиатуру/разметку (ваша функция)
        referal_system = await generate_referal_system(user_id, receive_invite_notifications)

        # Обновляем сообщение
        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=f"<b>{texts[current_language]['title']}\n\n{texts[current_language]['description']}</b>",
            reply_markup=referal_system,
            parse_mode='HTML'
        )

        # Убираем "часики" у callback'а
        await call.answer()
    except Exception as e:
        # Логируем ошибку и уведомляем пользователя (можно убрать show_alert)
        print(f"[ERROR] handle_referal_button: {e}")
        try:
            await call.answer("Произошла ошибка при обработке запроса.", show_alert=True)
        except Exception:
            pass


@dp.callback_query(lambda call: call.data.startswith('toggle_notifications_'))
async def toggle_notifications(call: types.CallbackQuery):
    parts = call.data.split('_')
    user_id = int(parts[2])
    action = parts[3]
    new_state = (action == 'on')
    cursor.execute("UPDATE users SET receive_invite_notifications = ? WHERE user_id = ?", (new_state, user_id))
    conn.commit()
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'
    texts = {
        'ru': {
            'enabled': "🔔 Оповещения о приглашении новых рефералов включены ✅",
            'disabled': "🔕 Оповещения о приглашении новых рефералов отключены ❌"
        },
        'en': {
            'enabled': "🔔 Notifications for inviting new referrals are enabled ✅",
            'disabled': "🔕 Notifications for inviting new referrals are disabled ❌"
        }
    }
    cursor.execute("SELECT receive_invite_notifications FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    receive_invite_notifications = result[0]
    referal_system = await generate_referal_system(user_id, receive_invite_notifications)
    await call.message.edit_reply_markup(reply_markup=referal_system)
    if new_state:
        await call.answer(texts[current_language]['enabled'], show_alert=True)
    else:
        await call.answer(texts[current_language]['disabled'], show_alert=True)


async def generated_keyboard(user_id, is_anonymous, language, period='top_all'):
    texts = {
        'ru': {'show': "👀 Показать никнейм", 'hide': "🙈 Скрыть никнейм", 'back': "⬅️ Назад", 'day': "🕒 За сутки",
               'month': "📅 За месяц", 'all': "♾ За всё время", 'info': "❔ Инфо"},
        'en': {'show': "👀 Show username", 'hide': "🙈 Hide username", 'back': "⬅️ Back", 'day': "🕒 Per day",
               'month': "📅 Per month", 'all': "♾ All time", 'info': "❔ Info"}
    }

    toggle_text = texts[language]['show'] if is_anonymous else texts[language]['hide']
    # Включаем period в callback_data, чтобы handler знал, какой период рендерить после переключения
    toggle_btn = InlineKeyboardButton(
        text=toggle_text,
        callback_data=f"toggle_username_{user_id}_{period}"
    )

    info_btn = InlineKeyboardButton(
        text=texts[language]['info'],
        callback_data="info"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=texts[language]['day'], callback_data="top_day"),
            InlineKeyboardButton(text=texts[language]['month'], callback_data="top_month"),
            InlineKeyboardButton(text=texts[language]['all'], callback_data="top_all")
        ],
        [info_btn, toggle_btn],
        [InlineKeyboardButton(text=texts[language]['back'], callback_data="back5_button")]
    ])

    return keyboard


from aiogram import Router, F, Bot, types
from aiogram.filters import Command
from aiogram.types import Message, PreCheckoutQuery
from aiogram import Dispatcher
import asyncio

import logging

from aiogram.types.message import ContentType
from aiogram.utils.callback_answer import CallbackAnswer, CallbackQuery
from typing import Optional
from aiogram.filters.callback_data import CallbackData
from aiogram.types.message import ContentType
from aiogram.methods.create_invoice_link import CreateInvoiceLink
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


@dp.message(Command('stars'))
async def create_invoice(msg: Message):
    one = types.LabeledPrice(label='Один товар', amount=1)

    await bot.send_invoice(
        msg.chat.id,
        title="Заголовок покупки ",
        description="Описание покупки ",
        provider_token="",
        currency="XTR",
        photo_url="<ссылка_на_картинку>",
        photo_width=3600,
        photo_height=2338,
        photo_size=262000,
        is_flexible=False,
        prices=[one],
        start_parameter="one-more",
        payload="one-more"
    )


@dp.pre_checkout_query()
async def checkout_handler(checkout_query: PreCheckoutQuery):
    await checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def star_payment(msg: Message, bot: Bot):
    # await bot.refund_star_payment(  # Тестирование возврата средств
    #     msg.chat.id,
    #     msg.successful_payment.telegram_payment_charge_id,
    # )

    await msg.answer(f"Id транзакции: {msg.successful_payment.telegram_payment_charge_id}")


# Константы для отображаемых бонусов (можете вынести в настройки)
DAILY_DISPLAY_BONUSES = [150, 100, 50]
MONTHLY_DISPLAY_BONUSES = [500, 300, 200]


async def render_top(call: CallbackQuery, period: str):
    user_id = call.from_user.id

    texts = {
        'ru': {
            'title_all': "<b>🚀 Топ-лист по количеству рефералов (за всё время)</b>\n\n",
            'title_day': "<b>🚀 Топ-лист по рефералам (за сутки)</b>\n\n",
            'title_month': "<b>🚀 Топ-лист по рефералам (за месяц)</b>\n\n",
            'anonymous': "Аноним",
            'no_users': "Пользователей нет.",
            'you_see_as': "👁 Вас видят так: {name} — {count}"
        },
        'en': {
            'title_all': "<b>🚀 Top list by referrals (all time)</b>\n\n",
            'title_day': "<b>🚀 Top list by referrals (per day)</b>\n\n",
            'title_month': "<b>🚀 Top list by referrals (per month)</b>\n\n",
            'anonymous': "Anonymous",
            'no_users': "No users found.",
            'you_see_as': "👁 You are seen as: {name} — {count}"
        }
    }

    # язык пользователя (защитно — на случай, если нет записи)
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    lang = row[0] if row and row[0] in ('ru', 'en') else 'ru'

    # вспомогательная функция: получить для конкретного user_id (username, count, is_anonymous)
    # count — в зависимости от period
    def get_user_info_for_period(target_user_id: int, period_value: str):
        if period_value in ('top_button', 'top_all'):
            cursor.execute(
                "SELECT username, invited_count AS cnt, is_anonymous FROM users WHERE user_id = ?",
                (target_user_id,)
            )
            return cursor.fetchone()  # (username, cnt, is_anonymous) или None
        elif period_value == 'top_day':
            cursor.execute("""
                SELECT u.username, COUNT(r.invited_id) AS cnt, u.is_anonymous
                FROM users u
                LEFT JOIN referrals r
                  ON u.user_id = r.inviter_id
                  AND r.invited_at >= datetime('now', '-1 day')
                WHERE u.user_id = ?
                GROUP BY u.user_id
            """, (target_user_id,))
            return cursor.fetchone()
        else:  # top_month
            cursor.execute("""
                SELECT u.username, COUNT(r.invited_id) AS cnt, u.is_anonymous
                FROM users u
                LEFT JOIN referrals r
                  ON u.user_id = r.inviter_id
                  AND r.invited_at >= datetime('now', '-1 month')
                WHERE u.user_id = ?
                GROUP BY u.user_id
            """, (target_user_id,))
            return cursor.fetchone()

    # SQL и заголовок для списка
    if period in ('top_button', 'top_all'):
        title = texts[lang]['title_all']
        cursor.execute(
            "SELECT username, invited_count AS cnt, is_anonymous FROM users ORDER BY invited_count DESC LIMIT 10")
        display_bonuses = None  # для all-time бонусы не показываем
    elif period == 'top_day':
        title = texts[lang]['title_day']
        cursor.execute("""
            SELECT u.username, COUNT(r.invited_id) AS cnt, u.is_anonymous
            FROM referrals r
            JOIN users u ON u.user_id = r.inviter_id
            WHERE r.invited_at >= datetime('now', '-1 day')
            GROUP BY r.inviter_id
            ORDER BY cnt DESC
            LIMIT 10
        """)
        display_bonuses = DAILY_DISPLAY_BONUSES
    else:  # top_month
        title = texts[lang]['title_month']
        cursor.execute("""
            SELECT u.username, COUNT(r.invited_id) AS cnt, u.is_anonymous
            FROM referrals r
            JOIN users u ON u.user_id = r.inviter_id
            WHERE r.invited_at >= datetime('now', '-1 month')
            GROUP BY r.inviter_id
            ORDER BY cnt DESC
            LIMIT 10
        """)
        display_bonuses = MONTHLY_DISPLAY_BONUSES

    results = cursor.fetchall()
    top_text = title

    if not results:
        top_text += texts[lang]['no_users']
    else:
        # Первый (если есть)
        username0, count0, is_anonymous0 = results[0]
        name0 = texts[lang]['anonymous'] if is_anonymous0 else (username0 or "—")
        bonus0 = None
        if display_bonuses and len(display_bonuses) > 0:
            bonus0 = display_bonuses[0]
        if bonus0 is not None:
            top_text += f"<b>🏆 {name0} — {count0} | 🎁 +{bonus0} 🍼</b>\n\n"
        else:
            top_text += f"<b>🏆 {name0} — {count0}</b>\n\n"

        # Второе и третье место
        for idx, row in enumerate(results[1:3], start=1):  # idx = 1 for second place, 2 for third
            username_i, count_i, is_anonymous_i = row
            name_i = texts[lang]['anonymous'] if is_anonymous_i else (username_i or "—")
            bonus_i = None
            if display_bonuses and len(display_bonuses) > idx:
                bonus_i = display_bonuses[idx]
            if bonus_i is not None:
                top_text += f"<b>▪️ {name_i} — {count_i} | 🎁 +{bonus_i} 🍼</b>\n\n"
            else:
                top_text += f"<b>▪️ {name_i} — {count_i}</b>\n\n"

        # Остальные места (4..N)
        for username, count, is_anonymous in results[3:]:
            name = texts[lang]['anonymous'] if is_anonymous else (username or "—")
            top_text += f"▫️ {name} — {count}\n"

    # Информация, как вас видят — получаем для того же периода, что и топ
    me = get_user_info_for_period(user_id, period)
    if me:
        my_username, my_count, my_anonymous = me
        my_name = texts[lang]['anonymous'] if my_anonymous else (my_username or "—")
        # Если списка пользователей не было — добавляем дополнительный пустой отступ (\n\n)
        if not results:
            top_text += "\n\n" + texts[lang]['you_see_as'].format(name=my_name, count=my_count)
        else:
            top_text += "\n" + texts[lang]['you_see_as'].format(name=my_name, count=my_count)

    # берём флаг анонимности для текущего пользователя и формируем клавиатуру с текущим period
    cursor.execute("SELECT is_anonymous FROM users WHERE user_id = ?", (user_id,))
    is_anonymous_row = cursor.fetchone()
    is_anonymous = bool(is_anonymous_row[0]) if is_anonymous_row else False

    # ВАЖНО: generated_keyboard должен поддерживать передачу period в callback_data
    keyboard = await generated_keyboard(user_id, is_anonymous, lang, period=period)

    try:
        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=top_text,
            reply_markup=keyboard,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.exception("Ошибка при редактировании топа: %s", e)


# старый хендлер для кнопок top_* теперь делегирует в render_top
@dp.callback_query(lambda call: call.data in ['top_all', 'top_day', 'top_month', 'top_button'])
async def handle_top(call: CallbackQuery):
    await render_top(call, period=call.data)


@dp.callback_query(lambda call: call.data == 'back_info')
async def handle_back_info(call: CallbackQuery):
    await render_top(call, period='top_all')  # явно просим показать all-time


@dp.callback_query(F.data.startswith("toggle_username_"))
async def toggle_username(call: CallbackQuery):
    # Ожидаем формат: toggle_username_<target_user_id>_<period>
    parts = call.data.split("_", 3)  # максимум 4 части
    # parts: ['toggle','username','<id>','<period>'] или ['toggle','username','<id>']
    if len(parts) < 3:
        await call.answer("Invalid callback", show_alert=True)
        return

    try:
        target_user_id = int(parts[2])
    except ValueError:
        await call.answer("Invalid user id", show_alert=True)
        return

    period = parts[3] if len(parts) >= 4 and parts[3] else 'top_all'

    cursor.execute("SELECT is_anonymous FROM users WHERE user_id = ?", (target_user_id,))
    result = cursor.fetchone()
    if not result:
        cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
        row = cursor.fetchone()
        lang = row[0] if row and row[0] in ('ru', 'en') else 'ru'
        texts = {'ru': "Пользователь не найден", 'en': "User not found"}
        await call.answer(texts[lang], show_alert=True)
        return

    is_anonymous = bool(result[0])
    new_is_anonymous = not is_anonymous
    cursor.execute("UPDATE users SET is_anonymous = ? WHERE user_id = ?", (int(new_is_anonymous), target_user_id))
    conn.commit()

    # Снова рендерим ТОТ ЖЕ период — т.е. используем переменную period
    await render_top(call, period=period)


@dp.callback_query(lambda call: call.data == 'pur_button')
async def handle_pur_button(call):
    cursor.execute(
        "SELECT language FROM users WHERE user_id = ?",
        (call.from_user.id,)
    )
    current_language = cursor.fetchone()[0]
    user_id = call.from_user.id

    # Получаем все покупки пользователя
    cursor.execute(
        "SELECT product_id, type FROM purchases WHERE user_id = ?",
        (user_id,)
    )
    purchased_items = cursor.fetchall()

    if not purchased_items:
        message_text = {
            'ru': "😕 Вы пока ничего не приобрели",
            'en': "😕 You haven't purchased anything yet."
        }

        await bot.answer_callback_query(
            call.id,
            text=message_text.get(current_language, "Нет данных"),
            show_alert=True
        )
        return

    purchases_text = ''
    shown_links = set()  # Ссылки, которые уже были показаны

    # Проходим по покупкам
    for product_id, purchase_type in purchased_items:

        if purchase_type == 'product':
            cursor.execute(
                "SELECT product_name, product_link FROM products WHERE id = ?",
                (product_id,)
            )

        elif purchase_type == 'action':
            cursor.execute(
                "SELECT product_name, product_link FROM action WHERE id = ?",
                (product_id,)
            )

        elif purchase_type == 'preview':
            name = '👀 Предпросмотр 👀'
            link = preview_link  # 📌 здесь нужно указать переменную с твоей ссылкой на превью

        else:
            continue

        result = cursor.fetchone()

        # Для покупки типа preview результат не нужен, он уже задан выше
        if purchase_type != 'preview' and not result:
            continue

        # Для preview берём заранее заданные name и link
        if purchase_type == 'preview':
            name = name
            link = link
        else:
            name, link = result

        # Если такая ссылка уже была показана — пропускаем
        if link in shown_links:
            continue

        shown_links.add(link)
        purchases_text += f"{name}\n{link}\n\n"

    # Если после удаления дублей ничего не осталось
    if not purchases_text:
        message_text = {
            'ru': "😕 Вы пока ничего не приобрели",
            'en': "😕 You haven't purchased anything yet."
        }

        await bot.answer_callback_query(
            call.id,
            text=message_text.get(current_language, "Нет данных"),
            show_alert=True
        )
        return

    message_text = {
        'ru': f"<b>🛒 Мои покупки\n\n{purchases_text}Нерабочие ссылки обновляются каждую пятницу в 18:00 по мск</b>",
        'en': f"<b>🛒 My Purchases\n\n{purchases_text}Non-working links are updated every Friday</b>"
    }.get(
        current_language,
        f"<b>🛒 Мои покупки\n\n{purchases_text}</b>"
    )

    pursearch = await create_pursearch_keyboard(current_language)

    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=pursearch,
        parse_mode='HTML'
    )


@dp.callback_query(lambda call: call.data == 'update_button')
async def handle_update_button(call):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    current_language = cursor.fetchone()[0]
    await handle_pur_button(call)


@dp.callback_query(lambda call: call.data == 'market_button')
async def handle_market_button(call):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    current_language = cursor.fetchone()[0] if cursor.rowcount > 0 else 'ru'  # задаём русский по умолчанию

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (call.from_user.id,))
    balance = cursor.fetchone()

    texts = {
        'ru': f"<b>🛍 Маркет\n\n💸 Баланс: {balance[0]} 🍼</b>",
        'en': f"<b>🛍 Market\n\n💸 Balance: {balance[0]} 🍼</b>"
    }

    button_texts = {
        'ru': {'back': "⬅️ Назад"},
        'en': {'back': "⬅️ Back"}
    }

    message_text = texts[current_language]
    kontent = await create_markett_keyboard(current_language, button_texts)

    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=kontent,
        parse_mode='HTML'
    )


async def create_back6_keyboard(language):
    texts = {
        'ru': {
            'go': f"✅ Я выполнил",
            'back': f"⬅️ Назад",
        },
        'en': {
            'go': f"✅ I Complete",
            'back': f"⬅️ Back",
        }
    }
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=texts[language]['go'], url=f"https://t.me/{ADMIN_USERNAME}")],
        [InlineKeyboardButton(text=texts[language]['back'], callback_data="back6_button")]
    ])

    return keyboard


async def create_backclaim_keyboard(language):
    texts = {
        'ru': {
            'go': f"✅ Я выполнил",
            'back': f"⬅️ Назад",
        },
        'en': {
            'go': f"✅ I Complete",
            'back': f"⬅️ Back",
        }
    }
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=texts[language]['go'], callback_data="claim_invite_15")],
        [InlineKeyboardButton(text=texts[language]['back'], callback_data="back6_button")]
    ])

    return keyboard


@dp.callback_query(lambda call: call.data == 'back6_button')
async def handle_back6_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (call.from_user.id,))
    balance = cursor.fetchone()

    texts = {
        'ru': f'<b>📋 Актуальные задания\n\n💸 Баланс: {balance[0]} 🍼</b>',
        'en': f'<b>📋 Actual Tasks\n\n💸 Balance: {balance[0]} 🍼</b>'
    }

    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=await create_tasks_main_keyboard(current_language), parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'task_button')
async def handle_task_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (call.from_user.id,))
    balance = cursor.fetchone()

    texts = {
        'ru': f'<b>📋 Актуальные задания\n\n💸 Баланс: {balance[0]} 🍼</b>',
        'en': f'<b>📋 Actual Tasks\n\n💸 Balance: {balance[0]} 🍼</b>'
    }

    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=await create_tasks_main_keyboard(current_language), parse_mode='HTML')


async def create_cases_keyboard(language):
    button_texts = {
        'ru': {
            'case1': "🥛 Стакан молока",
            'case2': "🪣 Ведро молока",
            'case3': "️️🏭 Молочный завод",
            'back': "️⬅️ Назад",
        },
        'en': {
            'case1': "🥛 A glass of milk",
            'case2': "🪣 A bucket of milk",
            'case3': "️️🏭 Dairy Plant",
            'back': "️⬅️ Back",
        }
    }
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=button_texts[language]['case1'], callback_data="case1_button")],
        [InlineKeyboardButton(text=button_texts[language]['case2'], callback_data="case2_button")],
        [InlineKeyboardButton(text=button_texts[language]['case3'], callback_data="case3_button")],
        [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="games_back")]
    ])
    return keyboard


async def create_case1_keyboard(language, user_id):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance, free_dice FROM users WHERE user_id = ?", (user_id,))
    user_record = cursor.fetchone()
    balance, free_dice = user_record
    opening_cost = 0 if free_dice > 0 else 50
    button_texts = {
        'ru': {
            'pur': f"🔐 Открыть ({opening_cost} 🍼)",
            'back': "️⬅️ Назад",
        },
        'en': {
            'pur': f"🔐 Open ({opening_cost} 🍼)",
            'back': "️⬅️ Back",
        }
    }

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=button_texts[language]['pur'], callback_data="case1_open")],
        [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back7_button")]
    ])
    return keyboard


async def create_case2_keyboard(language):
    button_texts = {
        'ru': {
            'pur': "🔐 Открыть (250 🍼)",
            'back': "️⬅️ Назад",
        },
        'en': {
            'pur': "🔐 Open (250 🍼)",
            'back': "️⬅️ Back",
        }
    }

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=button_texts[language]['pur'], callback_data="case2_open")],
        [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back7_button")]
    ])
    return keyboard


async def create_case3_keyboard(language):
    button_texts = {
        'ru': {
            'pur': "🔐 Открыть (500 🍼)",
            'back': "️⬅️ Назад",
        },
        'en': {
            'pur': "🔐 Open (500 🍼)",
            'back': "️⬅️ Back",
        }
    }
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=button_texts[language]['pur'], callback_data="case3_open")],
        [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back7_button")]
    ])
    return keyboard


import asyncio
import random
from aiogram import types

import asyncio
import random
import sqlite3
import logging

import uuid
import random
import asyncio
from aiogram import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# Глобальный словарь сессий: session_id -> {user_id: int, locked: bool}
active_sessions = {}


# Вспомогательная функция для получения данных пользователя
def get_user_record(user_id: int, fields: tuple):
    q = "SELECT {} FROM users WHERE user_id = ?".format(", ".join(fields))
    cursor.execute(q, (user_id,))
    return cursor.fetchone()


@dp.callback_query(lambda call: call.data == 'case1_open')
async def animate_case1(call: types.CallbackQuery):
    COLORS = ["⚪️ 💸", "🔵 💸", "🟣 💸"]
    COLOR_VALUES = {"⚪️ 💸": [25, 40], "🔵 💸": [45, 55], "🟣 💸": [60, 75]}
    COLOR_QUALITIES = {"⚪️ 💸": "⚪️ Обычное", "🔵 💸": "🔵 Редкое", "🟣 💸": "🟣 Эпическое"}
    COLOR_WEIGHTS = [0.30, 0.30, 0.40]

    def random_color():
        return random.choices(COLORS, weights=COLOR_WEIGHTS, k=1)[0]

    user_id = call.from_user.id
    row = get_user_record(user_id, ('language', 'balance', 'free_dice'))
    if not row:
        await call.answer("Пользователь не найден.", show_alert=True)
        return

    current_language, balance, free_dice = row

    # Стоимость открытия
    cost = 50
    if free_dice and free_dice > 0:
        cursor.execute("UPDATE users SET free_dice = free_dice - 1 WHERE user_id = ?", (user_id,))
        conn.commit()
    elif balance >= cost:
        balance -= cost
        cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (balance, user_id))
        conn.commit()
    else:
        await call.answer(
            {"ru": "Недостаточно средств.", "en": "Insufficient funds"}.get(current_language),
            show_alert=True
        )
        return

    # Создаём уникальную сессию для этой прокрутки
    session_id = uuid.uuid4().hex
    active_sessions[session_id] = {'user_id': user_id, 'locked': True}

    # Инициализируем окно анимации — реальные кнопки (каждая кнопка имеет callback)
    positions = [random_color() for _ in range(5)]

    def make_kb(positions_list):
        # callback_data: case1_select:<session_id>:<index>
        row_buttons = [InlineKeyboardButton(text=p, callback_data=f"case1_select:{session_id}:{i}")
                       for i, p in enumerate(positions_list)]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔽", callback_data="ignore")],
            row_buttons,
            [InlineKeyboardButton(text="🔼", callback_data="ignore")]
        ])
        return kb

    await call.message.edit_text(
        "<b>🥛 Стакан молока\n\n🔐 Открываем...</b>",
        parse_mode="HTML",
        reply_markup=make_kb(positions)
    )

    speeds = [
        0.5, 0.4, 0.3, 0.3, 0.25, 0.2,
        0.15, 0.15, 0.15, 0.15,
        0.2, 0.25, 0.3, 0.4, 0.5
    ]

    # Основная прокрутка — обновляем реальные кнопки
    for speed in speeds[:-3]:
        positions = positions[1:] + [random_color()]
        try:
            await call.message.edit_reply_markup(reply_markup=make_kb(positions))
        except Exception:
            pass
        await asyncio.sleep(speed)

    # В этот момент определяем победный кружочек случайно из тех, что видны сейчас
    winning_index = random.randrange(len(positions))  # от 0 до 4
    winning_color = positions[winning_index]
    reward = random.choice(COLOR_VALUES[winning_color])
    quality = COLOR_QUALITIES[winning_color]

    # Делаем финальную анимацию — подводим выбранный кружок к центру
    # шажок 1: сдвигаем и ставим выбранный кружок в конец
    positions = positions[1:] + [winning_color]
    try:
        await call.message.edit_reply_markup(reply_markup=make_kb(positions))
    except Exception:
        pass
    await asyncio.sleep(0.4)

    # шажок 2: добавляем случайный кружок справа
    positions = positions[1:] + [random_color()]
    try:
        await call.message.edit_reply_markup(reply_markup=make_kb(positions))
    except Exception:
        pass
    await asyncio.sleep(0.5)

    # Финал — гарантируем, что центр (индекс 2) содержит выигрышный кружок
    positions[2] = winning_color

    # Обновляем баланс и сохраняем
    balance += reward
    cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (balance, user_id))
    conn.commit()

    # Разблокируем сессию и удалим её
    active_sessions.pop(session_id, None)

    final_kb = make_kb(positions)

    await call.message.edit_text(
        f"<b>🥛 Стакан молока\n\n{quality}: 💸 Баланс +{reward} 🍼</b>",
        parse_mode="HTML",
        reply_markup=final_kb
    )

    texts = {
        'ru': (f'<b>🥛 Стакан молока\n\n🟣 Эпическое\n\n💸 +75 🍼\n💸 +60 🍼\n\n'
               f'🔵 Редкое\n\n💸 +55 🍼\n💸 +45 🍼\n\n'
               f'⚪️ Обычное\n\n💸 +40 🍼\n💸 +25 🍼\n\n'
               f'💰 Ваш баланс: {balance} 🍼</b>'),
        'en': (f'<b>🥛 Glass of milk\n\n🟣 Epic\n\n💸 +75 🍼\n💸 +60 🍼\n\n'
               f'🔵 Rare\n\n💸 +55 🍼\n💸 +45 🍼\n\n'
               f'⚪️ Regular\n\n💸 +40 🍼\n💸 +25 🍼\n\n'
               f'💰 Your balance: {balance} 🍼</b>')
    }

    await bot.send_message(
        chat_id=call.message.chat.id,
        text=texts.get(current_language, texts['ru']),
        reply_markup=await create_case1_keyboard(current_language, user_id),
        parse_mode='HTML'
    )


# Обработчик для реальных кнопок — пока крутится показываем сообщение, после завершения сессии кнопки становятся неактивными
@dp.callback_query(lambda call: call.data.startswith("case1_select:"))
async def case1_select_handler(call: types.CallbackQuery):
    # формат callback_data: case1_select:<session_id>:<index>
    parts = call.data.split(":")
    if len(parts) < 3:
        await call.answer()
        return
    session_id = parts[1]
    # index = parts[2]  # не используем индекс, т.к. результат определяется автоматически

    sess = active_sessions.get(session_id)
    if not sess:
        await call.answer("Сессия завершена или недействительна.", show_alert=True)
        return

    if sess.get('locked'):
        await call.answer("Идёт прокрутка — результат выбирается автоматически, подождите.", show_alert=False)
    else:
        await call.answer("Результат уже определён.", show_alert=False)


import uuid
import random
import asyncio
from aiogram import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# Глобальный словарь сессий: session_id -> {user_id: int, locked: bool}
active_sessions = {}


# Вспомогательная функция для получения данных пользователя
def get_user_record(user_id: int, fields: tuple):
    q = "SELECT {} FROM users WHERE user_id = ?".format(", ".join(fields))
    cursor.execute(q, (user_id,))
    return cursor.fetchone()


import uuid
import random
import asyncio
from aiogram import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


# Предполагается, что active_sessions, dp, cursor, conn и create_case2_keyboard определены глобально

@dp.callback_query(lambda call: call.data == 'case2_open')
async def animate_case2(call: types.CallbackQuery):
    COLORS = ["🔵 💸", "🟣 💸", "🔴 💸", "🟡 💎"]
    COLOR_VALUES = {"🔵 💸": [125, 175], "🟣 💸": [200, 250], "🔴 💸": [375, 500], "🟡 💎": [1, 3, 1000]}
    COLOR_QUALITIES = {"🔵 💸": "🔵 Редкое", "🟣 💸": "🟣 Эпическое", "🔴 💸": "🔴 Уникальное", "🟡 💎": "🟡 Легендарное"}
    COLOR_WEIGHTS = [0.4, 0.39, 0.15, 0.06]

    def random_color():
        return random.choices(COLORS, weights=COLOR_WEIGHTS, k=1)[0]

    user_id = call.from_user.id
    row = get_user_record(user_id, ('language', 'balance'))
    if not row:
        await call.answer("Пользователь не найден.", show_alert=True)
        return

    current_language, balance = row
    cost = 250
    if balance < cost:
        await call.answer(
            {"ru": "Недостаточно средств.", "en": "Insufficient funds"}.get(current_language, "Insufficient funds"),
            show_alert=True)
        return

    # Списываем стоимость сразу
    balance -= cost
    cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (balance, user_id))
    conn.commit()

    # Создаём уникальную сессию для этой прокрутки
    session_id = uuid.uuid4().hex
    active_sessions[session_id] = {'user_id': user_id, 'locked': True}

    positions = [random_color() for _ in range(5)]

    def make_kb(positions_list):
        # callback_data: case2_select:<session_id>:<index>
        row_buttons = [InlineKeyboardButton(text=p, callback_data=f"case2_select:{session_id}:{i}")
                       for i, p in enumerate(positions_list)]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔽", callback_data="ignore")],
            row_buttons,
            [InlineKeyboardButton(text="🔼", callback_data="ignore")]
        ])
        return kb

    initial_kb = make_kb(positions)

    await call.message.edit_text(
        "<b>🪣 Ведро молока\n\n🔐 Открываем кейс...</b>",
        parse_mode="HTML",
        reply_markup=initial_kb
    )

    # Основная прокрутка
    speeds = [0.5, 0.4, 0.3, 0.3, 0.15, 0.10, 0.1, 0.10, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1,
              0.15, 0.3, 0.3, 0.4, 0.5, 0.7, 0.8, 0.9]

    for speed in speeds[:-3]:
        positions = positions[1:] + [random_color()]
        try:
            await call.message.edit_reply_markup(reply_markup=make_kb(positions))
        except Exception:
            pass
        await asyncio.sleep(speed)

    # В этот момент выбираем победный кружочек из текущих видимых
    winning_index = random.randrange(len(positions))  # от 0 до 4
    winning_color = positions[winning_index]

    reward = 0
    premium_days = 0

    if winning_color == "🟡 💎":
        # Для легендарного значения в COLOR_VALUES могут быть как дни премиума (1,3), так и баланс (777).
        chosen = random.choice(COLOR_VALUES[winning_color])
        if chosen >= 100:
            # Большие числа считаем балансом
            reward = chosen
        else:
            # Маленькие — дни премиума
            premium_days = chosen
            cursor.execute(
                "UPDATE users SET premium_days = datetime('now', '+' || ? || ' day') WHERE user_id = ?",
                (premium_days, user_id)
            )
            conn.commit()
    else:
        # Для остальных — всегда баланс
        reward = random.choice(COLOR_VALUES[winning_color])

    # Если есть денежная награда — прибавляем к балансу
    if reward > 0:
        balance += reward
        cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (balance, user_id))
        conn.commit()

    # Финальная анимация — подводим выбранный кружок к центру
    positions = positions[1:] + [winning_color]
    try:
        await call.message.edit_reply_markup(reply_markup=make_kb(positions))
    except Exception:
        pass
    await asyncio.sleep(0.4)

    positions = positions[1:] + [random_color()]
    try:
        await call.message.edit_reply_markup(reply_markup=make_kb(positions))
    except Exception:
        pass
    await asyncio.sleep(0.5)

    # Гарантируем, что центр (индекс 2) содержит выигрышный кружок
    positions[2] = winning_color

    # Разблокируем сессию
    active_sessions.pop(session_id, None)

    # Показ финала
    display_reward_parts = []
    if premium_days > 0:
        display_reward_parts.append(f"+{premium_days} дн премиума")
    if reward > 0:
        display_reward_parts.append(f"💸 Баланс + {reward} 🍼")
    display_reward = ", ".join(display_reward_parts) if display_reward_parts else ""

    quality = COLOR_QUALITIES.get(winning_color, "")

    result_text = (f"<b>🪣 Ведро молока\n\n{quality}: {display_reward}</b>" if display_reward else
                   f"<b>🪣 Ведро молока\n\n{quality}: 💸 Баланс + {reward} 🍼</b>")

    try:
        await call.message.edit_text(result_text, parse_mode="HTML",
                                     reply_markup=make_kb(positions))
    except Exception:
        pass

    # Отправляем отдельное сообщение с информацией о кейсе
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = cursor.fetchone()[0]

    texts = {
        'ru': (f'<b>🪣 Ведро молока\n\n🟡 Легендарное\n\n⚜️ Премиум: +3 дн\n⚜️ Премиум: +1 дн\n💸 Баланс: +1000 🍼\n\n'
               f'🔴 Уникальное\n\n💸 Баланс: +500 🍼\n💸 Баланс: +375 🍼\n\n🟣 Эпическое\n\n💸 Баланс: +250 🍼\n💸 Баланс: +200 🍼\n\n🔵 Редкое\n\n💸 Баланс: +175 🍼\n💸 Баланс: +125 🍼\n\n💰 Ваш баланс: {balance} 🍼</b>'),
        'en': (
            f'<b>🪣 Bucket of milk\n\n🟡 Legendary\n\n⚜️ Premium: +3 days\n⚜️ Premium: +1 day\n💸 Balance: +1000 🍼\n\n'
            f'🔴 Unique\n\n💸 Balance: +500 🍼\n💸 Balance: +375 🍼\n\n🟣 Epic\n\n💸 Balance: +250 🍼\n💸 Balance: +200 🍼\n\n🔵 Rare\n\n💸 Balance: +175 🍼\n💸 Balance: +125 🍼\n\n💰 Your balance: {balance} 🍼</b>')
    }

    message_text = texts.get(current_language, texts['ru'])
    await bot.send_message(chat_id=call.message.chat.id, text=message_text,
                           reply_markup=await create_case2_keyboard(current_language), parse_mode='HTML')


# Обработчик для реальных кнопок case2 (если нужен)
@dp.callback_query(lambda call: call.data.startswith("case2_select:"))
async def case2_select_handler(call: types.CallbackQuery):
    parts = call.data.split(":")
    if len(parts) < 3:
        await call.answer()
        return
    session_id = parts[1]

    sess = active_sessions.get(session_id)
    if not sess:
        await call.answer("Сессия завершена или недействительна.", show_alert=True)
        return

    if sess.get('locked'):
        await call.answer("Идёт прокрутка — результат выбирается автоматически, подождите.", show_alert=False)
    else:
        await call.answer("Результат уже определён.", show_alert=False)


import uuid
import random
import asyncio
from aiogram import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# Глобальный словарь сессий: session_id -> {user_id: int, locked: bool}
active_sessions = {}


# Вспомогательная функция для получения данных пользователя (предполагается, что cursor определён глобально)
def get_user_record(user_id: int, fields: tuple):
    q = "SELECT {} FROM users WHERE user_id = ?".format(", ".join(fields))
    cursor.execute(q, (user_id,))
    return cursor.fetchone()


import uuid
import random
import asyncio
from aiogram import types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


# Предполагается, что active_sessions, dp, cursor, conn и create_case3_keyboard определены глобально

@dp.callback_query(lambda call: call.data == 'case3_open')
async def animate_case3(call: types.CallbackQuery):
    COLORS = ["🔵 💸", "🟣 💸", "🔴 💸", "🟡 💎"]
    COLOR_VALUES = {"🔵 💸": [250, 375], "🟣 💸": [500, 625], "🔴 💸": [750, 1000], "🟡 💎": [3, 7, 30]}
    COLOR_QUALITIES = {"🔵 💸": "🔵 Редкое", "🟣 💸": "🟣 Эпическое", "🔴 💸": "🔴 Уникальное", "🟡 💎": "🟡 Легендарное"}
    COLOR_WEIGHTS = [0.58, 0.22, 0.14, 0.06]

    def random_color():
        return random.choices(COLORS, weights=COLOR_WEIGHTS, k=1)[0]

    user_id = call.from_user.id
    row = get_user_record(user_id, ('language', 'balance'))
    if not row:
        await call.answer("Пользователь не найден.", show_alert=True)
        return

    current_language, balance = row
    cost = 500
    if balance < cost:
        await call.answer(
            {"ru": "Недостаточно средств.", "en": "Insufficient funds"}.get(current_language, "Insufficient funds"),
            show_alert=True)
        return

    # Списываем стоимость сразу
    balance -= cost
    cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (balance, user_id))
    conn.commit()

    # Создаём сессию для этой прокрутки и блокируем её
    session_id = uuid.uuid4().hex
    active_sessions[session_id] = {'user_id': user_id, 'locked': True}

    positions = [random_color() for _ in range(5)]

    def make_kb(positions_list):
        row_buttons = [InlineKeyboardButton(text=p, callback_data=f"case3_select:{session_id}:{i}")
                       for i, p in enumerate(positions_list)]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔽", callback_data="ignore")],
            row_buttons,
            [InlineKeyboardButton(text="🔼", callback_data="ignore")]
        ])
        return kb

    initial_kb = make_kb(positions)

    await call.message.edit_text(
        "<b>🏭 Молочный завод\n\n🔐 Открываем кейс...</b>",
        parse_mode='HTML',
        reply_markup=initial_kb
    )

    # Анимация — сначала прокручиваем большую часть
    speeds = [0.5, 0.4, 0.3, 0.3, 0.15, 0.10, 0.1, 0.10, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1,
              0.15, 0.3, 0.3, 0.4, 0.5, 0.7, 0.8, 0.9]

    for speed in speeds[:-3]:
        positions = positions[1:] + [random_color()]
        try:
            await call.message.edit_reply_markup(reply_markup=make_kb(positions))
        except Exception:
            pass
        await asyncio.sleep(speed)

    # Выбираем победный кружок из видимых в текущий момент
    winning_index = random.randrange(len(positions))  # 0..4
    winning_color = positions[winning_index]

    reward = 0
    premium_days = 0

    if winning_color == "🟡 💎":
        # Для легендарного значения — возможен либо премиум (малые числа), либо баланс (большие числа).
        chosen = random.choice(COLOR_VALUES[winning_color])
        if chosen >= 100:
            # Большие числа считаем балансом
            reward = chosen
        else:
            # Маленькие — дни премиума
            premium_days = chosen
            cursor.execute(
                "UPDATE users SET premium_days = datetime('now', '+' || ? || ' day') WHERE user_id = ?",
                (premium_days, user_id)
            )
            conn.commit()
    else:
        # Для остальных — всегда баланс
        reward = random.choice(COLOR_VALUES[winning_color])

    # Дополнительная анимация — подводим выбранный кружок к центру
    positions = positions[1:] + [winning_color]
    try:
        await call.message.edit_reply_markup(reply_markup=make_kb(positions))
    except Exception:
        pass
    await asyncio.sleep(0.4)

    positions = positions[1:] + [random_color()]
    try:
        await call.message.edit_reply_markup(reply_markup=make_kb(positions))
    except Exception:
        pass
    await asyncio.sleep(0.5)

    # Гарантируем, что центр (индекс 2) содержит выигрыш
    positions[2] = winning_color

    # Обновляем баланс, если это не премиум
    if reward > 0:
        balance += reward
        cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (balance, user_id))
        conn.commit()

    # Разблокируем и удаляем сессию
    active_sessions.pop(session_id, None)

    display_reward_parts = []
    if premium_days > 0:
        display_reward_parts.append(f"+{premium_days} дн премиума")
    if reward > 0:
        display_reward_parts.append(f"💸 Баланс + {reward} 🍼")
    display_reward = ", ".join(display_reward_parts) if display_reward_parts else ""

    quality = COLOR_QUALITIES.get(winning_color, "")

    result_text = (f"<b>🏭 Молочный завод\n\n{quality}: {display_reward}</b>" if display_reward else
                   f"<b>🏭 Молочный завод\n\n{quality}: 💸 Баланс + {reward} 🍼</b>")

    try:
        await call.message.edit_text(result_text, parse_mode='HTML', reply_markup=make_kb(positions))
    except Exception:
        pass

    # Отправляем итоговое сообщение с информацией о кейсе
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = cursor.fetchone()[0]

    texts = {
        'ru': (
            f'<b>🏭 Молочный завод\n\n🟡 Легендарное\n\n⚜️ Премиум: +30 дн\n⚜️ Премиум: +7 дн\n⚜️ Премиум: +3 дн\n💸 Баланс: +2000 🍼\n\n'
            f'🔴 Уникальное\n\n💸 Баланс: +1000 🍼\n💸 Баланс: +750 🍼\n\n🟣 Эпическое\n\n💸 Баланс: +625 🍼\n💸 Баланс: +500 🍼\n\n🔵 Редкое\n\n💸 Баланс: +375 🍼\n💸 Баланс: +250 🍼\n\n💰 Ваш баланс: {balance} 🍼</b>'),
        'en': (
            f'<b>🏭 Factory of milk\n\n🟡 Legendary\n\n⚜️ Premium: +30 days\n⚜️ Premium: +7 days\n⚜️ Premium: +3 days\n💸 Balance: +2000 🍼\n\n'
            f'🔴 Unique\n\n💸 Balance: +1000 🍼\n💸 Balance: +750 🍼\n\n🟣 Epic\n\n💸 Balance: +625 🍼\n💸 Баланс: +500 🍼\n\n🔵 Rare\n\n💸 Balance: +375 🍼\n💸 Balance: +250 🍼\n\n💰 Your balance: {balance} 🍼</b>')
    }

    message_text = texts.get(current_language, texts['ru'])
    await bot.send_message(chat_id=call.message.chat.id, text=message_text,
                           reply_markup=await create_case3_keyboard(current_language), parse_mode='HTML')


# Обработчик для реальных кнопок case3 (если нужен)
@dp.callback_query(lambda call: call.data.startswith("case3_select:"))
async def case3_select_handler(call: types.CallbackQuery):
    parts = call.data.split(":")
    if len(parts) < 3:
        await call.answer()
        return
    session_id = parts[1]

    sess = active_sessions.get(session_id)
    if not sess:
        await call.answer("Сессия завершена или недействительна.", show_alert=True)
        return

    if sess.get('locked'):
        await call.answer("Идёт прокрутка — результат выбирается автоматически, подождите.", show_alert=False)
    else:
        await call.answer("Результат уже определён.", show_alert=False)


@dp.callback_query(lambda call: call.data == 'case1_button')
async def handle_cases1_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance, free_dice FROM users WHERE user_id = ?", (user_id,))
    user_record = cursor.fetchone()
    balance, free_dice = user_record
    opening_cost = 0 if free_dice > 0 else 50
    texts = {
        'ru': f'<b>🥛 Стакан молока\n\n🟣 Эпическое\n\n💸 Баланс: +75 🍼\n💸 Баланс: +60 🍼\n\n 🔵 Редкое\n\n💸 Баланс: +55 🍼\n💸 Баланс: +45 🍼\n\n⚪️ Обычное\n\n💸 Баланс: +40 🍼\n💸 Баланс: +25 🍼\n\n💰 Ваш баланс: {balance} 🍼</b>',
        'en': f'<b>🥛 Glass of milk\n\n🟣 Epic\n\n💸 Balance: +75 🍼\n💸 Balance: +60 🍼\n\n 🔵 Rare\n\n💸 Баланс: +55 🍼\n💸 Баланс: +45 🍼\n\n⚪️ Regular\n\n💸 Баланс: +40 🍼\n💸 Баланс: +25 🍼\n\n💰 Your balance: {balance} 🍼</b>',
    }
    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=await create_case1_keyboard(current_language, user_id), parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'case2_button')
async def handle_cases2_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = cursor.fetchone()[0]
    texts = {
        'ru': f'<b>🪣 Ведро молока\n\n🟡 Легендарное\n\n⚜️ Премиум: +3 дн\n⚜️ Премиум: +1 дн\n💸 Баланс: +1000 🍼\n\n 🔴 Уникальное\n\n💸 Баланс: +500 🍼\n💸 Баланс: +375 🍼\n\n🟣 Эпическое\n\n💸 Баланс: +250 🍼\n💸 Баланс: +200 🍼\n\n🔵 Редкое\n\n💸 Баланс: +175 🍼\n💸 Баланс: +125 🍼\n\n💰 Ваш баланс: {balance} 🍼</b>',
        'en': f'<b>🪣 Bucket of milk\n\n🟡 Legendary\n\n⚜️ Premium: +3 days\n⚜️ Premium: +1 day\n💸 Balance: +1000 🍼\n 🔴 Unique\n\n💸 Balance: +500 🍼\n💸 Balance: +375 🍼\n\n🟣 Epic\n\n💸 Balance: +250 🍼\n💸 Balance: +200 🍼\n\n🔵 Rare\n\n💸 Balance: +175 🍼\n💸 Balance: +125 🍼\n\n💰 Your balance: {balance} 🍼</b>',
    }
    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=await create_case2_keyboard(current_language), parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'case3_button')
async def handle_cases3_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = cursor.fetchone()[0]
    texts = {
        'ru': f'<b>🪣 Ведро молока\n\n🟡 Легендарное\n\n⚜️ Премиум: +30 дн\n⚜️ Премиум: +7 дн\n⚜️ Премиум: +3 дн\n💸 Баланс: +2000 🍼\n\n 🔴 Уникальное\n\n💸 Баланс: +1000 🍼\n💸 Баланс: +750 🍼\n\n🟣 Эпическое\n\n💸 Баланс: +625 🍼\n💸 Баланс: +500 🍼\n\n🔵 Редкое\n\n💸 Баланс: +375 🍼\n💸 Баланс: +250 🍼\n\n💰 Ваш баланс: {balance} 🍼</b>',
        'en': f'<b>🪣 Bucket of milk\n\n🟡 Legendary\n\n⚜️ Premium: +30 days\n⚜️ Premium: +7 days\n⚜️ Premium: +3 days\n💸 Баланс: +2000 🍼\n\n 🔴 Unique\n\n💸 Balance: +1000 🍼\n💸 Balance: +750 🍼\n\n🟣 Epic\n\n💸 Balance: +625 🍼\n💸 Balance: +500 🍼\n\n🔵 Rare\n\n💸 Balance: +375 🍼\n💸 Balance: +250 🍼\n\n💰 Your balance: {balance} 🍼</b>',
    }
    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=await create_case3_keyboard(current_language), parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'cases_button')
async def handle_cases_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance, free_dice FROM users WHERE user_id = ?", (user_id,))
    user_record = cursor.fetchone()
    if user_record is None:
        await bot.answer_callback_query(call.id, text="Пользователь не найден.")
        return
    balance, free_dice = user_record
    texts = {
        'ru': f'<b>💼 Выберите кейс\n\n💸 Баланс: {balance} 🍼\n🆓 Бесплатные открытия: {free_dice}</b>',
        'en': f'<b>💼 Choose case\n\n💸 Balance: {balance} 🍼\n🆓 Free openings: {free_dice}</b>'
    }

    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=await create_cases_keyboard(current_language), parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'task3_button')
async def handle_task1_button(call):
    await bot.answer_callback_query(
        call.id,
        text="Временно недоступно",
        show_alert=True
    )



@dp.callback_query(lambda call: call.data == 'task4_button')
async def handle_task2_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]

    texts = {
        'ru': f'<b>Задание #2\n\nПригласите 15 людей по своей реферальной ссылке\n\nЗадание можно выполнять каждые 24 часа\n\n💰 Награда: 50 🍼</b>',
        'en': f'<b>Tasks #2\n\nInvite 15 people using your referral link\n\nThe task can be completed every 24 hours.\n\n💰 Reward: 50 🍼</b>'
    }
    back6 = await create_backclaim_keyboard(current_language)
    message_text = texts.get(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=back6, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'task2_button')
async def handle_task1_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]

    bot_link = '<a href="https://t.me/gram_piarbot?start=7599921056">@piargrambot</a>'

    texts = {
        'ru': f'<b>🔥 Задание #4\n\n1) Заходим в тикток, пишем в поиске "дет пит"\n\n2) Под каждым видео оставляем и лайкаем подобные комментарии:\n\n<code>@{PEREXOD} лучшее 👑</code>\n<code>@{PEREXOD} бесплатное 🎁</code>\n<code>@{PEREXOD} прекрасное ✨</code>\n\n3) После того как написали по одному комментарию под 30 РАЗНЫМИ видео — со скринами в поддержку\n\n💰 Награда: FREE PACK 🎁\n(👁 8.43 GB, 370 files)</b>',
        'en': f'<b>🔥 Task #4\n\n1) Go to TikTok and search for "кids feed"\n\n2) Leave the following comments under each video:\n\n<code>@{PEREXOD} is the best 👑</code>\n<code>@{PEREXOD} is free 🎁</code>\n<code>@{PEREXOD} is beautiful ✨</code>\n\n3) After leaving one comment under 30 different videos, include screenshots in support\n\n💰 Reward: FREE PACK 🎁\n(👁 8.43 GB, 370 files)</b>'
    }

    back6 = await create_back6_keyboard(current_language)
    message_text = texts.get(current_language, texts['ru'])
    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=back6,
        parse_mode='HTML',
        disable_web_page_preview=True  # <-- отключаем превью
    )

@dp.callback_query(lambda call: call.data == 'task1_button')
async def handle_task1_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]

    texts = {
        'ru': f'<b>🔥 Задание #3\n\n1) Заходим в тикток, пишем в поиске "дет пит"\n\n2) Под каждым видео оставляем и лайкаем подобные комментарии:\n\n<code>@{PEREXOD} лучшее 👑</code>\n<code>@{PEREXOD} бесплатное 🎁</code>\n<code>@{PEREXOD} прекрасное ✨</code>\n\n3) После того как написали по одному комментарию под 50 РАЗНЫМИ видео — со скринами в поддержку\n\n💰 Награда: FREE PACK 🎁\n(👁 13.82 GB, 520 files)</b>',
        'en': f'<b>🔥 Task #3\n\n1) Go to TikTok and search for "кids feed"\n\n2) Leave the following comments under each video:\n\n<code>@{PEREXOD} is the best 👑</code>\n<code>@{PEREXOD} is free 🎁</code>\n<code>@{PEREXOD} is beautiful ✨</code>\n\n3) After leaving one comment under 50 different videos, include screenshots in support\n\n💰 Reward: FREE PACK 🎁</b>\n(👁 13.82 GB, 520 files)'
    }

    back6 = await create_back6_keyboard(current_language)
    message_text = texts.get(current_language, texts['ru'])
    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=back6,
        parse_mode='HTML',
        disable_web_page_preview=True
    )

@dp.callback_query(lambda call: call.data == 'mrkt2_button')
async def handle_task1_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]

    bot_link = '<a href="https://t.me/gram_piarbot?start=7599921056">@piargrambot</a>'

    texts = {
        'ru': f'<b>🔥 Задание #2\n\n1) Заходим в тикток, пишем в поиске "дет пит"\n\n2) Под каждым видео оставляем и лайкаем подобные комментарии:\n\n<code>@{BOT_NICKNAME} лучшее 👑</code>\n<code>@{BOT_NICKNAME} бесплатное 🎁</code>\n<code>@{BOT_NICKNAME} прекрасное ✨</code>\n\n3) После того как написали по одному комментарию под 30 РАЗНЫМИ видео — со скринами в поддержку\n\n💰 Награда: FREE PACK 🎁\n(👁 8.43 GB, 370 files)</b>',
        'en': f'<b>🔥 Task #2\n\n1) Go to TikTok and search for "кids feed"\n\n2) Leave the following comments under each video:\n\n<code>@{BOT_NICKNAME} is the best 👑</code>\n<code>@{BOT_NICKNAME} is free 🎁</code>\n<code>@{BOT_NICKNAME} is beautiful ✨</code>\n\n3) After leaving one comment under 30 different videos, include screenshots in support\n\n💰 Reward: FREE PACK 🎁\n(👁 8.43 GB, 370 files)</b>'
    }

    back6 = await create_mrkt_keyboard(current_language)
    message_text = texts.get(current_language, texts['ru'])
    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=back6,
        parse_mode='HTML',
        disable_web_page_preview=True  # <-- отключаем превью
    )

@dp.callback_query(lambda call: call.data == 'mrkt1_button')
async def handle_task1_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]

    texts = {
        'ru': f'<b>🔥 Задание #1\n\n1) Заходим в тикток, пишем в поиске "дет пит"\n\n2) Под каждым видео оставляем и лайкаем подобные комментарии:\n\n<code>@{BOT_NICKNAME} лучшее 👑</code>\n<code>@{BOT_NICKNAME} бесплатное 🎁</code>\n<code>@{BOT_NICKNAME} прекрасное ✨</code>\n\n3) После того как написали по одному комментарию под 50 РАЗНЫМИ видео — со скринами в поддержку\n\n💰 Награда: FREE PACK 🎁\n(👁 13.82 GB, 520 files)</b>',
        'en': f'<b>🔥 Task #1\n\n1) Go to TikTok and search for "кids feed"\n\n2) Leave the following comments under each video:\n\n<code>@{BOT_NICKNAME} is the best 👑</code>\n<code>@{BOT_NICKNAME} is free 🎁</code>\n<code>@{BOT_NICKNAME} is beautiful ✨</code>\n\n3) After leaving one comment under 50 different videos, include screenshots in support\n\n💰 Reward: FREE PACK 🎁</b>\n(👁 13.82 GB, 520 files)'
    }
    back6 = await create_mrkt_keyboard(current_language)
    message_text = texts.get(current_language, texts['ru'])
    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=back6,
        parse_mode='HTML',
        disable_web_page_preview=True
    )

from datetime import datetime, timedelta, timezone
import logging

from aiogram import types
from aiogram.types import CallbackQuery

from datetime import datetime, timedelta, timezone
import logging

from aiogram.types import CallbackQuery

# Константы
REQUIRED_INVITES = 15
REWARD_AMOUNT = 50
TASK_KEY = 'invite_15_24h'  # уникальный ключ задания


def parse_db_datetime(s: str) -> datetime:
    """Парсит строку даты из БД в datetime с tz=UTC. Возвращает None, если не удалось."""
    if s is None:
        return None
    # пробуем несколько форматов
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    # fallback: fromisoformat
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        logging.exception("Не удалось распарсить дату из БД: %s", s)
        return None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def fmt_timedelta(td: timedelta) -> str:
    """Человеко-читаемый формат интервала, например '3h 12m'"""
    total_seconds = int(td.total_seconds())
    if total_seconds <= 0:
        return "0s"
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if not parts and seconds:
        parts.append(f"{seconds}s")
    return " ".join(parts)


def ensure_task_claims_table(conn, cursor):
    """Создаёт таблицу для хранения выполненных заданий (если ещё нет)."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS task_claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            task_key TEXT NOT NULL,
            claimed_at TEXT NOT NULL,
            amount INTEGER NOT NULL,
            used_15th_ts TEXT NOT NULL
        )
    """)
    conn.commit()


@dp.callback_query(lambda c: c.data == "claim_invite_15")
async def claim_invite_15_handler(call: CallbackQuery):
    user_id = call.from_user.id
    now = utc_now()
    window_start = now - timedelta(days=1)

    # берём язык пользователя (fallback 'ru')
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    lang = (row[0] if row and row[0] in ('ru', 'en') else 'ru')

    texts = {
        'ru': {
            'not_enough': "❌ Задание не выполнено\n\n👤 Приглашено {count} / 15 рефералов",
            'already_done': "🎉 Вы уже выполнили задание\n\n🕓 Возвращайтесь через: {time}.",
            'success': "✅ Задание выполнено!\n\n🚀 Вы получили +{amount} 🍼на баланс",
            'error': "Ошибка при попытке выполнить задание. Попробуйте позже."
        },
        'en': {
            'not_enough': "❌ Task not completed\n\n👤 Invited {count} / 15",
            'already_done': "🎉 You already completed the task\n\n🕓 Next attempt available in: {time}.",
            'success': "✅ Task completed!\n\n🚀 you get +{amount} 🍼 to balance",
            'error': "Error while processing the task. Try again later."
        }
    }

    try:
        ensure_task_claims_table(conn, cursor)

        # Получаем timestamps приглашений пользователя за последние 24ч (новые первыми)
        # Важно: format дата должна соответствовать тому, как stored invited_at в вашей БД.
        # Здесь используется формат "YYYY-MM-DD HH:MM:SS" (без TZ). При необходимости подправьте.
        cursor.execute("""
            SELECT invited_at
            FROM referrals
            WHERE inviter_id = ?
              AND invited_at >= ?
            ORDER BY invited_at DESC
        """, (user_id, window_start.strftime("%Y-%m-%d %H:%M:%S")))
        rows = cursor.fetchall()
        invite_timestamps = []
        for r in rows:
            dt = parse_db_datetime(r[0])
            if dt is not None:
                invite_timestamps.append(dt)

        count = len(invite_timestamps)
        if count < REQUIRED_INVITES:
            left = REQUIRED_INVITES - count
            await call.answer(text=texts[lang]['not_enough'].format(count=count, left=left), show_alert=True)
            return

        # Берём 15-е приглашение (15-е по старшинству среди последних 24ч).
        # Порядок: invite_timestamps[0] — самое новое, поэтому index 14 — 15-е новое.
        ts15 = invite_timestamps[REQUIRED_INVITES - 1]  # datetime UTC

        # Проверяем последний claim пользователя для этого задания
        cursor.execute("""
            SELECT claimed_at, used_15th_ts
            FROM task_claims
            WHERE user_id = ? AND task_key = ?
            ORDER BY id DESC
            LIMIT 1
        """, (user_id, TASK_KEY))
        last_claim = cursor.fetchone()

        if last_claim:
            _, used_15th_db = last_claim
            used_15th_dt = parse_db_datetime(used_15th_db)

            # Если предыдущий used_15th >= текущего ts15 => этот набор уже использован
            if used_15th_dt is not None and used_15th_dt >= ts15:
                next_available = used_15th_dt + timedelta(days=1)
                delta = next_available - now
                if delta.total_seconds() > 0:
                    human = fmt_timedelta(delta)
                    await call.answer(text=texts[lang]['already_done'].format(time=human), show_alert=True)
                    return
                # если delta <= 0 — прошлый набор устарел, можно повторно выполнять

        # Начисляем награду и записываем claim
        try:
            xp = REWARD_AMOUNT // 15
            conn.execute('BEGIN')
            cursor.execute("UPDATE users SET balance = COALESCE(balance, 0) + ?, xp = xp + ? WHERE user_id = ?",
                           (REWARD_AMOUNT, xp, user_id))
            cursor.execute("""
                INSERT INTO task_claims (user_id, task_key, claimed_at, amount, used_15th_ts)
                VALUES (?, ?, ?, ?, ?)
            """, (
            user_id, TASK_KEY, now.strftime("%Y-%m-%d %H:%M:%S"), REWARD_AMOUNT, ts15.strftime("%Y-%m-%d %H:%M:%S")))
            conn.commit()
        except Exception:
            conn.rollback()
            logging.exception("Ошибка при записи начисления задания")
            await call.answer(text=texts[lang]['error'], show_alert=True)
            return

        await call.answer(text=texts[lang]['success'].format(amount=REWARD_AMOUNT, count=count), show_alert=True)

    except Exception:
        logging.exception("Ошибка в claim_invite_15_handler")
        await call.answer(text=texts[lang]['error'], show_alert=True)


@dp.callback_query(lambda call: call.data == 'akcion1_button')
async def handle_akcion1_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = cursor.fetchone()
    balance = balance[0] if balance else 0  # Если баланс не найден, устанавливаем его на 0

    # Заготовки текстов для кнопок меню
    button_texts = {
        'ru': {
            'title': f"<b>🔥 Специальные предложения</b>",
            'buy': "🛍 Купить",
            'back': "Назад ⬅️"
        },
        'en': {
            'title': f"<b>🔥 Special Offers</b>",
            'buy': "Buy Now",
            'back': "Back ⬅️"
        }
    }

    # Передача текстов кнопок
    offers_keyboard = await create_special_offerss_keyboard(current_language, button_texts)

    # Основная надпись
    message_text = button_texts[current_language]['title']

    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=offers_keyboard,
        parse_mode='HTML',
        disable_web_page_preview=True
    )


@dp.callback_query(lambda call: call.data == 'profile_button')
async def handle_profile_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language, premium_days FROM users WHERE user_id = ?", (user_id,))
    user_data = cursor.fetchone()

    if user_data is None:
        print(f"User {user_id} not found in the database.")
        await bot.send_message(
            call.message.chat.id,
            "Пользователь не найден. Пожалуйста, зарегистрируйтесь или запустите бота."
        )
        return

    current_language, premium_end_date = user_data

    if premium_end_date:
        try:
            premium_end_datetime = datetime.fromisoformat(premium_end_date)

            if datetime.now() < premium_end_datetime:
                premium_status = "Активен" if current_language == "ru" else "Active"
            else:
                premium_status = "Отсутствует" if current_language == "ru" else "Inactive"

        except ValueError:
            print(f"Invalid date format for premium_end_date: {premium_end_date}")
            premium_status = "Отсутствует" if current_language == "ru" else "Inactive"
    else:
        premium_status = "Отсутствует" if current_language == "ru" else "Inactive"
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance_result = cursor.fetchone()
    balance = balance_result[0] if balance_result else 0  # Обработка случая, если balance None
    cursor.execute("SELECT invited_count FROM users WHERE user_id = ?", (user_id,))
    invited_count_result = cursor.fetchone()
    invited_count = invited_count_result[0] if invited_count_result else 0  # Обработка случая, если invited_count None
    texts = {
        'ru': {
            'title': "👤 Ваш профиль —",
            'level': "🏵 Уровень —",
            'id': "🔑 ID:",
            'balance': "💸 Баланс:",
            'premium': "⚜️ Premium:",
            'referrals': "⚡️ Рефералы",
            'invited': "💙 Приглашено реф-ов:",
            'earned': "💰 Заработано с реф-ов:",
            'active': "Активен",
            'inactive': "Отсутствует",
        },
        'en': {
            'title': "👤 Your Profile —",
            'level': "🏵 level —",
            'id': "🔑 ID:",
            'balance': "💸 Balance:",
            'premium': "⚜️ Premium:",
            'referrals': "⚡️ Referrals",
            'invited': "💙 Referrals Invited:",
            'earned': "💰 Earned from Referrals:",
            'active': "Active",
            'inactive': "Inactive",
        }
    }
    lang_texts = texts[current_language]
    username = call.from_user.username
    first_name = call.from_user.first_name
    if username:
        profile_link = f"<a href=\"https://t.me/{username}\">{first_name}</a>"
    else:
        profile_link = first_name

    cursor.execute("""
        SELECT level, xp
        FROM users WHERE user_id = ?
    """, (user_id,))
    result = cursor.fetchone()

    if not result:
        return

    level, xp = result

    next_level = level + 1
    next_required_xp = LEVEL_REQUIREMENTS.get(next_level)

    if next_required_xp:
        xp_to_next = max(next_required_xp - xp, 0)
        progress_text = f"[{xp}/{next_required_xp} EXP]"
    else:
        progress_text = f"[{xp} EXP]"

    message_text = (
        f"<b>{lang_texts['title']} {profile_link}</b>\n\n"
        f"<b>{lang_texts['level']} {level} {progress_text}</b>\n\n"
        f"<b>{lang_texts['id']}</b> <code>{user_id}</code>\n"
        f"<b>{lang_texts['balance']}</b> {balance} 🍼\n"
        f"<b>{lang_texts['premium']}</b> {premium_status}\n\n"
        f"<b>{lang_texts['invited']}</b> {invited_count}\n"
        f"<b>{lang_texts['earned']}</b> {invited_count * 12} 🍼"
    )
    profile_keyboard = await create_profile_keyboard(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=profile_keyboard, parse_mode='HTML', disable_web_page_preview=True)


@dp.callback_query(lambda call: call.data == 'gallery_button')
async def handle_gallery_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    gallery_keyboard = await create_gallery_keyboard(current_language)
    menu_texts = {
        'ru': "<b>🌅 Галерея\n\n🖼 Фото: 2 🍼\n📹 Видео: 3 🍼\n\nПри наличии ⚜️ Premium подписки: 0 🍼\n<code>+ постоянный доступ к галерее</code>\n<code>+ возможность скачивать, сохранять и пересылать контент</code></b>",
        'en': "<b>🌅 Gallery\n\n🖼 Photo: 2 🍼\n📹 Video: 3 🍼\n\nWith ⚜️ Premium subscription: 0 🍼\n<code>+ constant access to the gallery</code>\n<code>+ ability to download, save, and forward content</code></b>"
    }
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=menu_texts[current_language], reply_markup=gallery_keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'info_button')
async def handle_info_button(call):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    result = cursor.fetchone()
    menu_texts = {
        "ru": '<b>📝 Информация о проекте</b>\n\n<code>Milky Way - бот, в котором ты найдешь тот самый контент</code>\n\nСкам, обман, пробник - у нас такого нет и никогда не будет. Это не типичный скам бот в котором предлагают паки на 20000+ видео за 500 рублей. Мы работаем по следующему принципу уже третий год - клиент платит, получает свой товар, остаётся доволен и продолжит донатить нам, взамен получая то, что искал и нашёл у нас. Пробников у нас нет - сам бот является пробником.\n\nСомневаетесь в честности наших услуг - можете пополнить на минимальную сумму и после уже закупаться по суммам больше. (К примеру за 100 рублей получаете 100 баланса).\n\nЕсть правила, которые должны соблюдать все:\n1.1 Если товар недоступен по причине "P***graphic content", это может быть из-за вашего Iphone или региона. В данном случаe баланс не будет возвращен - ищите обходные пути Телеграмма в интернете.\n1.2 Если вы купили рабочий товар, хотя контент Вам не понравился - ваши проблемы. В данном случае нет возврата.\n1.3 Нельзя покупать один и тот же товар в маркете - бот будет выдавать ту же ссылку. "Случайно второй раз купил" - в данном случаe так же нет возврата.',
        "en": '<b>📝 Information about the project</b>\n\n<code>Milky Way is a place where you will find the same content</code>\n\nScam, deception, probe - we do not have this and never will. We have been working on the following principle for the second year now - the client pays, receives his goods, remains satisfied and will continue to donate to us, in return receiving what he was looking for and found with us. We dont have probes - the bot itself is a probe.If you doubt the honesty of our services, you can top up with a minimum amount and then purchase more amounts. (For example, for 1$ you get 100 balance).\n\n There are rules that everyone must follow:\n1. Payments:Checks are checked together with financiers and any fake check will be punished.\n2. Market and products:\n2.1 There may be products that will not work. In this case, contact Support, you will be given a new link, or the balance will be refunded for a non-working product\n2.2 If the product is unavailable due to "P***graphic content", it may be due to your Iphone or region. In this case, the balance will not be refunded - look for Telegram workarounds on the Internet.\n2.3 If you bought a working product, although you did not like the content, your problems. In this case, there is no refund.\n2.4 You cannot buy the same product in the market - the bot will give the same link. "Accidentally bought a second time" - in this case, there is also no refund.'
    }
    if result:
        current_language = result[0]
        back = await create_back_keyboard(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=menu_texts[current_language], reply_markup=back, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'info')
async def handle_info_button(call):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    result = cursor.fetchone()
    menu_texts = {
        "ru": '<b>🏆 Подробнее о топ-листе\n\n1. Каждые сутки в 21:00 по МСК начисляется фиксированный бонус для топ-3 пользователей, пригласивших большее количество рефералов за 24 часа\n\n2. Каждый месяц 1 числа в 00:05 по МСК начисляется фиксированный бонус для топ-3 пользователей, пригласивших большее количество рефералов за 30 дней\n\n3. Для людей, которые находятся в топ-3 за всё время предлагается индивидуальный бонус в виде денежного вознаграждения и дальнейшего сотрудничества\n\n🎁 Бонус выдается автоматически в виде рассылки в определенное время</b>',
        "en": '<b>🏆 More information about the top-list\n\n1. Every day at 18:00 UTC, a fixed bonus is awarded to the top 3 users who have invited the most referrals in the last 24 hours\n\n2. Every month, on the 1st day at 21:05 UTC, a fixed bonus is awarded to the top 3 users who have invited the most referrals in the last 30 days\n\n3. For people who are in the top 3 all the time, there is an individual bonus in the form of a monetary reward and further cooperation\n\n🎁 The bonus is issued automatically as a newsletter at a certain time</b>'
    }
    if result:
        current_language = result[0]
        back = await create_backinfo_keyboard(current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=menu_texts[current_language], reply_markup=back, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'photo_button')
async def handle_photo_button(call):
    user_id = call.from_user.id

    cursor.execute("SELECT language, premium_days, balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    # Получаем актуальный статус галереи из БД
    cursor.execute("SELECT active FROM setting WHERE id = 1")
    gallery_result = cursor.fetchone()
    gallery_active = bool(gallery_result[0]) if gallery_result else False

    current_language = row[0]
    has_premium = bool(row[1]) and datetime.now() < datetime.fromisoformat(row[1])

    # 🔴 Если галерея выключена и нет Premium — показываем "а пока..."
    if not gallery_active and not has_premium:
        message_text = {
            'ru': "<b>🌅 Галерея | 📹 Видео\n\n😔 Из-за постоянных блокировок эта категория будет доступна немного позже\n\n👉 А пока Вы ожидаете можете посмотреть товары в нашем Магазине\n\n⚜️ <code>При наличии Premium подписки доступ к галерее постоянный, без каких либо ожиданий</code></b>",
            'en': "<b>🌅 Gallery | 📹 Video\n\n😔 Due to constant blocks, this category will be available a little later\n\n👉 In the meantime, you can view products in our Store\n\n⚜️ <code>With a Premium subscription, you have constant access to the gallery without any waiting</code></b>"
        }
        keyboard = await create_notworking(current_language)

        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=message_text[current_language],
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        return

    # 📸 Отправка контента или списание для обычных пользователей
    # Премиум пропускает все проверки.
    if not has_premium and gallery_active:
        # Проверка баланса
        if int(row[2]) >= 2:
            new_balance = int(row[2]) - 2
            cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, user_id))
            conn.commit()
        else:
            # Недостаточно средств. Показывается только при активной галерее!
            await bot.answer_callback_query(
                callback_query_id=call.id,
                text="🤷‍♂️ Недостаточно средств",
                show_alert=True
            )
            return

    # ❗️ Здесь мы уже прошли все блокировки.
    # Либо у пользователя есть премиум, либо контент найден.

    cursor.execute("SELECT file_id FROM photos ORDER BY RANDOM() LIMIT 1")
    photo = cursor.fetchone()

    if photo:
        await bot.send_photo(
            chat_id=call.message.chat.id,
            photo=photo[0],
            protect_content=False,
            reply_markup=await create_photo_keyboard(current_language),
            parse_mode='HTML'
        )
    else:
        # Контент не найден в базе данных.
        # Это критическая ошибка, но ты просил оставить этот текст.
        message_text = {
            'ru': "<b>🌅 Галерея | 📹 Видео\n\n😔 Из-за постоянных блокировок эта категория будет доступна немного позже\n\n👉 А пока Вы ожидаете можете посмотреть товары в нашем Магазине\n\n⚜️ <code>При наличии Premium подписки доступ к галерее постоянный, без каких либо ожиданий</code></b>",
            'en': "<b>🌅 Gallery | 📹 Video\n\n😔 Due to constant blocks, this category will be available a little later\n\n👉 In the meantime, you can view products in our Store\n\n⚜️ <code>With a Premium subscription, you have constant access to the gallery without any waiting</code></b>"
        }
        keyboard = await create_notworking(current_language)

        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=message_text[current_language],
            reply_markup=keyboard,
            parse_mode="HTML"
        )


# Обработчик видео
@dp.callback_query(lambda call: call.data == 'video_button')
async def handle_video_button(call):
    user_id = call.from_user.id

    cursor.execute("SELECT language, premium_days, balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    # Получаем актуальный статус галереи из БД
    cursor.execute("SELECT active FROM setting WHERE id = 1")
    gallery_result = cursor.fetchone()
    gallery_active = bool(gallery_result[0]) if gallery_result else False

    current_language = row[0]
    has_premium = bool(row[1]) and datetime.now() < datetime.fromisoformat(row[1])

    # 🔴 Если галерея выключена и нет Premium — показываем "а пока..."
    if not gallery_active and not has_premium:
        message_text = {
            'ru': "<b>🌅 Галерея | 📹 Видео\n\n😔 Из-за постоянных блокировок эта категория будет доступна немного позже\n\n👉 А пока Вы ожидаете можете посмотреть товары в нашем Магазине\n\n⚜️ <code>При наличии Premium подписки доступ к галерее постоянный, без каких либо ожиданий</code></b>",
            'en': "<b>🌅 Gallery | 📹 Video\n\n😔 Due to constant blocks, this category will be available a little later\n\n👉 In the meantime, you can view products in our Store\n\n⚜️ <code>With a Premium subscription, you have constant access to the gallery without any waiting</code></b>"
        }
        keyboard = await create_notworking(current_language)

        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=message_text[current_language],
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        return

    # 🔹 Если есть Premium — контент отправляется бесплатно.
    # Если нет Premium, но галерея активна — проверяем баланс.
    if not has_premium and gallery_active:
        # Проверка и списание
        if int(row[2]) >= 3:
            new_balance = int(row[2]) - 3
            cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, user_id))
            conn.commit()
        else:
            # Недостаточно средств. Показывается только при активной галерее!
            await bot.answer_callback_query(
                callback_query_id=call.id,
                text="🤷‍♂️ Недостаточно средств",
                show_alert=True
            )
            return

    # ❗️ Здесь мы уже прошли все блокировки.
    # Либо у пользователя есть премиум, либо контент найден.

    cursor.execute("SELECT file_id FROM videos ORDER BY RANDOM() LIMIT 1")
    video = cursor.fetchone()

    if video:
        await bot.send_video(
            chat_id=call.message.chat.id,
            video=video[0],
            protect_content=False,
            reply_markup=await create_video_keyboard(current_language),
            parse_mode='HTML'
        )
    else:
        # Контент не найден в базе данных.
        # Это критическая ошибка, но ты просил оставить этот текст.
        message_text = {
            'ru': "<b>🌅 Галерея | 📹 Видео\n\n😔 Из-за постоянных блокировок эта категория будет доступна немного позже\n\n👉 А пока Вы ожидаете можете посмотреть товары в нашем Магазине\n\n⚜️ <code>При наличии Premium подписки доступ к галерее постоянный, без каких либо ожиданий</code></b>",
            'en': "<b>🌅 Gallery | 📹 Video\n\n😔 Due to constant blocks, this category will be available a little later\n\n👉 In the meantime, you can view products in our Store\n\n⚜️ <code>With a Premium subscription, you have constant access to the gallery without any waiting</code></b>"
        }
        keyboard = await create_notworking(current_language)

        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=message_text[current_language],
            reply_markup=keyboard,
            parse_mode="HTML"
        )

async def create_code_button(language):
    texts = {
        'ru': {
            'back': "⬅️ Назад",
        },
        'en': {
            'back': "⬅️ Back",
        }
    }
    code_button = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=texts[language]['back'], callback_data="back2_button")]])
    return code_button


@dp.callback_query(lambda call: call.data == 'code_button')
async def handle_code_button(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    message_text = {
        'ru': {
            'code_info': f"<b>⚙️ Исходный код ботов\n\nУникальное предложение, которое обеспечит вам легкий стабильный заработок\n\nЗа небольшую плату вы получите исходный код наших 2 ботов, при желании можно окупить стоимость кода за 1-2 дня и продолжить зарабатывать. Если вы имеете желание этим заниматься, но нет никаких знаний чтобы начать, мы поможем вам всё подготовить к работе, а так же дадим очень ценную информацию, так как сами работаем не первый год\n\nЕсть несколько вариантов, выберите более подходящий для вас:\n\n1. Исходный код бота Milk Gram (35$)\n\n2. Исходный код ботов Milk Gram и Worker (40$)\n\n3. Исходный код ботов Milk Gram и Worker + контент: 2500 видео и 300 фото (50$)\n\n4. Мы напишем уникального бота, следуя вашим предпочтениям и запросам (65$)\n\nЗаинтерисованы? пишите сюда - @{ADMIN_USERNAME}</b>"
        },
        'en': {
            'code_info': f"<b>⚙️ Bot source code\n\nA unique offer that will provide you with an easy stable income\n\nFor a small fee, you will receive the source code of our 2 bots, if desired, you can recoup the cost of the code in 1-2 days and continue earning. If you have a desire to do this, but do not have any knowledge to start, we will help you prepare everything for work, as well as give you very valuable information, since we have been working for years\n\nThere are several options, choose the one that suits you best:\n\n1. The source code of the Milk Gram bot ($35)\n\n2. Source code of Milk Gram and Worker bots ($40)\n\n3. Source code of Milk Gram and Worker bots + content: 2500 videos and 300 photos ($50)\n\n4. We will await create a unique bot, following your preferences and requests ($65)\n\nAre you interested? write here - @{ADMIN_USERNAME}</b>"
        }
    }
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=message_text[current_language]['code_info'],
                                reply_markup=await create_code_button(current_language), parse_mode='HTML',
                                disable_web_page_preview=True)


async def add_purchase(user_id, product_id, purchase_type='product'):
    cursor.execute("INSERT INTO purchases (user_id, product_id, type) VALUES (?, ?, ?)",
                   (user_id, product_id, purchase_type))
    conn.commit()


@dp.callback_query(lambda call: call.data == 'bonuses')
async def handle_bonuses(call):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    message_text = {
        'ru': {
            'code_info': f"<b>Доступные бонусы:</b>"
        },
        'en': {
            'code_info': f"<b>Available bonuses:</b>"
        }
    }
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=message_text[current_language]['code_info'],
                                reply_markup=await create_bonuses_keyboard(current_language), parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'bonus_hourly')
async def handle_bonus_hourly(call):
    user_id = call.from_user.id
    logging.info(f"handle_bonus_hourly called for user_id: {user_id}")
    try:
        cursor.execute("SELECT language, balance, last_hourly_bonus_time FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result is None:
            logging.warning(f"User not found for hourly bonus: {user_id}")
            return
        current_language, balance, last_hourly_bonus_time_str = result
        texts = {
            'ru': {
                'not_registered': "Вы еще не зарегистрированы в системе.",
                'bonus_received': "🎉 Вы получили +5 🍼 на свой баланс!",
                'balance_limit': "❌ Баланс должен быть ниже 20 🍼",
                'bonus_already_claimed': "❌ Вы уже получили бонус, возвращайтесь через час"
            },
            'en': {
                'not_registered': "You are not registered in the system yet.",
                'bonus_received': "🎉 You received +5 🍼 to your balance!",
                'balance_limit': "❌ Balance must be below 20 🍼",
                'bonus_already_claimed': "❌ You have already claimed the bonus today"
            }
        }
        # Преобразование строки времени в объект datetime (UTC)
        last_hourly_bonus_time = datetime.fromisoformat(
            last_hourly_bonus_time_str) if last_hourly_bonus_time_str else None
        if balance <= 20:
            # Используем текущее время в UTC
            now_utc = datetime.utcnow()

            if last_hourly_bonus_time is None or (now_utc - last_hourly_bonus_time).total_seconds() >= 3600:
                # Обновляем баланс и записываем время получения бонуса в UTC
                cursor.execute("UPDATE users SET balance = balance + 5, last_hourly_bonus_time = ? WHERE user_id = ?",
                               (now_utc.isoformat(), user_id))
                conn.commit()
                await bot.answer_callback_query(call.id, text=texts[current_language]['bonus_received'],
                                                show_alert=True)
            else:
                await bot.answer_callback_query(call.id, text=texts[current_language]['bonus_already_claimed'],
                                                show_alert=True)
        else:
            await bot.answer_callback_query(call.id, text=texts[current_language]['balance_limit'], show_alert=True)
    except sqlite3.Error as e:
        logging.error(f"Database error in handle_bonus_hourly: {e}")
    except Exception as e:
        logging.exception(f"Unexpected error in handle_bonus_hourly: {e}")


@dp.callback_query(lambda call: call.data == 'bonus_button')
async def handle_bonus_button(call):
    user_id = call.from_user.id
    logging.info(f"handle_bonus_button called for user_id: {user_id}")
    try:
        cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result is None:
            logging.warning(f"User not found for bonus: {user_id}")
            pass
            return
        current_language = result[0]
        texts = {
            'ru': {
                'not_registered': "Вы еще не зарегистрированы в системе.",
                'bonus_received': "🎉 Вы получили +12 🍼 на свой баланс!",
                'balance_limit': "❌ Баланс должен быть ниже 20 🍼",
                'bonus_already_claimed': "❌ Вы уже получали бонус сегодня"
            },
            'en': {
                'not_registered': "You are not registered in the system yet.",
                'bonus_received': "🎉 You received +12 🍼 to your balance!",
                'balance_limit': "❌ Balance must be below 20 🍼",
                'bonus_already_claimed': "❌ You have already claimed the bonus today"
            }
        }
        cursor.execute(
            "SELECT strftime('%Y-%m-%d %H:%M:%S', last_bonus_time), balance, invited_count FROM users WHERE user_id = ?",
            (user_id,))
        result = cursor.fetchone()
        if result is None:
            logging.warning(f"No bonus/balance data found for user {user_id}")
            await bot.answer_callback_query(call.id, text=texts[current_language]['not_registered'], show_alert=True)
            return
        last_bonus_time_str, balance, invited_count = result
        last_bonus_time = datetime.strptime(last_bonus_time_str, '%Y-%m-%d %H:%M:%S') if last_bonus_time_str else None
        if balance <= 20:
            now = datetime.now()
            if last_bonus_time is None or (now - last_bonus_time).total_seconds() > 86400:
                cursor.execute("SELECT user_id FROM users ORDER BY invited_count DESC LIMIT 4")
                top_users = [row[0] for row in cursor.fetchall()]  # List
                cursor.execute(
                    "UPDATE users SET balance = balance + 12, last_bonus_time = strftime('%Y-%m-%d %H:%M:%S', 'now') WHERE user_id = ?",
                    (user_id,))
                conn.commit()
                await bot.answer_callback_query(call.id, text=texts[current_language]['bonus_received'],
                                                show_alert=True)
            else:
                await bot.answer_callback_query(call.id, text=texts[current_language]['bonus_already_claimed'],
                                                show_alert=True)
        else:
            await bot.answer_callback_query(call.id, text=texts[current_language]['balance_limit'], show_alert=True)
    except sqlite3.Error as e:
        logging.error(f"Database error in handle_bonus_button: {e}")
        pass
    except Exception as e:
        logging.exception(f"Unexpected error in handle_bonus_button: {e}")


@dp.callback_query(lambda call: call.data.startswith('buy_'))
async def handle_buy(call: CallbackQuery):
    try:
        _, item_id = call.data.split('_')
        item_id = int(item_id)
    except (ValueError, IndexError):
        await bot.answer_callback_query(call.id, "Некорректный идентификатор товара", show_alert=True)
        return

    user_id = call.from_user.id

    # Получаем текущий баланс пользователя
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        await bot.answer_callback_query(call.id, "Пользователь не найден", show_alert=True)
        return
    current_balance = row[0]

    # Берём данные только из таблицы products
    cursor.execute("SELECT price, product_link, product_name FROM products WHERE id = ?", (item_id,))
    result = cursor.fetchone()
    if not result:
        await bot.answer_callback_query(call.id, "Товар не найден", show_alert=True)
        return
    price_str, product_link, product_name = result
    price = float(price_str)  # преобразуем цену в float

    # Проверка баланса пользователя
    if current_balance >= price:
        new_balance = current_balance - price
        cursor.execute("UPDATE users SET balance = ? WHERE user_id = ?", (new_balance, user_id))
        conn.commit()

        # Регистрация покупки
        await add_purchase(user_id, item_id, purchase_type='product')

        # Язык пользователя и формирование клавиатуры
        current_language = await get_current_language(user_id)
        purchase_keyboard = await create_purch_keyboard(current_language)

        # Сообщение пользователю
        text = f"<b>❤️ Спасибо за покупку!\n\n{product_link}</b>"
        await bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=text,
            reply_markup=purchase_keyboard,
            parse_mode='HTML'
        )
    else:
        await bot.answer_callback_query(call.id, "❌ Недостаточно средств", show_alert=True)


# Обработчик нажатия кнопки покупки (предполагается, что dp и bot уже определены)
@dp.callback_query(lambda call: call.data.startswith('buyy_'))
async def handle_buyy(call: CallbackQuery):
    # Получаем язык пользователя из БД
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    result = cursor.fetchone()
    current_language = result[0] if result and result[0] in ('ru', 'en') else 'ru'

    # Получаем состояние кнопок (если нужна)
    try:
        button_states = await get_button_states(call.from_user.id)
    except Exception:
        button_states = None  # если функция не доступна — пропускаем

    # Получаем product_id из callback data
    match = re.match(r'buyy_(.*)', call.data)
    if not match:
        # неверный формат — аккуратно выйдем
        await call.answer("Ошибка: неверные данные.", show_alert=True)
        return
    product_id = match.group(1)

    # Получаем сумму и название продукта из таблицы 'action'
    cursor.execute("SELECT price, product_name FROM action WHERE id = ?", (product_id,))
    row = cursor.fetchone()
    if row:
        action_price, product_name = row
    else:
        action_price, product_name = 0, "—"

    # Преобразуем цену в число безопасно
    try:
        action_price_num = float(action_price)
    except Exception:
        action_price_num = 0.0

    # Формируем сообщение и клавиатуру с правильным порядком аргументов
    if current_language == 'ru':
        message_text = (
            f"<b>🛍 Товар: {product_name}\n"
            f"💵 Сумма к оплате: {int(action_price_num)}₽\n\n(⚡️) — Моментальное зачисление товара\n\n"
            f"💳 Выберите способ оплаты:</b>"
        )
        keyboard = await create_paymentt_buttons(current_language, action_price_num, product_id)
    else:
        price_usd = round(action_price_num / 75, 2)  # примерный курс
        message_text = (
            f"<b>🛍 Product: {product_name}\n"
            f"💵 Amount to be paid: {price_usd:.2f}$\n\n(⚡️) — Instant product crediting\n\n"
            f"💳 Select the payment method:</b>"
        )
        keyboard = await create_paymentt_buttons(current_language, action_price_num, product_id)

    # Обновляем сообщение
    await bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )
    # Можно подтвердить callback, чтобы убрать "часики"
    await call.answer()


async def create_mm_keyboard(language):
    button_texts = {
        'ru': {
            'back': "🏠 Главное меню"
        },
        'en': {
            'back': "🏠 Main menu"
        }
    }

    mm_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="backk_button")]])
    return mm_keyboard


async def create_tq_keyboard(language):
    button_texts = {
        'ru': {
            'back': "❌ Отменить"
        },
        'en': {
            'back': "❌ Close"
        }
    }

    tq_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="backk_button")]])
    return tq_keyboard


async def create_admin_keyboard(language):
    button_texts = {
        'ru': {
            'paid': "⏳ Я ОПЛАТИЛ",
            'back': "🏠 Главное меню"
        },
        'en': {
            'paid': "⏳ I HAVE PAID",
            'back': "🏠 Main menu"
        }
    }

    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_texts[language]['paid'], url=f"https://t.me/{ADMIN_USERNAME}")],
            [InlineKeyboardButton(text=button_texts[language]['back'], callback_data="back_button")]])
    return admin_keyboard


async def save_button_states(user_id, states):
    try:
        states_json = json.dumps(states)
        cursor.execute("UPDATE users SET button_states = ? WHERE user_id = ?", (states_json, user_id))
        conn.commit()
    except sqlite3.Error as e:
        print(f"Database error saving button states: {e}")
        conn.rollback()


async def get_button_states(user_id):
    try:
        cursor.execute("SELECT button_states FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        if result and result[0]:
            states_json = result[0]
            return json.loads(states_json)
        else:
            return {}
    except sqlite3.Error as e:
        print(f"Database error getting button states: {e}")
        return {}


@dp.callback_query(lambda call: call.data == 'purc')
async def handle_purc(call: CallbackQuery):
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (call.from_user.id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'
    button_states = await get_button_states(call.from_user.id)
    active_deposits = [key for key, value in button_states.items() if key.startswith('deposit_') and value]
    active_premiums = [key for key, value in button_states.items() if key.isdigit() and value]
    if not active_deposits and not active_premiums:
        return await call.answer("Сначала выберите сумму пополнения или премиум-подписку!", show_alert=True)
    if active_premiums:
        selected_period = active_premiums[0]
        subscription_info = premium_subscriptions.get(selected_period, {})
        product_name = subscription_info.get('name', '')
        price = subscription_info.get('price', '')
        if isinstance(price, str):
            price = int(price)
            price_usd = round(price / 75, 2)  # Конвертация цены в доллары
        if current_language == 'ru':
            message_text = f"<b>🛍 Товар: {product_name}\n💵 Сумма к оплате: {price}₽\n\n(⚡️) — Моментальное зачисление товара\n\n💳 Выберите способ оплаты:</b>"
        else:
            message_text = f"<b>🛍 Product: {product_name}\n💵 Amount to be paid: {price_usd:.2f}$\n\n(⚡️) — Instant product crediting\n\n💳 Select the payment method:</b>"
        keyboard = await create_payment_buttons(product_name, current_language)
    elif active_deposits:
        amount_str = active_deposits[0].replace('deposit_', '')
        amount = int(amount_str)
        product_info = products_and_prices.get(amount, {})
        product_name = product_info.get('name', '')
        price = product_info.get('price', '')
        if isinstance(price, str):
            price = int(price)
            price_usd = round(price / 75, 2)  # Конвертация цены в доллары
        if current_language == 'ru':
            message_text = f"<b>🛍 Товар: {product_name}\n💵 Сумма к оплате: {price}₽\n\n(⚡️) — Моментальное зачисление товара\n\n💳 Выберите способ оплаты:</b>"
        else:
            message_text = f"<b>🛍 Product: {product_name}\n💵 Amount to be paid: {price_usd:.2f}$\n\n(⚡️) — Instant product crediting\n\n💳 Select the payment method:</b>"
        keyboard = await create_payment_buttons(product_name, current_language)
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=keyboard, parse_mode='HTML')


def format_rub(value):
    """
    Возвращает строку вида "777₽" или "777.5₽" — без лишнего ".0".
    """
    try:
        v = float(value)
    except Exception:
        return f"{value}₽"
    if v.is_integer():
        return f"{int(v)}₽"
    s = f"{v:.2f}".rstrip('0').rstrip('.')
    return f"{s}₽"


def format_usd_from_rub(rub_value, rate=75.0):
    """
    Возвращает строку вида "10.36$" (разделитель — точка, 2 знака после запятой).
    """
    try:
        usd = float(rub_value) / float(rate)
    except Exception:
        return ""
    return f"{usd:.2f}$"


from aiogram.types import LabeledPrice
import uuid


async def create_tgstars_invoice(stars_key: int, user_id: int):
    product = STARS_PRODUCTS_AND_PRICES.get(stars_key)
    if not product:
        return {"ok": False, "error": "Invalid stars product"}

    invoice_id = str(uuid.uuid4())

    title = product["product_name"]
    description = f"Оплата: {product['product_name']}"
    price_stars = product["price_stars"]

    prices = [
        LabeledPrice(
            label=product["product_name"],
            amount=price_stars
        )
    ]

    payload = f"st:{stars_key}:{user_id}:{invoice_id[:8]}"  # ✅ КОРОТКО

    try:
        pay_url = await bot.create_invoice_link(
            title=title,
            description=description,
            payload=payload,  # ✅ ТОЛЬКО СТРОКА
            provider_token="",  # ⭐ TG Stars
            currency="XTR",
            prices=prices,
        )

        return {
            "ok": True,
            "invoice_id": invoice_id,
            "pay_url": pay_url
        }

    except Exception as e:
        return {
            "ok": False,
            "error": str(e)
        }



@dp.callback_query(lambda call: call.data.startswith('payment:'))
async def handle_payment_method(call: CallbackQuery):
    user_id = call.from_user.id
    # Получаем язык пользователя
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    current_language = row[0] if row else 'ru'
    # Получаем состояние кнопок (активные депозит/премиум)
    button_states = await get_button_states(user_id)
    active_deposits = [k for k, v in button_states.items() if k.startswith('deposit_') and v]
    active_premiums = [k for k, v in button_states.items() if k.isdigit() and v]
    # Разбираем callback_data: payment:currency[:product_id]
    parts = call.data.split(':')
    currency_code = parts[1] if len(parts) > 1 else None
    product_id = parts[2] if len(parts) > 2 else None  # это строка id из таблицы action, если есть
    print("CALL DATA:", call.data)
    def resolve_product():
        if product_id:
            print("PRODUCT_ID FROM CALLBACK:", product_id)
            try:
                cursor.execute(
                    "SELECT price, product_name FROM action WHERE id = ?",
                    (int(product_id),)
                )
                res = cursor.fetchone()
                print("ACTION RESULT:", res)

                if res:
                    price_from_action, name_from_action = res
                    return {
                        "product_name": name_from_action or '—',
                        "price_rub": price_from_action,
                        "amount_key": None,
                        "is_premium": False
                    }

            except Exception as e:
                print("ERROR:", e)

        # ✅ 2) СНАЧАЛА ПРЕМИУМ
        if active_premiums:
            premium_key = active_premiums[0]
            try:
                premium_days = int(premium_key)
                if currency_code == 'CryptoBot':
                    prod = CRYPTOBOT_PRODUCTS_AND_LINKS.get(premium_days, {})
                    return {
                        "product_name": prod.get('product_name', '—'),
                        "price_rub": prod.get('price_rub'),
                        "amount_key": premium_days,
                        "is_premium": True
                    }
                else:
                    prod = premium_subscriptions.get(str(premium_days), {})
                    return {
                        "product_name": prod.get('name', '—'),
                        "price_rub": prod.get('price'),
                        "amount_key": premium_days,
                        "is_premium": True
                    }
            except:
                pass
        # ❌ 3) ПОТОМ депозит
        if active_deposits:
            deposit_key = active_deposits[0]
            try:
                deposit_amount = int(deposit_key.replace('deposit_', ''))
                prod = products_and_prices.get(deposit_amount, {})
                return {
                    "product_name": prod.get('name', f'{deposit_amount}'),
                    "price_rub": prod.get('price'),
                    "amount_key": deposit_amount,
                    "is_premium": False
                }
            except:
                pass
        return {"product_name": '—', "price_rub": None, "amount_key": None, "is_premium": False}

    product = resolve_product()
    product_name = product["product_name"]
    price_rub = product["price_rub"]
    amount_key = product["amount_key"]
    is_premium = product["is_premium"]

    def build_card_message(lang, product_name, amount_rub, selected_currency, network_info=None, card_rek=None,
                           user_id=user_id):

        usd_amount = None
        try:
            if amount_rub:
                usd_amount = round(float(amount_rub) / 75, 2)
        except Exception:
            usd_amount = None

        if lang == 'ru':
            price_line = ""
            if amount_rub:
                # 🇷🇺 Только рубли
                if lang == 'ru':
                    price_line = f"<b>💵 Сумма к оплате: {format_rub(amount_rub)}</b>\n"
                else:
                    # 🌍 Для других языков можно USD
                    if usd_amount is not None:
                        price_line = f"<b>💵 Amount to be paid: {usd_amount:.2f}$</b>\n"
                    else:
                        price_line = ""

            return (
                    f"<b>🛍 Товар: {product_name}</b>\n"
                    + price_line
                    + "\n"
                    + (f"<b>🪙 Монета: {selected_currency}\n🌐 Сеть: {network_info.get('network_name', '')}\n\n"
                       f"<code>{network_info.get('address', '')}</code></b>\n\n" if network_info else "")
                    + (f"<b>💳 Реквизит: {card_rek}</b>\n\n" if card_rek else "")
                    + "<b>⚠️ Выдача товара происходит в ручном режиме</b>\n\n"
                    + f"<b>📝 В сообщении админу предоставьте чек оплаты и ваш ID: <code>{user_id}</code></b>"
            )

        else:
            usd_line = ""
            if usd_amount is not None:
                usd_line = f"<b>💵 Amount to be paid: {usd_amount:.2f}$</b>\n"

            return (
                    f"<b>🛍 Product: {product_name}</b>\n"
                    + usd_line
                    + "\n"
                    + (f"<b>🪙 Coin: {selected_currency}\n🌐 Network: {network_info.get('network_name', '')}\n\n"
                       f"<code>{network_info.get('address', '')}</code></b>\n\n" if network_info else "")
                    + (f"<b>💳 Card number: {card_rek}</b>\n\n" if card_rek else "")
                    + "<b>⚠️ The delivery of the goods takes place in manual mode</b>\n\n"
                    + f"<b>📝 In the message to the admin, send the payment receipt and your ID: <code>{user_id}</code></b>"
            )

    # --- Обработка криптовалютных платежей ---
    # USDT (TON сеть)
    if currency_code == 'usdtton':
        selected_currency = "USDT"
        network_info = {
            "network_name": "TON",
            "address": "UQA0y8rp5snKhlmevirB88vI_bx5CFLJYsfsok3Jl4m7oekA"
        }
        amount_text = price_rub if price_rub is not None else None
        final_message = build_card_message(current_language, product_name or '—', amount_text, selected_currency,
                                           network_info)
        keyboard = await create_admin_keyboard(current_language)
        await call.message.edit_text(final_message, reply_markup=keyboard, parse_mode='HTML',
                                     disable_web_page_preview=True)
        return

    # USDT (TRC20 сеть)
    if currency_code == 'usdttrc20':
        selected_currency = "USDT"
        network_info = {
            "network_name": "TRC20",
            "address": "TPN4pBKtGUiaJEnaJnqJboDn4wBSSLMaTe"
        }
        amount_text = price_rub if price_rub is not None else None
        final_message = build_card_message(current_language, product_name or '—', amount_text, selected_currency,
                                           network_info)
        keyboard = await create_admin_keyboard(current_language)
        await call.message.edit_text(final_message, reply_markup=keyboard, parse_mode='HTML',
                                     disable_web_page_preview=True)
        return

    # TON
    if currency_code == 'ton':
        selected_currency = "TON"
        network_info = {
            "network_name": "TON",
            "address": "UQA0y8rp5snKhlmevirB88vI_bx5CFLJYsfsok3Jl4m7oekA"
        }
        amount_text = price_rub if price_rub is not None else None
        final_message = build_card_message(current_language, product_name or '—', amount_text, selected_currency,
                                           network_info)
        keyboard = await create_admin_keyboard(current_language)
        await call.message.edit_text(final_message, reply_markup=keyboard, parse_mode='HTML',
                                     disable_web_page_preview=True)
        return

    # TON
    if currency_code == 'usde':
        selected_currency = "USDe"
        network_info = {
            "network_name": "Ethena",
            "address": "UQA0y8rp5snKhlmevirB88vI_bx5CFLJYsfsok3Jl4m7oekA"
        }
        amount_text = price_rub if price_rub is not None else None
        final_message = build_card_message(current_language, product_name or '—', amount_text, selected_currency,
                                           network_info)
        keyboard = await create_admin_keyboard(current_language)
        await call.message.edit_text(final_message, reply_markup=keyboard, parse_mode='HTML',
                                     disable_web_page_preview=True)
        return

    # --- Обработка специальных валют, где пользователь связывается с админом или используются банковские реквизиты ---
    # SBER
    if currency_code == 'sber':
        selected_currency = "Сбер"
        network_info = {}
        card_rek = card_sber_number
        amount_text = price_rub if price_rub is not None else None
        final_message = build_card_message(current_language, product_name or '—', amount_text, selected_currency,
                                           network_info, card_rek)
        keyboard = await create_admin_keyboard(current_language)
        await call.message.edit_text(final_message, reply_markup=keyboard, parse_mode='HTML',
                                     disable_web_page_preview=True)
        return

    # VTB
    if currency_code == 'vtb':
        selected_currency = "ВТБ"
        network_info = {}
        card_rek = card_vtb_number
        amount_text = price_rub if price_rub is not None else None
        final_message = build_card_message(current_language, product_name or '—', amount_text, selected_currency,
                                           network_info, card_rek)
        keyboard = await create_admin_keyboard(current_language)
        await call.message.edit_text(final_message, reply_markup=keyboard, parse_mode='HTML',
                                     disable_web_page_preview=True)
        return

    if currency_code == 'tgstars':
        def find_stars_key():
            if amount_key is not None and amount_key in STARS_PRODUCTS_AND_PRICES:
                return amount_key
            if is_premium and amount_key in STARS_PRODUCTS_AND_PRICES:
                return amount_key
            for k, v in STARS_PRODUCTS_AND_PRICES.items():
                if v.get("product_name") == product_name:
                    return k
            return None

        stars_key = find_stars_key()
        if stars_key is None:
            if current_language == 'ru':
                text = (
                    f"<b>🛍 Товар: {product_name}\n"
                    f"💵 Цена: <code>Уточните у саппорта</code></b>\n\n<b>💳 Реквизит: @{ADMIN_USERNAME} (Отправьте ⭐️ TG Stars или 🎁 TG Gifts равные стоимости товара)\n\n🍀 Оплата через fragment.com = +10% к количеству товара</b>\n\n"
                    f"<b>⚠️ Выдача товара происходит в ручном режиме\n\n📝 После оплаты укажите в сообщении ваш ID: {user_id}</b>"
                )
                pay_text = "💫 Оплатить звёздами"
            else:
                text = (
                    f"<b>🛍 Product: {product_name}\n"
                    f"💵 Price: < code > Check with support < / code > < / b > \n\n < b > 💳 Pay for: @ {ADMIN_USERNAME}\n(Send ⭐️ TG Stars or 🎁 TG Gifts equal to the product's price)\n\n🍀 Payment via fragment.com = +10% to the quantity of the product</b>\n\n"
                    f"<b>⚠️ Product delivery is done manually\n\n📝 After payment, include your ID in the message: {user_id}</b>"
                )
                pay_text = "💫 Pay with Stars"
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="💬 Support" if current_language == 'ru' else "💬 Support",
                                          url=f"https://t.me/{ADMIN_USERNAME}")],
                    [InlineKeyboardButton(text="⬅️ Назад" if current_language == 'ru' else "⬅️ Back",
                                          callback_data='back_button')]
                ])
                await call.message.edit_text(text, reply_markup=kb, parse_mode='HTML')
            return

        # 🔐 создаём order
        order_id = uuid.uuid4().hex[:12]
        shop_url = f"https://t.me/{ADMIN_USERNAME}"
        price_stars = STARS_PRODUCTS_AND_PRICES[stars_key]["price_stars"]

        if current_language == 'ru':
            text = (
                f"<b>🛍 Товар: {STARS_PRODUCTS_AND_PRICES[stars_key]['product_name']}\n"
                f"💵 Цена: {price_stars} ⭐️</b>\n\n<b>💳 Реквизит: @{ADMIN_USERNAME} (Отправьте ⭐️ TG Stars или 🎁 TG Gifts равные стоимости товара)\n\n🍀 Оплата через fragment.com = +10% к количеству товара</b>\n\n"
                f"<b>⚠️ Выдача товара происходит в ручном режиме\n\n📝 После оплаты укажите в сообщении ваш ID: {user_id}</b>"
            )
            pay_text = "💫 Оплатить звёздами"
        else:
            text = (
                f"<b>🛍 Product: {STARS_PRODUCTS_AND_PRICES[stars_key]['product_name']}\n"
                f"💵 Price: {price_stars} ⭐️</b>\n\n<b>💳 Pay for: @{ADMIN_USERNAME}\n(Send ⭐️ TG Stars or 🎁 TG Gifts equal to the product's price)\n\n🍀 Payment via fragment.com = +10% to the quantity of the product</b>\n\n"
                f"<b>⚠️ Product delivery is done manually\n\n📝 After payment, include your ID in the message: {user_id}</b>"
            )
            pay_text = "💫 Pay with Stars"

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=pay_text, url=shop_url)],
            [InlineKeyboardButton(text="⬅️ Назад" if current_language == 'ru' else "⬅️ Back",
                                  callback_data='back_button')]
        ])
        await call.message.edit_text(text, reply_markup=kb, parse_mode='HTML')
        return

    if currency_code == 'CryptoBot':
        action_product = None
        invoice_message_id = None  # обязательно заранее
        cb_product = None

        # 1. Пытаемся найти товар по amount_key
        if amount_key is not None:
            cb_product = CRYPTOBOT_PRODUCTS_AND_LINKS.get(amount_key)
        # 2. Если не нашли — пробуем по product_id
        if not cb_product and product_id:
            try:
                pid_int = int(product_id)
                cb_product = CRYPTOBOT_PRODUCTS_AND_LINKS.get(pid_int)
            except Exception:
                cb_product = None

        # 3. Определяем товар и цену
        if cb_product:
            product_name = cb_product.get('product_name', product_name or '—')
            price_rub_cb = cb_product.get('price_rub')
        else:
            price_rub_cb = price_rub

        # 4. Проверка цены
        if price_rub_cb is None:
            final_message = (
                f"<b>🛍 Товар: {product_name}\n\n"
                f"❌ Не удалось определить цену товара\n\n"
                f"📝 Обратитесь к администратору: @{ADMIN_USERNAME}</b>"
            )
            back_button = InlineKeyboardButton(
                text='⬅️ Назад' if current_language == 'ru' else '⬅️ Back',
                callback_data='back_button'
            )
            await call.message.edit_text(
                final_message,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back_button]]),
                parse_mode='HTML'
            )
            return

        try:
            # 5. Конвертация
            amount_usd = round(float(price_rub_cb) / 75, 2)
            MIN_AMOUNT = 0.001
            MAX_AMOUNT = 10_000

            # 6. Минимум
            if amount_usd < MIN_AMOUNT:
                final_message = (
                    f"<b>🛍 Товар: {product_name}\n"
                    f"💵 Сумма в рублях: {format_rub(price_rub_cb)}\n"
                    f"💲 Сумма в USD: {amount_usd:.2f}\n\n"
                    f"❌ Минимальная сумма для оплаты через CryptoBot: {MIN_AMOUNT}$</b>"
                )
                back_button = InlineKeyboardButton(
                    text='⬅️ Назад' if current_language == 'ru' else '⬅️ Back',
                    callback_data='back_button'
                )
                await call.message.edit_text(
                    final_message,
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back_button]]),
                    parse_mode='HTML'
                )
                return

            # 7. Максимум
            if amount_usd > MAX_AMOUNT:
                final_message = (
                    f"<b>🛍 Товар: {product_name}\n"
                    f"💵 Сумма в рублях: {format_rub(price_rub_cb)}\n"
                    f"💲 Сумма в USD: {amount_usd:.2f}\n\n"
                    f"❌ Максимальная сумма для оплаты через CryptoBot: {MAX_AMOUNT}$</b>"
                )
                back_button = InlineKeyboardButton(
                    text='⬅️ Назад' if current_language == 'ru' else '⬅️ Back',
                    callback_data='back_button'
                )
                await call.message.edit_text(
                    final_message,
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[back_button]]),
                    parse_mode='HTML'
                )
                return

            # 8. Создание инвойса
            invoice = await crypto.create_invoice(
                currency_type="fiat",
                fiat="USD",
                amount=amount_usd,
                description=f"Оплата: {product_name}",
                accepted_assets="USDT,TON,TRX,ETH,BTC,BNB,USDC"
            )

            # 9. Текст сообщения
            if current_language == 'ru':
                final_message = (
                    f"<b>🛍 Товар: {product_name}\n"
                    f"💸 Сумма к оплате: {amount_usd:.2f}$\n\n"
                    f"📋 ID платежа: {invoice.invoice_id}\n\n"
                    f"<blockquote>⚠️ Платёж действителен в течение 15 минут</blockquote></b>"
                )
                pay_text = f"💳 Оплатить {amount_usd:.2f}$"
            else:
                final_message = (
                    f"<b>🛍 Product: {product_name}\n"
                    f"💸 Amount to pay: {amount_usd:.2f}$\n\n"
                    f"📋 Payment ID: {invoice.invoice_id}\n\n"
                    f"<blockquote>️ Payment is valid for 15 minutes</blockquote></b>"
                )
                pay_text = f"💳 Pay {amount_usd:.2f}$"

            # 10. Кнопки
            pay_button = InlineKeyboardButton(text=pay_text, url=invoice.bot_invoice_url)
            back_button = InlineKeyboardButton(text='❌ Отменить', callback_data='cancel_payment')
            crypto_keyboard = InlineKeyboardMarkup(inline_keyboard=[[pay_button], [back_button]])

            # 11. Отправка сообщения
            sent_msg = await call.message.edit_text(
                final_message,
                reply_markup=crypto_keyboard,
                parse_mode='HTML',
                disable_web_page_preview=True
            )
            invoice_message_id = sent_msg.message_id

            cursor.execute("SELECT message_id FROM invoices WHERE invoice_id = ?", (invoice.invoice_id,))
            existing = cursor.fetchone()
            if existing:
                # Обновляем message_id для существующего инвойса
                await update_invoice_message_id(invoice.invoice_id, invoice_message_id)
            else:
                # Сохраняем новый инвойс
                await save_invoice_to_db(
                    chat_id=call.message.chat.id,
                    asset="CryptoBot",
                    amount=amount_usd,
                    invoice_id=invoice.invoice_id,
                    status="pending",
                    order_id=product_id or str(amount_key) or "",
                    service="CryptoBot",
                    is_premium=1 if is_premium else 0,
                    days=amount_key if is_premium else 0,
                    message_id=invoice_message_id
                )

            # 13. Expire функция
            async def expire_payment_message(chat_id: int, message_id: int, product_name: str, amount_usd: float,
                                             invoice_id: str, current_language: str):
                await asyncio.sleep(15 * 60)
                try:
                    await bot.edit_message_text(
                        chat_id=chat_id,
                        message_id=message_id,
                        text=(
                            f"<b>🛍 Товар: {product_name}\n"
                            f"💸 Сумма к оплате: {amount_usd:.2f}$\n\n"
                            f"📋 ID платежа: {invoice_id}\n\n"
                            f"<blockquote>❌ Срок действия платежа истёк</blockquote></b>"
                        ) if current_language == 'ru' else (
                            f"<b>🛍 Product: {product_name}\n"
                            f"💸 Amount to pay: {amount_usd:.2f}$\n\n"
                            f"📋 Payment ID: {invoice_id}\n\n"
                            f"<blockquote>❌ Payment expired</blockquote></b>"
                        ),
                        parse_mode='HTML'
                    )
                except Exception as e:
                    print(f"Ошибка при обновлении сообщения: {e}")

            asyncio.create_task(
                expire_payment_message(
                    call.message.chat.id,
                    invoice_message_id,
                    product_name,
                    amount_usd,
                    invoice.invoice_id,
                    current_language
                )
            )
        except Exception:
            logging.exception("Ошибка при создании инвойса через CryptoBot")


@dp.callback_query(lambda c: c.data == 'cancel_payment')
async def cancel_payment(callback_query: types.CallbackQuery, state: FSMContext):
    await state.clear()

    user_id = callback_query.from_user.id
    chat_id = callback_query.message.chat.id

    # получаем язык
    try:
        cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        language = result[0] if result and result[0] else 'ru'
    except:
        language = 'ru'

    # удаляем текущее сообщение
    try:
        await callback_query.message.delete()
    except:
        await callback_query.answer()

    # ✅ текст меню
    menu_texts = {
        'ru': f"<b>🏠 Главное меню\n\n🔗 TG Канал: {TG_CHANNEL}\n\n👤 Поддержка: @{ADMIN_USERNAME} ㅤㅤㅤ</b>",
        'en': f"<b>🏠 Main Menu\n\n🔗 TG Channel: {TG_CHANNEL}\n\n👤 Support: @{ADMIN_USERNAME} ㅤㅤㅤ</b>"
    }

    # ✅ клавиатура
    main_keyboard = await create_main_keyboard(language)

    # ✅ отправляем ТОЛЬКО одно сообщение
    await bot.send_message(
        chat_id,
        text=menu_texts[language],
        reply_markup=main_keyboard,
        parse_mode='HTML'
    )

def get_user_data(user_id):
    cursor.execute('SELECT balance, attempts_left, last_reset, total_deposits, max_attempts FROM users WHERE user_id=?',
                   (user_id,))
    row = cursor.fetchone()
    if row:
        balance, attempts_left, last_reset, total_deposits, max_attempts = row
        if last_reset:
            last_reset = datetime.fromisoformat(last_reset)
        return balance, attempts_left, last_reset, total_deposits, max_attempts
    else:
        # Создаем нового пользователя с начальными значениями
        now = datetime.now()
        cursor.execute(
            'INSERT INTO users (user_id, balance, attempts_left, last_reset, total_deposits, max_attempts) VALUES (?, ?, ?, ?, ?, ?)',
            (user_id, 0, 10, now.isoformat(), 0, 10)
        )
        conn.commit()
        return 0, 10, now, 0, 10


def update_user_attempts(user_id, attempts_left, max_attempts, last_reset):
    cursor.execute(
        'UPDATE users SET attempts_left=?, max_attempts=?, last_reset=? WHERE user_id=?',
        (attempts_left, max_attempts, last_reset.isoformat(), user_id)
    )
    conn.commit()


def update_user_balance(user_id, amount):
    xp = amount // 15
    cursor.execute('UPDATE users SET balance=balance+?, xp = xp + ? WHERE user_id=?', (amount, xp, user_id))
    conn.commit()


# --- Функция для сброса попыток, если прошло 24 часа ---

async def reset_attempts_if_needed(user_id):
    balance, attempts_left, last_reset, total_deposits, max_attempts = get_user_data(user_id)
    now = datetime.now()

    # Если last_reset не задан, устанавливаем текущую дату и максимальные попытки
    if last_reset is None:
        last_reset = now
        max_attempts = 10 + (total_deposits // 25)
        attempts_left = max_attempts
        update_user_attempts(user_id, attempts_left, max_attempts, now)
        return

    # Проверяем, прошло ли 24 часа
    if now - last_reset >= timedelta(hours=24):
        # Пересчитываем max_attempts исходя из total_deposits
        new_max_attempts = 10 + (total_deposits // 25)
        max_attempts = max(max_attempts or 10, new_max_attempts)

        # Обновляем попытки и дату сброса
        attempts_left = max_attempts
        update_user_attempts(user_id, attempts_left, max_attempts, now)


# --- Генерация клавиатуры ---

def generate_keyboard():
    total_buttons = 25
    num_bottles = random.randint(2, 5)  # 2-5 бутылок
    bottle_positions = random.sample(range(total_buttons), num_bottles)
    buttons = []

    for i in range(total_buttons):
        if i in bottle_positions:
            text = '🍼'
        else:
            text = 'ㅤ'  # Пустая кнопка
        buttons.append(
            InlineKeyboardButton(
                text=text,
                callback_data=f'button_{i}'
            )
        )

    # Формируем кнопки 5x5
    keyboard = []
    for row in range(5):
        keyboard.append(buttons[row * 5: (row + 1) * 5])

    # Добавляем кнопку "Назад"
    back_button = InlineKeyboardButton(text='⬅️ Назад', callback_data='back_bonuses')
    keyboard.append([back_button])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# --- Обработчик кнопки "Назад" ---

@dp.callback_query(lambda call: call.data == 'back_bonuses')
async def handle_bonuses(call: CallbackQuery):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()[0]
    message_text = {
        'ru': "<b>Доступные бонусы:</b>",
        'en': "<b>Available bonuses:</b>"
    }
    await call.bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=message_text[current_language],
        reply_markup=await create_bonuses_keyboard(current_language),
        parse_mode='HTML'
    )


@dp.callback_query(lambda c: c.data == 'bonus_farm')
async def handle_farm_button(call: CallbackQuery):
    user_id = call.from_user.id

    await reset_attempts_if_needed(user_id)

    # Получаем данные пользователя (подгоните порядок под вашу реализацию)
    balance, attempts_left, last_reset, total_deposits, max_attempts = get_user_data(user_id)

    # Используем строго эти строки для чтения языка из БД
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()

    # Получаем количество приглашённых
    cursor.execute("SELECT invited_count FROM users WHERE user_id = ?", (user_id,))
    invited_row = cursor.fetchone()
    invited_count = invited_row[0] if invited_row else 0

    # Определяем язык ('en' если в БД 'en', иначе 'ru')
    lang = current_language

    # Проверка: Доступ разрешён если total_deposits >= 250 OR invited_count >= 30
    # Блокируем только когда оба условия НЕ выполняются
    if total_deposits < 250 and invited_count < 30:
        if lang == 'en':
            await call.answer(
                "❌ To access the farm, your deposit must be at least 250₽ or invited count must be at least 30",
                show_alert=True
            )
        else:
            await call.answer(
                "❌ Для доступа к ферме сумма пополнений должна быть не менее 250₽ или количество рефераллов не менее 30",
                show_alert=True
            )
        return

    # Генерируем клавиатуру — важно ВЫЗВАТЬ функцию, а не передать её
    if callable(generate_keyboard):
        if asyncio.iscoroutinefunction(generate_keyboard):
            keyboard = await generate_keyboard(lang=lang)
        else:
            keyboard = generate_keyboard()
    else:
        # на случай, если функция переопределена — создаём пустую клавиатуру, чтобы не упасть
        keyboard = InlineKeyboardMarkup()

    # Текст сообщения в зависимости от языка
    if lang == 'en':
        text = (
            "<b>🌾 Farm\n\n"
            "<blockquote>"
            "Tap the 🍼 to collect rewards to your balance!\n"
            f"You have {attempts_left} of {max_attempts} attempts"
            "</blockquote></b>"
        )
    else:
        text = (
            "<b>🌾 Ферма\n\n"
            "<blockquote>"
            "Нажимайте на 🍼, чтобы получить их на баланс!\n"
            f"У вас {attempts_left} из {max_attempts} попыток"
            "</blockquote></b>"
        )

    await call.message.edit_text(
        text=text,
        reply_markup=keyboard,
        parse_mode='HTML'
    )


@dp.callback_query(lambda c: c.data and c.data.startswith('button_'))
async def handle_button(callback: CallbackQuery):
    user_id = callback.from_user.id
    await reset_attempts_if_needed(user_id)
    balance, attempts_left, last_reset, total_deposits, max_attempts = get_user_data(user_id)

    # Получаем язык (ВАШИ строки)
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    current_language = cursor.fetchone()
    lang = 'en' if current_language and current_language[0] == 'en' else 'ru'

    if attempts_left <= 0:
        if lang == 'en':
            await callback.answer("You have no attempts left for today. Try again in 24 hours.", show_alert=True)
        else:
            await callback.answer("У вас закончились попытки за сегодня. Попробуйте через 24 часа.", show_alert=True)
        return

    data = callback.data
    message = callback.message

    # Получаем текущую клавиатуру
    keyboard = message.reply_markup.inline_keyboard

    found = False
    # Обработка нажатия
    for row_idx, row in enumerate(keyboard):
        for col_idx, button in enumerate(row):
            if button.callback_data == data:
                found = True
                if button.text == '🍼':
                    # Проверка баланса
                    if balance >= 175:
                        # Уведомление о лимите
                        if lang == 'en':
                            await callback.answer("❌ Your balance must be below 175", show_alert=True)
                        else:
                            await callback.answer("❌ ваш баланс должен быть ниже 175", show_alert=True)
                        # Не начисляем и не уменьшаем попытки
                        return
                    else:
                        # Пользователь нашёл бутылку
                        reward = random.randint(1, 3)
                        update_user_balance(user_id, reward)

                        # Обновляем кнопку
                        keyboard[row_idx][col_idx] = InlineKeyboardButton(text='ㅤ', callback_data='used')

                        # Уменьшаем попытки
                        attempts_left -= 1

                        # Обновляем в базе
                        update_user_attempts(user_id, attempts_left, max_attempts, last_reset)

                        # Обновляем сообщение
                        current_balance = get_user_data(user_id)[0]
                        if lang == 'en':
                            text = (
                                f"<b>🌾 Farm</b>\n\n"
                                f"<b><blockquote>💰 Balance: {current_balance} 🍼\n"
                                f"⏳ Attempts: {attempts_left}/{max_attempts}\n\n"
                                f"💸 Earned: +{reward} 🍼</blockquote></b>"
                            )
                        else:
                            text = (
                                f"<b>🌾 Ферма</b>\n\n"
                                f"<b><blockquote>💰 Баланс: {current_balance} 🍼\n"
                                f"⏳ Попытки: {attempts_left}/{max_attempts}\n\n"
                                f"💸 Заработано: + {reward} 🍼</blockquote></b>"
                            )

                        await callback.message.edit_text(
                            text,
                            parse_mode='HTML',
                            reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
                        )
                else:
                    if lang == 'en':
                        await callback.answer("This button is already used or empty.", show_alert=True)
                    else:
                        await callback.answer("Эта кнопка уже использована или пуста.", show_alert=True)
                break
        if found:
            break

    # Проверка, остались ли ещё бутылки
    remaining_bottles = sum(button.text == '🍼' for row in keyboard for button in row)
    if remaining_bottles == 0:
        # Все бутылки найдены, создаем новую клавиатуру (передаём lang, если generate_keyboard поддерживает)
        try:
            new_keyboard = generate_keyboard(lang=lang)
        except TypeError:
            new_keyboard = generate_keyboard()
        await callback.message.edit_reply_markup(reply_markup=new_keyboard)


@dp.callback_query(lambda call: call.data == 'deposit')
async def handle_deposit_main_menu(call: CallbackQuery):
    user_id = call.from_user.id
    await reset_button_states(user_id)
    cursor.execute("SELECT balance, language FROM users WHERE user_id = ?", (user_id,))
    balance, current_language = cursor.fetchone()
    texts = {
        'ru': {
            'text': f"<b>🍼 Пополнить\n\n💸 Баланс: {balance} 🍼</b>",
            'back_button': "⬅️ Назад"
        },
        'en': {
            'text': f"<b>🍼 Deposit\n\n💸 Balance: {balance} 🍼</b>",
            'back_button': "⬅️ Back"
        }
    }
    amounts = list(PRICE_MAPPING.keys())
    first_row = [InlineKeyboardButton(text=f"{amt} 🍼", callback_data=f"deposit_{amt}") for amt in amounts[:3]]
    second_row = [InlineKeyboardButton(text=f"{amt} 🍼", callback_data=f"deposit_{amt}") for amt in amounts[3:]]
    third_row = [InlineKeyboardButton(text=texts[current_language]['back_button'], callback_data="back3_button")]
    deposit_keyboard = InlineKeyboardMarkup(inline_keyboard=[first_row, second_row, third_row])
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                text=texts[current_language]['text'], reply_markup=deposit_keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data.startswith('deposit_'))
async def handle_deposit_buttons(call: CallbackQuery):
    amount_str = call.data.replace('deposit_', '')
    try:
        amount = int(amount_str)
    except ValueError:
        return await call.answer("Ошибка! Некорректная сумма.", show_alert=True)
    cursor.execute("SELECT balance, language FROM users WHERE user_id = ?", (call.from_user.id,))
    balance, current_language = cursor.fetchone()
    texts = {
        'ru': {
            'text_initial': f"<b>🍼 Пополнить\n\n💸 Баланс: {balance} 🍼 (+ {amount} 🍼)\n\n💰 Цена: {PRICE_MAPPING.get(amount)}₽</b>",
            'text_after': f"<b>🍼 Пополнить\n\n💸 Баланс: {balance} 🍼</b>",
            'back_button': "⬅️ Назад",
            'buy': "🔥 Приобрести"
        },
        'en': {
            'text_initial': f"<b>🍼 Deposit\n\n💸 Balance: {balance} 🍼 (+ {amount} 🍼)\n\n💰 Price: ${PRICE_MAPPING.get(amount) / 75:.2f}</b>",
            'text_after': f"<b>🍼 Deposit\n\n💸 Balance: {balance} 🍼</b>",
            'back_button': "⬅️ Back",
            'buy': "🔥 Purchase"
        }
    }
    button_states = await get_button_states(call.from_user.id)
    selected_button_state = f'deposit_{amount}'
    button_states[selected_button_state] = not button_states.get(selected_button_state, False)
    any_deposit_selected = any(value for key, value in button_states.items() if key.startswith('deposit_') and value)
    button_states['purc_active'] = any_deposit_selected
    for btn in ['deposit_100', 'deposit_250', 'deposit_500', 'deposit_1000', 'deposit_2500', 'deposit_5000']:
        if btn != selected_button_state:
            button_states[btn] = False
    await save_button_states(call.from_user.id, button_states)
    message_text = texts[current_language]['text_initial'] if button_states[selected_button_state] else \
        texts[current_language]['text_after']
    back_button = InlineKeyboardButton(text=texts[current_language]['back_button'], callback_data="back3_button")
    amounts = list(PRICE_MAPPING.keys())
    first_row = [
        InlineKeyboardButton(text=(f'✅ {amt} 🍼' if button_states.get(f'deposit_{amt}') else f'{amt} 🍼'),
                             callback_data=f"deposit_{amt}"
                             ) for amt in amounts[:3]
    ]
    second_row = [
        InlineKeyboardButton(text=(f'✅ {amt} 🍼' if button_states.get(f'deposit_{amt}') else f'{amt} 🍼'),
                             callback_data=f"deposit_{amt}"
                             ) for amt in amounts[3:]
    ]
    third_row = [back_button]
    deposit_keyboard = InlineKeyboardMarkup(inline_keyboard=[first_row, second_row, third_row])
    if button_states['purc_active']:
        purc = InlineKeyboardButton(text=texts[current_language]['buy'], callback_data="purc")
        deposit_keyboard.inline_keyboard.insert(0, [purc])
    await bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=message_text,
                                reply_markup=deposit_keyboard, parse_mode='HTML')


@dp.callback_query(lambda call: call.data == 'premium')
async def handle_premium_button(call: types.CallbackQuery):
    user_id = call.from_user.id
    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if row is None or len(row) != 1:
        await call.answer("Пользователь не найден", show_alert=True)
        return
    language = row[0]

    # Локализированные тексты
    texts = {
        'ru': {
            'heading': "⚜️ Премиум подписка",
            'content': "<b>+ Безлимитный доступ к контенту\n(0 🍼 за просмотр фото и видео)</b>\n\n<code>+ Постоянный доступ к галерее</code>\n\n<code>+ Возможность скачивания, сохранения и отправки контента</code>",
            'premium7': "7 дней",
            'premium30': "30 дней",
            'premium90': "90 дней",
            'buy': "🔥 Приобрести",
            'back': "⬅️ Назад"
        },
        'en': {
            'heading': "⚜️ Premium Subscription",
            'content': "<b>+ Unlimited access to content\n(0 🍼 per photo and video view)</b>\n\n<code>+ Permanent access to the gallery</code>\n\n<code>+ Ability to download, save and forward content</code>",
            'premium7': "7 days",
            'premium30': "30 days",
            'premium90': "90 days",
            'buy': "🔥 Purchase",
            'back': "⬅️ Back"
        }
    }

    # Получаем состояние кнопок пользователя
    button_states = await get_button_states(user_id)

    # Находим активную подписку
    active_period = next((p for p in ('7', '30', '90') if button_states.get(p)), None)

    # Заголовок и содержание зависят от языка
    heading = texts[language]['heading']
    content = texts[language]['content']

    # Генерируем кнопки
    buttons = []
    for p in ['7', '30', '90']:
        label = texts[language][f'premium{p}']
        btn_text = f'✅ {label}' if button_states.get(p) else label
        buttons.append(InlineKeyboardButton(text=btn_text, callback_data=f'premium_{p}'))

    # Собираем кнопки группами по 3
    inline_buttons = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]

    # Если подписка активна, добавляем кнопку покупки
    if active_period:
        purc = InlineKeyboardButton(text=texts[language]['buy'], callback_data='purc')
        inline_buttons.insert(0, [purc])

    # Кнопка "Назад"
    back_button = InlineKeyboardButton(text=texts[language]['back'], callback_data='back3_button')
    inline_buttons.append([back_button])

    # Создание клавиатуры
    keyboard = InlineKeyboardMarkup(inline_keyboard=inline_buttons)

    # Дополнительно формируем информацию о стоимости подписки
    additional_text = ""
    if active_period:
        price_info = premium_subscriptions.get(active_period)
        if price_info:
            price = price_info['price']
            price_in_dollars = round(float(price) / 75, 2)
            additional_text = f"\n\n<b>💰 Price: ${price_in_dollars:.2f}</b>" if language == 'en' else f"\n\n<b>💰 Цена: {price}₽</b>"

    # Редактируем сообщение
    await call.message.edit_text(
        text=f"<b>{heading}</b>\n\n{content}{additional_text}",
        reply_markup=keyboard,
        parse_mode='HTML',
        disable_web_page_preview=True
    )


@dp.callback_query(lambda call: call.data.startswith('premium_'))
async def handle_premium_selection(call: types.CallbackQuery):
    user_id = call.from_user.id
    period = call.data.replace('premium_', '')  # Получаем срок подписки: '7', '30' или '90'

    # Изменяем статус активности подписок
    button_states = await get_button_states(user_id)
    for p in ['7', '30', '90']:
        button_states[p] = (p == period)  # Устанавливаем активное состояние для выбранной подписки

    # Сохраняем обновленные состояния кнопок
    await save_button_states(user_id, button_states)

    # Повторно показываем меню с обновлениями
    await handle_premium_button(call)

from decimal import Decimal, ROUND_FLOOR

def get_db_connection():
    return sqlite3.connect(DB_PATH)

async def update_invoice_message_id(invoice_id: str, new_message_id: int):
    """Обновляет message_id для существующего инвойса"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE invoices SET message_id = ? WHERE invoice_id = ?",
            (new_message_id, invoice_id)
        )
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Ошибка обновления message_id: {e}")
        return False


import asyncio
from decimal import Decimal

async def check_invoices():
    while True:
        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute("""
                SELECT chat_id, invoice_id, amount, is_premium, days, order_id, message_id
                FROM invoices
                WHERE status = 'pending' AND service = 'CryptoBot'
            """)

            pending_invoices = cursor.fetchall() or []
            conn.close()

            if not pending_invoices:
                await asyncio.sleep(CHECK_INTERVAL)
                continue

            invoice_ids = [row[1] for row in pending_invoices]

            # ===== Crypto API =====
            try:
                invoices_list = await crypto.get_invoices(invoice_ids=invoice_ids)
            except Exception as e:
                print(f"Ошибка CryptoPay API: {e}")
                await asyncio.sleep(3)
                continue

            if not invoices_list:
                await asyncio.sleep(3)
                continue

            invoices_map = {
                str(inv.invoice_id): inv for inv in invoices_list
            }

            # ===== обработка =====
            for chat_id, invoice_id, amount, is_premium, days, order_id, message_id in pending_invoices:
                try:
                    invoice = invoices_map.get(str(invoice_id))
                    if not invoice:
                        continue

                    status = invoice.status
                    product_name = "—"

                    # =========================
                    # PAID
                    # =========================
                    if status == "paid":

                        conn = get_db_connection()
                        cursor = conn.cursor()

                        cursor.execute("""
                            UPDATE invoices 
                            SET status = ? 
                            WHERE invoice_id = ? AND status = 'pending'
                        """, (status, invoice_id))

                        if cursor.rowcount == 0:
                            conn.close()
                            continue

                        conn.commit()
                        conn.close()

                        # ===== product_name =====
                        if order_id:
                            try:
                                conn = get_db_connection()
                                cursor = conn.cursor()

                                cursor.execute("""
                                    SELECT product_name 
                                    FROM action 
                                    WHERE id = ?
                                """, (order_id,))

                                row = cursor.fetchone()
                                conn.close()

                                if row:
                                    product_name = row[0] or "—"

                            except Exception as e:
                                print(f"Ошибка product_name: {e}")

                        # ===== сообщение =====
                        success_text = (
                            f"<b>🛍 Товар: {product_name}\n"
                            f"💸 Сумма к оплате: {amount}$\n\n"
                            f"📋 ID платежа: {invoice_id}\n\n"
                            f"<blockquote>✅ Счёт успешно оплачен!</blockquote></b>"
                        )

                        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                            InlineKeyboardButton(
                                text="🏠 Главное меню",
                                callback_data="back_button"
                            )
                        ]])

                        try:
                            await bot.edit_message_text(
                                chat_id=chat_id,
                                message_id=message_id,
                                text=success_text,
                                reply_markup=keyboard,
                                parse_mode="HTML"
                            )
                        except Exception:
                            await bot.send_message(
                                chat_id=chat_id,
                                text=success_text,
                                reply_markup=keyboard,
                                parse_mode="HTML"
                            )

                        # ===== награда =====
                        try:
                            if is_premium:
                                await add_premium_days(chat_id, days)
                                continue

                            conn = get_db_connection()
                            cursor = conn.cursor()

                            cursor.execute("""
                                SELECT reward_type, reward_value 
                                FROM action 
                                WHERE id = ?
                            """, (order_id,))

                            action_data = cursor.fetchone()
                            conn.close()

                            if not action_data:
                                continue

                            reward_type, reward_value = action_data

                            # BALANCE
                            if reward_type == "balance":
                                try:
                                    amount_balance = int(reward_value)
                                except:
                                    amount_balance = 0

                                update_user_balance(chat_id, amount_balance)

                                balances = await get_user_balance(chat_id)
                                current_balance = Decimal(str(balances.get("balance", 0)))

                                await bot.send_message(
                                    chat_id,
                                    f"<b>✅ Успешное пополнение!\n\n"
                                    f"На ваш баланс начислено {amount_balance} 🍼\n"
                                    f"💸 Баланс: {current_balance}</b>",
                                    parse_mode="HTML",
                                    reply_markup=back_keyboard()
                                )

                            # PREMIUM
                            elif reward_type == "premium":
                                try:
                                    premium_days = int(reward_value)
                                except:
                                    premium_days = 0

                                await add_premium_days(chat_id, premium_days)

                            # TEXT
                            elif reward_type == "text":
                                await bot.send_message(
                                    chat_id,
                                    f"<b>🎁 Ваш товар:\n\n{reward_value}</b>",
                                    parse_mode="HTML",
                                    reply_markup=back_keyboard()
                                )

                            # EXP
                            else:
                                try:
                                    amount_exp = int(reward_value)
                                except:
                                    amount_exp = 0

                                conn = get_db_connection()
                                cursor = conn.cursor()

                                cursor.execute("""
                                    UPDATE users 
                                    SET xp = xp + ? 
                                    WHERE user_id = ?
                                """, (amount_exp, chat_id))

                                conn.commit()
                                conn.close()

                                await bot.send_message(
                                    chat_id,
                                    f"<b>✅ Успешное пополнение!\n\n"
                                    f"🏵 Вы получили {amount_exp} EXP</b>",
                                    parse_mode="HTML",
                                    reply_markup=back_keyboard()
                                )

                        except Exception as e:
                            print(f"Ошибка награды: {e}")

                    # =========================
                    # EXPIRED
                    # =========================
                    elif status == "expired":
                        try:
                            expired_text = (
                                f"<b>🛍 Товар: {product_name}\n"
                                f"💸 Сумма к оплате: {amount}$\n\n"
                                f"📋 ID платежа: {invoice_id}\n\n"
                                f"<blockquote>❌ Срок действия платежа истёк</blockquote></b>"
                            )

                            await bot.edit_message_text(
                                chat_id=chat_id,
                                message_id=message_id,
                                text=expired_text,
                                parse_mode="HTML"
                            )
                        except Exception:
                            pass

                except Exception as e:
                    print(f"Ошибка инвойса {invoice_id}: {e}")

        except Exception as e:
            print(f"Ошибка check_invoices: {e}")

        await asyncio.sleep(CHECK_INTERVAL)


async def add_xp_to_user(user_id: int, amount: int = None):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT xp FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

        if row is None:
            raise ValueError(f"Пользователь {user_id} не найден")

        current_xp = row[0]

        # если amount не передан → добиваем до 5000
        if amount is None:
            target_xp = 5000
            add_xp = max(target_xp - current_xp, 0)
        else:
            add_xp = amount

        await db.execute(
            "UPDATE users SET xp = xp + ? WHERE user_id = ?",
            (add_xp, user_id)
        )
        await db.commit()

    # обновляем уровень
    await sync_user_level(user_id)
    return add_xp


@dp.message(F.text.startswith("/exp"))
async def exp_cmd(message: types.Message):
    parts = message.text.split()

    try:
        if len(parts) == 2:
            # /exp user_id
            user_id = int(parts[1])
            added = await add_xp_to_user(user_id)

            await message.answer(
                f"✅ Пользователь {user_id} добит до 5000 XP (+{added})"
            )

        elif len(parts) == 3:
            # /exp user_id amount
            user_id = int(parts[1])
            amount = int(parts[2])

            added = await add_xp_to_user(user_id, amount)

            await message.answer(
                f"✅ Пользователю {user_id} добавлено {added} XP"
            )

        else:
            await message.answer("Формат:\n/exp user_id\n/exp user_id amount")

    except Exception as e:
        await message.answer(f"Ошибка: {e}")

async def main():
    await set_commands()
    await init_invoices_table()

    init_gallery_status(cursor)

    asyncio.create_task(check_invoices())
    await dp.start_polling(bot)

async def bootstrap():
    bot_task = asyncio.create_task(main())
    # ежедневный начислитель: каждый день в 21:00 Europe/Moscow (как в вашем примере)
    daily_task = asyncio.create_task(schedule_daily_at(21, 0, 'Europe/Moscow', mode='daily', period_type='yesterday'))
    # ежемесячный начислитель: 1-го числа в 00:05 Europe/Moscow, начисляет за предыдущий календарный месяц
    monthly_task = asyncio.create_task(
        schedule_monthly_on(day=1, hour=0, minute=5, tz_str='Europe/Moscow', period_type='calendar_month'))
    try:
        await asyncio.gather(bot_task, daily_task, monthly_task)
    except asyncio.CancelledError:
        pass
    finally:
        for t in (bot_task, daily_task, monthly_task):
            if not t.done():
                t.cancel()
        await asyncio.gather(bot_task, daily_task, monthly_task, return_exceptions=True)

from datetime import datetime, timedelta
import logging  # <- импортируем logging

logging.basicConfig(level=logging.INFO)

from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR
import asyncio
import aiosqlite

async def add_premium_days(user_id: int, days: int):
    try:
        now = datetime.now()

        # получаем текущий премиум и язык
        cursor.execute(
            "SELECT premium_days, language FROM users WHERE user_id = ?",
            (user_id,)
        )
        result = cursor.fetchone()

        if not result:
            return False

        premium_end_str, language = result

        # парсим дату
        premium_end = datetime.fromisoformat(premium_end_str) if premium_end_str else None

        # считаем новую дату
        if premium_end and now < premium_end:
            new_premium_end = premium_end + timedelta(days=days)
        else:
            new_premium_end = now + timedelta(days=days)

        new_premium_end_str = new_premium_end.strftime('%Y-%m-%d %H:%M:%S')

        # цена (если есть)
        price = 0
        try:
            price = int(premium_subscriptions[str(days)]['price'])
        except:
            pass

        # обновляем БД
        cursor.execute(
            """
            UPDATE users 
            SET premium_days = ?, 
                total_deposits = total_deposits + ?
            WHERE user_id = ?
            """,
            (new_premium_end_str, price, user_id)
        )
        conn.commit()
        await sync_user_level(user_id)
        await sync_user_xp(user_id)

        # отправляем сообщение
        texts = {
            'ru': f"<b>🌟 Премиум активирован!\n\n⚜️ Вы получили {days} дней премиума</b>",
            'en': f"<b>🌟 Premium activated!\n\n⚜️ You received {days} days of premium</b>"
        }

        await bot.send_message(
            user_id,
            texts.get(language, texts['ru']),
            parse_mode='HTML'
        )

        return True

    except Exception as e:
        print(f"Ошибка в add_premium_days: {e}")
        return False

@dp.message(F.text == "/reset_xp")
async def reset_xp(message: types.Message):
    user_id = message.from_user.id

    if message.from_user.id != ADMIN_ID:
        await message.answer("❌ Нет доступа")
        return

    async with aiosqlite.connect(DB_PATH) as db:
        # Сброс XP, уровня и депозитов
        await db.execute(
            "UPDATE users SET xp = 0, level = 0, total_deposits = 0 WHERE user_id = ?",
            (user_id,)
        )

        # Удаление полученных наград
        await db.execute(
            "DELETE FROM claimed_rewards WHERE user_id = ?",
            (user_id,)
        )

        await db.commit()

    await message.answer("♻️ Прогресс полностью сброшен!")

if __name__ == "__main__":
    try:
        asyncio.run(bootstrap())
    except KeyboardInterrupt:
        print("Приложение остановлено.")

