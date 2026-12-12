import sqlite3
import requests
import telebot
from telebot import types
import logging

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Токен
bot = telebot.TeleBot('7829607899:AAF-l-LTQmk1EEKG46c3kDfWumbBxkw_LRY')
link_milk = 't.me/MilkGram298_bot'
link_cosmo = '-'
Channel = 't.me/+IiFbYnTpsT8xMjcy'
Reserve = 't.me/+XHFB_EsI3l9hODM1'
ADMIN_ID = 8111703869

# Создаем соединение с базой данных
conn = sqlite3.connect('milkgram_users.db', check_same_thread=False)
cursor = conn.cursor()

# Создаем таблицу users
cursor.execute("""CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    referrer_id INTEGER,
    username TEXT,
    invited_count INTEGER DEFAULT 0,
    balance INTEGER DEFAULT 15,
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
    reward_claimed INTEGER DEFAULT 0
)
""")
conn.commit()

# Создаем таблицу promocodes
cursor.execute("""
CREATE TABLE IF NOT EXISTS promocodes (
    promocode TEXT PRIMARY KEY,
    max_activations INTEGER,
    current_activations INTEGER DEFAULT 0,
    bonus INTEGER,
    promocode_type TEXT
)
""")
conn.commit()

# Создаем таблицу user_promocodes
cursor.execute("""
CREATE TABLE IF NOT EXISTS user_promocodes (
    user_id INTEGER,
    promocode TEXT,
    PRIMARY KEY (user_id, promocode),
    FOREIGN KEY (user_id) REFERENCES users(user_id)
)
""")
conn.commit()

# Таблица videos
cursor.execute("""
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id TEXT UNIQUE
)
""")
conn.commit()

# Таблица photos
cursor.execute("""
CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id TEXT UNIQUE
)
""")
conn.commit()

# Таблица purchases
cursor.execute("""
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    product_id INTEGER,
    purchase_time DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")
conn.commit()

# Таблица links
cursor.execute("""
CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    product_link TEXT NOT NULL
)
""")
conn.commit()



# Функция для проверки, может ли пользователь получать сообщения
def user_can_receive_messages(user_id):
    cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
    return cursor.fetchone() is not None

# Определение клавиатур
def create_main_keyboard(language):
    button_texts = {
        'ru': {
            'links': "🤖 Актуальные боты",
        },
        'en': {
            'links': "🤖 Actually Bots",
        }
    }

    main_keyboard = types.InlineKeyboardMarkup()
    main = types.InlineKeyboardButton(button_texts[language]['links'], callback_data="links_button")
    main_keyboard.add(main)
    return main_keyboard


def create_back_keyboard(language):
    button_texts = {
        'ru': {
            'up': "🔄 Обновить",
            'back': "🔙 Назад",
        },
        'en': {
            'up': "🔄 Update",
            'back': "🔙 Back",
        }
    }

    back_keyboard = types.InlineKeyboardMarkup()
    update_button = types.InlineKeyboardButton(button_texts[language]['up'], callback_data="update_button")
    back_button = types.InlineKeyboardButton(button_texts[language]['back'], callback_data="back_button")
    back_keyboard.add(update_button)
    back_keyboard.add(back_button)
    return back_keyboard


@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id

    if not user_can_receive_messages(user_id):
        logger.info(f"User {user_id} cannot receive messages (possibly blocked the bot).")
        return

    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()

    if result is None:
        cursor.execute("INSERT INTO users (user_id, language) VALUES (?, ?)", (user_id, 'ru'))
        conn.commit()
        current_language = 'ru'
    else:
        current_language = result[0]

    c1 = types.BotCommand(command='start', description='♻️ Перезагрузить бота')
    bot.set_my_commands([c1])
    bot.set_chat_menu_button(message.chat.id, types.MenuButtonCommands('commands'))

    main_keyboard = create_main_keyboard(current_language)
    if current_language == 'ru':
        bot.send_message(message.chat.id,f'<b>🌐 Подключение установлено</b>\n\nОтправьте ваше сообщение, чтобы связаться с администратором\n\n🔮 Хорошего дня!', parse_mode='HTML', reply_markup=main_keyboard)
    else:
        bot.send_message(message.chat.id,f'<b>🌐 Connection is established</b>\n\nSend your message to contact the administrator.\n\n🔮 Have a nice day!',parse_mode='HTML', reply_markup=main_keyboard)


@bot.message_handler(commands=['reply'])
def reply_to_user(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "У вас нет прав для использования этой команды.")
        return

    bot.send_message(message.chat.id, "Введите ID пользователя, которому вы хотите ответить:")
    bot.register_next_step_handler(message, process_user_id)

def process_user_id(message):
    user_id = message.text
    if not user_can_receive_messages(user_id):
        bot.send_message(message.chat.id, "Пользователь не найден или заблокировал бота.")
        return

    bot.send_message(message.chat.id, "Введите текст сообщения для пользователя:")
    bot.register_next_step_handler(message, lambda msg: send_message_to_user(user_id, msg.text))

def send_message_to_user(user_id, message_text):
    bot.send_message(user_id, f"👤 Admin:\n\n{message_text}")
    bot.send_message(ADMIN_ID, "Сообщение отправлено пользователю.")

@bot.callback_query_handler(func=lambda call: call.data == "update_button")
def links_update_callback(call):
    user_id = call.from_user.id

    if not user_can_receive_messages(user_id):
        logger.info(f"User {user_id} cannot receive messages (possibly blocked the bot).")
        return

    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'

    back = create_back_keyboard(current_language)

    if current_language == 'ru':
        text = f"<b>🤖 Актуальные боты\n\nMilk Gram\n{link_milk}\n\nCosmo Gram\n{link_cosmo}\n\n🔗 Актуальные каналы\n\nChannel\n{Channel}\n\nReserve\n{Reserve}\n\n---------------------------------------------------\n\n<code>Ссылки регулярно обновляются\n\nEсли ни одна не работает, зайдите позже</code></b>"
    else:
        text = f"<b>🤖 Actually Bots\n\nMilk Gram\n{link_milk}\n\nCosmo Gram\n{link_cosmo}\n\n🔗 Actually Channels\n\nChannel\n{Channel}\n\nReserve\n{Reserve}\n\n---------------------------------------------------\n\n<code>The links are updated regularly\n\nIf none of them work, come back later</code></b>"

    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=text,parse_mode='HTML', reply_markup=back)

@bot.callback_query_handler(func=lambda call: call.data == "links_button")
def links_button_callback(call):
    user_id = call.from_user.id

    if not user_can_receive_messages(user_id):
        logger.info(f"User {user_id} cannot receive messages (possibly blocked the bot).")
        return

    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'

    back = create_back_keyboard(current_language)

    if current_language == 'ru':
        text = f"<b>🤖 Актуальные боты\n\nMilk Gram\n{link_milk}\n\nCosmo Gram\n{link_cosmo}\n\n🔗 Актуальные каналы\n\nChannel\n{Channel}\n\nReserve\n{Reserve}\n\n---------------------------------------------------\n\n<code>Ссылки регулярно обновляются\n\nEсли ни одна не работает, зайдите позже</code></b>"
    else:
        text = f"<b>🤖 Actually Bots\n\nMilk Gram\n{link_milk}\n\nCosmo Gram\n{link_cosmo}\n\n🔗 Actually Channels\n\nChannel\n{Channel}\n\nReserve\n{Reserve}\n\n---------------------------------------------------\n\n<code>The links are updated regularly\n\nIf none of them work, come back later</code></b>"

    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=text, parse_mode='HTML', reply_markup=back)


@bot.callback_query_handler(func=lambda call: call.data == "back_button")
def back_button_callback(call):
    user_id = call.from_user.id

    if not user_can_receive_messages(user_id):
        logger.info(f"User {user_id} cannot receive messages (possibly blocked the bot).")
        return

    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'

    main_keyboard = create_main_keyboard(current_language)

    if current_language == 'ru':
        text = f'<b>🌐 Подключение установлено</b>\n\nОтправьте ваше сообщение, чтобы связаться с администратором\n\n🔮 Хорошего дня!'
    else:
        text = f'<b>🌐 Connection is established</b>\n\nSend any message to contact the administrator\n\n🔮 Have a nice day!'

    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text=text,
                          parse_mode='HTML', reply_markup=main_keyboard)


@bot.message_handler(content_types=['photo', 'video', 'text', 'document'])
def handle_media(message):
    ADMIN_ID = 8111703869

    user_id = message.from_user.id
    if not user_can_receive_messages(user_id):
        logger.info(f"User {user_id} cannot send messages (possibly blocked the bot).")
        return

    username = message.from_user.username if message.from_user.username else message.from_user.first_name
    original_message_id = message.message_id
    admin_message_header = f"От пользователя @{username}\nID: {user_id}\nMessage ID: {original_message_id}\n\n"

    cursor.execute("SELECT language FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    current_language = result[0] if result else 'ru'

    try:
        back_keyboard = create_back_keyboard(current_language)

        if message.content_type == 'photo':
            file_id = message.photo[-1].file_id
            caption = message.caption if message.caption else ""
            full_message = admin_message_header + caption
            bot.send_photo(ADMIN_ID, file_id, caption=full_message)

        elif message.content_type == 'video':
            file_id = message.video.file_id
            caption = message.caption if message.caption else ""
            full_message = admin_message_header + caption
            bot.send_video(ADMIN_ID, file_id, caption=full_message)

        elif message.content_type == 'text':
            bot.send_message(ADMIN_ID, admin_message_header + message.text)

        elif message.content_type == 'document':
            file_id = message.document.file_id
            caption = message.caption if message.caption else ""
            full_message = admin_message_header + caption
            bot.send_document(ADMIN_ID, file_id, caption=full_message)


    except telebot.apihelper.ApiTelegramException as e:
        if e.error_code == 403:
            logger.info(f"Ошибка 403: Бот был заблокирован пользователем {user_id}")
            cursor.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
            conn.commit()
        else:
            logger.error(f"Telegram API Error: {e}")
    except Exception as e:
        logger.error(f"Непредвиденная ошибка: {e}")


if __name__ == '__main__':
    while True:
        try:
            bot.polling(none_stop=True, interval=0)
        except requests.exceptions.SSLError as e:
            logger.error(f"SSLError: {e}")
            continue
        except Exception as e:
            logger.error(f"An error occurred: {e}")
            continue
