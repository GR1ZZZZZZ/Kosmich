
import asyncio
import aiosqlite
import random
import string
import logging
import json
import time
import traceback
import aiohttp
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from textwrap import dedent
from html import escape
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters.command import Command
from aiogram.types import (Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, BotCommand, ContentType,
                           LabeledPrice, CopyTextButton)
from aiogram.utils.keyboard import InlineKeyboardBuilder, InlineKeyboardMarkup
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiocryptopay import AioCryptoPay, Networks

# ===== FSM Состояния =====
class WithdrawState(StatesGroup):
    choosing_method = State()
    entering_amount_stars = State()
    entering_amount_sbp = State()
    entering_bank_card = State()
    entering_amount_crypto = State()
    entering_wallet_address = State()
    waiting_for_check = State()


class DepositState(StatesGroup):
    choosing_method = State()
    entering_amount = State()
    entering_crypto_check = State()
    waiting_for_stars_payment = State()


# --- Настройки ---
import os
PROXY_URL = os.getenv("PROXY_URL", "")

if PROXY_URL:
    session = AiohttpSession(proxy=PROXY_URL)
else:
    session = AiohttpSession()

TELEGRAM_BOT_TOKEN = '8911363727:AAG3ShgBoa8-v6jUl3gSNeYzypGvEmURGuA'
ADMIN_ID = 8564635772
ADMIN_USERNAME = "@HETHETHETHETHETHETHETHETHET"
BOT_USERNAME = "COMET_VPN_ROBOT"

# CryptoPay
CRYPTO_TOKEN = "628590:AAkUKNjs0xAhZHezn6NSfBluVO8ptHf7PI3"
crypto = AioCryptoPay(token=CRYPTO_TOKEN, network=Networks.MAIN_NET)

# Замени на свой file_id для баннера
BANNER_PHOTO = "AgACAgIAAxkBAAMpaoRwybvYN1akUgABOAvQc4TruNseAAKPGGsb4HooSHoU_g47d893AQADAgADeQADPQQ"

bot = Bot(token=TELEGRAM_BOT_TOKEN, session=session)
dp = Dispatcher()
DB_PATH = 'data/vpn_users.db'

# Премиум эмодзи для текста сообщений
EMOJI = {

    "one": '<tg-emoji emoji-id="6035119514117479385">✅</tg-emoji>',
    "two": '<tg-emoji emoji-id="6035052967894195175">✅</tg-emoji>',
    "three": '<tg-emoji emoji-id="6035054406708239038">✅</tg-emoji>',
    "napravo": '<tg-emoji emoji-id="5443160329376778407">✅</tg-emoji>',

    "ios": '<tg-emoji emoji-id="5334955749409834455">✅</tg-emoji>',
    "windows": '<tg-emoji emoji-id="5370857634440170316">✅</tg-emoji>',
    "linux": '<tg-emoji emoji-id="5328064671951896068">✅</tg-emoji>',
    "androeed": '<tg-emoji emoji-id="6048857619848761040">✅</tg-emoji>',
    "world": '<tg-emoji emoji-id="6035115824740572889">✅</tg-emoji>',
    "buy": '<tg-emoji emoji-id="6033072176221920706">✅</tg-emoji>',
    "status": '<tg-emoji emoji-id="6034989698730958354">✅</tg-emoji>',
    "id": '<tg-emoji emoji-id="6035070237957693426">✅</tg-emoji>',
    "hi": '<tg-emoji emoji-id="6034834079180921076">✅</tg-emoji>',
    "podarok2": '<tg-emoji emoji-id="5884147165940421826">👤</tg-emoji>',
    "vpn": '<tg-emoji emoji-id="5364035134725043602">✅</tg-emoji>',
    "profile": '<tg-emoji emoji-id="6035117267849583293">👤</tg-emoji>',
    "free": '<tg-emoji emoji-id="5204136981218495781">🎁</tg-emoji>',
    "ref": '<tg-emoji emoji-id="6035114789653453493">🎯</tg-emoji>',
    "ref2": '<tg-emoji emoji-id="6035141727688333789">🎯</tg-emoji>',
    "check": '<tg-emoji emoji-id="5364035134725043602">✅</tg-emoji>',
    "star": '<tg-emoji emoji-id="5244512332385639127">⭐</tg-emoji>',
    "premium": '<tg-emoji emoji-id="5325872507759124625">💎</tg-emoji>',
    "lock": '<tg-emoji emoji-id="5210952531676504517">🔒</tg-emoji>',
    "unlock": '<tg-emoji emoji-id="5260726538302660868">🔓</tg-emoji>',
    "time": '<tg-emoji emoji-id="6035025342664547517">⏰</tg-emoji>',
    "help": '<tg-emoji emoji-id="5409181322679706928">❓</tg-emoji>',
    "error": '<tg-emoji emoji-id="5258236805890710909">❌</tg-emoji>',
    "back": '<tg-emoji emoji-id="4940774504365298763">◀️</tg-emoji>',
    "menu": '<tg-emoji emoji-id="5244730426529963872">🏠</tg-emoji>',
    "plus": '<tg-emoji emoji-id="5258362837411045098">➕</tg-emoji>',
    "user": '<tg-emoji emoji-id="5258011929993026890">👤</tg-emoji>',
    "eye": '<tg-emoji emoji-id="5253959125838090076">👁</tg-emoji>',
    "podarok1": '<tg-emoji emoji-id="5204136981218495781">🎁</tg-emoji>',
    "podarok": '<tg-emoji emoji-id="5280615440928758599">🎁</tg-emoji>',
    "money": '<tg-emoji emoji-id="5197423762651226991">💰</tg-emoji>',
    "money1": '<tg-emoji emoji-id="5197423762651226991">💰</tg-emoji>',
    "money2": '<tg-emoji emoji-id="5395765764697369708">💵</tg-emoji>',
    "money3": '<tg-emoji emoji-id="5280922999241859582">💲</tg-emoji>',
    "money4": '<tg-emoji emoji-id="5280858699286471614">💳</tg-emoji>',
    "kubok": '<tg-emoji emoji-id="5244590801438138696">🏆</tg-emoji>',
    "trophy": '<tg-emoji emoji-id="5280769763398671636">🏆</tg-emoji>',
    "link": '<tg-emoji emoji-id="6035072312426898043">🔗</tg-emoji>',
    "net": '<tg-emoji emoji-id="5841692565270697088">🌐</tg-emoji>',
    "info": '<tg-emoji emoji-id="5258503720928288433">ℹ️</tg-emoji>',
    "deposit": '<tg-emoji emoji-id="5258336354642697821">💳</tg-emoji>',
    "withdraw": '<tg-emoji emoji-id="5258043150110301407">💸</tg-emoji>',
    "earn": '<tg-emoji emoji-id="5427107837568360763">💵</tg-emoji>',
    "balance": '<tg-emoji emoji-id="6035038605523557589">💰</tg-emoji>',
    "coin": '<tg-emoji emoji-id="5244512332385639127">🪙</tg-emoji>',
    "important": '<tg-emoji emoji-id="6032887488333224667">❗</tg-emoji>',
    "stats": '<tg-emoji emoji-id="6035375575772701102">📊</tg-emoji>',
    "success": '<tg-emoji emoji-id="6035119514117479385">✅</tg-emoji>',

}

# ID премиум эмодзи для кнопок
EMOJI_IDS = {
    "vpn": "6034834079180921076",  # ✅
    "profile": "6035117267849583293",  # 👤
    "free": "5884147165940421826",  # 🎁 (podarok1)
    "ref": "5884147165940421826",  # 🎯
    "check": "5364035134725043602",  # ✅
    "premium": "5325872507759124625",  # 💎
    "lock": "5210952531676504517",  # 🔒
    "unlock": "5260726538302660868",  # 🔓
    "help": "5409181322679706928",  # ❓
    "back": "4940774504365298763",  # ◀️
    "menu": "5244730426529963872",  # 🏠
    "star": "5244512332385639127",  # ⭐
    "money": "5197423762651226991",  # 💰
    "link": "5260730055880876557",  # 🔗
    "net": "5841692565270697088",  # 🌐
}

# Тарифы VPN (в рублях)
VPN_PLANS = {
    "1month": {"name": "1 месяц", "price": 169.00, "duration_days": 30},
    "3months": {"name": "3 месяца", "price": 449.00, "duration_days": 90},
    "6months": {"name": "6 месяцев", "price": 769.00, "duration_days": 180},
    "12months": {"name": "12 месяцев", "price": 1199.00, "duration_days": 365},
}

# Коэффициенты для устройств (множители к цене подписки)
DEVICE_MULTIPLIERS = {
    2: 1.0,  # 2 устройства включены в базовый тариф
    3: 1.5,  # 3 устройства
    5: 2.5,  # 5 устройств
    10: 4.0  # 10 устройств
}


async def _edit_menu(user_id: int, chat_id: int, text: str, reply_markup=None):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT menu_message_id FROM users WHERE user_id = ?", (user_id,)) as cur:
            result = await cur.fetchone()
            mid = result[0] if result and result[0] else 0
    if mid:
        try:
            await bot.edit_message_caption(chat_id=chat_id, message_id=mid, caption=text, parse_mode="HTML", reply_markup=reply_markup)
            return True
        except Exception:
            pass
    return False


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

    admin_text = (
        f"{EMOJI['plus']} <b>Получен новый файл</b>\n\n"
        f"{EMOJI['user']} Пользователь: {message.from_user.mention_html()}\n"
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


# ===== Инициализация БД =====
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                balance REAL DEFAULT 0.0,
                vpn_until INTEGER DEFAULT 0,
                referrer_id INTEGER,
                referral_count INTEGER DEFAULT 0,
                referral_earnings REAL DEFAULT 0.0,
                free_days_used INTEGER DEFAULT 0,
                is_subscribed_sponsors INTEGER DEFAULT 0,
                created_at INTEGER DEFAULT (strftime('%s', 'now')),
                last_check INTEGER DEFAULT 0,
                menu_message_id INTEGER DEFAULT 0,
                ref_invited INTEGER DEFAULT 0,
                ref_registered INTEGER DEFAULT 0,
                ref_activated INTEGER DEFAULT 0,
                ref_payments INTEGER DEFAULT 0,
                ref_total_amount REAL DEFAULT 0.0,
                ref_withdrawn REAL DEFAULT 0.0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                plan_key TEXT,
                price REAL,
                duration_days INTEGER,
                started_at INTEGER,
                ends_at INTEGER,
                payment_status TEXT DEFAULT 'pending'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS promo_codes (
                code TEXT PRIMARY KEY,
                bonus_days INTEGER,
                max_uses INTEGER,
                uses_count INTEGER DEFAULT 0,
                created_by INTEGER
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS used_promo_codes (
                user_id INTEGER,
                code TEXT,
                used_at INTEGER DEFAULT (strftime('%s', 'now')),
                PRIMARY KEY (user_id, code)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS vpn_invoices (
                user_id INTEGER,
                period_key TEXT,
                device_count INTEGER,
                total_price REAL,
                invoice_id TEXT PRIMARY KEY,
                status TEXT,
                service TEXT,
                message_id INTEGER,
                created_at INTEGER DEFAULT (strftime('%s', 'now'))
            )
        """)
        await db.commit()


# ===== CryptoBot API функции =====
async def create_cryptobot_invoice(amount: float, asset: str = "USDT", description: str = ""):
    """Создает инвойс через CryptoBot API"""
    headers = {
        "Crypto-Pay-API-Token": CRYPTOBOT_API_TOKEN
    }

    data = {
        "asset": asset,
        "amount": amount,
        "description": description,
        "paid_btn_name": "auto"
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(f"{CRYPTOBOT_BASE_URL}createInvoice", headers=headers, json=data) as response:
            if response.status == 200:
                result = await response.json()
                if result.get("ok"):
                    return {
                        "status": "success",
                        "url": result["result"]["pay_url"],
                        "id": result["result"]["invoice_id"]
                    }
                else:
                    return {"status": "error", "message": result.get("description")}
            else:
                return {"status": "http_error", "code": response.status}


async def get_cryptobot_invoice(invoice_id: str):
    """Получает статус инвойса через CryptoBot API"""
    headers = {
        "Crypto-Pay-API-Token": CRYPTOBOT_API_TOKEN
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(f"{CRYPTOBOT_BASE_URL}getInvoices", headers=headers, params={"invoice_ids": invoice_id}) as response:
            if response.status == 200:
                result = await response.json()
                if result.get("ok") and result.get("result", {}).get("items"):
                    invoice = result["result"]["items"][0]
                    return {
                        "status": "success",
                        "invoice_status": invoice.get("status"),
                        "amount": invoice.get("amount"),
                        "asset": invoice.get("asset")
                    }
                else:
                    return {"status": "error", "message": result.get("description")}
            else:
                return {"status": "http_error", "code": response.status}


# ===== CoinGecko API для курсов =====
async def get_crypto_price(crypto_id: str = "tether", vs_currency: str = "usd"):
    """Получает цену криптовалюты через CoinGecko API"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://api.coingecko.com/api/v3/simple/price", params={"ids": crypto_id, "vs_currencies": vs_currency}) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get(crypto_id, {}).get(vs_currency)
        return None
    except Exception as e:
        logging.error(f"Error getting crypto price: {e}")
        return None


@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    username = message.from_user.username

    # Удаляем сообщение /start (если бот имеет права на это)
    try:
        await message.delete()
    except Exception as e:
        print(f"Не удалось удалить стартовое сообщение: {e}")

    # Сначала читаем старый menu_message_id из БД (ДО любых изменений)
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT menu_message_id FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        old_menu_msg_id = row[0] if row and row[0] else 0

    # Если у нас есть сохраненный ID прошлого сообщения — удалим его
    if old_menu_msg_id:
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=old_menu_msg_id)
        except Exception as e:
            print(f"Не удалось удалить старое главное меню: {e}")  # Пользователь мог сам удалить сообщение

    # Регистрация/обновление пользователя (ПОСЛЕ чтения старого ID)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO users (
                user_id,
                username,
                created_at
            ) VALUES (?, ?, COALESCE(
                (SELECT created_at FROM users WHERE user_id = ?),
                strftime('%s', 'now')
            ))
        """, (user_id, username, user_id))
        await db.commit()

    # Отправляем новое главное меню
    await show_main_menu(message, user_id, message.from_user)


async def show_main_menu(message: Message, user_id: int, user_info=None, state: FSMContext = None):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Подключить VPN",
                callback_data="vpn_connect",
                icon_custom_emoji_id="6035155609022635175",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Профиль",
                callback_data="profile",
                icon_custom_emoji_id="6035117267849583293"
            ),
            InlineKeyboardButton(
                text="Бонусы",
                callback_data="bonuses",
                icon_custom_emoji_id="6035091450801167146"
            )
        ],
        [
            InlineKeyboardButton(
                text="Инструкция к подключению",
                callback_data="connection_guide",
                icon_custom_emoji_id="6035115824740572889"
            )
        ]
    ])

    caption = (
        f"{EMOJI['hi']} <b>Добро пожаловать в <a href=\"https://t.me/COMET_VPN_NEWS\">COMET VPN</a>!</b>\n\n"
        f"<b>Здесь вы можете приобрести надёжный и скоростной VPN с максимально выгодными тарифами.</b>\n\n"
        f"<blockquote>{EMOJI['podarok2']} <b>Бонус 7 дней бесплатного VPN для новых пользователей!</b></blockquote>"
    )

    async with aiosqlite.connect(DB_PATH) as db:
        # Получаем сохраненный menu_message_id из БД
        cursor = await db.execute("SELECT menu_message_id FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        old_msg_id = row[0] if row and row[0] else 0

        # Если есть старое сообщение — редактируем его
        if old_msg_id:
            try:
                await bot.edit_message_caption(
                    chat_id=message.chat.id,
                    message_id=old_msg_id,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard
                )
                return
            except Exception:
                pass  # Если редактирование не удалось, отправляем новое

        # Отправляем новое сообщение
        sent_message = None
        # Проверяем наличие BANNER_PHOTO, чтобы избежать падения бота
        if BANNER_PHOTO:
            sent_message = await message.answer_photo(
                photo=BANNER_PHOTO,
                caption=caption,
                parse_mode="HTML",
                reply_markup=keyboard
            )
        else:
            sent_message = await message.answer(
                text=caption,
                parse_mode="HTML",
                reply_markup=keyboard
            )

        # Сохраняем новый message_id в базу данных
        await db.execute(
            "UPDATE users SET menu_message_id = ? WHERE user_id = ?",
            (sent_message.message_id, user_id)
        )
        await db.commit()


# ===== Callback хендлеры =====
@dp.callback_query(F.data == "vpn_connect")
async def callback_vpn_connect(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_vpn_plans(callback.message, callback.from_user.id, callback.from_user)


@dp.callback_query(F.data == "profile")
async def callback_profile(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_profile(callback.message, callback.from_user.id, callback.from_user, state)


@dp.callback_query(F.data == "bonuses")
async def callback_bonuses(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_referral_program(callback.message, callback.from_user.id, state)


@dp.callback_query(F.data == "connection_guide")
async def callback_connection_guide(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_connection_guide(callback.message, callback.from_user.id, state)


@dp.callback_query(F.data == "free_days")
async def callback_free_days(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_free_days_info(callback.message, callback.from_user.id, state)


@dp.callback_query(F.data == "check_subscription")
async def callback_check_subscription(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await check_subscription(callback.message, callback.from_user.id)


@dp.callback_query(F.data == "back_to_menu")
async def callback_back_to_menu(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_main_menu(callback.message, callback.from_user.id, state)


@dp.callback_query(F.data == "deposit")
async def callback_deposit(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _edit_menu(callback.from_user.id, callback.message.chat.id, f"{EMOJI['info']} <b>Функция пополнения в разработке</b>")


@dp.callback_query(F.data == "deposit_main")
async def callback_deposit_main(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_deposit(callback.message, callback.from_user.id, state)


@dp.callback_query(F.data == "withdraw")
async def callback_withdraw(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_withdrawal(callback.message, callback.from_user.id, state)


@dp.callback_query(F.data == "withdraw_sbp")
async def callback_withdraw_sbp(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Вывод через СБП в разработке (будет использован платежный агрегатор)", show_alert=True)


@dp.callback_query(F.data == "withdraw_stars")
async def callback_withdraw_stars(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(WithdrawState.entering_amount_stars)
    
    # Редактируем сообщение вместо отправки нового
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_withdraw",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['withdraw']} <b>Введите сумму для вывода (Stars):</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return
    return


@dp.callback_query(F.data == "withdraw_crypto")
async def callback_withdraw_crypto(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="CryptoBot",
                callback_data="withdraw_crypto_bot",
                icon_custom_emoji_id="5406612507034948020",
                style="primary"
            ),
            InlineKeyboardButton(
                text="xRocket",
                callback_data="withdraw_crypto_xrocket",
                icon_custom_emoji_id="5415897719522744378",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Прямой перевод по адресу",
                callback_data="withdraw_crypto_address",
                icon_custom_emoji_id="5312014881677934423",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="withdraw",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['buy']} <b>Выберите способ вывода криптовалюты:</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return
    return


@dp.callback_query(F.data == "deposit_sbp")
async def callback_deposit_sbp(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(DepositState.entering_amount)
    await state.update_data(deposit_method="sbp")
    
    # Редактируем сообщение вместо отправки нового
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_deposit",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['deposit']} <b>Введите сумму пополнения (СБП):</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return
    return


@dp.callback_query(F.data == "deposit_crypto")
async def callback_deposit_crypto(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="CryptoBot",
                callback_data="deposit_crypto_bot",
                icon_custom_emoji_id="5406612507034948020",
                style="primary"
            ),
            InlineKeyboardButton(
                text="xRocket",
                callback_data="deposit_crypto_xrocket",
                icon_custom_emoji_id="5415897719522744378",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Прямой перевод по адресу",
                callback_data="deposit_crypto_address",
                icon_custom_emoji_id="5312014881677934423",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="deposit_back",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['buy']} <b>Выберите способ пополнения криптовалютой:</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return
    return


@dp.callback_query(F.data == "deposit_stars")
async def callback_deposit_stars(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(DepositState.entering_amount)
    await state.update_data(deposit_method="stars")
    
    # Редактируем сообщение вместо отправки нового
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_deposit",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['deposit']} <b>Введите сумму пополнения (Stars):</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return
    return


@dp.callback_query(F.data == "promo")
async def callback_promo(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _edit_menu(callback.from_user.id, callback.message.chat.id, f"{EMOJI['info']} <b>Функция промокодов в разработке</b>")

@dp.callback_query(F.data == "transactions")
async def callback_transactions(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _edit_menu(callback.from_user.id, callback.message.chat.id, f"{EMOJI['info']} <b>Функция транзакций в разработке</b>")

@dp.callback_query(F.data == "orders")
async def callback_orders(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await _edit_menu(callback.from_user.id, callback.message.chat.id, f"{EMOJI['info']} <b>Функция заказов в разработке</b>")

@dp.callback_query(F.data == "balance_management")
async def callback_balance_management(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_balance_management(callback.message, callback.from_user.id, state)

@dp.callback_query(F.data == "partner_program")
async def callback_partner_program(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_partner_program(callback.message, callback.from_user.id, state)

@dp.callback_query(F.data.startswith("buy_"))
async def callback_buy_subscription(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    period_key = callback.data.replace("buy_", "")
    await show_device_selection(callback.message, callback.from_user.id, period_key, state)


@dp.callback_query(F.data.startswith("period_"))
async def callback_select_period(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    period_key = callback.data.replace("period_", "")
    await show_device_selection(callback.message, callback.from_user.id, period_key, state)

@dp.callback_query(F.data.startswith("device_"))
async def callback_select_device(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    period_key = data[1]
    device_count = int(data[2])

    plan = VPN_PLANS[period_key]
    base_price = plan['price']
    total_price = int(base_price * DEVICE_MULTIPLIERS[device_count])

    await show_payment_methods(callback.message, callback.from_user.id, period_key, device_count, total_price)

@dp.callback_query(F.data.startswith("payment_sbp_"))
async def callback_payment_sbp(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Оплата через СБП в разработке (будет использован платежный агрегатор)", show_alert=True)

@dp.callback_query(F.data.startswith("payment_crypto_"))
async def callback_payment_crypto(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    period_key = data[2]
    device_count = int(data[3])

    plan = VPN_PLANS[period_key]
    base_price = plan['price']
    total_price = int(base_price * DEVICE_MULTIPLIERS[device_count])

    await show_crypto_methods(callback.message, callback.from_user.id, period_key, device_count, total_price)

@dp.callback_query(F.data.startswith("payment_stars_"))
async def callback_payment_stars(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    period_key = data[2]
    device_count = int(data[3])

    plan = VPN_PLANS[period_key]
    base_price = plan['price']
    total_price = int(base_price * DEVICE_MULTIPLIERS[device_count])

    try:
        stars_amount = int(total_price / 1.5)
        if stars_amount < 1:
            stars_amount = 1

        prices = [
            LabeledPrice(
                label=f"VPN подписка {plan['name']} на {device_count} устройств",
                amount=stars_amount
            )
        ]

        # Создаем клавиатуру с pay кнопкой и другими кнопками
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Оплатить {stars_amount} XTR",
                    pay=True
                )
            ],
            [
                InlineKeyboardButton(
                    text="Поддержка",
                    url=f"https://t.me/{ADMIN_USERNAME}",
                    icon_custom_emoji_id="6035117267849583293"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data=f"back_to_payment_{period_key}_{device_count}",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ])

        text = (
            f"{EMOJI['buy']} <b>Оплата через Stars</b>\n\n"
            f"<b>Период:</b> {plan['name']}\n"
            f"<b>Устройства:</b> {device_count}\n"
            f"<b>Итого:</b> {total_price}₽ ({stars_amount}⭐)\n\n"
            f"<b>Нажмите кнопку ниже для оплаты</b>"
        )

        await callback.message.edit_caption(
            caption=text,
            parse_mode="HTML",
            reply_markup=keyboard
        )
    except Exception as e:
        await _edit_menu(callback.from_user.id, callback.message.chat.id, f"{EMOJI['error']} <b>Ошибка создания инвойса Stars</b>")

@dp.callback_query(F.data.startswith("payment_balance_"))
async def callback_payment_balance(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    period_key = data[2]
    device_count = int(data[3])

    plan = VPN_PLANS[period_key]
    base_price = plan['price']
    total_price = int(base_price * DEVICE_MULTIPLIERS[device_count])

    await show_payment_confirmation(callback.message, callback.from_user.id, period_key, device_count, total_price,
                                    "balance")

@dp.callback_query(F.data.startswith("back_to_device_"))
async def callback_back_to_device(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    period_key = callback.data.replace("back_to_device_", "")
    await show_device_selection(callback.message, callback.from_user.id, period_key, state)

@dp.callback_query(F.data.startswith("back_to_payment_"))
async def callback_back_to_payment(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    period_key = data[3]

    # Проверяем валидность period_key
    if period_key not in VPN_PLANS:
        await callback.answer("Ошибка навигации", show_alert=True)
        return

    # Попытка получить device_count, если есть, иначе дефолт 2
    device_count = 2
    if len(data) > 4:
        try:
            device_count = int(data[4])
        except ValueError:
            device_count = 2

    plan = VPN_PLANS[period_key]
    base_price = plan['price']
    total_price = int(base_price * DEVICE_MULTIPLIERS[device_count])

    await show_payment_methods(callback.message, callback.from_user.id, period_key, device_count, total_price)

@dp.callback_query(F.data.startswith("crypto_bot_"))
async def callback_crypto_bot(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    period_key = data[2]
    device_count = int(data[3])

    plan = VPN_PLANS[period_key]
    base_price = plan['price']
    total_price = int(base_price * DEVICE_MULTIPLIERS[device_count])

    # Создаем инвойс через CryptoBot API
    try:
        usd_amount = round(total_price / 92.0, 2)

        invoice = await crypto.create_invoice(
            currency_type="fiat",
            fiat="USD",
            amount=usd_amount,
            description=f"VPN подписка {plan['name']} на {device_count} устройств"
        )

        # Сохраняем инвойс в БД
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                '''
                INSERT OR REPLACE INTO vpn_invoices
                (user_id, period_key, device_count, total_price, invoice_id, status, service, message_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (callback.from_user.id, period_key, device_count, total_price, invoice.invoice_id, 'pending', 'CryptoBot', callback.message.message_id)
            )
            await db.commit()

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Оплатить",
                    url=invoice.bot_invoice_url,
                    icon_custom_emoji_id="6035155609022635175",
                    style="success"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data=f"back_to_payment_{period_key}_{device_count}",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ])

        text = (
            f"{EMOJI['buy']} <b>Оплата через CryptoBot</b>\n\n"
            f"<b>Период:</b> {plan['name']}\n"
            f"<b>Устройства:</b> {device_count}\n"
            f"<b>Сумма:</b> {total_price}₽ (${usd_amount})\n\n"
            f"<blockquote><b>{EMOJI['info']}<i>Платёж действителен 15 минут</i></b></blockquote>"
        )

        await callback.message.edit_caption(
            caption=text,
            parse_mode="HTML",
            reply_markup=keyboard
        )

        # Функция для истечения платежа через 15 минут
        async def expire_payment_message(chat_id: int, message_id: int, invoice_id: str):
            await asyncio.sleep(15 * 60)

            try:
                await bot.edit_message_caption(
                    chat_id=chat_id,
                    message_id=message_id,
                    caption=(
                        f"{EMOJI['buy']} <b>Оплата через CryptoBot</b>\n\n"
                        f"<b>Период:</b> {plan['name']}\n"
                        f"<b>Устройства:</b> {device_count}\n"
                        f"<b>Сумма:</b> {total_price}₽ (${usd_amount})\n\n"
                        f"<blockquote><b>{EMOJI['error']}<i>Срок действия платежа истёк</i></b></blockquote>"
                    ),
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="Назад",
                                callback_data=f"back_to_payment_{period_key}_{device_count}",
                                icon_custom_emoji_id="5258236805890710909"
                            )
                        ]
                    ])
                )
            except Exception as e:
                print(f"expire edit error: {e}")

        asyncio.create_task(
            expire_payment_message(
                callback.from_user.id,
                callback.message.message_id,
                invoice.invoice_id
            )
        )

    except Exception as e:
        logging.exception("Ошибка при создании инвойса CryptoBot")
        await callback.answer("Ошибка создания платежа", show_alert=True)

@dp.callback_query(F.data.startswith("crypto_address_"))
async def callback_crypto_address(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Прямой перевод по адресу в разработке (будет использован платежный агрегатор)", show_alert=True)

@dp.callback_query(F.data.startswith("crypto_xrocket_"))
async def callback_crypto_xrocket(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Оплата через xRocket в разработке", show_alert=True)

# ===== Показ тарифов VPN =====
async def show_vpn_plans(message: Message, user_id: int, user_info=None, state: FSMContext = None):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[])
    buttons = []

    # Проверяем, получал ли пользователь бонус
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT free_days_used FROM users WHERE user_id = ?", (user_id,)) as cur:
            user = await cur.fetchone()

    free_days_used = user[0] if user else 0

    # Если пользователь не получал бонус, добавляем кнопку 7 дней бесплатно
    if free_days_used == 0:
        buttons.append([
            InlineKeyboardButton(
                text="7 дней бесплатно",
                callback_data="free_days",
                icon_custom_emoji_id="6035091450801167146",
                style="success"
            )
        ])

    # Добавляем тарифы
    for key, plan in VPN_PLANS.items():
        buttons.append([
            InlineKeyboardButton(
                text=f"{plan['name']} — {int(plan['price'])}₽",
                callback_data=f"buy_{key}", style="primary"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="Назад",
            callback_data="back_to_menu",
            icon_custom_emoji_id="5852713983928178736"
        )
    ])

    keyboard.inline_keyboard = buttons

    text = (
        f"{EMOJI['buy']} <b>Выберите период подписки:</b>\n\n"
        f"<b>В базовый тариф включено 2 устройства</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return
    return

# ===== Показ профиля =====
async def show_profile(message: Message, user_id: int, user_info=None, state: FSMContext = None):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            user = await cur.fetchone()

    if not user:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} <b>Ошибка: пользователь не найден</b>")
        return

    vpn_until = user[3]
    balance = user[2]
    ref_count = user[5]
    ref_earnings = user[6]

    now = int(time.time())
    vpn_days_left = max(0, (vpn_until - now) // 86400) if vpn_until > now else 0
    vpn_hours_left = max(0, (vpn_until - now) // 3600) if vpn_until > now else 0
    vpn_minutes_left = max(0, (vpn_until - now) // 60) if vpn_until > now else 0

    # Форматируем оставшееся время
    if vpn_until > now:
        remaining_days = (vpn_until - now) // 86400
        remaining_hours = ((vpn_until - now) % 86400) // 3600
        remaining_minutes = ((vpn_until - now) % 3600) // 60
        remaining_time = f"{remaining_days} дней {remaining_hours} часов {remaining_minutes} минут"
        vpn_status = f"<b>Активен до {datetime.fromtimestamp(vpn_until).strftime('%d.%m.%Y')}</b>"
        is_vpn_active = True
    else:
        remaining_time = "0 дней"
        vpn_status = f"<b>Не подключён</b>"
        is_vpn_active = False

    # Генерируем ссылку на подписку (в реальном проекте это должно быть уникально для каждого пользователя)
    vpn_link = f"https://cometvpn.com/sub/{user_id}"

    # Получаем имя пользователя
    if user_info:
        user_name = user_info.first_name if user_info.first_name else user_info.username
    else:
        user_name = user[1] if user[1] else "Пользователь"

    # Создаем клавиатуру профиля
    keyboard_buttons = [
        [
            InlineKeyboardButton(
                text="Управление балансом",
                callback_data="balance_management",
                icon_custom_emoji_id="6034962271069806494",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Активировать промокод",
                callback_data="promo",
                icon_custom_emoji_id="6035091450801167146",
                style="primary"
            )
        ]
    ]

    # Добавляем кнопку копирования только если VPN активен
    if is_vpn_active:
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="Скопировать ключ VPN",
                style="primary",
                copy_text=CopyTextButton(text=vpn_link)
            )
        ])

    keyboard_buttons.append([
        InlineKeyboardButton(
            text="Назад",
            callback_data="back_to_menu",
            icon_custom_emoji_id="5852713983928178736"
        )
    ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

    # Кликабельное имя пользователя
    if user_info and user_info.username:
        user_display = f"<a href=\"tg://user?id={user_id}\">{user_name}</a>"
    else:
        user_display = f"<b>{user_name}</b>"

    text = (
        f"{EMOJI['profile']} <b>Профиль — {user_display}</b>\n\n"
        f"{EMOJI['id']} <b>{user_id}</b>\n"
        f"{EMOJI['balance']} <b>Баланс:</b> <b>{balance:.2f} ₽</b>\n\n"
        f"{EMOJI['status']} <b>Статус VPN:</b> {vpn_status}\n"
    )

    # Добавляем время и ссылку только если VPN активен
    if is_vpn_active:
        text += f"{EMOJI['time']} <b>Осталось:</b> <b>{remaining_time}</b>\n\n"
        text += f"{EMOJI['link']} <b>Ваша ссылка подписки:</b>\n"
        text += f"<code>{vpn_link}</code>"

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== 7 дней бесплатно =====
async def show_free_days_info(message: Message, user_id: int, state: FSMContext = None):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT free_days_used, is_subscribed_sponsors FROM users WHERE user_id = ?",
                              (user_id,)) as cur:
            user = await cur.fetchone()

    if not user:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} <b>Ошибка: пользователь не найден</b>")
        return

    free_days_used = user[0]
    is_subscribed = user[1]

    if free_days_used >= 1:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="back_to_menu",
                    icon_custom_emoji_id="5852713983928178736"
                )
            ]
        ])

        text = (
            f"{EMOJI['lock']} Вы уже использовали бесплатный период.\n\n"
            f"Приобретите подписку по выгодным тарифам!"
        )

        if await _edit_menu(user_id, message.chat.id, text, keyboard):
            return
        return

    if is_subscribed:
        # Выдать 7 дней
        now = int(time.time())
        new_vpn_until = now + (7 * 86400)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET vpn_until = ?, free_days_used = 1 WHERE user_id = ?",
                (new_vpn_until, user_id)
            )
            await db.commit()

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="back_to_menu",
                    icon_custom_emoji_id="5852713983928178736"
                )
            ]
        ])

        text = (
            f"{EMOJI['check']} Поздравляем! Вам начислено 7 дней бесплатного VPN!\n\n"
            f"Ваш VPN активен до: {datetime.fromtimestamp(new_vpn_until).strftime('%d.%m.%Y %H:%M')}"
        )

        if await _edit_menu(user_id, message.chat.id, text, keyboard):
            return
    else:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Я подписался",
                    callback_data="check_subscription",
                    icon_custom_emoji_id="5364035134725043602"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="vpn_connect",
                    icon_custom_emoji_id="5852713983928178736"
                )
            ]
        ])

        text = (
            f"{EMOJI['podarok1']} <b>Получите 7 дней бесплатно!</b>\n\n"
            f"Для получения бесплатного периода:\n"
            f"1. Подпишитесь на наши каналы-спонсоры\n"
            f"2. Нажмите кнопку 'Я подписался'\n"
            f"3. Получите 7 дней VPN бесплатно!"
        )

        if await _edit_menu(user_id, message.chat.id, text, keyboard):
            return

# ===== Реферальная программа =====
async def show_referral_program(message: Message, user_id: int, state: FSMContext = None):
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{user_id}"

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                "SELECT referral_count, referral_earnings, ref_activated FROM users WHERE user_id = ?",
                (user_id,)) as cur:
            user = await cur.fetchone()

    if not user:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} <b>Ошибка: пользователь не найден</b>")
        return

    ref_count = user[0]
    ref_earnings = user[1]
    ref_activated = user[2] if user[2] else 0

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Партнерская программа",
                callback_data="partner_program",
                icon_custom_emoji_id="6035141727688333789", style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back_to_menu",
                icon_custom_emoji_id="5852713983928178736"
            )
        ]
    ])

    text = (
        f"<b>{EMOJI['ref']} Реферальная программа</b>\n\n"
        f"<b>Приглашайте друзей и получайте бонусы:</b>\n"
        f"<blockquote><b>• <b>40₽</b> за каждого нового пользователя\n"
        f"• <b>30%</b> от пополнений рефералов</b></blockquote>\n\n"
        f"<b>{EMOJI['important']} Важно:</b>\n"
        f"<b><blockquote expandable>Реферальная программа — бонусы внутри бота (на оплату VPN)\n"
        f"Партнёрская программа — реальные деньги с возможностью вывода</blockquote></b>\n\n"
        f"<b>{EMOJI['link']} Ваша реферальная ссылка:</b>\n"
        f"<blockquote><code>{ref_link}</code></blockquote>\n\n"
        f"<b>{EMOJI['stats']} Статистика:</b>\n"
        f"<b>├ Приглашено реф-ов: {ref_count}</b>\n"
        f"<b>├ Прошли активацию: {ref_activated}</b>\n"
        f"<b>└ Заработано с реф-ов: {ref_earnings:.2f}₽</b>\n\n"
        f"<b>Бонусы начисляются после активации любой VPN-подписки вашим рефералом</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Партнерская программа =====
async def show_partner_program(message: Message, user_id: int, state: FSMContext = None):
    # Генерируем уникальный код для партнерской ссылки
    import base64
    code = base64.b64encode(str(user_id).encode()).decode()[:6]
    ref_link = f"https://t.me/{BOT_USERNAME}?start=partner_{code}"

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
                "SELECT ref_invited, ref_activated, ref_payments, ref_total_amount, ref_withdrawn FROM users WHERE user_id = ?",
                (user_id,)) as cur:
            user = await cur.fetchone()

    if not user:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} <b>Ошибка: пользователь не найден</b>")
        return

    ref_invited = user[0] if user[0] else 0
    ref_activated = user[1] if user[1] else 0
    ref_payments = user[2] if user[2] else 0
    ref_total_amount = user[3] if user[3] else 0.0
    ref_withdrawn = user[4] if user[4] else 0.0
    available = ref_total_amount - ref_withdrawn

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Вывести (От 100Р)",
                callback_data="withdraw",
                icon_custom_emoji_id="6035038605523557589", style="success"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="bonuses",
                icon_custom_emoji_id="5852713983928178736"
            )
        ]
    ])

    text = (
        f"<b>{EMOJI['ref2']} Партнёрская программа</b>\n\n"
        f"<b>Приглашайте людей и зарабатывайте с нами — платим 50% от каждой приведённой оплаты</b>\n\n"
        f"<b>{EMOJI['link']} Ваша специальная ссылка:</b>\n"
        f"<blockquote><code>{ref_link}</code></blockquote>\n\n"
        f"<b>{EMOJI['stats']} Статистика:</b>\n"
        f"<b>├ Приглашено реф-ов: {ref_invited}</b>\n"
        f"<b>├ Прошли активацию: {ref_activated}</b>\n"
        f"<b>├ Количество оплат: {ref_payments}</b>\n"
        f"<b>├ Сумма всех оплат: {ref_total_amount:.2f} ₽</b>\n"
        f"<b>├ Выведено: {ref_withdrawn:.2f} ₽</b>\n"
        f"<b>└ Доступно к выводу: {available:.2f} ₽</b>\n\n"
        f"<b>Бонусы начисляются автоматически</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Управление балансом =====
async def show_balance_management(message: Message, user_id: int, state: FSMContext):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Пополнить баланс",
                callback_data="deposit_main",
                icon_custom_emoji_id="6034830308199635631",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Мои транзакции",
                callback_data="transactions",
                icon_custom_emoji_id="6035375575772701102"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="profile",
                icon_custom_emoji_id="5852713983928178736"
            )
        ]
    ])

    text = (
        f"{EMOJI['balance']} <b>Управление балансом</b>\n\n"
        f"<b>Ваш баланс:</b> <b>0.00 ₽</b>\n\n"
        f"Здесь вы можете пополнить баланс и просмотреть историю транзакций."
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Выбор количества устройств =====
async def show_device_selection(message: Message, user_id: int, period_key: str, state: FSMContext = None):
    plan = VPN_PLANS[period_key]
    base_price = plan['price']

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="2 устройства — включено",
                callback_data=f"device_{period_key}_2",
                icon_custom_emoji_id="6034836961103977051",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text=f"3 устройства — {int(base_price * DEVICE_MULTIPLIERS[3])}₽",
                callback_data=f"device_{period_key}_3",
                icon_custom_emoji_id="6035115824740572889",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                text=f"5 устройств — {int(base_price * DEVICE_MULTIPLIERS[5])}₽",
                callback_data=f"device_{period_key}_5",
                icon_custom_emoji_id="6035115824740572889",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                text=f"10 устройств — {int(base_price * DEVICE_MULTIPLIERS[10])}₽",
                callback_data=f"device_{period_key}_10",
                icon_custom_emoji_id="6035115824740572889",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="vpn_connect",
                icon_custom_emoji_id="5852713983928178736"
            )
        ]
    ])

    text = (
        f"{EMOJI['buy']} <b>Выберите количество устройств:</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Выбор способа оплаты =====
async def show_payment_methods(message: Message, user_id: int, period_key: str, device_count: int,
                               total_price: int):
    plan = VPN_PLANS[period_key]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="СБП",
                callback_data=f"payment_sbp_{period_key}_{device_count}",
                icon_custom_emoji_id="5363972466857252756",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Crypto",
                callback_data=f"payment_crypto_{period_key}_{device_count}",
                icon_custom_emoji_id="5433987005081995280",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Stars",
                callback_data=f"payment_stars_{period_key}_{device_count}",
                icon_custom_emoji_id="5433623560654441414",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Оплатить балансом",
                callback_data=f"payment_balance_{period_key}_{device_count}",
                icon_custom_emoji_id="5433923851882874823",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data=f"back_to_device_{period_key}",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    text = (
        f"{EMOJI['buy']} <b>Выберите метод оплаты:</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Подтверждение оплаты =====
async def show_payment_confirmation(message: Message, user_id: int, period_key: str, device_count: int,
                                    total_price: int, payment_method: str):
    plan = VPN_PLANS[period_key]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Оплатить",
                callback_data=f"confirm_payment_{period_key}_{device_count}_{payment_method}",
                icon_custom_emoji_id="6035155609022635175",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                text="Поддержка",
                url=f"https://t.me/{ADMIN_USERNAME}",
                icon_custom_emoji_id="6035117267849583293"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data=f"back_to_payment_{period_key}_{device_count}",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    device_text = "2 устройства" if device_count == 2 else f"{device_count} устройств"

    text = (
        f"{EMOJI['buy']} <b>Проверьте заказ</b>\n\n"
        f"<b>Период:</b> {plan['name']}\n"
        f"<b>Устройства:</b> {device_text}\n"
        f"<b>Итого:</b> {total_price}₽\n\n"
        f"<i>Подписка будет активирована после подтверждения оплаты банком</i>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Выбор метода крипто =====
async def show_crypto_methods(message: Message, user_id: int, period_key: str, device_count: int, total_price: int):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="CryptoBot",
                callback_data=f"crypto_bot_{period_key}_{device_count}",
                icon_custom_emoji_id="5406612507034948020",
                style="primary"
            ),
            InlineKeyboardButton(
                text="xRocket",
                callback_data=f"crypto_xrocket_{period_key}_{device_count}",
                icon_custom_emoji_id="5415897719522744378",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Прямой перевод по адресу",
                callback_data=f"crypto_address_{period_key}_{device_count}",
                icon_custom_emoji_id="5312014881677934423",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data=f"back_to_payment_{period_key}_{device_count}",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    text = (
        f"{EMOJI['buy']} <b>Выберите способ оплаты криптовалютой:</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Вывод средств =====
async def show_withdrawal(message: Message, user_id: int, state: FSMContext):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="СБП",
                callback_data="withdraw_sbp",
                icon_custom_emoji_id="5363972466857252756",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Crypto",
                callback_data="withdraw_crypto",
                icon_custom_emoji_id="5433987005081995280",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Stars",
                callback_data="withdraw_stars",
                icon_custom_emoji_id="5433623560654441414",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="partner",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    text = (
        f"{EMOJI['withdraw']} <b>Вывод средств</b>\n\n"
        f"<b>Минимальный вывод:</b> 100₽\n\n"
        f"<b>Выберите способ вывода:</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Popолнение баланса =====
async def show_deposit(message: Message, user_id: int, state: FSMContext):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="СБП",
                callback_data="deposit_sbp",
                icon_custom_emoji_id="5363972466857252756",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Crypto",
                callback_data="deposit_crypto",
                icon_custom_emoji_id="5433987005081995280",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Stars",
                callback_data="deposit_stars",
                icon_custom_emoji_id="5433623560654441414",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="balance_management",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    text = (
        f"{EMOJI['deposit']} <b>Пополнение баланса</b>\n\n"
        f"<b>Выберите способ пополнения:</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Close keyboard =====
def close_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Закрыть", callback_data="close")
        ]
    ])

@dp.callback_query(F.data == "close")
async def callback_close(callback: CallbackQuery):
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass

# ===== Инструкция по подключению =====
async def show_connection_guide(message: Message, user_id: int, state: FSMContext = None):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="iOS",
                callback_data="guide_ios",
                icon_custom_emoji_id="5334955749409834455"
            ),
            InlineKeyboardButton(
                text="macOS",
                callback_data="guide_macos",
                icon_custom_emoji_id="5334955749409834455"
            )
        ],
        [
            InlineKeyboardButton(
                text="Android",
                callback_data="guide_android",
                icon_custom_emoji_id="6048857619848761040"
            ),
            InlineKeyboardButton(
                text="Windows",
                callback_data="guide_windows",
                icon_custom_emoji_id="5370857634440170316"
            )
        ],
        [
            InlineKeyboardButton(
                text="Linux",
                callback_data="guide_linux",
                icon_custom_emoji_id="5328064671951896068"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back_to_menu",
                icon_custom_emoji_id="5852713983928178736"
            ),
            InlineKeyboardButton(
                text="Поддержка",
                url=f"https://t.me/{ADMIN_USERNAME}",
                icon_custom_emoji_id="6035117267849583293"
            )
        ]
    ])

    text = (
        f"{EMOJI['world']} <b>Инструкция по подключению VPN</b>\n\n"
        f"<b>Выберите вашу платформу:</b>"
    )

    if await _edit_menu(user_id, message.chat.id, text, keyboard):
        return

# ===== Инструкции для каждой платформы =====
async def show_platform_guide(message: Message, user_id: int, platform: str):
    guides = {
        "ios": {
            "emoji": EMOJI['ios'],
            "title": "Активация VPN на iOS (iPhone / iPad)",
            "download_url": "https://apps.apple.com/ru/app/happ-proxy-utility-plus/id6746188973",
            "download_text": "Скачать Happ в App Store"
        },
        "macos": {
            "emoji": EMOJI['ios'],
            "title": "Активация VPN на macOS",
            "download_url": "https://apps.apple.com/ru/app/happ-proxy-utility-plus/id6746188973",
            "download_text": "Скачать Happ в Mac App Store"
        },
        "android": {
            "emoji": EMOJI['androeed'],
            "title": "Активация VPN на Android",
            "download_url": "https://play.google.com/store/apps/details?id=com.happproxy",
            "download_text": "Скачать Happ в Google Play"
        },
        "windows": {
            "emoji": EMOJI['windows'],
            "title": "Активация VPN на Windows",
            "download_url": "https://github.com/Happ-proxy/happ-desktop/releases/latest/download/setup-Happ.x64.exe",
            "download_text": "Скачать Happ для Windows"
        },
        "linux": {
            "emoji": EMOJI['linux'],
            "title": "Активация VPN на Linux",
            "download_url": "https://github.com/Happ-proxy/happ-desktop/releases/latest/download/Happ.linux.x64.deb",
            "download_text": "Скачать Happ для Linux"
        }
    }

    guide = guides[platform]

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data="back_to_menu",
                icon_custom_emoji_id="5852713983928178736"
            ),
            InlineKeyboardButton(
                text="Поддержка",
                url=f"https://t.me/{ADMIN_USERNAME}",
                icon_custom_emoji_id="6035117267849583293"
            )
        ]
    ])

    text = (
        f"<b>{guide['emoji']} {guide['title']}</b>\n\n"
        f"<b>{EMOJI['one']} Установите Happ:</b>\n"
        f"<b>{EMOJI['napravo']} <a href=\"{guide['download_url']}\">{guide['download_text']}</a></b>\n\n"
        f"<b>{EMOJI['two']} "
    )

    # Проверяем, есть ли активная подписка
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT vpn_until FROM users WHERE user_id = ?", (user_id,)) as cur:
            user = await cur.fetchone()

    if user and user[0] and user[0] > int(time.time()):
        vpn_link = f"https://cometvpn.com/sub/{user_id}"
        text += f"Подключите VPN по ссылке ниже:</b>\n"
        text += f"{EMOJI['napravo']} <b>{vpn_link}</b>"
    else:
        text += f"У вас нет активной подписки. Подключите VPN в главном меню, чтобы получить ссылку</b>"

    text += f"\n\n<b>{EMOJI['three']} Выберите сервер из списка в Happ и нажмите большую кнопку включения</b>"

    # Редактируем сообщение вместо отправки нового
    if await _edit_menu(message.from_user.id, message.chat.id, text, keyboard):
        return

# ===== Выбор сети для прямых переводов =====
async def show_crypto_network_selection(message: Message, user_id: int, period_key: str, device_count: int, total_price: int):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="USDT TON",
                callback_data=f"network_usdt_ton_{period_key}_{device_count}",
                icon_custom_emoji_id="5406841020769936275",
                style="primary"
            ),
            InlineKeyboardButton(
                text="USDT TRC-20",
                callback_data=f"network_usdt_trc20_{period_key}_{device_count}",
                icon_custom_emoji_id="5406841020769936275",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="GRAM",
                callback_data=f"network_gram_{period_key}_{device_count}",
                icon_custom_emoji_id="5318901904686754959",
                style="primary"
            ),
            InlineKeyboardButton(
                text="TRX TRON",
                callback_data=f"network_trx_{period_key}_{device_count}",
                icon_custom_emoji_id="5406978786140918829",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data=f"back_to_payment_{period_key}_{device_count}",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    text = (
        f"{EMOJI['buy']} <b>Выберите сеть для оплаты:</b>"
    )

    await _edit_menu(user_id, message.chat.id, text, keyboard)


# Адреса для переводов
CRYPTO_ADDRESSES = {
    "usdt_ton": "UQA0y8rp5snKhlmevirB88vI_bx5CFLJYsfsok3Jl4m7oekA",
    "usdt_trc20": "TPN4pBKtGUiaJEnaJnqJboDn4wBSSLMaTe",
    "gram": "UQA0y8rp5snKhlmevirB88vI_bx5CFLJYsfsok3Jl4m7oekA",
    "trx": "уточните у поддержки"
}


async def show_crypto_address(message: Message, user_id: int, period_key: str, device_count: int, total_price: int, network: str):
    # Получаем курс из CoinGecko
    price_usd = None
    amount_to_send = None
    currency_symbol = ""

    if network == "usdt_ton" or network == "usdt_trc20":
        price_usd = await get_crypto_price("tether", "usd")
        if price_usd:
            amount_to_send = round(total_price / 92.0 / price_usd, 2)
            currency_symbol = "USDT"
    elif network == "gram":
        price_usd = await get_crypto_price("the-open-network", "usd")
        if price_usd:
            amount_to_send = round(total_price / 92.0 / price_usd, 2)
            currency_symbol = "GRAM"
    elif network == "trx":
        price_usd = await get_crypto_price("tron", "usd")
        if price_usd:
            amount_to_send = round(total_price / 92.0 / price_usd, 2)
            currency_symbol = "TRX"

    address = CRYPTO_ADDRESSES.get(network, "уточните у поддержки")

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Скопировать адрес",
                callback_data=f"copy_address_{network}",
                icon_custom_emoji_id="5370857634440170316"
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад",
                callback_data=f"network_selection_{period_key}_{device_count}",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    network_names = {
        "usdt_ton": "USDT (TON Network)",
        "usdt_trc20": "USDT (TRC-20)",
        "gram": "GRAM (ex-TON)",
        "trx": "TRX (TRON)"
    }

    if amount_to_send:
        text = (
            f"{EMOJI['buy']} <b>Оплата {network_names[network]}</b>\n\n"
            f"<b>Адрес для перевода:</b>\n"
            f"<code>{address}</code>\n\n"
            f"<b>Сумма к переводу:</b> {amount_to_send} {currency_symbol}\n"
            f"<b>Минимальная сумма:</b> 0.1 {currency_symbol}\n\n"
            f"<i>Отправьте монеты на указанный адрес. После оплаты подписка будет активирована автоматически.</i>"
        )
    else:
        text = (
            f"{EMOJI['buy']} <b>Оплата {network_names[network]}</b>\n\n"
            f"<b>Адрес для перевода:</b>\n"
            f"<code>{address}</code>\n\n"
            f"<i>Уточните актуальный курс и сумму у поддержки.</i>"
        )

    await _edit_menu(user_id, message.chat.id, text, keyboard)


# ===== Callback хендлеры для инструкций =====
@dp.callback_query(F.data == "guide_ios")
async def callback_guide_ios(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_platform_guide(callback.message, callback.from_user.id, "ios")

@dp.callback_query(F.data == "guide_macos")
async def callback_guide_macos(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_platform_guide(callback.message, callback.from_user.id, "macos")

@dp.callback_query(F.data == "guide_android")
async def callback_guide_android(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_platform_guide(callback.message, callback.from_user.id, "android")

@dp.callback_query(F.data == "guide_windows")
async def callback_guide_windows(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_platform_guide(callback.message, callback.from_user.id, "windows")

@dp.callback_query(F.data == "guide_linux")
async def callback_guide_linux(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_platform_guide(callback.message, callback.from_user.id, "linux")

# ===== Callback хендлеры для выбора сети =====
@dp.callback_query(F.data.startswith("network_"))
async def callback_network_selection(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Прямой перевод по адресу в разработке (будет использован платежный агрегатор)", show_alert=True)


@dp.callback_query(F.data.startswith("network_selection_"))
async def callback_network_selection_return(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Прямой перевод по адресу в разработке (будет использован платежный агрегатор)", show_alert=True)


@dp.callback_query(F.data.startswith("copy_address_"))
async def callback_copy_address(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Прямой перевод по адресу в разработке (будет использован платежный агрегатор)", show_alert=True)


@dp.callback_query(F.data.startswith("confirm_payment_"))
async def callback_confirm_payment(callback: CallbackQuery, state: FSMContext):
    data = callback.data.split("_")
    period_key = data[2]
    device_count = int(data[3])
    payment_method = data[4]

    plan = VPN_PLANS[period_key]
    base_price = plan['price']
    total_price = int(base_price * DEVICE_MULTIPLIERS[device_count])

    # Если оплата через xRocket - заглушка (пользователь реализует сам)
    if payment_method == "crypto_xrocket":
        await callback.answer("Оплата через xRocket в разработке", show_alert=True)

    elif payment_method == "balance":
        # Оплата балансом - проверяем наличие средств
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT balance FROM users WHERE user_id = ?", (callback.from_user.id,)) as cur:
                result = await cur.fetchone()
                balance = result[0] if result else 0

        if balance >= total_price:
            await callback.answer()
        else:
            await callback.answer("Недостаточно средств на балансе", show_alert=True)

    else:
        # СБП - пока просто сообщение
        await callback.answer("Функция оплаты СБП в разработке", show_alert=True)

@dp.message(F.content_type == ContentType.SUCCESSFUL_PAYMENT)
async def successful_vpn_payment(message: Message, state: FSMContext):
    payment = message.successful_payment
    payload = payment.invoice_payload

    # Пополнение баланса через Stars
    if payload.startswith("vpn_deposit_"):
        data = payload.split("_")
        amount = int(data[2])
        stars_amount = int(data[3])

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (amount, message.from_user.id)
            )
            await db.commit()

        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['success']} Баланс пополнен на {amount}₽ ({stars_amount}⭐)!")
        await show_main_menu(message, message.from_user.id, state)
        return

    # Подписка VPN через Stars
    if not payload.startswith("vpn_stars_"):
        return

    data = payload.split("_")
    period_key = data[2]
    device_count = int(data[3])
    total_price = int(data[4])

    plan = VPN_PLANS[period_key]
    duration_days = plan['duration_days']
    new_vpn_until = int(time.time()) + (duration_days * 86400)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET vpn_until = ? WHERE user_id = ?",
            (new_vpn_until, message.from_user.id)
        )
        await db.commit()

    await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['success']} Подписка успешно активирована!")
    await show_main_menu(message, message.from_user.id, state)

async def check_subscription(message: Message, user_id: int, state: FSMContext = None):
    # Здесь должна быть логика проверки подписки на каналы-спонсоры
    # Пока просто ставим флаг подписки
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_subscribed_sponsors = 1 WHERE user_id = ?",
            (user_id,)
        )
        await db.commit()

    await show_free_days_info(message, user_id)

# ===== Обработчики сообщений для FSM =====
@dp.message(WithdrawState.entering_amount_stars)
async def process_withdraw_stars_amount(message: Message, state: FSMContext):
    try:
        amount_rub = int(message.text)
        if amount_rub < 150:
            await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Минимальная сумма вывода: 150₽")
            return

        stars_amount = int(amount_rub / 1.5)
        if stars_amount < 100:
            await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Минимальная сумма вывода: 100⭐")
            return

        # Удаляем сообщение с суммой
        await message.delete()

        # Сохраняем данные в state
        await state.update_data(amount_rub=amount_rub, stars_amount=stars_amount, method="stars")

        # Показываем подтверждение
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Подтвердить",
                    callback_data="confirm_withdraw",
                    icon_custom_emoji_id="6034834079180921076",
                    style="primary"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data="cancel_withdraw",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ])

        text = (
            f"{EMOJI['withdraw']} <b>Подтверждение вывода</b>\n\n"
            f"<b>Сумма вывода:</b> {stars_amount}⭐ ({amount_rub}₽)\n\n"
            f"<b>Подтвердить вывод?</b>"
        )

        if await _edit_menu(message.from_user.id, message.chat.id, text, keyboard):
            return

    except ValueError:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Введите корректную сумму (целое число)")

@dp.message(WithdrawState.entering_amount_sbp)
async def process_withdraw_sbp_amount(message: Message, state: FSMContext):
    try:
        amount = int(message.text)
        if amount < 150:
            await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Минимальная сумма вывода: 150₽")
            return

        # Удаляем сообщение с суммой
        await message.delete()

        # Сохраняем данные в state
        await state.update_data(amount=amount, method="sbp")

        # Запрашиваем банк и номер карты
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data="cancel_withdraw",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ])

        text = (
            f"{EMOJI['withdraw']} <b>Вывод через СБП</b>\n\n"
            f"<b>Сумма:</b> {amount}₽\n\n"
            f"<b>Введите банк и номер карты:</b>\n"
            f"<i>Пример: Сбер 1234 5678 9012 3456</i>"
        )

        if await _edit_menu(message.from_user.id, message.chat.id, text, keyboard):
            return

        await state.set_state(WithdrawState.entering_bank_card)

    except ValueError:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Введите корректную сумму (целое число)")

@dp.message(WithdrawState.entering_bank_card)
async def process_withdraw_bank_card(message: Message, state: FSMContext):
    try:
        bank_card = message.text

        # Удаляем сообщение с банком и картой
        await message.delete()

        # Сохраняем данные в state
        await state.update_data(bank_card=bank_card)

        # Показываем подтверждение
        data = await state.get_data()
        amount = data.get('amount', 0)

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Подтвердить",
                    callback_data="confirm_withdraw",
                    icon_custom_emoji_id="6034834079180921076",
                    style="primary"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data="cancel_withdraw",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ])

        text = (
            f"{EMOJI['withdraw']} <b>Подтверждение вывода</b>\n\n"
            f"<b>Сумма:</b> {amount}₽\n"
            f"<b>Банк и карта:</b> {bank_card}\n\n"
            f"<b>Подтвердить вывод?</b>"
        )

        if await _edit_menu(message.from_user.id, message.chat.id, text, keyboard):
            return

    except Exception:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Ошибка. Попробуйте снова.")

@dp.callback_query(F.data == "confirm_withdraw")
async def callback_confirm_withdraw(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()

    amount = data.get('amount_rub', data.get('amount', 0))
    method = data.get('method', 'unknown')
    bank_card = data.get('bank_card', '')
    stars_amount = data.get('stars_amount', 0)
    crypto_method = data.get('crypto_method', 'address')
    wallet_address = data.get('wallet_address', '')

    # Формируем текст для админа
    if method == "stars":
        emoji = "⭐"
        amount_text = f"{stars_amount}⭐ ({amount}₽)"
    elif method == "sbp":
        emoji = "₽"
        amount_text = f"{amount}₽\n{bank_card}"
    elif method == "crypto":
        emoji = "₽"
        # Конвертируем в доллары для CryptoBot
        usd_amount = round(amount / 92.0, 2)  # Примерный курс 92₽ = 1$
        if crypto_method == "bot":
            amount_text = f"{amount}₽ (${usd_amount})\nCryptoBot/xRocket"
        else:
            amount_text = f"{amount}₽\n{wallet_address}"
    else:
        emoji = "₽"
        amount_text = f"{amount}₽"

    admin_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Подтвердить",
                callback_data=f"approve_withdraw_{callback.from_user.id}_{amount}_{method}_{crypto_method}",
                icon_custom_emoji_id="6034834079180921076",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Отклонить",
                callback_data=f"reject_withdraw_{callback.from_user.id}",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    admin_text = (
        f"{EMOJI['withdraw']} <b>Заявка на вывод</b>\n\n"
        f"{EMOJI['user']} Пользователь: {callback.from_user.mention_html()}\n"
        f"{EMOJI['eye']} ID: <code>{callback.from_user.id}</code>\n\n"
        f"{EMOJI['money']} Сумма: {amount_text}\n"
        f"{EMOJI['net']} Способ: {method}\n\n"
        f"<b>Подтвердить или отклонить?</b>"
    )

    # Отправляем заявку админу
    await bot.send_message(ADMIN_ID, admin_text, parse_mode="HTML", reply_markup=admin_keyboard)

    # Очищаем state
    await state.clear()

    # Показываем alert пользователю
    await callback.answer("Заявка на вывод передана в обработку", show_alert=True)

    # Возвращаемся в главное меню
    await show_main_menu(callback.message, callback.from_user.id)

@dp.callback_query(F.data == "cancel_withdraw")
async def callback_cancel_withdraw(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.clear()
    await show_withdrawal(callback.message, callback.from_user.id, state)

@dp.callback_query(F.data.startswith("approve_withdraw_"))
async def callback_approve_withdraw(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    user_id = int(data[2])
    amount = int(data[3])
    method = data[4]
    crypto_method = data[5] if len(data) > 5 else "none"

    # Если это CryptoBot/xRocket - запрашиваем чек
    if method == "crypto" and crypto_method == "bot":
        # Сохраняем данные в state админа
        await state.update_data(
            withdraw_user_id=user_id,
            withdraw_amount=amount,
            withdraw_method=method,
            withdraw_crypto_method=crypto_method,
            admin_message_id=callback.message.message_id
        )

        # Редактируем сообщение админа
        await callback.message.edit_caption(
            caption=callback.message.caption + "\n\n⏳ Ожидание чека...",
            parse_mode="HTML",
            reply_markup=None
        )

        # Запрашиваем чек у пользователя
        await bot.send_message(
            user_id,
            f"{EMOJI['buy']} <b>Заявка одобрена!</b>\n\n"
            f"Пожалуйста, отправьте ссылку на чек оплаты.",
            parse_mode="HTML"
        )

        # Устанавливаем состояние для ожидания чека
        await state.set_state(WithdrawState.waiting_for_check)
        return

    # Для остальных методов сразу одобряем
    # Редактируем сообщение админа
    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n✅ Запрос одобрен",
        parse_mode="HTML",
        reply_markup=None
    )

    # Отправляем сообщение пользователю
    if method == "stars":
        emoji = "⭐"
        amount_text = f"{int(amount / 1.5)}⭐"
    else:
        emoji = "₽"
        amount_text = f"{amount}₽"

    user_keyboard = close_keyboard()
    user_text = (
        f"{EMOJI['one']} <b>Заявка на вывод {amount_text} была успешно одобрена</b>"
    )

    await bot.send_message(user_id, user_text, parse_mode="HTML", reply_markup=user_keyboard)

@dp.message(WithdrawState.waiting_for_check)
async def process_crypto_check(message: Message, state: FSMContext):
    check_link = message.text

    # Получаем данные из state
    data = await state.get_data()
    user_id = data.get('withdraw_user_id')
    amount = data.get('withdraw_amount', 0)
    admin_message_id = data.get('admin_message_id')

    # Редактируем сообщение админа с информацией о чеке
    if admin_message_id:
        try:
            await bot.edit_message_caption(
                chat_id=ADMIN_ID,
                message_id=admin_message_id,
                caption=f"Заявка на вывод {amount}₽\n\n✅ Запрос одобрен\n📄 Чек: {check_link}",
                parse_mode="HTML"
            )
        except Exception:
            pass

    # Отправляем подтверждение пользователю
    await _edit_menu(
        message.from_user.id, message.chat.id,
        f"{EMOJI['one']} <b>Чек получен! Заявка на вывод {amount}₽ была успешно одобрена</b>",
        close_keyboard()
    )

    # Очищаем state
    await state.clear()

@dp.callback_query(F.data.startswith("reject_withdraw_"))
async def callback_reject_withdraw(callback: CallbackQuery):
    await callback.answer()

    # Редактируем сообщение админа
    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n❌ Запрос отклонен",
        parse_mode="HTML",
        reply_markup=None
    )

@dp.callback_query(F.data == "withdraw_crypto_xrocket")
async def callback_withdraw_crypto_xrocket(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Вывод через xRocket в разработке", show_alert=True)

@dp.callback_query(F.data == "withdraw_crypto_bot")
async def callback_withdraw_crypto_bot(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(WithdrawState.entering_amount_crypto)
    await state.update_data(crypto_method="bot")
    
    # Редактируем сообщение вместо отправки нового
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_withdraw",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['withdraw']} <b>Введите сумму для вывода (CryptoBot/xRocket):</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return


@dp.callback_query(F.data == "withdraw_crypto_address")
async def callback_withdraw_crypto_address(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(WithdrawState.entering_amount_crypto)
    await state.update_data(crypto_method="address")
    
    # Редактируем сообщение вместо отправки нового
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_withdraw",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['withdraw']} <b>Введите сумму для вывода (перевод по адресу):</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return

@dp.message(WithdrawState.entering_amount_crypto)
async def process_withdraw_crypto_amount(message: Message, state: FSMContext):
    try:
        amount = int(message.text)
        if amount < 150:
            await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Минимальная сумма вывода: 150₽")
            return

        # Удаляем сообщение с суммой
        await message.delete()

        # Сохраняем данные в state
        await state.update_data(amount=amount, method="crypto")

        # Проверяем, какой метод крипто выбран
        data = await state.get_data()

        # Показываем запрос адреса кошелька (для перевода по адресу)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Отменить",
                    callback_data="cancel_withdraw",
                    icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ])

        text = (
            f"{EMOJI['withdraw']} <b>Вывод криптовалюты</b>\n\n"
            f"<b>Сумма:</b> {amount}₽\n\n"
            f"<b>Введите адрес кошелька и сеть:</b>\n"
            f"<i>Пример: UQ... (TON) или TLP... (USDT)</i>\n\n"
            f"<b>Принимаем только TON и USDT!</b>"
        )

        if await _edit_menu(message.from_user.id, message.chat.id, text, keyboard):
            return

        await state.set_state(WithdrawState.entering_wallet_address)

    except ValueError:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Введите корректную сумму (целое число)")

@dp.message(WithdrawState.entering_wallet_address)
async def process_withdraw_wallet_address(message: Message, state: FSMContext):
    wallet_address = message.text

    # Удаляем сообщение с адресом
    await message.delete()

    # Сохраняем данные в state
    await state.update_data(wallet_address=wallet_address)

    # Показываем подтверждение
    data = await state.get_data()
    amount = data.get('amount', 0)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Подтвердить",
                callback_data="confirm_withdraw",
                icon_custom_emoji_id="6034834079180921076",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_withdraw",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])

    text = (
        f"{EMOJI['withdraw']} <b>Подтверждение вывода</b>\n\n"
        f"<b>Сумма:</b> {amount}₽\n"
        f"<b>Адрес кошелька:</b> {wallet_address}\n\n"
        f"<b>Подтвердить вывод?</b>"
    )

    if await _edit_menu(message.from_user.id, message.chat.id, text, keyboard):
        return

# ===== Обработчики для пополнения =====
@dp.message(DepositState.entering_amount)
async def process_deposit_amount(message: Message, state: FSMContext):
    try:
        amount = int(message.text)
        if amount < 100:
            await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Минимальная сумма пополнения: 100₽")
            return
        
        # Удаляем сообщение с суммой
        await message.delete()
        
        # Сохраняем данные в state
        deposit_method = (await state.get_data()).get('deposit_method', 'sbp')
        await state.update_data(amount=amount)
        
        if deposit_method == "stars":
            # Для Stars - используем нативную оплату Telegram Stars
            try:
                stars_amount = int(amount / 1.5)
                if stars_amount < 1:
                    stars_amount = 1

                prices = [
                    LabeledPrice(
                        label=f"Пополнение баланса VPN на {amount}₽",
                        amount=stars_amount
                    )
                ]

                keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=f"Оплатить {stars_amount} XTR",
                            pay=True
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Поддержка",
                            url=f"https://t.me/{ADMIN_USERNAME}",
                            icon_custom_emoji_id="6035117267849583293"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Назад",
                            callback_data="cancel_deposit",
                            icon_custom_emoji_id="5258236805890710909"
                        )
                    ]
                ])

                text = (
                    f"{EMOJI['deposit']} <b>Оплата через Stars</b>\n\n"
                    f"<b>Сумма:</b> {amount}₽ ({stars_amount}⭐)\n"
                    f"<b>Курс:</b> 1⭐ = 1.5₽\n\n"
                    f"<b>Нажмите кнопку ниже для оплаты</b>"
                )

                # Получаем сохраненный menu_message_id из БД
                async with aiosqlite.connect(DB_PATH) as db:
                    async with db.execute("SELECT menu_message_id FROM users WHERE user_id = ?", (message.from_user.id,)) as cur:
                        result = await cur.fetchone()
                        menu_message_id = result[0] if result and result[0] else 0

                # Редактируем сообщение
                if menu_message_id:
                    try:
                        await bot.edit_message_caption(
                            chat_id=message.chat.id,
                            message_id=menu_message_id,
                            caption=text,
                            parse_mode="HTML",
                            reply_markup=keyboard
                        )
                    except Exception:
                        pass

                # Отправляем инвойс через send_invoice
                await bot.send_invoice(
                    chat_id=message.chat.id,
                    title="Пополнение баланса VPN",
                    description=f"Пополнение баланса на {amount}₽ ({stars_amount}⭐)",
                    payload=f"vpn_deposit_{amount}_{stars_amount}",
                    currency="XTR",
                    prices=prices,
                    reply_markup=keyboard
                )

                await state.update_data(deposit_amount=amount, deposit_stars=stars_amount)
                await state.set_state(DepositState.waiting_for_stars_payment)

            except Exception as e:
                logging.exception("Ошибка при создании инвойса Stars")
                await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Ошибка создания платежа")
                await state.clear()
        
        elif deposit_method == "crypto_bot":
            # Для CryptoBot создаем инвойс с mini app
            try:
                usd_amount = round(amount / 92.0, 2)
                
                invoice = await crypto.create_invoice(
                    currency_type="fiat",
                    fiat="USD",
                    amount=usd_amount,
                    description=f"Пополнение баланса VPN на {amount}₽"
                )
                
                keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Оплатить",
                            url=invoice.mini_app_invoice_url,
                            icon_custom_emoji_id="6034834079180921076",
                            style="primary"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Проверить оплату",
                            callback_data=f"check_payment_{invoice.invoice_id}_{amount}",
                            icon_custom_emoji_id="6035115824740572889"
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Отменить",
                            callback_data="cancel_deposit",
                            icon_custom_emoji_id="5258236805890710909"
                        )
                    ]
                ])
                
                text = (
                    f"{EMOJI['deposit']} <b>Оплата криптовалютой</b>\n\n"
                    f"<b>Сумма:</b> {amount}₽ (${usd_amount})\n\n"
                    f"<b>Нажмите кнопку ниже для оплаты</b>"
                )
                
                if await _edit_menu(message.from_user.id, message.chat.id, text, keyboard):
                    return
                
                # Сохраняем ID инвойса для проверки
                await state.update_data(invoice_id=invoice.invoice_id)
                
            except Exception as e:
                logging.exception("Ошибка при создании инвойса")
                await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Ошибка создания платежа")
                await state.clear()
        
        else:
            # Для СБП пока просто сообщение
            await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['info']} Функция пополнения СБП в разработке")
            await state.clear()
        
    except ValueError:
        await _edit_menu(message.from_user.id, message.chat.id, f"{EMOJI['error']} Введите корректную сумму (целое число)")

@dp.callback_query(F.data == "confirm_deposit")
async def callback_confirm_deposit(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    amount = data.get('amount', 0)
    deposit_method = data.get('deposit_method', 'sbp')

    # Если это крипто - создаем инвойс
    if deposit_method in ['crypto_bot', 'crypto_address']:
        try:
            # Конвертируем рубли в доллары для CryptoPay
            usd_amount = round(amount / 92.0, 2)  # Примерный курс

            invoice = await crypto.create_invoice(
                currency_type="fiat",
                fiat="USD",
                amount=usd_amount,
                description=f"Пополнение баланса VPN на {amount}₽"
            )

            # Формируем кнопку оплаты
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Оплатить",
                        url=invoice.bot_invoice_url,
                        icon_custom_emoji_id="6034834079180921076",
                        style="primary"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Проверить оплату",
                        callback_data=f"check_payment_{invoice.invoice_id}_{amount}",
                        icon_custom_emoji_id="6035115824740572889"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="Отменить",
                        callback_data="cancel_deposit",
                        icon_custom_emoji_id="5258236805890710909"
                    )
                ]
            ])

            text = (
                f"{EMOJI['deposit']} <b>Оплата криптовалютой</b>\n\n"
                f"<b>Сумма:</b> {amount}₽ (${usd_amount})\n\n"
                f"<b>Нажмите кнопку ниже для оплаты</b>"
            )

            # Редактируем сообщение
            await callback.message.edit_caption(
                caption=text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

            # Сохраняем ID инвойса в state
            await state.update_data(invoice_id=invoice.invoice_id)

        except Exception as e:
            logging.exception("Ошибка при создании инвойса")
            await callback.answer("Ошибка создания платежа", show_alert=True)
            await state.clear()

    else:
        # Для СБП - пока просто сообщение
        await callback.answer("Функция пополнения СБП в разработке", show_alert=True)
        await state.clear()
        await show_main_menu(callback.message, callback.from_user.id)

@dp.callback_query(F.data.startswith("check_payment_"))
async def callback_check_payment(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    data = callback.data.split("_")
    invoice_id = data[2]
    amount = int(data[3])

    try:
        # Проверяем статус инвойса
        invoice = await crypto.get_invoice(invoice_id)

        if invoice.status == "paid":
            # Оплата прошла успешно
            await callback.message.edit_caption(
                caption=f"{EMOJI['one']} <b>Оплата успешно завершена!</b>\n\nСумма: {amount}₽",
                parse_mode="HTML",
                reply_markup=close_keyboard()
            )

            # Здесь нужно добавить логику пополнения баланса в БД
            # await update_user_balance(callback.from_user.id, amount)

            await state.clear()

        else:
            await callback.answer("Оплата еще не прошла", show_alert=True)

    except Exception as e:
        logging.exception("Ошибка при проверке оплаты")
        await callback.answer("Ошибка проверки оплаты", show_alert=True)

@dp.callback_query(F.data == "cancel_deposit")
async def callback_cancel_deposit(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.clear()
    await show_main_menu(callback.message, callback.from_user.id)

# ===== Обработчики для крипто-пополнения =====
@dp.callback_query(F.data == "deposit_back")
async def callback_deposit_back(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await show_deposit(callback.message, callback.from_user.id, state)

@dp.callback_query(F.data == "deposit_crypto_xrocket")
async def callback_deposit_crypto_xrocket(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Оплата через xRocket в разработке", show_alert=True)

@dp.callback_query(F.data == "deposit_crypto_bot")
async def callback_deposit_crypto_bot(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(DepositState.entering_amount)
    await state.update_data(deposit_method="crypto_bot")
    
    # Редактируем сообщение вместо отправки нового
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_deposit",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['deposit']} <b>Введите сумму пополнения (CryptoBot/xRocket):</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return


@dp.callback_query(F.data == "deposit_crypto_address")
async def callback_deposit_crypto_address(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(DepositState.entering_amount)
    await state.update_data(deposit_method="crypto_address")
    
    # Редактируем сообщение вместо отправки нового
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Отменить",
                callback_data="cancel_deposit",
                icon_custom_emoji_id="5258236805890710909"
            )
        ]
    ])
    
    text = f"{EMOJI['deposit']} <b>Введите сумму пополнения (перевод по адресу):</b>"
    
    if await _edit_menu(callback.from_user.id, callback.message.chat.id, text, keyboard):
        return

# ===== Запуск бота =====
async def check_vpn_invoices():
    while True:
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    'SELECT user_id, invoice_id, period_key, device_count, total_price, message_id FROM vpn_invoices WHERE status = "pending" AND service = "CryptoBot"'
                ) as cursor:
                    pending_invoices = await cursor.fetchall()

            for user_id, invoice_id, period_key, device_count, total_price, message_id in pending_invoices:
                try:
                    invoices_list = await crypto.get_invoices(invoice_ids=str(invoice_id))
                    invoice = next((inv for inv in invoices_list if str(inv.invoice_id) == str(invoice_id)), None)

                    if not invoice:
                        print(f"Invoice {invoice_id} not found")
                        continue

                    status = invoice.status

                    if status == "paid":
                        plan = VPN_PLANS[period_key]
                        duration_days = plan['duration_days']
                        new_vpn_until = int(time.time()) + (duration_days * 86400)

                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                "UPDATE users SET vpn_until = ? WHERE user_id = ?",
                                (new_vpn_until, user_id)
                            )
                            await db.execute(
                                'UPDATE vpn_invoices SET status = ? WHERE invoice_id = ?',
                                (status, invoice_id)
                            )
                            await db.commit()

                        try:
                            await bot.edit_message_caption(
                                chat_id=user_id,
                                message_id=message_id,
                                caption=f"{EMOJI['success']} <b>Подписка успешно активирована!</b>\n\nПериод: {plan['name']}\nУстройства: {device_count}",
                                parse_mode="HTML",
                                reply_markup=close_keyboard()
                            )
                        except Exception as e:
                            print(f"Ошибка редактирования сообщения: {e}")

                    elif status in ['expired', 'cancelled']:
                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                'UPDATE vpn_invoices SET status = ? WHERE invoice_id = ?',
                                (status, invoice_id)
                            )
                            await db.commit()

                        try:
                            await bot.edit_message_caption(
                                chat_id=user_id,
                                message_id=message_id,
                                caption=f"{EMOJI['error']} <b>Срок оплаты истек</b>",
                                parse_mode="HTML",
                                reply_markup=close_keyboard()
                            )
                        except Exception as e:
                            print(f"Ошибка редактирования сообщения: {e}")

                except Exception as e:
                    print(f"Ошибка при проверке инвойса {invoice_id}: {e}")

        except Exception as e:
            print(f"Ошибка при чтении базы данных: {e}")

        await asyncio.sleep(15)

async def set_bot_commands(bot):
    commands = [
        BotCommand(command="start", description="♻️ Перезапустить бота"),
    ]

    await bot.set_my_commands(commands)

async def main():
    await init_db()
    await set_bot_commands(bot)
    asyncio.create_task(check_vpn_invoices())
    print("VPN Bot запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
