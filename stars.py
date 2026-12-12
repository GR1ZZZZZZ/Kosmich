import asyncio
import sqlite3
import uuid
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery

# --- Настройки ---
SHOP_BOT_TOKEN = "8405739725:AAEDAVkkUy--Wa4TNC-tjDcmmHzOMmEsHu0"
DB_PATH = "C:/python/MilkGram/milkgram_users.db"
ADMIN_USERNAME = "ваш_админ"
BOT_USERNAME = "kinofixshopbot"  # username вашего shop_bot без @

bot = Bot(token=SHOP_BOT_TOKEN)
dp = Dispatcher()

# --- Работа с базой ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS stars_orders (
            invoice_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            stars_price INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def get_order(invoice_id: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, product_name, stars_price, status FROM stars_orders WHERE invoice_id = ?", (invoice_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def update_order_status(invoice_id: str, status: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE stars_orders SET status = ? WHERE invoice_id = ?", (status, invoice_id))
    conn.commit()
    conn.close()

async def create_order(invoice_id: str, user_id: int, product_name: str, stars_price: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR IGNORE INTO stars_orders(invoice_id, user_id, product_name, stars_price, status)
        VALUES (?, ?, ?, ?, 'pending')
    """, (invoice_id, user_id, product_name, stars_price))
    conn.commit()
    conn.close()

# --- Создание инвойса TG Stars ---
def build_invoice_text(product_name: str, stars_price: int, invoice_id: str) -> str:
    return (
        f"🛒 Товар: {product_name}\n"
        f"⭐ Стоимость: {stars_price} XTR\n\n"
        f"Для оплаты используйте кнопку ниже.\n"
        f"После оплаты обязательно уведомите администратора: @{ADMIN_USERNAME}\n"
        f"ID заказа: {invoice_id}"
    )

def build_invoice_keyboard(invoice_id: str) -> InlineKeyboardMarkup:
    url = f"https://t.me/{BOT_USERNAME}?start=pay_{invoice_id}"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💫 Оплатить XTR", url=url)]
    ])

# --- Команда /start ---
@dp.message(Command("start"))
async def start(message: types.Message):
    parts = message.text.split()
    invoice_id = None
    if len(parts) > 1 and parts[1].startswith("pay_"):
        invoice_id = parts[1][4:]  # убираем "pay_"

    if not invoice_id:
        await message.reply("Нет ордера для оплаты. Ссылка некорректна.")
        return

    order = get_order(invoice_id)
    if not order:
        await message.reply("Инвойс не найден.")
        return

    user_id, product_name, stars_price, status = order
    if status != "pending":
        await message.reply(f"Инвойс уже обработан. Статус: {status}")
        return

    invoice_text = build_invoice_text(product_name, stars_price, invoice_id)
    keyboard = build_invoice_keyboard(invoice_id)
    await message.reply(invoice_text, reply_markup=keyboard)

# --- Callback для имитации списания TG Stars ---
@dp.callback_query(lambda c: c.data.startswith("pay_"))
async def pay_callback(call: CallbackQuery):
    invoice_id = call.data.split("_")[1]

    order = get_order(invoice_id)
    if not order:
        await call.message.edit_text("Инвойс не найден.")
        return

    user_id, product_name, stars_price, status = order
    if status != "pending":
        await call.message.edit_text(f"Инвойс уже обработан. Статус: {status}")
        return

    # 🔹 Здесь подключаем реальный TG Stars API для списания XTR
    # result = await tgstars_pay(user_id, stars_price)
    result = True  # для теста считаем, что оплата успешна

    if result:
        update_order_status(invoice_id, "paid")
        await call.message.edit_text(
            f"✅ Оплата успешна!\n"
            f"Товар: {product_name}\n⭐ {stars_price} XTR\n\n"
            f"Администратор уведомлён."
        )
    else:
        await call.message.edit_text("❌ Ошибка при обработке платежа. Попробуйте позже.")

# --- Команда проверки инвойса ---
@dp.message(Command("check_invoice"))
async def check_invoice(message: types.Message):
    parts = message.text.split()
    if len(parts) != 2:
        await message.reply("Используй: /check_invoice <invoice_id>")
        return

    invoice_id = parts[1]
    order = get_order(invoice_id)
    if not order:
        await message.reply("Инвойс не найден.")
        return

    user_id, product_name, stars_price, status = order
    await message.reply(
        f"Инвойс: {invoice_id}\n"
        f"Товар: {product_name}\n"
        f"⭐ Стоимость: {stars_price} XTR\n"
        f"Статус: {status}"
    )

# --- Инициализация ---
if __name__ == "__main__":
    init_db()
    asyncio.run(dp.start_polling(bot))
