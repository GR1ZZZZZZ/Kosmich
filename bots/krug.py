import asyncio
import aiohttp
import aiosqlite
import hashlib
import html
import json
import logging
import random
import re
import os
import sys
import time
import uuid
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Load environment variables from .env file
def _load_env_fallback(env_path: Path):
    """Fallback .env loader without python-dotenv dependency."""
    if not env_path.exists():
        return
    with open(env_path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' in line:
                key, _, value = line.partition('=')
                os.environ.setdefault(key.strip(), value.strip())

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
try:
    from dotenv import load_dotenv
    load_dotenv(_ENV_PATH)
except ImportError:
    _load_env_fallback(_ENV_PATH)
from aiogram.client.session.aiohttp import AiohttpSession
from aiohttp_socks import ProxyConnector
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.filters.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.middleware import BaseMiddleware
from aiogram.fsm.storage.base import BaseStorage
from aiogram.types import InputRichMessage,  Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, BotCommand, CopyTextButton, InputMediaPhoto, ReplyParameters, ChatMemberUpdated, LabeledPrice, PreCheckoutQuery, FSInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram import types
from sponsors_core import SponsorIntegration
from sponsors_core.stats import piarflow_metrics, local_metrics, pool_metrics, sponsors_earned, sponsor_task_counts_detail, sponsor_task_counts_all, user_sponsor_stats
from sponsors_core.config import SERVICES
from sponsors_core.db import get_penalty_metrics
from sponsors_core import db as sponsors_core_db
from sponsors_core import penalty as sponsor_penalty
from sponsors_core import own as own_core
from sponsors_core import gate as sponsor_gate
from sponsors_core import detect as sponsor_detect
from sponsors_core.adapters import linkni as sponsor_linkni
from sponsors_core.models import Sponsor, SubscriptionEvent
import asyncio


class LazyProxyAiohttpSession(AiohttpSession):
    """AiohttpSession that creates ProxyConnector lazily on first use."""
    
    def __init__(self, proxy_url: str):
        self._proxy_url = proxy_url
        self._connector = None
        super().__init__(proxy=None)  # Don't let parent setup proxy
    
    def _create_connector(self):
        if self._connector is None:
            self._connector = ProxyConnector.from_url(
                self._proxy_url,
                ssl=False,
                limit=100,
                limit_per_host=30,
                rdns=True,
            )
        return self._connector
    
    async def create_session(self):
        # Create the connector once, then reuse it
        connector = self._create_connector()
        if self._should_reset_connector:
            await self.close()
        
        if self._session is None or self._session.closed:
            from aiohttp import ClientSession
            from aiogram.client.session.aiohttp import USER_AGENT, SERVER_SOFTWARE
            from aiogram import __version__
            self._session = ClientSession(
                connector=connector,
                headers={
                    USER_AGENT: f"{SERVER_SOFTWARE} aiogram/{__version__}",
                },
            )
            self._should_reset_connector = False
        
        return self._session

# Load .env
from dotenv import load_dotenv
load_dotenv()

# Database path - configurable via env for Amvera
DB_PATH = Path(os.getenv("DB_PATH_KRUG", "data/krug_users.db"))

def get_db_path() -> str:
    """Get absolute path to database file"""
    return str(DB_PATH)

PRE_W = 56


def _pre_w(s: str) -> int:
    """Видимая ширина строки в <pre>: широкие символы/emoji = 2."""
    import re
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
               for c in re.sub(r"<[^>]+>", "", s))


_ADMIN_TITLE_EMOJI = {
    "\U0001f465": "user", "\U0001f4b0": "money", "\U0001f3ae": "circle",
    "\U0001f381": "gift", "\U0001f39f": "tasks", "\U0001f4cb": "tasks",
    "\U0001f310": "globe", "\U0001f4ca": "stats", "\U0001f4c8": "stats",
    "\U0001f3c6": "rating", "\U0001f4b3": "buy", "\U0001f4b8": "withdraw",
    "\U0001f525": "fire1", "\u2b50": "stars", "\U0001f48e": "premium_tag",
    "\u2699\ufe0f": "settings", "\u2699": "settings", "\U0001f517": "invite",
    "\U0001f4bc": "wallet", "\U0001f4dd": "note",
}


def _admin_title(title: str) -> str:
    for emo, key in _ADMIN_TITLE_EMOJI.items():
        if emo in title:
            return title.replace(emo, EMOJI.get(key, emo), 1)
    return title


def fmt_pre_row(label: str, value: str) -> str:
    return _adm_row(label, value)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN_KRUG", "9276346814:AAF4dE9NjHlQE2LWEcfDjAwIYEUHvOwNadA")

PROXY_URL = os.getenv("PROXY_URL", "")

if PROXY_URL and PROXY_URL.startswith("socks5://"):
    session = LazyProxyAiohttpSession(PROXY_URL)
elif PROXY_URL:
    session = AiohttpSession(proxy=PROXY_URL)
else:
    session = AiohttpSession()

bot = Bot(token=TELEGRAM_BOT_TOKEN, session=session)


def _adm_d(delta) -> str:
    if delta in (None, "", 0, "0"):
        return ""
    s = str(delta).strip().strip("()").replace(" ", "")
    try:
        v = int(float(s))
    except (TypeError, ValueError):
        return ""
    if v > 0:
        return f" <i>+{v}</i>"
    if v < 0:
        return f" <i>{v}</i>"
    return ""


_ADM_BTN_EMOJI = re.compile(r'^[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\s]+')


def _adm_btn(t: str) -> str:
    return _ADM_BTN_EMOJI.sub('', t or '', count=1)


def _adm_row(label: str, value: str, delta: str = "") -> str:
    label = (label or "").replace("\n", " ")
    val = (value or "").strip().replace("\n", " ")
    if not val:
        return f'<tr><td colspan="2">{label}</td></tr>'
    return f'<tr><td>{label}</td><td align="right"><b>{val}</b>{_adm_d(delta)}</td></tr>'


def _adm_sec(title: str, delta: str, rows: list) -> str:
    head = f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    return head + '<table striped compact>' + "".join(r for r in rows if r) + "</table>"


def _install_rich(bot: Bot) -> None:
    _send = bot.send_message
    _edit = bot.edit_message_text

    async def send_message(chat_id, text=None, *args, **kwargs):
        if isinstance(text, str) and "<table" in text:
            for k in ("parse_mode", "entities", "link_preview_options", "disable_web_page_preview",
                      "receiver_user_id", "reply_to_message_id", "callback_query_id", "allow_sending_without_reply"):
                kwargs.pop(k, None)
            return await bot.send_rich_message(chat_id, InputRichMessage(html=text), *args, **kwargs)
        return await _send(chat_id, text, *args, **kwargs)

    async def edit_message_text(text=None, *args, **kwargs):
        if isinstance(text, str) and "<table" in text:
            for k in ("parse_mode", "entities", "link_preview_options"):
                kwargs.pop(k, None)
            kwargs["rich_message"] = InputRichMessage(html=text)
            return await _edit(None, *args, **kwargs)
        return await _edit(text, *args, **kwargs)

    bot.send_message = send_message
    bot.edit_message_text = edit_message_text

_install_rich(bot)

class SqliteFSMStorage(BaseStorage):
    def __init__(self, db_path):
        self._db = str(db_path)

    async def set_state(self, key, state=None):
        state_val = state.state if isinstance(state, State) else state
        async with aiosqlite.connect(self._db) as db:
            await db.execute(
                "INSERT INTO fsm_states (bot_id, chat_id, user_id, state, data) VALUES (?,?,?,?,?) "
                "ON CONFLICT(bot_id, chat_id, user_id) DO UPDATE SET state=excluded.state",
                (key.bot_id, key.chat_id, key.user_id, state_val, "{}"))
            await db.commit()

    async def get_state(self, key):
        async with aiosqlite.connect(self._db) as db:
            cur = await db.execute(
                "SELECT state FROM fsm_states WHERE bot_id=? AND chat_id=? AND user_id=?",
                (key.bot_id, key.chat_id, key.user_id))
            row = await cur.fetchone()
            return row[0] if row else None

    async def set_data(self, key, data):
        async with aiosqlite.connect(self._db) as db:
            await db.execute(
                "INSERT INTO fsm_states (bot_id, chat_id, user_id, state, data) VALUES (?,?,?,?,?) "
                "ON CONFLICT(bot_id, chat_id, user_id) DO UPDATE SET data=excluded.data",
                (key.bot_id, key.chat_id, key.user_id, None, json.dumps(data, ensure_ascii=False)))
            await db.commit()

    async def get_data(self, key):
        async with aiosqlite.connect(self._db) as db:
            cur = await db.execute(
                "SELECT data FROM fsm_states WHERE bot_id=? AND chat_id=? AND user_id=?",
                (key.bot_id, key.chat_id, key.user_id))
            row = await cur.fetchone()
            return json.loads(row[0]) if row and row[0] else {}

    async def close(self):
        pass

dp = Dispatcher(storage=SqliteFSMStorage(DB_PATH))

ADMIN_ID = int(os.getenv("ADMIN_ID", "8564635772"))
REQUIRED_CHANNEL_ID = int(os.getenv("REQUIRED_CHANNEL_ID", "-1003751786325"))
REQUIRED_CHANNEL_URL = os.getenv("REQUIRED_CHANNEL_URL", "https://t.me/SharkW1nNews")
BOT_USERNAME = os.getenv("BOT_USERNAME_KRUG", "KRUG_rebot")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

WEBHOOK_BASE_URL = os.getenv("WEBHOOK_BASE_URL", "https://plastic-mantra-bunkbed.ngrok-free.dev")
PIARFLOW_BOT_ID = int(os.getenv("PIARFLOW_BOT_ID_KRUG", "9276346814"))

# SponsorIntegration instance
sponsor_integration = SponsorIntegration(
    bot_name='krug',
    webhook_base_url=WEBHOOK_BASE_URL,
    piarflow_bot_id=PIARFLOW_BOT_ID,
    proxy=PROXY_URL
)

# ============================================================
# Video Storage Constants
# ============================================================
VIDEO_DIR = Path("C:/python/MilkGram/PROJECTS/krug/videos")
VIDEO_DIR.mkdir(parents=True, exist_ok=True)

# ============================================================
# Helper Functions for Video Storage
# ============================================================
async def save_circle_video(user_id: int, video_file_id: str) -> tuple[str, str]:
    """Save video locally and return (circle_id, local_file_path)"""
    circle_id = str(uuid.uuid4())
    file = await bot.get_file(video_file_id)
    file_bytes = await bot.download_file(file.file_path)
    filename = f"{uuid.uuid4().hex}.mp4"
    video_path = VIDEO_DIR / str(user_id) / filename
    video_path.parent.mkdir(parents=True, exist_ok=True)
    video_path.write_bytes(file_bytes.read() if hasattr(file_bytes, 'read') else file_bytes)
    return circle_id, str(video_path)

async def get_circle_video_path(circle_id: str) -> str | None:
    """Get local video path for a circle"""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT author_id, filename FROM circles WHERE id = ?", (circle_id,))
        row = await cursor.fetchone()
        if row:
            author_id, filename = row
            return f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}/{filename}"
        return None

async def send_circle_video(bot: Bot, chat_id: int, circle_id: str, user_id: int = None, reply_markup=None, **kwargs):
    """Send circle video with file_id fallback to local file, saves active_msg_id if user_id provided"""
    # Try to get cached file_id first
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT cached_file_id, author_id, filename FROM circles WHERE id = ?", (circle_id,))
        row = await cursor.fetchone()
    
    if not row:
        return False
    
    cached_file_id, author_id, filename = row
    
    # Try using cached file_id first
    if cached_file_id:
        try:
            msg = await bot.send_video_note(chat_id, video_note=cached_file_id, reply_markup=reply_markup, **kwargs)
            if user_id:
                async with aiosqlite.connect(get_db_path()) as db:
                    await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (msg.message_id, user_id))
                    await db.commit()
            return True
        except Exception:
            pass  # Fall back to local file
    
    # Fallback to local file
    filepath = f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}/{filename}"
    try:
        msg = await bot.send_video_note(chat_id, video_note=FSInputFile(filepath), reply_markup=reply_markup, **kwargs)
        if user_id:
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (msg.message_id, user_id))
                await db.commit()
        return True
    except Exception as e:
        print(f"Error sending circle video: {e}")
        return False


async def _edit_or_resend_video(callback: CallbackQuery, circle_id: str, reply_markup=None, user_id: int = None, **kwargs) -> bool:
    """Try to edit message with new video, if fails - delete and send new."""
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    
    try:
        async with aiosqlite.connect(get_db_path()) as db:
            cursor = await db.execute(
                "SELECT cached_file_id, author_id, filename FROM circles WHERE id = ?", (circle_id,))
            row = await cursor.fetchone()
        
        if not row:
            return False
        
        cached_file_id, author_id, filename = row
        
        if cached_file_id:
            await bot.edit_message_media(
                media=InputMediaVideo(media=cached_file_id),
                chat_id=callback.message.chat.id,
                message_id=callback.message.message_id,
                reply_markup=reply_markup)
            if user_id:
                async with aiosqlite.connect(get_db_path()) as db:
                    await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (callback.message.message_id, user_id))
                    await db.commit()
            return True
        
        # Fallback to local file - can't edit with local file easily, need resend
        raise Exception("No cached file_id")
        
    except Exception as e:
        print(f"edit video failed: {e}")
        try:
            await bot.delete_message(chat_id, callback.message.message_id)
        except Exception:
            pass
        
        # Resend new video
        try:
            return await send_circle_video(bot, callback.message.chat.id, circle_id, user_id, reply_markup)
        except Exception as e2:
            print(f"resend video failed: {e2}")
            return False


async def send_circle_video(bot: Bot, chat_id: int, circle_id: str, user_id: int = None, reply_markup=None, **kwargs):
    """Send circle video with file_id fallback to local file, saves active_msg_id if user_id provided"""
    # Try to get cached file_id first
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT cached_file_id, author_id, filename FROM circles WHERE id = ?", (circle_id,))
        row = await cursor.fetchone()
    
    if not row:
        return False
    
    cached_file_id, author_id, filename = row
    
    # Try using cached file_id first
    if cached_file_id:
        try:
            msg = await bot.send_video_note(chat_id, video_note=cached_file_id, reply_markup=reply_markup, **kwargs)
            if user_id:
                async with aiosqlite.connect(get_db_path()) as db:
                    await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (msg.message_id, user_id))
                    await db.commit()
            return True
        except Exception:
            pass  # Fall back to local file
    
    # Fallback to local file
    filepath = f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}/{filename}"
    try:
        msg = await bot.send_video_note(chat_id, video_note=FSInputFile(filepath), reply_markup=reply_markup, **kwargs)
        if user_id:
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (msg.message_id, user_id))
                await db.commit()
        return True
    except Exception as e:
        print(f"Error sending circle video: {e}")
        return False

CRYPTOBOT_TOKEN = "678562:AAxBQqkOOaDEPVXPMADh8yUbKcY1Vcb5AnF"
XROCKET_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhcHBJZCI6IjMwOTc4OCIsImp0aSI6ImFwcDozMDk3ODg6OWM4NmYzYzMtNWZjMC00ZjZlLTg3ZDktODA4YjhmNGFjNGNhIiwiaWF0IjoxNzk0Nzg3MDIwfQ.n4IoR3QAvsq_xm5_ygvNTnVGcHCLhKL_Pkm2X4kbeZ0"
XROCKET_API_URL = "https://pay.api.xrocket.exchange"
CHECK_INTERVAL = 7        # период проверки инвойсов, сек
INVOICE_TTL = 15 * 60     # срок жизни инвойса, сек (15 минут)
COINS_PER_USDT = 190  # курс: сколько монет за 1 USDT (2 монеты = 1₽, 1 USDT ≈ 95₽ — подстрой)
STARS_COINS_PER_STAR = 0.5  # 1 монета = 2 звезды

# Rate cache for USDT-RUB from CryptoBot
USDT_RUB_RATE_CACHE = {"rate": None, "ts": 0}

PREMIUM_TIERS = {
    "lite": {"name": "LITE", "daily": 80, "views": 100, "protect": True, "upload_limit": 10, "emoji": "fire1",
             "perks": [
                 "perk_view_all",
                 "perk_daily_views"
             ]},
    "premium": {"name": "PRIME", "daily": 100, "views": 250, "protect": True, "upload_limit": 25, "emoji": "fire2",
                "perks": [
                     "perk_view_all",
                     "perk_daily_views",
                     "perk_no_ads"
                 ]},
    "max": {"name": "MAX", "daily": 150, "views": 500, "protect": False, "upload_limit": 50, "emoji": "fire3",
            "perks": [
                "perk_view_all",
                "perk_daily_views",
                "perk_forward",
                "perk_download",
                "perk_no_ads"
            ]},
    }

EMOJI = {
    "profile": '<tg-emoji emoji-id="6032693626394382504">⭐️</tg-emoji>',
    "balance": '<tg-emoji emoji-id="5258204546391351475">⭐️</tg-emoji>',
    "setting": '<tg-emoji emoji-id="5341715473882955310">⭐️</tg-emoji>',
    "coin": '<tg-emoji emoji-id="5199552030615558774">🪙</tg-emoji>',
    "girl": '<tg-emoji emoji-id="5834515786588229330">👧</tg-emoji>',
    "boy": '<tg-emoji emoji-id="6039789346159070623">👦</tg-emoji>',
    "any": '<tg-emoji emoji-id="6032609071373226027">⚧</tg-emoji>',
    "gift": '<tg-emoji emoji-id="6032644646587338669">🎁</tg-emoji>',
    "premium_tag": '<tg-emoji emoji-id="5890925363067886150">💎</tg-emoji>',
    "ref_bonus": '<tg-emoji emoji-id="5258362837411045098">🎉</tg-emoji>',
    "right": '<tg-emoji emoji-id="5193191330079062069">👦</tg-emoji>',
    "rules": '<tg-emoji emoji-id="5258503720928288433">👦</tg-emoji>',
    "boy_emoji": '<tg-emoji emoji-id="6039789346159070623">👦</tg-emoji>',
    "completed": '<tg-emoji emoji-id="5357069174512303778">👦</tg-emoji>',
    "premium_active": '<tg-emoji emoji-id="6028338546736107668">💎</tg-emoji>',
    "premium_none": '<tg-emoji emoji-id="5767199127775481841">💎</tg-emoji>',
    "eye": '<tg-emoji emoji-id="5258508428212445001">👁</tg-emoji>',
    "note": '<tg-emoji emoji-id="5348573222394703417">📝</tg-emoji>',
    "user": '<tg-emoji emoji-id="5258011929993026890">👤</tg-emoji>',
    "add": '<tg-emoji emoji-id="5841719945687208823">➕</tg-emoji>',
    "shop": '<tg-emoji emoji-id="5280769763398671636">🛍</tg-emoji>',
    "invite": '<tg-emoji emoji-id="5258513401784573443">🔗</tg-emoji>',
    "circle": '<tg-emoji emoji-id="6030506650522096180">🎬</tg-emoji>',
    "buy": '<tg-emoji emoji-id="5258336354642697821">💳</tg-emoji>',
    "author": '<tg-emoji emoji-id="6032594876506312598">👤</tg-emoji>',
    "money": '<tg-emoji emoji-id="5197423762651226991">💰</tg-emoji>',
    "fire1": '<tg-emoji emoji-id="5317053114539324216">🔥</tg-emoji>',
    "fire2": '<tg-emoji emoji-id="5316521079760498358">🔥</tg-emoji>',
    "fire3": '<tg-emoji emoji-id="5318868545675736169">🔥</tg-emoji>',
    "notify_on": '<tg-emoji emoji-id="5260325873688518261">🔔</tg-emoji>',
    "notify_off": '<tg-emoji emoji-id="5258267368877989660">🔕</tg-emoji>',
    "referals": '<tg-emoji emoji-id="6032609071373226027">👥</tg-emoji>',
    "ru": '🇷🇺',
    "en": '🇬🇧',
    "earn_promo": '<tg-emoji emoji-id="5255981634527704754">⭐️</tg-emoji>',
    "earn_arrow": '<tg-emoji emoji-id="5231102735817918643">⭐️</tg-emoji>',
    "pay_id": '<tg-emoji emoji-id="5253959125838090076">🆔</tg-emoji>',
    "timer_info": '<tg-emoji emoji-id="5258503720928288433">ℹ️</tg-emoji>',
    "profile_emoji": '<tg-emoji emoji-id="6032693626394382504">⭐️</tg-emoji>',
    "emoji_18": '<tg-emoji emoji-id="6030506650522096180">⭐️</tg-emoji>',
    "emoji_question": '<tg-emoji emoji-id="6030848053177486888">⭐️</tg-emoji>',
    "emoji_money": '<tg-emoji emoji-id="5440457429147997980">⭐️</tg-emoji>',
    "emoji_star": '<tg-emoji emoji-id="5433623560654441414">⭐️</tg-emoji>',
    "emoji_card": '<tg-emoji emoji-id="5363972466857252756">⭐️</tg-emoji>',
    "emoji_crypto": '<tg-emoji emoji-id="5406612507034948020">💎</tg-emoji>',
    "emoji_crypto_usdt": '<tg-emoji emoji-id="5406841020769936275">💎</tg-emoji>',
    "emoji_xrocket": '<tg-emoji emoji-id="5415897719522744378">🚀</tg-emoji>',
    "deposit": '<tg-emoji emoji-id="5258336354642697821">💳</tg-emoji>',
    "stars": '<tg-emoji emoji-id="5433623560654441414">⭐</tg-emoji>',
    "total": '<tg-emoji emoji-id="5778145208411624388">📊</tg-emoji>',
    "coin_rub": '<tg-emoji emoji-id="5199552030615558774">💰</tg-emoji>',
    "starsgold": '<tg-emoji emoji-id="5433623560654441414">⭐</tg-emoji>',
    "winrate": '<tg-emoji emoji-id="5317053114539324216">🔥</tg-emoji>',
    "dollar": '<tg-emoji emoji-id="5197423762651226991">💵</tg-emoji>',
    "emoji_check": '<tg-emoji emoji-id="5774022692642492953">✅</tg-emoji>',
    "girl_emoji": '<tg-emoji emoji-id="6028435952299413210">👧</tg-emoji>',
    "rating": '<tg-emoji emoji-id="6034923938486684992">⭐</tg-emoji>',
    "like": '<tg-emoji emoji-id="6041720006973067267">👍</tg-emoji>',
    "dislike": '<tg-emoji emoji-id="6041716699848249286">👎</tg-emoji>',
    "dm_label": '<tg-emoji emoji-id="5927118708873892465">💬</tg-emoji>',
    "dm": '<tg-emoji emoji-id="5927118708873892465">💬</tg-emoji>',
    "referals": '<tg-emoji emoji-id="6032609071373226027">👥</tg-emoji>',
    "refs": '<tg-emoji emoji-id="6032609071373226027">👥</tg-emoji>',
    "tasks_title": '<tg-emoji emoji-id="6007983438294949171">📋</tg-emoji>',
    "tasks": '<tg-emoji emoji-id="6007983438294949171">📋</tg-emoji>',
    "sub_lock": '<tg-emoji emoji-id="5891184096192763888">🔒</tg-emoji>',
    "lock": '<tg-emoji emoji-id="5891184096192763888">🔒</tg-emoji>',
    "globe": '<tg-emoji emoji-id="5409181322679706928">🌐</tg-emoji>',
    "check": '<tg-emoji emoji-id="5774022692642492953">✅</tg-emoji>',
    "edit": '<tg-emoji emoji-id="5774022692642492953">✏️</tg-emoji>',
	"cross": '<tg-emoji emoji-id="5774077015388852135">❌</tg-emoji>',
	"calendar": '<tg-emoji emoji-id="6037083366438737901">📅</tg-emoji>',
	"timer": '<tg-emoji emoji-id="5258419835922030550">⏳</tg-emoji>',
    "ad_off_title": '<tg-emoji emoji-id="5298988357538328017">📵</tg-emoji>',
    "ad_off_info": '<tg-emoji emoji-id="5257965174979042426">✍️</tg-emoji>',
    "ad_off_bonus": '<tg-emoji emoji-id="5204136981218495781">🎁</tg-emoji>',
	"stats": '<tg-emoji emoji-id="5778145208411624388">📊</tg-emoji>',
	"check_close": '<tg-emoji emoji-id="5774077015388852135">❌</tg-emoji>',
    "sub_lock": '<tg-emoji emoji-id="5891184096192763888">🔒</tg-emoji>',
    "sub_hint": '<tg-emoji emoji-id="5231102735817918643">💡</tg-emoji>',
    "check_btn": '<tg-emoji emoji-id="5938252440926163756">✅</tg-emoji>',
    "sub_click": '<tg-emoji emoji-id="5274008024585871702">👆</tg-emoji>',
    "broadcast": '<tg-emoji emoji-id="5890925363067886150">📢</tg-emoji>',
    "ban": '<tg-emoji emoji-id="5774077015388852135">🚫</tg-emoji>',
    "search": '<tg-emoji emoji-id="6030506650522096180">🔍</tg-emoji>',
    "purchases": '<tg-emoji emoji-id="5805550320985578625">🛍</tg-emoji>',
    "wallet": '<tg-emoji emoji-id="5258204546391351475">💰</tg-emoji>',
    "back": '<tg-emoji emoji-id="5258236805890710909">⬅️</tg-emoji>',
    "settings": '<tg-emoji emoji-id="5341715473882955310">⚙️</tg-emoji>',
    "referral_link": '<tg-emoji emoji-id="5260730055880876557">🔗</tg-emoji>',
    "referral_title": '<tg-emoji emoji-id="6032609071373226027">👥</tg-emoji>',
    "referral_count": '<tg-emoji emoji-id="6032609071373226027">👥</tg-emoji>',
    "lang_globe": '<tg-emoji emoji-id="5409181322679706928">🌐</tg-emoji>',
    "profile_title": '<tg-emoji emoji-id="6041685260687642937">📝</tg-emoji>',
    "profile_photo_prompt": '<tg-emoji emoji-id="5258254475386167466">🖼</tg-emoji>',
    "profile_desc_prompt": '<tg-emoji emoji-id="5257965174979042426">✍️</tg-emoji>',
    # Daily tasks emojis
    "tasks_title": '<tg-emoji emoji-id="6007983438294949171">📋</tg-emoji>',
    "tasks_refresh": '<tg-emoji emoji-id="5228788444230071758">⏱</tg-emoji>',
    "tasks_unchecked": '<tg-emoji emoji-id="5260342697075416641">⬜</tg-emoji>',
    "tasks_checked": '<tg-emoji emoji-id="5260416304224936047">✅</tg-emoji>',
    "tasks_footer": '<tg-emoji emoji-id="6037175527846975726">🎯</tg-emoji>',
    # Tab emojis
    "tab_tasks": '<tg-emoji emoji-id="5938492039971737551">📋</tg-emoji>',
    "tab_sponsors": '<tg-emoji emoji-id="6041919344995209164">👥</tg-emoji>',
    # Withdraw button emoji
    "withdraw": '<tg-emoji emoji-id="6032644646587338669">💸</tg-emoji>',
    # Daily tasks redesign emojis
    "special_reward": '<tg-emoji emoji-id="5278467510604160626">🎁</tg-emoji>',
    "emoji_special_reward": '<tg-emoji emoji-id="5278467510604160626">🎁</tg-emoji>',
    "task_condition": '<tg-emoji emoji-id="5258474669769497337">⚙️</tg-emoji>',
    "progress_icon": '<tg-emoji emoji-id="5258474669769497337">⚙️</tg-emoji>',
    "info": '<tg-emoji emoji-id="5258503720928288433">ℹ️</tg-emoji>',
    # Progress bar emojis
    "pb_start": '<tg-emoji emoji-id="6190715854150177312">🔹</tg-emoji>',
    "pb_mid_empty": '<tg-emoji emoji-id="5204187734847030429">⬜</tg-emoji>',
    "pb_mid_half": '<tg-emoji emoji-id="6197389447349145286">🌓</tg-emoji>',
    "pb_mid_full": '<tg-emoji emoji-id="6188183270849516093">🟩</tg-emoji>',
    "pb_end_empty": '<tg-emoji emoji-id="5204094160394554517">⚪</tg-emoji>',
    "pb_end_half": '<tg-emoji emoji-id="6192457922950205514">🌓</tg-emoji>',
    "pb_end_full": '<tg-emoji emoji-id="6190211745248710668">🏆</tg-emoji>',
    # Ad message emojis (shown after every 3 views)
    "ad_warning": '<tg-emoji emoji-id="5337260982911655617">📢</tg-emoji>',
    "ad_info": '<tg-emoji emoji-id="6007983438294949171">📋</tg-emoji>',
    "ad_premium": '<tg-emoji emoji-id="5260249440450520061">💎</tg-emoji>',
    "net": '<tg-emoji emoji-id="5841692565270697088">⭐️</tg-emoji>',
# Main title emoji
    "circles_18": '<tg-emoji emoji-id="5190451544671168671">🔞</tg-emoji>',
    "menu": '<tg-emoji emoji-id="5280769763398671636">🛍</tg-emoji>',
    "right": '<tg-emoji emoji-id="5193191330079062069">👉</tg-emoji>',
    # Language button emojis
    "lang_ru": '<tg-emoji emoji-id="5449408995691341691">🇷🇺</tg-emoji>',
    "lang_en": '<tg-emoji emoji-id="5202196682497859879">🇬🇧</tg-emoji>',
}

def emoji_id(key: str) -> str:
    """Extract numeric emoji ID from EMOJI dict entry"""
    import re
    match = re.search(r'emoji-id="(\d+)"', EMOJI.get(key, ''))
    return match.group(1) if match else ''

TEXTS = {
    "ru": {
        "main_title": "{emoji_circles_18} Кружочки 18+",
        "balance": "Баланс",
        "feed_label": "Лента",
        "buttons_bottom": "Кнопки внизу",
        "btn_watch": "Смотреть кружки",
        "btn_profiles": "Анкеты",
	    "btn_pro": "Задания",
        "btn_shop": "Магазин",
        "btn_profile": "Профиль",
        "btn_more": "Ещё",
        "profile_title": "Профиль — {name}",
        "wallet_balance": "Баланс",
        "premium": "Премиум",
        "viewed_circles": "Просмотрено кружков",
        "viewed_authors": "Просмотрено авторов",
        "earn_text": "{emoji_earn_promo} Хочешь зарабатывать в Кружочке — жми «Профиль автора» {emoji_earn_arrow}",
        "btn_add_balance": "Пополнить баланс",
        "btn_invite": "Пригласить друга",
        "btn_my_circles": "Мои кружки",
        "btn_my_purchases": "Мои покупки",
        "btn_author_profile": "Профиль автора",
        "btn_back": "Назад",
        "btn_details": "Подробнее",
        "shop_title": "Магазин",
        "shop_subtitle": "Введите свою сумму, или выберите пак ниже",
        "shop_rate": "1 {coin} = 2₽, минимум 10 {coin}",
        "shop_balance": "Баланс: {balance} {coin}",
        "tab_balance": "Баланс",
        "tab_premium": "Премиум",
        "premium_choose": "Выберите тип подписки:",
        "premium_lite": "Lite",
        "premium_lite_desc": [
            "Бесплатный просмотр всех кружков",
            "До 100 кружков в день бесплатно"
        ],
        "premium_premium": "Premium",
        "premium_premium_desc": [
            "Бесплатный просмотр всех кружков",
            "До 250 кружков в день бесплатно",
            "Пересылка кружков"
        ],
        "premium_max": "MAX",
        "premium_max_desc": [
            "Бесплатный просмотр всех кружков",
            "До 500 кружков в день бесплатно",
            "Пересылка кружков",
            "Скачивание кружков",
            "Лимит загрузки кружков до 50 в день"
        ],
        "sub_lite_btn": "Подписка Liteㆍ80/день",
        "sub_premium_btn": "Подписка Premiumㆍ100/день",
        "sub_max_btn": "Подписка MAXㆍ150/день",
        "feed_settings_title": "Лента",
        "feed_current": "Сейчас показываю: {emoji} {label}",
        "feed_choose": "Выбери, какие кружочки хочешь смотреть",
        "feed_girl_btn": "Женские",
        "feed_any_btn": "Любые",
        "feed_boy_btn": "Мужские",
        "more_title": "Что открыть?",
        "btn_feed": "Лента кружков",
        "btn_lang": "Язык",
        "btn_notify": "Уведомления",
        "btn_support": "Поддержка",
        "btn_rules": "Правила и FAQ",
        "lang_ru": "Русский",
        "lang_en": "English",
        "notify_on_text": "🔔 Уведомления о приглашении рефералов включены",
        "notify_off_text": "🔕 Уведомления о приглашении рефералов отключены",
        "support_url": f"tg://user?id={ADMIN_ID}",
        "rules_title": "Правила сервиса",
        "rules_list": [
            "Запрещены материалы: ЛГБТ, обнажённые видео пользователей до 18 лет, реклама, спам, оскорбления и незаконный контент",
            "Минимальная длина кружка = 8 секунд",
            "Уважай других пользователей и не злоупотребляй жалобами"
        ],
        "rules_warning": "За нарушение правил доступ к боту может быть ограничен без предупреждения.",
        "rules_agreement": "Совершая оплату вы соглашаетесь с <a href='https://telegra.ph/POLITIKA-KONFIDENCIALNOSTI-08-12-99'>пользовательским соглашением</a> и <a href='https://telegra.ph/PUBLICHNAYA-OFERTA-08-12-15'>политикой конфиденциальности</a>.",
        "btn_read_faq": "Прочитать FAQ",
        "btn_read_rules": "Прочитать правила",
        "faq_title": "❓ FAQ",
        "faq_q1": "Откуда берутся монетки?",
        "faq_a1": "Купить за ₽ в «Магазине» или продать свой контент: люди покупают доступ к твоим кружочкам, и 50% цены достаётся тебе. Ещё за друга по твоей ссылке дают 5.",
        "faq_q2": "Сколько стоит просмотр?",
        "faq_a2": "2 монетки за кружок. Один и тот же кружок дважды не попадётся, свои — не показываются.",
        "faq_q3": "Что такое PRO кружки?",
        "faq_a3": "Самые популярные кружочки по количеству оценок, по порядку сверху. Обычная лента выдаёт случайный кружок, PRO — лучший из оставшихшихся. Просмотр стоит 10 монеток и оплачивается только монетками: подписки и бесплатные просмотры на PRO не действуют.",
        "faq_q4": "Как заработать?",
        "faq_a4": "Только продажей: кто-то покупает доступ ко всем твоим кружочкам или твою личку — тебе идёт 50% цены. За саму загрузку кружочков монетки не начисляются.",
        "faq_q5": "Тогда зачем загружать кружочки?",
        "faq_a5": "Это единственный способ, которым тебя находят: зритель смотрит кружок и открывает по кнопке твою анкету. Чем больше лайков собирает кружок, тем большему числу людей его показывают.",
        "faq_q6": "Что такое анкета?",
        "faq_a6": "Витрина: фото, описание и твои цены. Заполняется в «Профиле» кнопкой «Моя анкета», проходит проверку, потом её показывают в «Анкетах».",
        "faq_q7": "Как вывести заработанное?",
        "faq_a7": "В «Профиле» кнопка «Вывести заработок»: от 1000 монеток, курс 2 монетки = 1 ₽. Выводятся только заработанные монетки, купленные за ₽ — нет. Заявку закрывает админ вручную.",
        "faq_q8": "Почему кружок не приняли?",
        "faq_a8": "Либо он короче минимума, либо такой уже есть в базе, либо модератор счёл его нарушающим правила.",
        "faq_q9": "Долго ли ждать проверки?",
        "faq_a9": "Обычно недолго. Пока кружок на проверке, можно загружать следующие — до 3 штук.",
        "faq_q10": "Можно ли скачать или переслать кружок?",
        "faq_a10": "По умолчанию нет: кружочки уходят с защитой от пересылки и сохранения. Защита снимается подпиской Premium или MAX — они в «Подписке».",
        "faq_q11": "Можно ли привести людей на свою анкету со стороны?",
        "faq_a11": "Да. «Профиль» → «🔗 Ссылка на мою анкету»: ставь её в свой канал или куда угодно ещё. Кто перейдёт — сразу увидит твою анкету и сможет купить доступ к кружочкам. Сколько людей пришло, видно там же.",
        "faq_q12": "Как получить больше просмотров анкеты?",
        "faq_a12": "Кнопка «🚀 Продвижение» в «Моей анкете»: пока оплачено, твоя анкета идёт в начале выдачи, и её видит намного больше людей. Когда срок кончится, бот пришлёт, сколько человек её увидело.",
        "faq_q13": "Что дают подписки?",
        "faq_a13": "Просмотр кружочков перестаёт стоить монетки: Подписка Lite даёт бесплатный лимит в день, Premium и MAX — увеличенный лимит в несколько раз, плюс пересылка и скачивание. Платятся монетками за день, кнопка «Подписка» в меню.",
        "faq_q14": "Почему для загрузки нужна анкета?",
        "faq_a14": "Потому что кружок и автор связаны: под каждым кружком есть кнопка «Профиль автора», через неё зритель покупает доступ ко всем твоим кружочкам. Без анкеты этот путь обрывается.",
        "faq_q15": "Кто увидит, кто я?",
        "faq_a15": "В анкете — только фото и описание, которые ты сам выбрал. Имя и @username не показываются никогда; @username уходит покупателю только если ты сам включил продажу лички и он за неё заплатил.",
        "faq_q16": "Что делать с нарушением?",
        "faq_a16": "Кнопка «Пожаловаться» под кружком. Жалобы уходят модераторам.",
        "invite_text": "<b>{referral_title} Реферальная система</b>\n\n<b>Получай +5 {circle} за каждого приглашенного друга, который посмотрит 10 кружков!</b>\n\n<b>{emoji_referral_link} Твоя реферальная ссылка:</b>\n<blockquote><code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n<b>{referral_count} Приглашено друзей: {invited_count}</b>\n<b>├ Выполнили условие: {completed_count}</b>\n<b>└ Заработано: {ref_earned} {circle}</b>",
        "invite_btn_call": "Позвать друга",
        "invite_btn_copy": "Скопировать ссылку",
        "invite_btn_where": "Где звать людей?",
        "invite_link_copied": "Ссылка скопирована!",
        "invite_ref_link": "https://t.me/share/url?url=https%3A//t.me/{BOT_USERNAME}%3Fstart%3D{user_id}&text=%D0%9A%D1%80%D1%83%D0%B6%D0%BE%D1%87%D0%BA%D0%B8%20%D0%B1%D0%B5%D0%B7%20%D0%BB%D0%B8%D1%88%D0%BD%D0%B8%D1%85%20%D1%81%D0%BB%D0%BE%D0%B2%20%E2%80%94%20%D0%BF%D0%BE%20%D0%BC%D0%BE%D0%B5%D0%B9%20%D1%81%D1%81%D1%8B%D0%BB%D0%BA%D0%B5%20%D0%BF%D0%B0%D1%80%D1%83%20%D0%B4%D0%B0%D1%80%D1%8F%D1%82%20%D0%B1%D0%B5%D1%81%D0%BF%D0%BB%D0%B0%D1%82%D0%BD%D0%BE",
        "invite_ref_link_clean": "https://t.me/{BOT_USERNAME}?start={user_id}",
        "invite_story_text": "Мои кружочки тут 👇\nhttps://t.me/{BOT_USERNAME}?start={user_id}",
        "invite_friend_text": "Глянь, тут кружочки от реальных людей. По моей ссылке ещё и бесплатно: https://t.me/{BOT_USERNAME}?start={user_id}",
        "invite_where_title": "📣 Где звать людей",
        "invite_where_text": "Лучше всего работает аудитория, которая у тебя уже есть:\n• шапка профиля в TikTok, Instagram, YouTube — ссылка в описании\n• сторис и подпись под Reels и Shorts: «ссылка в профиле»\n• описание и закреп твоего Telegram-канала\n• друзья, которым это зайдёт, — в личку, по одному\n\n🚫 Не спамь по чатам и незнакомым в личку. На спам жалуются, бота за это ограничивает Telegram — и твоя ссылка перестаёт работать вместе с ним. За спам можем закрыть доступ.\n\nГотовые тексты — нажми, чтобы скопировать 👇",
        "invite_btn_story": "Текст для сторис и шапки",
        "invite_btn_friend": "Текст для друга",
        "invite_story_copied": "Текст для сторис скопирован!",
        "invite_friend_copied": "Текст для друга скопирован!",
        "my_circles_text_no_profile": "<b>Для своих кружков нужно иметь свой профиль — жми «Профиль автора»</b>",
        "my_circles_text": "<b>У вас еще нет кружков — Можете отправлять кружки в чат в любой момент</b>",
        "my_purchases_text": "Мои покупки\n\nИстория покупок пуста.",
        "author_profile_text": "<b>Хотите зарабатывать в Кружочке?</b>\n\n<b>1. {emoji_profile} Настройте свой профиль красиво и привлекательно!</b>\n<b>— Поставьте справедливую цену</b>\n<b>— Выставите красивую фотографию</b>\n<b>— Напишите привлекательное описание</b>\n\n<b>2. {emoji_18} Загружайте интересные кружки чтобы привлечь больше людей</b>\n\n<b>3. {emoji_question} Как все работает?</b>\n<b>Пользователям будет показываться ваши кружки, и у них будет доступ к просмотру вашего профиля. Поэтому сделайте очень привлекательный профиль, и много интересных кружков</b>\n\n<b>4. Доступные способы вывода денег {emoji_money}</b>\n<b>{emoji_crypto_usdt} Крипта</b>\n<b>{emoji_star} Тг звезды</b>\n<b>{emoji_card} Перевод на карту</b>\n\n<b>С каждой покупки вы зарабатываете 50% в виде монет {coin}</b>\n\n<b>Нажмите на кнопку соглашения чтобы начать настройку профиля.</b>",
        "watch_circles_text": "Смотрите {emoji_circles_18} Кружочки 18+\n\n{emoji_girl} Женские кружки\n{emoji_boy} Мужские кружки",
        "profiles_available": "Анкеты доступны!",
        "pro_available": "PRO кружки доступны!",
        "buy_answer": "Покупка {amount} {coin} — в разработке",
        "sub_answer": "Подписка {type} — {price}/день — в разработке",
        "feed_labels": {"girl": "Женские", "boy": "Мужские", "any": "Любые"},
        "feed_emojis": {"girl": "girl", "boy": "boy_emoji", "any": "any"},
        "lang_select_title": "<tg-emoji emoji-id='5776233299424843260'>🌐</tg-emoji> Выберите язык / Choose a language",
        "btn_lang_ru": "Русский",
        "btn_lang_en": "English",
        "subscribe_title": "Обязательная подписка",
        "subscribe_text": "Для использования бота необходимо подписаться на канал:",
        "btn_subscribe": "Кликни",
        "btn_check_sub": "Проверить подписку",
        "sub_not_done": "Вы не подписались на канал. Подпишитесь и нажмите «Проверить подписку».",
        "ref_bonus_title": EMOJI['ref_bonus'] + " Новый реферал!",
        "ref_bonus_text": EMOJI['gift'] + " Вам начислено +5 {circle}",
        "ref_bonus_btn_disable": "Отключить уведомления",
        "ref_bonus_btn_close": "Закрыть",
        "ref_notify_enabled": "🔔 Уведомления о рефералах включены",
        "ref_notify_disabled": "🔕 Уведомления о рефералах отключены",
        "invited_count": "Приглашено друзей",
        "completed_count": "Выполнили условие",
        "ref_earned_text": "Заработано",
        "btn_agree": "Начать настройку",
        "btn_close": "Закрыть",
        "btn_girl": "Девушка",
        "btn_boy": "Парень",
        "author_photo_prompt": f"<b>{EMOJI['profile_title']} Моя анкета\n\n{EMOJI['profile_photo_prompt']} Пришли фото для анкеты — его увидят все, кто листает анкеты. Лицо показывать необязательно</b>",
        "author_desc_prompt": f"<b>{EMOJI['profile_title']} Моя анкета\n\n{EMOJI['profile_desc_prompt']} Теперь описание — пара строк о себе. До 300 символов. «-» — оставить пустым</b>",
        "author_gender_prompt": "Кто ты?",
        "author_circle_price_prompt": "💰 Цена доступа ко всем твоим кружочкам в монетках.\nОт 30 до 1000.\n\nТебе достаётся 50% с каждой покупки.\n\n💡 Лучше всего продаются анкеты за 30–50 {coin}.\n\n✍️ Напиши цену числом или выбери кнопкой ниже",
        "author_dm_prompt": "Продавать доступ к личке? Покупатель получит твой @username и сможет написать напрямую.\n\nЭто снимает анонимность — решай сам.",
        "author_dm_price_prompt": "💬 Цена за доступ к личке в монетках.\nОт 50 до 1000.",
        "author_submitted": "✅ Анкета отправлена на проверку. Как только модератор её одобрит, её начнут показывать другим",
        "author_pending": "Ваша заявка на рассмотрении",
        "author_no_profile": "У вас нет анкеты",
        "btn_sell_dm_yes": "Продавать",
        "btn_sell_dm_no": "Не продавать",
        "btn_no_dm": "Не продавать",
        "price_30": "30 ✦",
        "price_50": "50 ✦",
        "price_100": "100 ✦",
        "btn_profile_photo": "Добавить фото",
        "btn_profile_desc": "Изменить описание",
        "btn_profile_price_circles": "Цена кружков",
        "btn_profile_price_dm": "Цена лички",
        "btn_withdraw": "Вывод",
        "profile_title": "Твой профиль — {name}",
        "profile_name": "{name}",
        "profile_videos": "🎞 Загружено всего: {count}",
        "profile_likes": "Лайков: {likes} • Дизлайков: {dislikes}",
        "profile_photo": "Фото: {status}",
        "profile_desc": "ℹОписание: {status}",
        "profile_price_circles": "Цена кружков: {price}",
        "profile_price_dm": "Цена лички: {price}",
        "profile_bought_profile": "Купили профиль: {count} раз",
        "profile_bought_dm": "Купили личку: {count} раз",
        "profile_earned": "Заработано: {earned}",
        "profile_balance": "Ваш баланс: {balance} ₽",
        "profile_need_content": "Чтобы попадать в «Анкеты», запиши хотя-бы 1 кружок и установи цены",
        "btn_profile_photo": "Добавить фото",
        "btn_profile_desc": "Изменить описание",
        "btn_profile_price_circles": "Цена кружков",
        "btn_profile_price_dm": "Цена лички",
        "btn_withdraw": "Вывод",
        "btn_back": "Назад",
        "profile_no_photo": "Нет",
        "profile_no_desc": "Нет",
        "profile_price_default": "0 {coin}",
        # Phase 1: Three balances
        "wallet_balance": "Монеты: {balance} {coin}  |  Просмотры: {views_balance} {circle}",
        "views_balance": "Просмотры",
        "coins_balance": "Монеты",
        "author_balance": "Авторский баланс",
        "views_balance_emoji": "👁",
        # Phase 2: Daily tasks
        "daily_tasks_title": "<b>" + EMOJI['ad_info'] + " Задания на сегодня • Обновляется каждые 12ч</b>",
        "daily_tasks_empty": "<b>Нет заданий на сегодня</b>",
        "task_view_3": "<b>Посмотреть 3 кружка</b>",
        "task_like_2": "<b>Поставить 2 лайка</b>",
        "task_share_ref": "<b>Поделиться реф-ссылкой</b>",
        "task_view_10": "<b>Посмотреть 10 кружков</b>",
        "task_buy_profile": "<b>Купить профиль автора</b>",
        "task_ref_complete": "<b>Пригласить друга (выполнит 10 просмотров)</b>",
        "task_view_30": "<b>Посмотреть 30 кружков за день</b>",
        "task_buy_3_profiles": "<b>Купить 3 профиля</b>",
        "task_ref_3": "<b>Пригласить 3 друга (выполнят 10 просмотров)</b>",
        "task_reward": "<b>+{reward} {circle}</b>",
        "task_completed": "<b>✅</b>",
        "task_pending": "<b>⬜</b>",
        "tasks_refresh_in": "<b>Обновление через</b>",
        "special_reward": "<b>{emoji_special_reward} Особая награда — {special_reward} {emoji_coin}</b>",
        "progress_text": "<b>{emoji_progress_icon} Прогресс: {progress_percent}%</b>",
        "all_completed": "<b>{emoji_completed} Все задания выполнены!\n{emoji_special_reward} Особая награда {special_reward} {emoji_coin} получена</b>",
        "tasks_footer": "<b>{emoji_tasks_footer} Выполняй задания и получай просмотры!</b>",
        # Penalty system
        "penalty_text": "{emoji_net} Штраф за отписку от спонсоров\n\n{emoji_sub_lock} Подпишись на спонсоров и нажми «Проверить» чтобы продолжить",
        # Check activation
        "check_activating": "<b>{emoji_tasks_title} Активация чека...</b>",
        "check_activating_short": "<b>{emoji_tasks_title} Активация чека..</b>",
        "check_already_used": "{emoji_cross} <b>Вы уже активировали этот чек</b>",
        "check_activations_ended": "{emoji_cross} <b>Активации чека закончились</b>",
        "check_activated": "{emoji_tasks_checked} <b>Чек активирован!</b>\n\n<b>Начислено: {reward_text} на баланс</b>",
        # Subscribe only mode
        "sub_only_text": "<b>{emoji_sub_lock} Бот работает только для подписчиков\n\n{emoji_sub_hint} Подпишись на каналы и нажми «Проверить»</b>",
        # Sponsor prompts
        "sponsors_subscribe_text": "<b>{emoji_ad_warning} Подпишитесь на спонсоров, чтобы получить просмотры!\n\n{emoji_ad_info} +{views_per_sponsor} просмотров за спонсора ({sponsor_count} × {views_per_sponsor} = {total_views} {emoji_circle})\n\n{emoji_ad_premium} Не отписывайтесь от спонсоров в течение 24ч, чтобы избежать штрафа!</b>",
        # Ad prompts
        "ad_warning_text": "<b>{emoji_ad_warning} Подпишитесь на спонсоров, чтобы получить просмотры!\n\n{emoji_ad_info} +{views_per_sponsor} просмотров за спонсора ({sponsor_count} × {views_per_sponsor} = {views_reward} {emoji_circle})\n\n{emoji_ad_premium} Не отписывайтесь от спонсоров в течение 24ч, чтобы избежать штрафа!</b>",
        "ad_sponsors_text": "<b>{emoji_ad_premium} Перед просмотром кружков подпишитесь на каналы\n\nПосле подтверждения подписок вы получите +{views_reward} {emoji_circle}\n\n{emoji_ad_info} Купить отключение рекламы /offadd</b>",
        # Offadd purchase
        "offadd_text": "<b>{e_title} Отключение рекламы\n\n{e_info} Убирает необходимость подписок на ресурсы при просмотре кружков\n<blockquote>{e_bonus} Бонус: +5 {e_circle} каждый день!</blockquote>\n\n{e_timer} Выберите период:</b>",
        "offadd_pay_text": "<b>{e_timer} Отключение рекламы на {days} дн.\n\nСтоимость: {price} {e_coin}</b>",
        "offadd_success": "<b>{e_check} Отключение рекламы активно до {date}\n\n{e_bonus} Бонус: +5 {e_circle} каждый день</b>",
        "offadd_topup": "<b>{e_wallet} Пополните {missing} {e_coin}\n\nДля отключения рекламы на {days} дн. не хватает {missing} {e_coin}</b>\n\n<b>Выберите способ оплаты:</b>",
        "offadd_d1": "1 день • 19 ✦",
        "offadd_d7": "7 дней • 49 ✦",
        "offadd_d30": "30 дней • 99 ✦",
        # Phase 3: Admin menu
        "admin_stats_title": "📊 Админ-панель",
        "admin_broadcast": "📢 Рассылка",
        "admin_ban": "🔨 Бан / Разбан",
        "admin_balances": "⚖️ Балансы",
        "admin_check_user": "🔍 Проверить юзера (/check)",
        "admin_user_tx": "📋 Транзакции юзера",
        "admin_stats_menu": "⬅️ Назад в меню",
        "admin_refresh": "🔄 Обновить",
        # SBP / Direct transfer
        "sbp_unavailable": "СБП временно недоступно",
        "direct_transfer_unavailable": "Временно недоступно",
        # Daily tasks UI
        "btn_daily_tasks": "Задания",
        "daily_tasks_footer": "Выполняй задания и получай просмотры!",
        # Sponsors tab in daily_tasks
        "sponsors_tab": "Спонсоры",
        "sponsors_title": "📋 Спонсоры PiarFlow",
        "sponsors_empty": "Нет доступных спонсоров",
        "sponsors_subscribed": "✅ Подписан",
        "sponsors_not_subscribed": "❌ Не подписан",
        "sponsors_click": "👆 Клик",
        "sponsors_check": "✅ Проверить",
        "sponsors_check_success": "✅ Проверка пройдена!",
        "sponsors_check_fail": "❌ Вы не подписаны на все ресурсы",
        "sponsors_stats_subs": "Подписчиков: {count}",
        "sponsors_stats_unsubs": "Отписалось: {count}",
        "sponsors_stats_pending": "На проверке: {count}",
        "sponsors_back": "⬅️ Назад к заданиям",
        "views_granted": "Начислено +{views_granted} просмотров!",
        "not_subscribed_all": "Вы не подписаны на все ресурсы",
        "no_sponsors_now": "Спонсоров пока нет, зайди через 5 минут",
        "no_views_left_alert": "Просмотров не осталось\n\nПополни баланс, пригласи рефералов или выполни задания",
        # Checks (чеки)
        "check_create_title": EMOJI['gift'] + " Создание чека",
        "check_create_type_prompt": "Выбери тип награды:",
        "check_create_amount_prompt": "Введите сумму в {unit} (мин. 10):",
        "check_create_max_uses_prompt": "Введите кол-во активаций (1–100):",
        "check_created": EMOJI['check_btn'] + " Чек создан!\n\n<b>Тип:</b> {type_text}\n<b>Сумма:</b> {amount} {emoji}\n<b>Активаций:</b> {max_uses}\n<b>Ссылка:</b> <code>https://t.me/{BOT_USERNAME}?start=check_{code}</code>\n\nЧек действует 24 часа.",
        "check_activated": EMOJI['check_btn'] + " <b>Чек активирован!</b>\n\n<b>" + EMOJI['gift'] + " Начислено: +{amount} {emoji}</b>",
        "check_already_used": EMOJI['cross'] + " <b>Вы уже активировали этот чек</b>",
        "check_expired": EMOJI['cross'] + " <b>Срок действия чека истёк</b>",
        "check_invalid": EMOJI['cross'] + " <b>Чек не найден или недействителен</b>",
        "check_fully_used": EMOJI['cross'] + " <b>Чек уже полностью использован</b>",
        "check_amount_invalid": EMOJI['cross'] + " <b>Сумма должна быть от 10 до 10000</b>",
        "check_max_uses_invalid": EMOJI['cross'] + " <b>Кол-во активаций должно быть от 1 до 100</b>",
        # Missing translations for hardcoded strings
        "topup_amount_prompt": "<b>Выбери сумму пополнения:</b>",
        "invalid_input_price_30_1000": "<b>Invalid input</b>\n\n<b>Price must be 30-1000</b>\n\n<b>Try again</b>",
        "invalid_input_price_50_1000": "<b>Invalid input</b>\n\n<b>Price must be 50-1000</b>\n\n<b>Try again</b>",
        "profile_purchased": "<b>Профиль куплен\n\nАвтор: {author_link}\n\nКружки автора доступны в профиле, кнопка «Мои покупки»</b>",
        "dm_purchased_head": "<b>{head}\n\nАвтор: {author_link}\n\nЛичка автора доступна в профиле, кнопка «Мои покупки»</b>",
        "my_purchases_empty": "<b>Мои покупки\n\nИстория покупок пуста.</b>",
        "comment_length_error": "<b>Комментарий должен быть от 1 до 500 символов</b>",
        "ad_broadcast_disabled": "<b>Рекламная рассылка также отключена.</b>",
        "amount_must_be_positive": "<b>Сумма должна быть больше 0</b>",
        "days_must_be_1_365": "<b>Дней должно быть от 1 до 365</b>",
        "no_transactions": "<b>Транзакций не найдено</b>",
        "enter_start_date": "<b>Введите дату начала (ГГГГ-ММ-ДД):</b>",
        "enter_end_date": "<b>Введите дату окончания (ГГГГ-ММ-ДД):</b>",
        "sponsor_added": "<b>✅ Спонсор успешно добавлен</b>",
        "select_field": "<b>Выберите поле:</b>",
        "invalid_link": "<b>Неверная ссылка</b>\nСсылка должна начинаться с http:// или https://",
        "select_category": "<b>Выберите категорию для управления:</b>",
        "click_task_to_edit": "<b>Нажмите на задание чтобы редактировать</b>",
        "select_reward_type": "<b>Выбери тип награды:</b>",
        "need_user_id": "<b>Нужен user_id</b>",
        "invalid_id_format": "<b>Неверный формат ID</b>",
        "user_action_done": "<b>✅ Пользователь <code>{target_id}</code> {action_text}</b>",
        "select_field_edit": "<b>Выберите поле для редактирования:</b>",
        "restoring_file_ids": "{emoji_check} Запуск восстановления file_id: {i}/{total}\n",
        "all_circles_have_file_id": "<b>{emoji_check} Все кружки уже имеют file_id</b>",
        "enter_amount": "<b>Введите сумму в {unit} (мин. 10):</b>",
        "invalid_amount": "<b>" + EMOJI['cross'] + " Неверная сумма. Введите сумму в монетах (мин. 10):</b>",
        "invalid_count": "<b>" + EMOJI['cross'] + " Неверное количество. Введите (1-100):</b>",
        "no_circles_for_viewing": "<b>Пока нет кружков для просмотра</b>",
        "need_author_profile": "<b>Для своих кружков нужно иметь свой профиль — жми «Профиль автора»</b>",
        "no_circles_yet_send": "<b>У вас еще нет кружков — Можете отправлять кружки в чат в любой момент</b>",
        "earn_intro": "<b>Хотите зарабатывать в Кружочке?</b>\n\n<b>1. {emoji_profile} Настройте свой профиль красиво и привлекательно!</b>\n<b>— Поставьте справедливую цену</b>\n<b>— Выставите красивую фотографию</b>\n<b>— Напишите привлекательное описание</b>\n\n<b>2. {emoji_18} Загружайте интересные кружки чтобы привлечь больше людей</b>\n\n<b>3. {emoji_question} Как все работает?</b>\n<b>Пользователям будет показываться ваши кружки, и у них будет доступ к просмотру вашего профиля. Поэтому сделайте очень привлекательный профиль, и много интересных кружков</b>\n\n<b>4. Доступные способы вывода денег {emoji_money}</b>\n<b>{emoji_crypto_usdt} Крипта</b>\n<b>{emoji_star} Тг звезды</b>\n<b>{emoji_card} Перевод на карту</b>\n\n<b>С каждой покупки вы зарабатываете 50% в виде монет {coin}</b>\n\n<b>Нажмите на кнопку соглашения чтобы начать настройку профиля.</b>",
        "btn_no": "<b>Нет</b>",
        "checking_subscriptions": "<b><i>Проверяю подписки...</i></b>",
        "author_no_circles_text": "<b>У этого автора пока нет кружков</b>",
        "withdraw_enter_valid_amount": "<b>{emoji_info} <i>Введите корректное число (например: 500 или 500.50)</i></b>",
        "withdraw_min_amount": "<b>{emoji_info} <i>Минимальная сумма вывода — {min_amount}₽</i></b>",
        "withdraw_max_amount": "<b>{emoji_info} <i>Максимальная сумма — {max_amount}₽</i></b>",
        "stars_enter_valid_number": "<b>{emoji_info} <i>Введите корректное число</i></b>",
        "stars_min_amount": "<b>{emoji_info} <i>Минимальная сумма — {min_stars} {stars_emoji}</i></b>",
        "stars_max_amount": "<b>{emoji_info} <i>Максимальная сумма — {max_stars} {stars_emoji}</i></b>",
        "stars_insufficient": "<b>{emoji_info} <i>Недостаточно Stars для покупки ({price} {coin_emoji} нужно)</i></b>",
        "stars_invoice_error": "<b>{emoji_info} <i>Не удалось создать счёт, попробуй позже</i></b>",
        "access_already_active": "Доступ уже активен",
        "access_already_active_alert": "Доступ уже активен",
        "comment_added": "Комментарий добавлен!",
        "invalid_id": "Неверный ID",
        "user_not_found": "Пользователь не найден",
        "approved": "Одобрено",
        "rejected": "Отклонено",
        # Payment and premium texts used in code
        "balance_topped_up": "<b>{emoji_balance} Баланс пополнен на {amount} {emoji_coin}!</b>\n\n",
        "choose_payment_method": "<b>Выберите способ оплаты:</b>",
        "premium_choose_duration": "{emoji_premium_active} {tier_name} на {days} дней\n\n<b>Стоимость: {price} {emoji_coin}</b>\n\n<b>Выберите способ оплаты:</b>",
        "premium_tier_info": "<b>{emoji_tier} {tier_name} • {daily} ✦/день</b>\n\n{perks_text}\n\n<b>Выберите длительность:</b>\n\n{emoji_tag} <b>Выгоднее подолгу: неделя −20%, месяц −40%.</b>",
        "promo_deleted": "{emoji_check} Промокод <code>{code}</code> удален",
        "select_amount": "{label} — выберите сумму пополнения:",
        "stars_topup": "{emoji_deposit} Пополнение {price} {emoji_coin} через Stars\n\n",
        "thanks_for_support": "Спасибо за поддержку бота {emoji_premium_active}",
        "topup_bonus": "{emoji_check} Бонус за пополнение!\n\n<b>Пополнено:</b> {amount} {emoji_coin} ({amount_rub}₽)\n<b>Бонус (+20%):</b> {bonus} {emoji_coin}\n<b>Всего зачислено:</b> {total} {emoji_coin}",
        "topup_for_premium": "{emoji_wallet} Пополните {missing} {emoji_coin}\n\n<b>Для {tier_name} на {days} дней не хватает {missing} {emoji_coin}</b>\n\nВыберите способ оплаты:",
        "admin_notify_error": "{emoji_check_close} Ошибка уведомления админа об анкете\n\nUser: <code>{user_id}</code>\nError: {e}",
        "admin_save_error": "{emoji_check_close} Ошибка сохранения анкеты автора\n\nUser: <code>{user_id}</code>\nError: {e}",
        "application_approved": "✅ Твоя анкета одобрена!\n\nЗаписывай первые кружочки и жди покупок",
        "application_not_found": "Анкета не найдена",
        "application_rejected": "❌ Анкета отклонена модератором.\n\n<b>Причина: фото или описание не по теме</b>\n\n<b>Заполни заново — это минута. Без анкеты нельзя загружать кружочки и зарабатывать.</b>",
        "application_submit_error": "Ошибка отправки анкеты. Попробуй позже.",
        "author_no_more_circles_alert": "У автора больше нет кружков",
        "check_created_final": EMOJI['check_btn'] + " Чек создан!\n\n<b>Тип:</b> {type_text}\n<b>Сумма:</b> {reward_text}\n<b>Активаций:</b> {max_uses}\n<b>Ссылка:</b> <code>{check_link}</code>\n\n",
        "circle_moderated": "Кружок отправлен на модерацию",
        "circle_not_found": "Кружок не найден",
        "circle_not_found_alert": "Кружок не найден",
        "circle_price_updated": "Цена кружка обновлена: {price} ✦",
        "dislike_added_alert": "Дизлайк добавлен!",
        "dislike_removed_alert": "Дизлайк убран",
        "dm_not_selling": "Личка не продаётся",
        "dm_price_updated": "Цена лички обновлена: {price} ✦",
        "dm_selling_disabled": "Продажа лички отключена",
        "feature_wip": "Функция в разработке",
        "field_updated": "✅ Поле {field} обновлено",
        "insufficient_funds": "Недостаточно средств\n\nПополните баланс, приглашайте рефералов или выполняйте задания",
        "insufficient_funds_short": "Недостаточно средств\n\nПополните баланс, приглашайте рефералов или выполняйте задания",
        "invalid_field_value": "Неверное значение для поля {field}",
        "invalid_format": "Неверный формат",
        "invalid_format_user_amount_admin": "<b>Неверный формат. user_id и amount должны быть числами.</b>",
        "invalid_format_user_days_admin": "<b>Неверный формат. user_id и days должны быть числами.</b>",
        "invalid_tier_admin_admin": "<b>Ошибка: неверный тир</b>",
        "invalid_tier_admin_text": "<b>Неверный тир.</b> Валидные: lite, premium, max",
        "invalid_user_id_admin": "<b>Неверный user_id</b>",
        "like_added_alert": "Лайк добавлен!",
        "like_removed_alert": "Лайк убран",
        "log_channel_error": "Ошибка: можно сохранить только основной канал логов (<code>{main_id}</code>) или уже настроенный (<code>{current_id}</code>). Пересланный канал: <code>{chat_id}</code>",
        "log_channel_saved": "Канал логов сохранён: <code>{chat_id}</code>",
        "no_approved_profile_circles": "<b>У тебя нет одобренной анкеты. Сначала создай анкету автора.</b>",
        "no_approved_profile_circles_alert": "Нет одобренной анкеты",
        "no_changes_to_save": "Нет изменений для сохранения",
        "no_checks": "{emoji_gift} Нет чеков",
        "no_circles_yet": "У тебя пока нет кружков",
        "no_profiles": "Анкет пока нет",
        "no_promos": "Нет промокодов",
        "no_sponsors": "Нет спонсоров",
        "partial_withdraw_success": "{emoji_check} Частичный вывод обработан!\n\nСумма: {amount:.2f}₽ ({coins_amount} монет)\n\nЖди перевод на указанные реквизиты.",
        "payment_data_error_admin": "<b>Ошибка: неверные данные оплаты</b>",
        "payment_external_wip": "Внешняя оплата в разработке",
        "payment_failed": "Не удалось создать счёт, попробуй позже",
        "payment_unknown": "<b>Ошибка оплаты: неизвестный платёж</b>",
        "price_already_set": "Цена уже установлена: {price} ✦",
        "price_invalid": "❌ Неверный ввод\n\n<b>Цена должна быть 30–1000</b>\n\n<b>Попробуй ещё раз</b>",
        "price_must_be_50_1000": "Цена должна быть 50-1000. Попробуй ещё раз.",
        "profile_edit_approved": "✅ Изменения анкеты одобрены!",
        "profile_edit_rejected": "❌ Запрос на изменение анкеты отклонён.\n\n<b>Причина: фото или описание не по теме</b>\n\n<b>Твоя анкета осталась без изменений.</b>",
        "profile_not_found_alert": "Анкета не найдена",
        "profile_pending": "Твоя анкета на модерации",
        "profile_pending_circles": "<b>Твоя анкета на модерации. Кружочки будут проверяться после одобрения анкеты.</b>",
        "promo_exhausted": "Промокод исчерпан",
        "promo_expired": "Промокод истёк",
        "promo_not_found": "Промокод не найден",
        "submitted_for_moderation": "Отправлено на модерацию",
        "temporarily_unavailable": "Временно недоступно",
        "unknown_promo_type": "Неизвестный тип промокода",
        "unknown_tier": "Неизвестный тир",
        "usage_ban_admin": "<b>Использование:</b> /ban <user_id> [причина]",
        "usage_set_premium_admin": "<b>Использование:</b> /set_premium <user_id> <tier> <days>\n\nТиры: lite, premium, max",
        "user_not_found_admin": "<b>Пользователь не найден</b>",
        "video_save_error_alert": "Ошибка сохранения видео",
        "k_b_p0_b": "<b>{p0}</b>\n\n<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Баланс</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Монетки: {p1} {p2}</b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Просмотры: {p3} {p4}</b></blockquote>\n\n<tg-emoji emoji-id='5258096772776991776'>📋</tg-emoji> <b>{p5}: {p6} {p7}</b>",
        "k_p0_ch_p1": "{p0}ч {p1}м",
        "k_tg_emoji_emoji": "<tg-emoji emoji-id='6032693626394382504'>👤</tg-emoji> <b>Твой профиль — {p0}</b>\n\n<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Баланс</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Монетки: {p1} {p2}</b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Просмотры: {p3} {p4}</b></blockquote>\n\n<b>{p5} {p6}: {p7}</b>\n\n<b>{p8} {p9}: {p10}</b>\n<b>{p11} {p12}: {p13}</b>\n\n<b>{p14}</b>",
        "k_b_p0_popolnenie": "<b>{p0} Пополнение на {p1} {p2}</b>\n\n<b><i>{p3} Оплатите по кнопке ниже</i></b>",
        "k_b_p0_id": "<b>{p0} ID платежа: {p1}</b>\n\n<b>{p2} Пополнение на {p3}</b>\n<blockquote><b><i>{p4} Платёж активен 15 минут</i></b></blockquote>",
        "k_b_p0_p1": "<b>{p0} {p1}</b>\n\n<b>{p2} {p3}</b>\n\n<b>{p4} Оценка: {p5} {p6} • {p7} {p8}</b>\n<b>{p9} Кружочков у автора: {p10}</b>\n\n<b>{p11} Профиль: {p12} {p13}</b>\n<b>{p14} Личка: {p15}</b>\n\n<b>{p16} Купили: {p17} раз</b>\n\n<i>После сохранения отправится заявка админу. Измени фото и описание сразу перед отправкой.</i>",
        "k_b_zayavka_na": "<b>✏️ Заявка на редактирование профиля</b>\n\n{p0}\n\n{p1}",
        "k_b_p0_p1_2": "<b>{p0} {p1}</b>\n\n<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Баланс</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Монетки: {p2} {p3}</b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Просмотры: {p4} {p5}</b></blockquote>\n\n<b>{p6} {p7}: {p8}</b>\n\n<b>{p9} {p10}: {p11}</b>\n<b>{p12} {p13}: {p14}</b>\n\n<b>{p15}</b>",
        "k_b_novaya_zayavka": "<b>🟢 Новая заявка</b>\n{p0}",
        "k_b_p0_pro": "<b>{p0} PRO Кружки (стр. {p1}/{p2})</b>\n\n",
        "k_b_vsego_pro": "<b>Всего PRO кружков: {p0}</b>\n\n",
        "k_i_minimum_50": "<i>Минимум 50 лайков для попадания в PRO</i>",
        "k_p0_ocenka_p1": "{p0} Оценка: {p1} {p2} • {p3} {p4}",
        "k_p0_kruzhochkov_u": "{p0} Кружочков у автора: {p1}",
        "k_p0_profil_p1": "{p0} Профиль: {p1} {p2}",
        "k_p0_lichka_p1": "{p0} Личка: {p1}",
        "k_p0_kupili_p1": "{p0} Купили: {p1} раз",
        "k_pre_b_p0": "<b>{p0}</b>\n\n<b>{p1}</b>\n\n<b>{p2}</b>\n<b>{p3}</b>\n\n<b>{p4}</b>\n<b>{p5}</b>\n\n<b>{p6}</b>\n\n<b><i>{p7} Покупка профиля открывает все кружочки этого автора</i></b>",
        "k_b_p0_moi": "<b>{p0} Мои покупки</b>\n\n<b>{p1}/{p2} • Анкета автора</b>\n<b>{p3} Профиль {p4} • {p5} Личка {p6}</b>\n\n<b>{p7} {p8}</b>\n\n<b>{p9} {p10}</b>\n\n<b>{p11} Оценка: {p12} {p13} • {p14} {p15}</b>\n<b>{p16} Кружочков у автора: {p17}</b>\n<b>{p18} Купили профиль: {p19} раз</b>\n\n<b>{p20} Куплено: {p21}</b>\n{p22}",
        "k_b_p0_kommentarii": "<b>{p0} Комментарии к кружку</b>\n\n",
        "k_b_p0_p1_3": "<b>{p0} {p1}</b>\n\n<b>{p2} {p3}</b>\n\n<b>{p4} Оценка: {p5} {p6} • {p7} {p8}</b>\n<b>{p9} Кружочков у автора: {p10}</b>\n\n<b>{p11} Профиль: {p12} {p13}</b>\n<b>{p14} Личка: {p15}</b>\n\n<b>{p16} Купили: {p17} раз</b>\n\n<b><i>{p18} Покупка профиля открывает все кружочки этого автора</i></b>",
        "k_b_p0_admin": "<h1>{p0} Админ-панель</h1><br><blockquote>{p0} Выберите раздел</blockquote>",
        "k_b_p0_profil": "<b>{p0} Профиль пользователя</b>\n\n{p1} <b>Имя:</b> {p2} ({p3})\n{p4} <b>ID:</b> <code>{p5}</code>\n{p6} <b>Язык:</b> {p7}\n{p8} <b>Премиум:</b> {p9}\n\n{p10} <b>Баланс:</b>\n├ {p11} <b>Монеты:</b> {p12:,} {p13} ({p14:,}₽)\n\n{p15} <b>Кружек просмотрено:</b> {p16:,}\n{p17} <b>Анкет просмотрено:</b> {p18:,}\n{p19} <b>Кружек загружено:</b> {p20:,} (на модерации: {p21:,})\n{p22} <b>Лайков:</b> {p23:,} | {p24} <b>Дизлайков:</b> {p25:,}\n{p26} <b>Профиля просмотрено:</b> {p27:,}\n{p28} <b>Куплено профилей:</b> {p29:,} | {p30} <b>Куплено личек:</b> {p31:,}\n{p32} <b>Заработано:</b> {p33:,} {p34} ({p35:,}₽)\n\n{p36} <b>Рефералы:</b>\n├ {p37} <b>Приглашено:</b> {p38:,}\n├ {p39} <b>Завершили:</b> {p40:,}\n└ {p41} <b>Заработано:</b> {p42:,} {p43} ({p44:,}₽)\n\n{p45} <b>Финансы:</b>\n├ {p46} <b>Пополнение баланса:</b> {p47:,}₽\n├ {p48} <b>Куплено премиума:</b> {p49:,}₽\n└ {p50} <b>Реф. заработок:</b> {p51:,}₽\n{p52}\n\n{p53} <b>История операций:</b>\n{p54}",
        "k_b_p0_tranzakcii": "<b>{p0} Транзакции пользователя {p1} {p2} (ID: {p3})</b>\n\n",
        "k_b_p0_polzovateli": "<b>{p0} Пользователи</b>  {p1}\n\n{p2}\n\n{p3}\n\n{p4}\n\n{p5}",
        "k_b_p0_statistika": "<b>{p0} Статистика транзакций</b>\n\n{p1}",
        "k_b_p0_statistika_2": "<b>{p0} Статистика</b>  Реф: {p1}  Мод: {p2}\n\n{p3}\n\n{p4}\n\n{p5}\n\n{p6}\n\n{p7}\n\n{p8}\n\n{p9}",
        "k_b_p0_kontent": "<b>{p0} Контент</b>  {p1}\n\n{p2}\n\n{p3}\n\n{p4}\n\n{p5}\n\n{p6}",
        "k_b_p0_finansy": "<b>{p0} Финансы: {p1}</b>  {p2}\n\n{p3}\n\n{p4}\n\n{p5}",
        "k_b_p0_referalka": "<b>{p0} Рефералка</b>  {p1}\n\n{p2}\n\n{p3}\n\n{p4}",
        "k_b_moderaciya_b": "<b>🔨 Модерация</b>\n\nВыберите инструмент:",
        "k_p0_podpiski_own": "{p0} ПОДПИСКИ OWN\nВсего: {p1}\n  ├─ Активные: {p2}\n  ├─ Not counted: {p3}\n  └─ выполнено: {p4}\n",
        "k_p0_podpiski_piarflow": "{p0} ПОДПИСКИ PIARFLOW\nВсего: {p1}\n  ├─ Subscribed: {p2}\n  └─ Not counted: {p3}\n\nПодписки: {p4}\n  ├─ Активные Subscribed: {p5}\n  ├─ Активные Not counted: {p6}\n  └─ выполнено: {p7}\n\n{p8}",
        "k_b_p0_sponsory": "<b>{p0} Спонсоры</b>\n\n{p1}",
        "k_b_redaktirovanie_sponsora": "<b>⚙️ Редактирование спонсора</b>\n\n<b>ID:</b> {p0}\n<b>Название:</b> {p1}\n<b>Ссылка:</b> {p2}\n<b>Chat ID:</b> {p3}\n<b>Статус:</b> {p4}\n<b>Проверка:</b> {p5}\n\n{p6}",
        "k_b_p0_zadaniya": "<b>{p0} Задания: Статистика</b>\n\n{p1}",
        "k_b_zadaniya_konfiguraciya": "<b>⚙️ Задания: Конфигурация</b>\n\n{p0}\n\n{p1}",
        "k_b_p0_topy": "<b>{p0} Топы</b>\n\nВыберите категорию (топ-30):",
        "k_b_p0_top": "<b>{p0} Топ-30: Баланс</b>\n\n{p1}\n\n{p2}\n\n{p3}",
        "k_b_p0_top_2": "<b>{p0} Топ-30: Просмотры</b>\n\n{p1}\n\n{p2}",
        "k_b_p0_top_3": "<b>{p0} Топ-30: Покупатели</b>\n\n{p1}\n\n{p2}\n\n{p3}",
        "k_b_p0_top_4": "<b>{p0} Топ-30: Рефералка</b>\n\n{p1}\n\n{p2}",
        "k_b_p0_top_5": "<b>{p0} Топ-30: Задания</b>\n\n{p1}\n\n{p2}\n\n{p3}",
        "k_b_p0_top_6": "<b>{p0} Топ-30: Авторы</b>\n\n{p1}\n\n{p2}\n\n{p3}\n\n{p4}\n\n{p5}\n\n{p6}",
        "k_b_p0_top_7": "<b>{p0} Топ-30: Спонсоры (по активным подпискам)</b>\n\n{p1}\n\n{p2}",
        "k_b_p0_top_8": "<b>{p0} Топ-30: Заработок на халяву</b>\n\n{p1}\n\n{p2}\n\n{p3}\n\n{p4}",
        "k_b_p0_statistika_3": "<b>{p0} Статистика чека</b>\n\n{p1}\n\n{p2}",
        "k_b_rassylka_zavershena": "<b>✅ Рассылка завершена</b>\n\n✅ Отправлено: {p0}\n❌ Ошибок: {p1}\n👤 Всего пользователей: {p2}",
        "k_b_p0_top_9": "<b>{p0} Топ балансов</b> (стр. {p1}/{p2})\n\n{p3} <b>Всего монет:</b> {p4:,}\n{p5} <b>Всего просмотров:</b> {p6:,}\n{p7} <b>Всего авторский баланс:</b> {p8:,.2f}₽\n\n<b>Топ:</b>\n",
        "k_b_profil_polzovatelya": "<b>👤 Профиль пользователя</b>\n\n{p0}\n\n{p1}\n\n{p2}\n\n{p3}\n\n{p4}",
        "k_b_redaktirovanie_zadaniya": "<b>⚙️ Редактирование задания</b>\n\n{p0} <b>Категория:</b> {p1}\n<b>ID:</b> <code>{p2}</code>\n<b>Название:</b> {p3}\n<b>Описание:</b> {p4}\n<b>Цель:</b> {p5}\n<b>Награда:</b> {p6}\n<b>Вес:</b> {p7}\n<b>Статус:</b> {p8}\n\n{p9}",
        "k_klikni": "Кликни",
        "k_p0_own_sponsor": "{p0} OWN-спонсор добавлен:\nТип: <b>{p1}</b>\nURL: {p2}\nchat_id: <code>{p3}</code>\nПроверка: {p4}\nTask ID: <code>{p5}</code>\nTarget: <code>{p6}</code>\n\n{p7}\n\nВсего OWN-спонсоров: <b>{p8}</b>",
        "k_b_own_sponsory": "<b>OWN-спонсоры:</b>\n",
        "k_b_promokody_b": "<b>📋 Промокоды:</b>\n\n",
        "k_b_cheki_b": "<b>🎁 Чеки:</b>\n\n",
        "k_b_net_b": "<b>Нет</b>",
        "k_anketa_ne_naydena": "Анкета не найдена",
        "k_dostup_uzhe_aktiven": "Доступ уже активен",
        "k_lichka_kupлена": "Личка куплена",
        "k_premium_uspeh": "Спасибо за покупку!\n\nПремиум активен до: {date}",
        "k_nedostatochno_sredstv_popolnite": "Недостаточно средств\n\nПополните баланс, приглашайте рефералов или выполняйте задания",
        "k_tg_emoji_emoji_2": "<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Баланс</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Монетки: {p0} {p1}</b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Просмотры: {p2} {p3}</b></blockquote>\n\n<blockquote><b>{p4}</b></blockquote>\n\n{p5}",
        "k_net_opisaniya": "Нет описания",
        "k_devushka": "Девушка",
        "k_ne_prodaetsya": "Не продается",
        "k_i_posle_sohraneniya": "\n\n<i>После сохранения отправится заявка админу. Измени фото и описание сразу перед отправкой.</i>",
        "k_b_p0_p1_4": "<b>{p0} {p1}</b>\n\n<b>{p2} {p3}</b>\n\n<b>{p4} Оценка: {p5} {p6} • {p7} {p8}</b>\n<b>{p9} Кружочков у автора: {p10}</b>\n\n<b>{p11} Профиль: {p12} {p13} • Продано: {p14} {p15} {p16:g} {p17}</b>\n<b>{p18} Личка: {p19} • Продано: {p20} {p21} {p22:g} {p23}</b>\n\n<b>{p24} Купили: {p25} раз • Заработано: {p26} {p27} ({p28})</b>\n\n<b>{p29} Авторский баланс: {p30:g} {p31} ({p32})</b>",
        "k_b_p0_p1_5": "<b>{p0} {p1}</b>\n\n<b>{p2} {p3}</b>\n\n<b>{p4} Оценка: {p5} {p6} • {p7} {p8}</b>\n<b>{p9} Кружочков у автора: {p10}</b>\n\n<b>{p11} Профиль: {p12} {p13}</b>\n<b>{p14} Личка: {p15}</b>\n\n<b>{p16} Купили: {p17} раз</b>",
        "k_net": "нет",
        "k_profil": "Профиль",
        "k_izmeneniya": "Изменения",
        "k_paren": "Парень",
        "k_ne_prodavat": "Не продавать",
        "k_anketa": "Анкета",
        "k_i_kommentariev_poka": "<i>Комментариев пока нет</i>",
        "k_i_net_operaciy": "└ <i>Нет операций</i>",
        "k_p0_b_avtor": "\n{p0} <b>Автор:</b>\n├ {p1} <b>Кружек:</b> {p2:,} (активных: {p3:,})\n├ {p4} <b>Лайков:</b> {p5:,} | {p6} <b>Дизлайков:</b> {p7:,}\n└ {p8} <b>Просмотров:</b> {p9:,}",
        "k_b_p0_istoriya": "<b>{p0} История транзакций</b>\n\n<i>{p1}</i>",
        "k_b_p0_istoriya_2": "<b>{p0} История транзакций</b> (стр. {p1}/{p2})\n\n",
        "k_polzovateli": "👥 Пользователи",
        "k_yazyki": "🌐 Языки",
        "k_lenta": "📋 Лента",
        "k_premium_po_tire": "💎 Премиум по тире",
        "k_statistika_tranzakciy": "💰 Статистика транзакций",
        "k_kruzhki": "🎬 Кружки",
        "k_finansy_za_vse": "💰 Финансы (за все время)",
        "k_zadaniya": "📋 Задания",
        "k_referalka": "🔗 Рефералка",
        "k_sponsory_own": "📋 Обязательные подписки",
        "k_sponsory_piarflow": "🤝 Спонсоры: PIARFLOW",
        "k_sponsory_all": "🌐 Спонсоры",
        "k_sponsory_flyer": "📣 Спонсоры: FLYER",
        "k_sponsory_mgram": "💰 Спонсоры: MGRAM",
        "k_sponsory_tgrass": "🌿 Спонсоры: TGRASS",
        "k_sponsory_botohub": "🤖 Спонсоры: BOTOHUB",
        "k_sponsory_trafsly": "🚗 Спонсоры: TRAFSLY",
        "k_sponsory_traffy": "💸 Спонсоры: TRAFFY (USD)",
        "k_sponsory_linkni": "🔗 Спонсоры: LINKNI",
        "k_moderaciya": "Модерация",
        "k_aktivnye": "Активные",
        "k_otpisok": "Отписки",
        "k_aktivnyh_shtrafov": "Активных штрафов",
        "k_po_servisam": "По сервисам",
        "k_otklonennye": "Отклоненные",
        "k_udalennye": "Удаленные",
        "k_avtory": "👤 Авторы",
        "k_dohod_avtorov": "💰 Доход авторов",
        "k_top_5_avtorov": "🏆 Топ-5 авторов по заработку",
        "k_segodnya": "Сегодня",
        "k_dohod": "💳 Доход",
        "k_dohod_popolneniya": "💳 Доходы от пополнений",
        "k_dohod_sponsory": "🌐 Доходы от спонсоров",
        "k_metod_sbp": "СБП",
        "k_metod_cryptobot": "CryptoBot",
        "k_metod_xrocket": "xRocket",
        "k_metod_direct": "Прямой перевод",
        "k_metod_stars": "Stars",
        "k_rashod": "💸 Расход",
        "k_pribyl": "💰 Прибыль",
        "k_obschaya_statistika": "📊 Общая статистика",
        "k_top_30_refovodov": "🏆 Топ-30 рефоводов",
        "k_otpiski_p0_bez": "Отписки: {p0}\n  ├─ Без штрафа: {p1}\n  ├─ Со штрафом: {p2}\n  ├─ Вернул: {p3}\n  └─ Активные штрафы: {p4}\n\n",
        "k_otpiski_p0_vernul": "\nОтписки: {p0}\n  ├─ Вернул: {p1}\n  └─ Активные штрафы: {p2}",
        "k_piarflow_shtrafy_otpiski": "⚠️ PIARFLOW Штрафы / Отписки / Возвраты",
        "k_b_upravlenie_own": "<b>⚙️ Управление OWN спонсорами</b>\n\nСпонсоров нет. Добавьте через /add",
        "k_vkl": "✅ Вкл",
        "k_vykl": "❌ Выкл",
        "k_obyaz": "🔒 Обяз.",
        "k_ne_obyaz": "🔓 Не обяз.",
        "k_nazvanie_tekst": "название (текст)",
        "k_ssylka_https": "ссылка (https://...)",
        "k_chat_id_kanala": "chat_id канала (число, например -1001234567890)",
        "k_donatnye": "Донатные",
        "k_tyazhelye": "Тяжелые",
        "k_srednie": "Средние",
        "k_legkie": "Легкие",

        "k_monety_p0": "Монеты {p0}",
        "k_prosmotry_p0": "Просмотры {p0}",
        "k_avtorskiy_balans_p0": "Авторский баланс {p0}",
        "k_kruzhki_p0": "Кружки {p0}",
        "k_ankety_p0": "Анкеты {p0}",
        "k_top_po_popolneniyam": "Топ по пополнениям {p0}",
        "k_kupleno_profiley_p0": "Куплено профилей {p0}",
        "k_kupleno_lichek_p0": "Куплено личек {p0}",
        "k_po_zarabotku_p0": "По заработку {p0}",
        "k_po_priglashennym_p0": "По приглашенным {p0}",
        "k_vypolneno_zadaniy_p0": "Выполнено заданий {p0}",
        "k_kategorii_za_24ch": "Категории за 24ч {p0}",
        "k_top_zadaniy_p0": "Топ заданий {p0}",
        "k_top_yuzerov_p0": "Топ юзеров {p0}",
        "k_cat_donation": "Донаты",
        "k_cat_hard": "Сложные",
        "k_cat_medium": "Средние",
        "k_cat_easy": "Лёгкие",
        "k_cat_special": "Особые",
        "k_task_special_all": "Особая награда (все задания)",
        "k_kruzhkov_p0": "Кружков {p0}",
        "k_prosmotrov_p0": "Просмотров {p0}",
        "k_zarabotok_p0": "Заработок {p0}",
        "k_laykov_p0": "Лайков {p0}",
        "k_dizlaykov_p0": "Дизлайков {p0}",
        "k_obschiy_zarabotok_p0": "Общий заработок {p0}",
        "k_sponsory_p0": "Спонсоры {p0}",
        "k_zadaniya_p0": "Задания {p0}",
        "k_referalka_p0": "Рефералка {p0}",
        "k_b_p0_chekov": "<b>{p0} Чеков нет</b>",
        "k_b_p0_upravlenie": "<b>{p0} Управление чеками:</b> (стр. {p1}/{p2})\n{p3}\n\n{p4}",
        "k_aktiven": EMOJI['check_btn'] + " Активен",
        "k_neaktiven": EMOJI['cross'] + " Неактивен",
        "k_monetki": "Монетки",
        "k_prosmotry": "Просмотры",
        "k_bessrochno": "бессрочно",
        "k_informaciya": "Информация",
        "k_aktivacii": "Активации",
        "k_balans": "Баланс",
        "k_aktivnost": "Активность",
        "k_referaly": "Рефералы",
        "k_finansy": "Финансы",
        "k_net_profilya_avtora": "Нет профиля автора",
        "k_b_profil_polzovatelya_2": "<b>👤 Профиль пользователя</b>\n\n{p0}\n\n{p1}\n\n{p2}\n\n{p3}\n\n{p4}\n\n{p5}",
        "k_vklyucheno": "✅ Включено",
        "k_vyklyucheno": "❌ Выключено",
        "k_cel_chislo": "цель (число)",
        "k_nagrada_v_monetah": "награда в монетах (число)",
        "k_nagrada_v_prosmotrah": "награда в просмотрах (число)",
        "k_ves_chislo_chem": "вес (число, чем больше тем чаще выпадает)",
        "k_kategoriya_donation_hard": "категория (donation/hard/medium/easy)",
        "k_otobrazhaemoe_nazvanie_tekst": "отображаемое название (текст)",
        "k_opisanie_tekst": "описание (текст)",
        "k_b_veb_app": "⚠️ <b>Веб-апп</b>: переход проверить НЕЛЬЗЯ — get_chat_member не видит открытие Mini App. Спонсор добавлен по доверию (check=0).",
        "k_code_p0_code": "<code>{p0}</code> | {p1}={p2} | макс: {p3} | изм: {p4} | всего активаций: {p5} | до: {p6} | {p7}\n",
        "k_monetkah": "монетках",
        "k_prosmotrah": "просмотрах",
        "k_code_p0_code_2": "<code>{p0}</code> | {p1} {p2} {p3} | макс: {p4} | изм: {p5} | до: {p6} | {p7}\n",
        "k_ne_zadan": "не задан",
        "k_kruzhkam": "кружкам",
        "k_lichke": "личке",
        "k_ne_ukazano": "Не указано",
        "k_b_p0_vyvod": "<b>{p0} Вывод средств</b>\n\nДоступно: {p1:.2f}₽ ({p2} монет)\n\nМинимальный вывод: 300₽\nВыберите действие:",
        "k_b_p0_vyvod_2": "<b>{p0} Вывод успешно оформлен!</b>\n\nСумма: {p1:.2f}₽ ({p2} монет)\n\nОжидайте перевода на указанные реквизиты.",
        "k_vyvod_oformlen": "Вывод оформлен",
        "k_b_p0_chastichnyy": "<b>{p0} Частичный вывод</b>\n\nДоступно: {p1:.2f}₽ ({p2} монет)\n\nВведите сумму в рублях (минимум 300₽):",
        "k_izmeneniya_otmeneny": "Изменения отменены",
        "k_polzovatel": "Пользователь:",
        "k_yuzerneym": "Юзернейм:",
        "k_balans_2": "Баланс:",
        "k_staroe_foto": "Старое фото:",
        "k_novoe_foto": "Новое фото:",
        "k_staroe_opisanie": "Старое описание:",
        "k_novoe_opisanie": "Новое описание:",
        "k_net_opisaniya_2": "нет описания",
        "k_premium": "Премиум:",
        "k_pol": "Пол:",
        "k_cena_kruzhkov": "Цена кружков:",
        "k_cena_lichki": "Цена лички:",
        "k_opisanie": "Описание:",
        "k_otmeneno": "Отменено",
        "k_p0_profil_aktiven": "{p0} Профиль активен до {p1}",
        "k_p0_lichka_aktivna": "{p0} Личка активна до {p1}",
        "k_p0_srok_dostupa": "{p0} Срок доступа истёк",
        "k_dostup_do": "<b>{p0} Доступ до {p1}</b>",
        "k_b_p0_napishite": "<b>{p0} Напишите ваш комментарий:</b>\n\n<i>Максимум 500 символов</i>",
        "k_v_razrabotke": "В разработке",
        "k_b_profil_kuplen": "<b>Профиль куплен\n\nКружки автора доступны в профиле, кнопка «Мои покупки»</b>",
        "k_b_p0_balans": "<b>{p0} Баланс пополнен!</b>\n\n<b>Пользователь:</b> <code>{p1}</code>\n<b>Сумма:</b> {p2} {p3} ({p4}₽)",
        "k_b_p0_premium": "<b>{p0} Премиум выдан!</b>\n\n<b>Пользователь:</b> <code>{p1}</code>\n<b>Тариф:</b> {p2}\n<b>Срок:</b> {p3} дней",
        "k_b_p0_oplata": "<b>{p0} Оплата Премиум {p1} на {p2} дней</b>\n\n<blockquote>{p3} Курс: 1 {p4} = {p5} {p6}</blockquote>\n\n{p7} Нажмите кнопку ниже для оплаты",
        "k_p0_bonus": " +{p0} бонус",
        "k_filtry_sbrosheny": "Фильтры сброшены",
        "k_7_dney": "7 дней",
        "k_30_dney": "30 дней",
        "k_vse": "Все",
        "k_b_upravlenie_own_2": "<b>⚙️ Управление OWN спонсорами</b>\n\n",
        "k_sponsory_perezagruzheny": "Спонсоры перезагружены ✅",
        "k_b_dobavlenie_own": "<b>➕ Добавление OWN спонсора</b>\n\nВведите название спонсора (например: 'Кликни'):",
        "k_b_dobavlenie_own_2": "<b>➕ Добавление OWN спонсора</b>\n\nНазвание: <b>{p0}</b>\n\nВведите ссылку (https://t.me/...):",
        "k_b_dobavlenie_own_3": "<b>➕ Добавление OWN спонсора</b>\n\nНазвание: <b>{p0}</b>\nСсылка: <b>{p1}</b>\n\nВведите chat_id канала (например: -1001234567890) или нажмите Пропустить:",
        "k_b_redaktirovanie_polya": "<b>⚙️ Редактирование поля</b>\n\n<b>Спонсор ID:</b> {p0}\n<b>Поле:</b> {p1}\n\nВведите новое значение:",
        "k_sponsor_udalen": "Спонсор удален ✅",
        "k_b_upravlenie_chekami": "<b>" + EMOJI['gift'] + " Управление чеками</b>\n\nВыберите действие:",
        "k_chek_p0_udalyon": "Чек {p0} удалён",
        "k_kod": "Код:",
        "k_tip": "Тип:",
        "k_summa": "Сумма:",
        "k_maks_aktivaciy": "Макс. активаций:",
        "k_ispolzovano": "Использовано:",
        "k_status": "Статус:",
        "k_sozdan": "Создан:",
        "k_istekaet": "Истекает:",
        "k_b_rassylka_b": "<b>📢 Рассылка</b>\n\nПришлите текст сообщения для рассылки (поддерживается HTML).\nМожно прикрепить фото/видео/кружок — они будут отправлены вместе с текстом.",
        "k_b_ban_razban": "<b>🔨 Бан / Разбан</b>\n\nПришлите ID пользователя для бана/разбана.\nФормат: <code>user_id</code> (бан) или <code>user_id unban</code> (разбан)",
        "k_b_proverit_yuzera": "<b>🔍 Проверить юзера</b>\n\nПришлите ID пользователя для проверки.",
        "k_monety": "Монеты:",
        "k_prosmotry_2": "Просмотры:",
        "k_avtorskiy_balans": "Авторский баланс:",
        "k_kruzhek_prosmotreno": "Кружек просмотрено:",
        "k_anket_prosmotreno": "Анкет просмотрено:",
        "k_kruzhek_zagruzheno": "Кружек загружено:",
        "k_na_moderacii": "На модерации:",
        "k_laykov": "Лайков:",
        "k_dizlaykov": "Дизлайков:",
        "k_profilya_prosmotreno": "Профиля просмотрено:",
        "k_kupleno_profiley": "Куплено профилей:",
        "k_kupleno_lichek": "Куплено личек:",
        "k_zarabotano": "Заработано:",
        "k_priglasheno": "Приглашено:",
        "k_zavershili": "Завершили:",
        "k_popolneno": "Пополнено:",
        "k_ref_zarabotok": "Реф. заработок:",
        "k_avtor": "Автор",
        "k_imya": "Имя:",
        "k_yazyk": "Язык:",
        "k_b_tranzakcii_yuzera": "<b>📋 Транзакции юзера</b>\n\nПришлите ID пользователя для просмотра транзакций.",
        "k_b_p0_redaktirovanie": "<b>{p0} Редактирование поля</b>\n\n<b>Задание:</b> <code>{p1}</code>\n<b>Поле:</b> {p2}\n\nВведите новое значение:",
        "k_sponsor_p0_udalyon": "Спонсор #{p0} удалён. Осталось OWN-спонсоров: <b>{p1}</b>",
        "k_sponsor_p0_otklyuchyon": "Спонсор #{p0} отключён. Осталось OWN-спонсоров: <b>{p1}</b>",
        "k_sponsor_p0_vklyuchyon": "Спонсор #{p0} включён. Всего OWN-спонсоров: <b>{p1}</b>",
        "k_b_p0_vosstanovlenie": "<b>{p0} Восстановление завершено</b>\n\nВсего кружков: {p1}\n{p2} Успешно восстановлено: {p3}\n{p4} Ошибок: {p5}",
        "k_b_p0_promokod": "<b>{p0} Промокод создан!</b>\n\n<b>Код:</b> <code>{p1}</code>\n<b>Тип:</b> {p2}\n<b>Значение:</b> {p3}\n<b>Макс. использований:</b> {p4}\n<b>Срок:</b> {p5}",
        "k_b_p0_promokod_2": "<b>{p0} Промокод активирован!</b>\n\n<b>Награда:</b> {p1}\n<b>Использований:</b> {p2}/{p3}",
        "k_b_log_media": "<b>Лог медиа-канала</b>\nID: {p0}\nКанал: {p1}\n\n<b>Настройка:</b> бот должен быть админом канала. Перешли сюда любое сообщение из канала — ID сохранится. Также ID подхватится автоматически из любого нового поста в канале.",
        "k_zakryt": "Закрыть",
        "k_proverit": "Проверить",
        "k_zakryt_2": "Закрыть",
        "k_b_kto_to": "<b>🎉 Кто-то купил доступ к твоим {p0}!\n\nЦена: {p1} {p2}\nТы заработал: {p3} {p4} ({p5})\n\n{p6} Баланс для вывода: обновлён</b>",
        "k_sbp": "СБП",
        "k_pryamoy_perevod_po": "Прямой перевод по адресу",
        "k_oplatit": "Оплатить",
        "k_1_dn_p0": "1 дн • {p0} ✦",
        "k_7_dn_p0": "7 дн • {p0} ✦ (-20%)",
        "k_30_dn_p0": "30 дн • {p0} ✦ (-40%)",
        "k_oplatit_monetkami_p0": "Оплатить монетками • {p0} ✦",
        "k_tg_emoji_emoji_3": "\n\n<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Баланс</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Монетки: {p0} {p1}</b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Просмотры: {p2} {p3}</b></blockquote>",
        "k_zayavka_na_redaktirovanie": "Заявка на редактирование уже на рассмотрении",
        "k_sohranit": "Сохранить",
        "k_otmenit": "Отменить",
        "k_izmenit_foto": "Изменить фото",
        "k_izmenit_opisanie": "Изменить описание",
        "k_profil_p0": "Профиль: {p0} ✦",
        "k_vyvod_p0": "Вывод • {p0}",
        "k_vyvod_ot_500": "Вывод от 500₽\n\nУ вас {p0}",
        "k_vyvesti_vsyo": "Вывести всё",
        "k_vyvesti_chast": "Вывести часть",
        "k_nazad": "Назад",
        "k_vyvod_ot_300": "Вывод от 300₽",
        "k_est": "Есть",
        "k_net_2": "Нет",
        "k_odobrit": "✅ Одобрить",
        "k_otklonit": "❌ Отклонить",
        "k_net_prav": "Нет прав",
        "k_ne_vashe_uvedomlenie": "Не ваше уведомление",
        "k_vremenno_nedostupno": "Временно недоступно",
        "k_menyu": "Меню",
        "k_otpravit_na_moderaciyu": "Отправить на модерацию",
        "k_oshibka": "Ошибка",
        "k_odobrit_2": "Одобрить",
        "k_otklonit_2": "Отклонить",
        "k_eto_byl_udalennyy": "✅ Это был удаленный кружок\n\nТеперь вновь показывается в боте",
        "k_profil_avtora": "Профиль автора",
        "k_sleduyuschiy_kruzhok": "Следующий кружок",
        "k_kupit_profil_p0": "Купить профиль • {p0} ✦",
        "k_b_moi_pokupki": "<b>Мои покупки\n\nИстория покупок пуста.</b>",
        "k_otmena": "Отмена",
        "k_sleduyuschaya_anketa": "Следующая анкета",
        "k_premium_p0": "Премиум {p0}",
        "k_p0_oplatit_p1": "{p0} Оплатить {p1} ⭐",
        "k_statistika": "📊 Статистика",
        "k_kontent": "🎬 Контент",
        "k_sponsory": "🤝 Спонсоры",
        "k_finansy_2": "💰 Финансы",
        "k_topy": "🏆 Топы",
        "k_moderaciya_2": "🔨 Модерация",
        "k_b_ispolzovanie_b": "<b>Использование:</b> /check <user_id>",
        "k_p0_b_popolnenie": "├ {p0} <b>Пополнение:</b> {p1:,} оп. | {p2:,}₽ ({p3:,} {p4})",
        "k_obnovit": "Обновить",
        "k_tranzakcii": "Транзакции",
        "k_b_ispolzovanie_b_2": "<b>Использование:</b> /transactions <user_id>",
        "k_popolnenie": "Пополнение",
        "k_premium_2": "Премиум",
        "k_premium_3": "💎 Премиум",
        "k_prochee": "Прочее",
        "k_unik_pokupatelej": "Уник. покупателей",
        "k_lichka": "Личка",
        "k_bonusy": "Бонусы",
        "k_data_ot": "Дата от",
        "k_data_do": "Дата до",
        "k_sbros_filtrov": "Сброс фильтров",
        "k_net_dostupa": "Нет доступа",
        "k_vsego": "Всего",
        "k_za_24ch": "За 24ч",
        "k_boty": "Боты",
        "k_lyudi": "Люди",
        "k_avtory_2": "Авторы",
        "k_net_dannyh": "Нет данных",
        "k_popolneniya": "Пополнения",
        "k_p0_op_p1": "{p0:,} оп. | {p1:,}₽",
        "k_profili": "Профили",
        "k_vyvody_avtorov": "Выводы авторов",
        "k_vsego_oborota": "Всего оборота",
        "k_onlayn_5_min": "Онлайн 5 мин",
        "k_onlayn_24ch": "Онлайн 24ч",
        "k_onlayn_30_dn": "Онлайн 30 дн",
        "k_kruzhkov": "Кружков",
        "k_prosmotrov": "Просмотров",
        "k_ocenok": "Оценок",
        "k_piarflow_zarabotok": "Спонсоры заработок",
        "k_vyplaty_avtoram": "Выплаты авторам",
        "k_pribyl_2": "Прибыль",
        "k_vsego_vypolneno": "Всего выполнено",
        "k_vypolneno_24ch": "За 24ч",
        "k_nachali_vypolnenie": "Начали выполнение",
        "k_osobyh_nagrad_5": "Особых наград (5/5)",
        "k_prosmotrov_polucheno": "Просмотров получено",
        "k_monet_polucheno": "Монет получено",
        "k_po_kategoriyam": "По категориям",
        "k_priglasheno_2": "Приглашено",
        "k_vypolnili_uslovie": "Выполнили условие",
        "k_zarabotano_refovodami": "Заработано рефоводами",
        "k_refovodov": "Рефоводов",
        "k_podpisok": "Подписок",
        "k_vydano_sponsorov": "Выдано спонсоров",
        "k_unikalnyh_yuzerov": "Уникальных юзеров",
        "k_prodano_podpisok": "Продано подписок",
        "k_vydano_podpisok": "Выдано подписок",
        "k_zarabotano_2": "Заработано",
        "k_na_moderacii_2": "На модерации",
        "k_otkloneno": "Отклонено",
        "k_dublikaty": "Дубликаты",
        "k_prosmotry_24ch": "Просмотры 24ч",
        "k_layki": "Лайки",
        "k_dizlayki": "Дизлайки",
        "k_lichki": "Лички",
        "k_itogo": "Итого",
        "k_povtornye_skidka": "Повторные −90%",
        "k_op_short": "оп.",
        "k_sredniy_chek": "Средний чек",
        "k_vse_vremya": "Все время",
        "k_vyplaty": "Выплаты",
        "k_vyruchka": "Выручка",
        "k_roi_invayt": "ROI/инвайт",
        "k_proverit_yuzera": "Проверить юзера",
        "k_ban_razban": "Бан / Разбан",
        "k_rassylka": "Рассылка",
        "k_cheki": "Чеки",
        "k_tranzakcii_yuzera": "Транзакции юзера",
        "k_ne_zaschitano": "Не засчитано",
        "k_dostupno_k_vyvodu": "Доступно к выводу",
        "k_otpisalos": "Отписалось",
        "k_shtrafov": "Штрафов",
        "k_vernulis": "Вернулись",
        "k_aktivnyh_shtrafov": "Активных штрафов",
        "k_dobavit": "➕ Добавить",
        "k_perezagruzit": "🔄 Перезагрузить",
        "k_propustit": "Пропустить",
        "k_sponsor_ne_nayden": "Спонсор не найден",
        "k_nazvanie": "📝 Название",
        "k_ssylka": "🔗 Ссылка",
        "k_statistika_2": "Статистика ●",
        "k_konfig": "Конфиг",
        "k_konfig_2": "Конфиг ●",
        "k_legkie_2": "🟢 Легкие",
        "k_srednie_2": "🟡 Средние",
        "k_tyazhelye_2": "🔴 Тяжелые",
        "k_donatnye_2": "💎 Донатные",
        "k_net_zadaniy": "Нет заданий",
        "k_balans_3": "💰 Баланс",
        "k_prosmotry_3": "Просмотры",
        "k_pokupateli": "🛒 Покупатели",
        "k_avtory_3": "👥 Авторы",
        "k_sponsory_2": "🔑 Спонсоры",
        "k_zarabotok": "🆓 Заработок",
        "k_p0_inv": "{p0} инв",
        "k_p0_got": "{p0} гот",
        "k_sozdat_chek": "Создать чек",
        "k_upravlenie_chekami": "Управление чеками",
        "k_monetki_2": "Монетки",
        "k_vsego_chekov_sozdano": "Всего чеков создано:",
        "k_aktivnyh_seychas": "Активных сейчас:",
        "k_vsego_aktivaciy_tekuschie": "Всего активаций (текущие чеки):",
        "k_vsego_aktivaciy_za": "Всего активаций за ВСЁ ВРЕМЯ:",
        "k_vydano_monet_za": "Выдано монет за всё время:",
        "k_vydano_prosmotrov_za": "Выдано просмотров за всё время:",
        "k_v_menyu": "В меню",
        "k_net_aktivaciy": "Нет активаций",
        "k_tekst_obyazatelen_dlya": "Текст обязателен для рассылки",
        "k_kruzhek": "Кружек:",
        "k_prosmotrov_2": "Просмотров:",
        "k_zadanie_ne_naydeno": "Задание не найдено",
        "k_p0_vkl_vykl": "{p0} Вкл/Выкл",
        "k_cel_p0": "🎯 Цель ({p0})",
        "k_monety_p0_2": "🪙 Монеты ({p0})",
        "k_prosmotry_p0_2": "🎬 Просмотры ({p0})",
        "k_ves_p0": "⚖️ Вес ({p0})",
        "k_kategoriya_p0": "📦 Категория ({p0})",
        "k_opisanie_2": "📄 Описание",
        "k_ispolzovanie_code_add": "Использование:\n<code>/add URL [chat_id] [--title T] [--limit N] [--task_id ID] [--target N]</code>\n\nПримеры:\n<code>/add https://t.me/MyChannel</code> — канал (chat_id определится сам)\n<code>/add https://t.me/+инвайт -100123456789</code> — приватный канал\n<code>/add https://t.me/SomeBot?start=ref</code> — бот (по доверию)\n<code>/add https://t.me/SomeBot/app?startapp=xxx</code> — веб-апп (по доверию)\n<code>/add https://t.me/MyChannel --limit 100</code> — лимит подписок\n\nУправление: <code>/list_own</code> • <code>/off ID</code> • <code>/on ID</code> • <code>/del ID</code>",
        "k_parametry_ne_mogut": "Параметры не могут быть отрицательными.",
        "k_privatnyy_invayt_bez": "⚠️ Приватный инвайт без <code>chat_id</code> — проверять нечего, добавлен по доверию (check=0). Укажи chat_id, чтобы проверять.",
        "k_vklyuchena": "включена",
        "k_vyklyuchena_doverie": "выключена (доверие)",
        "k_hist_title": "История транзакций",
        "k_hist_page": "(стр. {p0}/{p1})",
        "k_bonus_suff": " +{p0} бонус",
        "k_hist_topup": "Пополнение",
        "k_hist_premium": "Премиум",
        "k_hist_circles": "🎬 Кружки",
        "k_hist_dm": "Личка",
        "k_hist_refs": "Рефералы",
        "k_hist_bonuses": "Бонусы",
        "k_hist_date_from": "Дата от",
        "k_hist_date_to": "Дата до",
        "k_hist_reset": "Сброс фильтров",
        "k_hist_next": "Вперёд",
        "k_payment_ok": "<b>{p0} Успешная оплата!\n\n{p1} {p2} зачислено на баланс</b>",
        "k_premium_ok": "<b>{p0} Премиум {p1} активирован!\n\nДействует до: {p2}</b>",
        "k_click": "Кликни",
        "k_forever": "бессрочно",
        "k_days_suffix": " дней",
        "k_stats_all": EMOJI['gift'] + " Статистика за всё время",
        "perk_view_all": "Бесплатный просмотр всех кружков",
        "perk_daily_views": "До {n} кружков в день бесплатно",
        "perk_forward": "Пересылка кружков",
        "perk_download": "Скачивание кружков",
        "perk_no_ads": "Без рекламы спонсоров",
        "task_buy_profile_1": "Купить профиль",
        "task_buy_dm_1": "Купить личку",
        "task_topup_any": "Пополнить 10+",
        "task_topup_20": "Пополнить 20+",
        "task_buy_2_profiles": "Купить 2 профиля",
        "task_buy_2_dm": "Купить 2 лички",
        "task_view_30": "Посмотреть 30 кружков",
        "task_view_25": "Посмотреть 25 кружков",
        "task_ref_3": "Пригласить 3 рефералов",
        "task_ref_5": "Пригласить 5 рефералов",
        "task_like_25": "Поставить 25 лайков",
        "task_like_30": "Поставить 30 лайков",
        "task_view_15": "Посмотреть 15 кружков",
        "task_view_10": "Посмотреть 10 кружков",
        "task_ref_1": "Пригласить 1 реферала",
        "task_ref_2": "Пригласить 2 рефералов",
        "task_sponsor_5": "Подписаться на 5 спонсоров",
        "task_like_10": "Поставить 10 лайков",
        "task_view_5": "Посмотреть 5 кружков",
        "task_view_3": "Посмотреть 3 кружка",
        "task_like_3": "Поставить 3 лайка",
        "task_like_2": "Поставить 2 лайка",
        "task_sponsor_3": "Подписаться на 3 спонсора",
        "task_sponsor_2": "Подписаться на 2 спонсора",
        "k_task_completed_toast": "{p0} Задание «{p1}» выполнено! +{p2} просмотров",
        "k_all_tasks_completed_toast": "🎉 Все 5 заданий выполнены! Особая награда: +{p0} монет",
        "tx_buy_profile": "Покупка профиля автора {p0}",
        "tx_buy_dm": "Покупка лички автора {p0}",
        "tx_topup": "Пополнение баланса ({p0})",
        "tx_premium": "Премиум {p0} на {p1} дн.",
        "tx_premium_admin": "Премиум {p0} на {p1} дн. (админ)",
        "tx_withdraw": "Вывод средств автора",
        "tx_withdraw_partial": "Частичный вывод автора",
        "tx_admin_topup": "Админское пополнение баланса",
        "tt_balance_topup": "Пополнение",
        "tt_premium_purchase": "Премиум",
        "tt_circle_purchase": "Покупка профиля",
        "tt_dm_purchase": "Личка",
        "tt_ref_earning": "Реферал",
        "tt_ref_bonus": "Бонус",
        "tt_author_withdraw": "Вывод",
        "k_ispolzovanie_code_del": "Использование: <code>/del ID</code> (ID — из <code>/list_own</code>)",
        "k_ispolzovanie_code_off": "Использование: <code>/off ID</code> · <code>/off ID krug</code>",
        "k_own_off_bot": "Спонсор #{p0} отключён для <b>{p1}</b> (в остальных ботах активен).",
        "k_ispolzovanie_code_on": "Использование: <code>/on ID</code> · <code>/on ID krug</code>",
        "k_own_on_bot": "Спонсор #{p0} включён для <b>{p1}</b>.",
        "k_own_sponsorov_poka": "OWN-спонсоров пока нет.",
        "k_b_ispolzovanie_b_3": "<b>Использование:</b>\n<code>/add_promo &lt;type&gt; &lt;value&gt; [max_uses] [days]</code>\n\n<b>Типы:</b>\n<code>coins</code> — монеты (например: 500)\n<code>views</code> — просмотры (например: 100)\n<code>premium_days</code> — дней премиума (например: 7)\n<code>premium_tier</code> — тариф (lite/premium/max)\n\n<b>Параметры:</b>\n<code>max_uses</code> — макс. использований (по умолчанию: 1)\n<code>days</code> — срок действия в днях (по умолчанию: бессрочно)",
        "k_b_nevernyy_tip": "<b>Неверный тип.</b> Допустимые: {p0}",
        "k_b_ispolzovanie_b_4": "<b>Использование:</b> <code>/del_promo &lt;code&gt;</code>",
        "k_b_ispolzovanie_b_5": "<b>Использование:</b> <code>/promo &lt;code&gt;</code>\n\nВведите промокод, чтобы получить награду.",
        "k_premium_na_p0": "Premium на {p0} дней",
        "k_p0_b_aktiven": "{p0} <b>(Активен до {p1})</b>",
        "k_russkiy": "Русский",
        "k_p0_monet": "{p0} монет",
        "k_popolnenie_balansa_na": "Пополнение баланса на {p0} монет",
        "k_prodavat": "Продавать",
        "k_izmenit_cenu": "Изменить цену",
        "k_lichka_p0": "Личка: {p0} ✦",
        "k_lichka_ne_prodaetsya": "Личка: Не продается",
        "k_dublikat": " (дубликат)",
        "k_b_poka_net": "<b>Пока нет кружков для просмотра</b>",
        "k_dalee": "Далее",
        "k_napisat_v_ls": "Написать в ЛС • {p0} ✦",
        "k_napisat_v_ls_2": "Написать в ЛС",
        "k_kruzhok_ne_nayden": "Кружок не найден",
        "k_pokazat_kruzhki": "Показать кружки",
        "k_dokupit_kruzhki_p0": "Докупить кружки • {p0} ✦",
        "k_dobavit_kommentariy": "Добавить комментарий",
        "k_premium_p0_na": "Премиум {p0} на {p1} дней",
        "k_p0_b_premium": "├ {p0} <b>Премиум:</b> {p1:,} оп. | {p2:,}₽ ({p3:,} {p4})",
        "k_vperyod": "Вперёд",
        "k_devochki": "Девочки",
        "k_malchiki": "Мальчики",
        "k_lyubye": "Любые",
        "k_p0_inv_p1": "{p0}{e_user} {p1}{e_check} {p2:,}{e_circle}",
        "k_p0_inv_p1_2": "{p0}{e_user} {p1}{e_check} ({p2:.1f}%) {p3:,}{e_circle}",
        "k_arpu_p0_1f": "ARPU:{p0:.1f} CTR:{p1:.2f}% | П:{p2} Л:{p3}",
        "k_statistika_za_vsyo": "📊 Статистика за всё время",
        "k_statistika_3": "Статистика",
        "k_chek_ne_nayden": "Чек не найден",
        "k_i_eschyo_p0": "... и ещё {p0}",
        "k_p0_b_bot": "{p0} <b>Бот</b>: переход проверить нельзя — засчитывается по доверию (check=0).",
        "k_p0_ne_udalos": "{p0} Не удалось определить тип ссылки — добавлен как бот (по доверию, check=0).",
        "k_nekorrektnyy_id": "Некорректный ID.",
        "k_sponsor_p0_ne": "Спонсор #{p0} не найден.",
        "k_b_oshibka_b": "<b>Ошибка:</b> value должно быть числом",
        "k_b_nevernyy_tarif": "<b>Неверный тариф.</b> Допустимые: lite, premium, max",
        "k_b_oshibka_b_2": "<b>Ошибка:</b> промокод с таким кодом уже существует",
        "k_podrobnee": "Подробнее",
        "k_video_dublikat_eto": "⚠️ Видео-дубликат! Это видео уже есть в системе.",
        "k_odobreno": "Одобрено",
        "k_dokupit_lichku_p0": "Докупить личку • {p0} ✦",
        "k_p0_b_referaly": "├ {p0} <b>Рефералы:</b> {p1:,} нач. | {p2:,}₽ ({p3:,} {p4})",
        "k_vkl_2": "Вкл",
        "k_vykl_2": "Выкл",
        "k_vklyucheno_2": "Включено",
        "k_vyklyucheno_2": "Выключено",
        "k_nekorrektnoe_chislo_v": "Некорректное число в параметрах.",
        "k_b_p0_vosstanovlenie_2": "<b>{p0} Восстановление file_id: {p1}/{p2}\n{p3} Успешно: {p4}\n{p5} Ошибок: {p6}</b>",
        "k_b_oshibka_b_3": "<b>Ошибка:</b> max_uses должно быть числом",
        "k_b_oshibka_b_4": "<b>Ошибка:</b> days должно быть числом",
        "k_p0_b_ref": "├ {p0} <b>Реф. бонус:</b> {p1:,} нач. | {p2:,}₽ ({p3:,} {p4})",
        "k_dney": " дней",
        "k_p0_b_pokupka": "├ {p0} <b>Покупка профиля:</b> {p1:,} оп. | {p2:,}₽ ({p3:,} {p4})",
        "k_p0_bot_ne": "{p0} Бот не состоит в администраторах чата <code>{p1}</code>. Добавьте бота в админы и попробуйте снова.",
        "k_p0_ne_udalos_2": "{p0} Не удалось проверить статус администратора: {p1}",
        "k_b_p0_vyberite": "<b>{p0} Выберите тип подписки:</b>\n\n<b>{p1} {p2}</b>\n",
        "k_p0_b_pokupka_2": "├ {p0} <b>Покупка лички:</b> {p1:,} оп. | {p2:,}₽ ({p3:,} {p4})",
        "k_b_p0_uspeshnaya": "<b>{p0} Успешная оплата!\n\n{p1} {p2} зачислено на баланс</b>",
        "k_p0_b_vyvod": "├ {p0} <b>Вывод:</b> {p1:,} оп. | {p2:,}₽",
    },
    "en": {
        "main_title": "{emoji_circles_18} Circles 18+",
        "balance": "Balance",
        "feed_label": "Feed",
        "buttons_bottom": "Buttons below",
        "btn_watch": "Watch circles",
        "btn_profiles": "Profiles",
        "btn_pro": "Tasks",
        "btn_shop": "Shop",
        "btn_profile": "Profile",
        "btn_more": "More",
        "profile_title": "Profile — {name}",
        "wallet_balance": "Balance",
        "premium": "Premium",
        "viewed_circles": "Circles viewed",
        "viewed_authors": "Authors viewed",
        "earn_text": "{emoji_earn_promo} Want to earn in Kruzhki — tap «Author Profile» {emoji_earn_arrow}",
        "btn_add_balance": "Add Balance",
        "btn_invite": "Invite Friend",
        "btn_my_circles": "My Circles",
        "btn_my_purchases": "My Purchases",
        "btn_author_profile": "Author Profile",
        "btn_back": "Back",
        "btn_details": "Details",
        "shop_title": "Shop",
        "shop_subtitle": "Enter your amount or choose a pack below",
        "shop_rate": "1 {coin} = 2₽, minimum 10 {coin}",
        "shop_balance": "Balance: {balance} {coin}",
        "tab_balance": "Balance",
        "tab_premium": "Premium",
        "premium_choose": "Choose subscription type:",
        "premium_lite": "Lite",
        "premium_lite_desc": [
            "Free viewing of all circles",
            "Up to 100 circles per day free"
        ],
        "premium_premium": "Premium",
        "premium_premium_desc": [
            "Free viewing of all circles",
            "Up to 250 circles per day free",
            "Forward circles"
        ],
        "premium_max": "MAX",
        "premium_max_desc": [
            "Free viewing of all circles",
            "Up to 500 circles per day free",
            "Forward circles",
            "Download circles",
            "Upload limit up to 50 per day"
        ],
        "sub_lite_btn": "Lite Subscriptionㆍ80/day",
        "sub_premium_btn": "Premium Subscriptionㆍ100/day",
        "sub_max_btn": "MAX Subscriptionㆍ150/day",
        "feed_settings_title": "Feed",
        "feed_current": "Currently showing: {emoji} {label}",
        "feed_choose": "Choose which circles you want to watch",
        "feed_girl_btn": "Female",
        "feed_any_btn": "Any",
        "feed_boy_btn": "Male",
        "more_title": "What to open?",
        "btn_feed": "Circle Feed",
        "btn_lang": "Language",
        "btn_lang_ru": "Русский",
        "btn_lang_en": "English",
        "btn_notify": "Notifications",
        "btn_support": "Support",
        "btn_rules": "Rules & FAQ",
        "lang_ru": "Русский",
        "lang_en": "English",
        "notify_on_text": "🔔 Referral invitation notifications enabled",
        "notify_off_text": "🔕 Referral invitation notifications disabled",
        "support_url": f"tg://user?id={ADMIN_ID}",
        "rules_title": "ℹ️ Service Rules",
        "rules_list": [
            "Prohibited content: LGBT, nude videos of users under 18, ads, spam, insults, and illegal content",
            "Minimum circle length = 8 seconds",
            "Respect other users and don't abuse reports"
        ],
        "rules_warning": "Rule violations may result in bot access restriction without warning.",
        "rules_agreement": "By making a payment you agree to the <a href='https://telegra.ph/POLITIKA-KONFIDENCIALNOSTI-08-12-99'>User Agreement</a> and <a href='https://telegra.ph/PUBLICHNAYA-OFERTA-08-12-15'>Privacy Policy</a>.",
        "btn_read_faq": "Read FAQ",
        "btn_read_rules": "Read Rules",
        "faq_title": "❓ FAQ",
        "faq_q1": "Where do coins come from?",
        "faq_a1": "Buy for ₽ in the «Shop» or sell your content: people buy access to your circles, and you get 50% of the price. Also 5 coins for each friend via your link.",
        "faq_q2": "How much does viewing cost?",
        "faq_a2": "2 coins per circle. The same circle won't appear twice, yours are not shown.",
        "faq_q3": "What are PRO circles?",
        "faq_a3": "Most popular circles by rating, in order from top. Regular feed gives random circle, PRO — best of remaining. View costs 10 coins, paid only with coins: subscriptions and free views don't work on PRO.",
        "faq_q4": "How to earn?",
        "faq_a4": "Only by selling: someone buys access to all your circles or your DM — you get 50% of the price. Uploading circles doesn't give coins.",
        "faq_q5": "Why upload circles then?",
        "faq_a5": "It's the only way to be found: viewer watches a circle and opens your profile via button. More likes = shown to more people.",
        "faq_q6": "What is a profile?",
        "faq_a6": "Showcase: photo, description, and your prices. Filled in «Profile» via «My Profile» button, passes moderation, then shown in «Profiles».",
        "faq_q7": "How to withdraw earnings?",
        "faq_a7": "In «Profile» button «Withdraw Earnings»: from 1000 coins, rate 2 coins = 1 ₽. Only earned coins withdrawn, purchased ones — no. Admin processes manually.",
        "faq_q8": "Why was circle rejected?",
        "faq_a8": "Either shorter than minimum, or already in database, or moderator deemed it rule-breaking.",
        "faq_q9": "How long to wait for review?",
        "faq_a9": "Usually not long. While circle is under review, you can upload next ones — up to 3.",
        "faq_q10": "Can I download or forward a circle?",
        "faq_a10": "By default no: circles have forward/save protection. Protection removed with Premium or MAX subscription — in «Subscription».",
        "faq_q11": "Can I bring people to my profile from outside?",
        "faq_a11": "Yes. «Profile» → «🔗 Link to my profile»: put it in your channel or anywhere. Whoever clicks sees your profile and can buy access. Visitor count shown there.",
        "faq_q12": "How to get more profile views?",
        "faq_a12": "Button «🚀 Promotion» in «My Profile»: while paid, your profile goes to top of feed, many more people see it. When expires, bot sends how many saw it.",
        "faq_q13": "What do subscriptions give?",
        "faq_a13": "Circle viewing becomes free: Lite gives daily free limit, Premium and MAX — increased limit multiple times, plus forwarding and download. Paid daily in coins, «Subscription» button in menu.",
        "faq_q14": "Why is profile needed for upload?",
        "faq_a14": "Because circle and author are linked: under each circle there's «Author Profile» button, through which viewer buys access to all your circles. Without profile this path breaks.",
        "faq_q15": "Who will see who I am?",
        "faq_a15": "In profile — only photo and description you chose. Name and @username never shown; @username goes to buyer only if you enabled DM sale and they paid for it.",
        "faq_q16": "What to do with violations?",
        "faq_a16": "«Report» button under circle. Reports go to moderators.",
        "invite_text": "Invite Friend\n\nGet +5 {circle} for each invited friend who watches 10 circles!\n\n{emoji_referral_link} Your referral link:\n<blockquote><code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\n\n{referral_title} Referral System\n\n{referral_count} Invited Friends: {invited_count}\n├ Completed Condition: {completed_count}\n└ Earned: {ref_earned} {circle}",
        "my_circles_text": "My Circles\n\nYour circles will be here.",
        "my_purchases_text": "My Purchases\n\nPurchase history is empty.",
        "author_profile_text": "Author Profile\n\nBecome an author and earn!",
        "watch_circles_text": "Watch {emoji_circles_18} Circles 18+\n\n{emoji_girl} Female circles\n{emoji_boy} Male circles",
        "profiles_available": "Profiles available!",
        "pro_available": "PRO circles available!",
        "buy_answer": "Purchase {amount} {coin} — in development",
        "sub_answer": "Subscription {type} — {price}/day — in development",
        "feed_labels": {"girl": "Female", "boy": "Male", "any": "Any"},
        "feed_emojis": {"girl": "girl", "boy": "boy", "any": "girl+boy"},
        "btn_close": "Close",
        "btn_girl": "Girl",
        "btn_boy": "Boy",
        "author_photo_prompt": f"{EMOJI['profile_title']} My Profile\n\n{EMOJI['profile_photo_prompt']} Send a photo for your profile — everyone browsing will see it.\nShowing face is optional.",
        "author_desc_prompt": f"{EMOJI['profile_title']} My Profile\n\n{EMOJI['profile_desc_prompt']} Now description — a few lines about yourself.\nUp to 300 characters. «-» — leave empty.",
        "author_gender_prompt": "Who are you?",
        "author_circle_price_prompt": "💰 Price for access to all your circles in coins.\nFrom 30 to 1000.\n\nYou get 50% from each purchase.\n\n💡 Best selling profiles are priced at 30–50 {coin}.\n\n✍️ Write the price or choose a button below",
        "author_dm_prompt": "Sell DM access? Buyer gets your @username and can message directly.\n\nThis removes anonymity — your choice.",
        "author_dm_price_prompt": "💬 Price for DM access in coins.\nFrom 50 to 1000.",
        "author_submitted": "✅ Profile submitted for review. Once approved, it will be shown to others",
        "author_pending": "Your application is under review",
        "author_no_profile": "You don't have a profile",
        "btn_sell_dm_yes": "Sell DM",
        "btn_sell_dm_no": "Don't sell",
        "btn_no_dm": "Don't sell",
        "price_30": "30 ✦",
        "price_50": "50 ✦",
        # Phase 1: Three balances
        "wallet_balance": "Coins: {balance} {coin}  |  Views: {views_balance} {circle}",
        "views_balance": "Views",
        "coins_balance": "Coins",
        "author_balance": "Author Balance",
        "views_balance_emoji": "👁",
        # Phase 2: Daily tasks
        "daily_tasks_title": "<b>" + EMOJI['ad_info'] + " Daily Tasks • Updates every 12h</b>",
        "daily_tasks_empty": "No tasks for today",
        "task_view_3": "Watch 3 circles",
        "task_like_2": "Like 2 circles",
        "task_share_ref": "Share referral link",
        "task_view_10": "Watch 10 circles",
        "task_buy_profile": "Buy author profile",
        "task_ref_complete": "Invite a friend (completes 10 views)",
        "task_view_30": "Watch 30 circles in a day",
        "task_buy_3_profiles": "Buy 3 profiles",
        "task_ref_3": "Invite 3 friends (complete 10 views each)",
        "task_reward": "+{reward} {circle}",
        "task_completed": "✅",
        "task_pending": "⬜",
        # Phase 3: Admin menu
        "admin_stats_title": "📊 Admin Panel",
        "admin_broadcast": "📢 Broadcast",
        "admin_ban": "🔨 Ban / Unban",
        "admin_balances": "⚖️ Balances",
        "admin_check_user": "🔍 Check User (/check)",
        "admin_user_tx": "📋 User Transactions",
        "admin_stats_menu": "⬅️ Back to Menu",
        "admin_refresh": "🔄 Refresh",
        # SBP / Direct transfer
        "sbp_unavailable": "SBP temporarily unavailable",
        "direct_transfer_unavailable": "Temporarily unavailable",
        # Daily tasks UI
        "btn_daily_tasks": "Tasks",
        "daily_tasks_footer": "<b>Complete tasks to earn views!</b>",
        "tasks_refresh_in": "<b>New tasks in</b>",
        "special_reward": "<b>{emoji_special_reward} Special reward — {special_reward} {emoji_coin}</b>",
        "progress_text": "<b>{emoji_progress_icon} Progress: {progress_percent}%</b>",
        "all_completed": "<b>{emoji_completed} All tasks completed!\n{emoji_special_reward} Special reward {special_reward} {emoji_coin} received</b>",
        "tasks_footer": "<b>{emoji_tasks_footer} Complete tasks and earn views!</b>",
        # Penalty system
        "penalty_text": "{emoji_net} Penalty for unsubscribing from sponsors\n\n{emoji_sub_lock} Subscribe to sponsors and press «Check» to continue",
        # Check activation
        "check_activating": "<b>{emoji_tasks_title} Activating check...</b>",
        "check_activating_short": "<b>{emoji_tasks_title} Activating check..</b>",
        "check_already_used": EMOJI['cross'] + " <b>You have already activated this check</b>",
        "check_activations_ended": EMOJI['cross'] + " <b>Check activations have ended</b>",
        "check_activated": EMOJI['check_btn'] + " Check activated!\n\n<b>" + EMOJI['gift'] + " Credited: {reward_text} to balance</b>",
        # Subscribe only mode
        "sub_only_text": "<b>{emoji_sub_lock} Bot works for subscribers only\n\n{emoji_sub_hint} Subscribe to channels and tap \"Check\"</b>",
        # Sponsor prompts
        "sponsors_subscribe_text": "<b>{emoji_ad_warning} Subscribe to sponsors to get views!\n\n{emoji_ad_info} +{views_per_sponsor} views per sponsor ({sponsor_count} × {views_per_sponsor} = {total_views} {emoji_circle})\n\n{emoji_ad_premium} Don't unsubscribe from sponsors within 24h to avoid penalty!</b>",
        # Ad prompts
        "ad_warning_text": "<b>{emoji_ad_warning} Subscribe to sponsors to get views!\n\n{emoji_ad_info} +{views_per_sponsor} views per sponsor ({sponsor_count} × {views_per_sponsor} = {views_reward} {emoji_circle})\n\n{emoji_ad_premium} Don't unsubscribe from sponsors within 24h to avoid penalty!</b>",
        "ad_sponsors_text": "<b>{emoji_ad_premium} Subscribe to channels before watching circles\n\nAfter confirming subscriptions you'll get +{views_reward} {emoji_circle}\n\n{emoji_ad_info} Buy ad-free /offadd</b>",
        # Sponsors tab in daily_tasks
        "sponsors_tab": "Sponsors",
        "sponsors_title": "📋 PiarFlow Sponsors",
        "sponsors_empty": "No sponsors available",
        "sponsors_subscribed": "✅ Subscribed",
        "sponsors_not_subscribed": "❌ Not subscribed",
        "sponsors_click": "👆 Click",
        "sponsors_check": "✅ Check",
        "sponsors_check_success": "✅ Check passed!",
        "sponsors_check_fail": "❌ You are not subscribed to all resources",
        "sponsors_stats_subs": "Subscribers: {count}",
        "sponsors_stats_unsubs": "Unsubscribed: {count}",
        "sponsors_stats_pending": "Pending: {count}",
        "sponsors_back": "⬅️ Back to tasks",
        # Referral system
        "invite_btn_call": "Call a friend",
        "invite_btn_copy": "Copy link",
        "invite_btn_where": "Where to invite?",
        "invite_link_copied": "Link copied!",
        "invite_ref_link": "https://t.me/share/url?url=https%3A//t.me/{BOT_USERNAME}%3Fstart%3D{user_id}&text=Circles%20without%20extra%20words%20%E2%80%94%20get%20free%20circles%20by%20my%20link",
        "invite_ref_link_clean": "https://t.me/{BOT_USERNAME}?start={user_id}",
        "invite_story_text": "My circles here 👇\nhttps://t.me/{BOT_USERNAME}?start={user_id}",
        "invite_friend_text": "Check this out, real circles from real people. Free via my link: https://t.me/{BOT_USERNAME}?start={user_id}",
        "invite_where_title": "📣 Where to invite people",
        "invite_where_text": "Best works with your existing audience:\n• TikTok, Instagram, YouTube profile header — link in bio\n• Stories and Reels/Shorts captions: \"link in bio\"\n• Your Telegram channel description and pinned post\n• Friends who'd like it — DM them one by one\n\n🚫 Don't spam chats and strangers' DMs. Spam gets reported, Telegram restricts the bot — and your link stops working with it. We may ban for spam.\n\nReady texts — tap to copy 👇",
        "invite_btn_story": "Text for stories and bio",
        "invite_btn_friend": "Text for a friend",
        "invite_story_copied": "Story text copied!",
        "invite_friend_copied": "Friend text copied!",
        "invited_count": "Invited friends",
        "completed_count": "Completed condition",
        "ref_earned_text": "Earned",
        "ref_bonus_title": EMOJI['ref_bonus'] + " New referral!",
        "ref_bonus_text": EMOJI['gift'] + " You earned +5 {circle}",
        "ref_bonus_btn_disable": "Disable notifications",
        "ref_bonus_btn_close": "Close",
        "ref_notify_enabled": "🔔 Referral notifications enabled",
        "ref_notify_disabled": "🔕 Referral notifications disabled",
        "views_granted": "Granted +{views_granted} views!",
        "not_subscribed_all": "You are not subscribed to all resources",
        # Subscribe
        "subscribe_title": "Mandatory subscription",
        "subscribe_text": "To use the bot, subscribe to the channel:",
        "btn_subscribe": "Click",
        "btn_check_sub": "Check subscription",
        "sub_not_done": "You haven't subscribed to the channel. Subscribe and press \"Check subscription\".",
        # Author profile
        "btn_agree": "Start setup",
        "btn_profile_photo": "Add photo",
        "btn_profile_desc": "Change description",
        "btn_profile_price_circles": "Circle price",
        "btn_profile_price_dm": "DM price",
        "btn_withdraw": "Withdraw",
        "profile_name": "{name}",
        "profile_videos": "🎞 Uploaded total: {count}",
        "profile_likes": "Likes: {likes} • Dislikes: {dislikes}",
        "profile_photo": "Photo: {status}",
        "profile_desc": "ℹDescription: {status}",
        "profile_price_circles": "Circle price: {price}",
        "profile_price_dm": "DM price: {price}",
        "profile_bought_profile": "Bought profile: {count} times",
        "profile_bought_dm": "Bought DM: {count} times",
        "profile_earned": "Earned: {earned}",
        "profile_balance": "Your balance: {balance} ₽",
        "profile_need_content": "To appear in \"Profiles\", record at least 1 circle and set prices",
        "profile_no_photo": "No",
        "profile_no_desc": "No",
        "profile_price_default": "0 {coin}",
        "price_100": "100 ✦",
        "my_circles_text_no_profile": "<b>To have your own circles you need a profile — tap \"Author Profile\"</b>",
        "lang_select_title": "<tg-emoji emoji-id='5776233299424843260'>🌐</tg-emoji> Choose a language",
        # Checks
        "check_create_type_prompt": "Choose reward type:",
        # Checks (чеки)
        "check_create_title": EMOJI['gift'] + " Create Check",
        "check_create_amount_prompt": "Enter amount in coins (min. 10):",
        "check_create_max_uses_prompt": "Enter number of activations (1–100):",
        "check_created": EMOJI['check_btn'] + " Check created!\n\n<b>Amount:</b> {amount} {coin}\n<b>Activations:</b> {max_uses}\n<b>Link:</b> <code>https://t.me/{BOT_USERNAME}?start=check_{code}</code>\n\nCheck expires in 24 hours.",
        "check_activated": "✅ Check activated!\n\n<b>Credited:</b> +{amount} {coin}",
        "check_already_used": EMOJI['cross'] + " You have already activated this check",
        "check_expired": EMOJI['cross'] + " Check has expired",
        "check_invalid": EMOJI['cross'] + " Check not found or invalid",
        "check_fully_used": EMOJI['cross'] + " Check has been fully used",
        "check_amount_invalid": EMOJI['cross'] + " Amount must be between 10 and 10000",
        "check_max_uses_invalid": EMOJI['cross'] + " Activations must be between 1 and 100",
        # Penalty system
        "penalty_text": "{emoji_net} Penalty for unsubscribing from sponsors\n\n{emoji_sub_lock} Subscribe to sponsors and press «Check» to continue",
        # Check activation
        "check_activating": "<b>{emoji_tasks_title} Activating check...</b>",
        "check_activating_short": "<b>{emoji_tasks_title} Activating check..</b>",
        "check_already_used": EMOJI['cross'] + " <b>You have already activated this check</b>",
        "check_activations_ended": EMOJI['cross'] + " <b>Check activations have ended</b>",
        "check_activated": EMOJI['check_btn'] + " Check activated!\n\n<b>" + EMOJI['gift'] + " Credited: {reward_text} to balance</b>",
        # Subscribe only mode
        "sub_only_text": "<b>{emoji_sub_lock} Bot works for subscribers only\n\n{emoji_sub_hint} Subscribe to channels and tap \"Check\"</b>",
        # Daily tasks
        "daily_tasks_title": "<b>" + EMOJI['ad_info'] + " Tasks for today • Updates every 12h</b>",
        "special_reward": "<b>{emoji_special_reward} Special reward — {special_reward} {emoji_coin}</b>",
        "progress_text": "<b>{emoji_progress_icon} Progress: {progress_percent}%</b>",
        "all_completed": "<b>{emoji_completed} All tasks completed!\n{emoji_special_reward} Special reward {special_reward} {emoji_coin} received</b>",
        "tasks_footer": "<b>{emoji_tasks_footer} Complete tasks and earn views!</b>",
        # Sponsor prompts
        "sponsors_subscribe_text": "<b>{emoji_ad_warning} Subscribe to sponsors to get views!\n\n{emoji_ad_info} +{views_per_sponsor} views per sponsor ({sponsor_count} × {views_per_sponsor} = {total_views} {emoji_circle})\n\n{emoji_ad_premium} Don't unsubscribe from sponsors within 24h to avoid penalty!</b>",
        # Ad prompts
        "ad_warning_text": "<b>{emoji_ad_warning} Subscribe to sponsors to get views!\n\n{emoji_ad_info} +{views_per_sponsor} views per sponsor ({sponsor_count} × {views_per_sponsor} = {views_reward} {emoji_circle})\n\n{emoji_ad_premium} Don't unsubscribe from sponsors within 24h to avoid penalty!</b>",
        "ad_sponsors_text": "<b>{emoji_ad_premium} Subscribe to channels before watching circles\n\nAfter confirming subscriptions you'll get +{views_reward} {emoji_circle}\n\n{emoji_ad_info} Buy ad-free /offadd</b>",
        # Offadd purchase
        "offadd_text": "<b>{e_title} Ad-free mode\n\n{e_info} Removes the need to subscribe to resources when watching circles\n<blockquote>{e_bonus} Bonus: +5 {e_circle} every day!</blockquote>\n\n{e_timer} Choose period:</b>",
        "offadd_pay_text": "<b>{e_timer} Ad-free for {days} days\n\nPrice: {price} {e_coin}</b>",
        "offadd_success": "<b>{e_check} Ad-free active until {date}\n\n{e_bonus} Bonus: +5 {e_circle} every day</b>",
        "offadd_topup": "<b>{e_wallet} Topup {missing} {e_coin}\n\nAd-free for {days} days is missing {missing} {e_coin}</b>\n\n<b>Choose payment method:</b>",
        "offadd_d1": "1 day • 19 ✦",
        "offadd_d7": "7 days • 49 ✦",
        "offadd_d30": "30 days • 99 ✦",
        # Purchase notification
        "purchase_notification": "🎉 Someone bought access to your {what}!\n\n",
        # Payment texts
        "choose_payment_method": "Choose payment method:",
        "topup_bonus": "{emoji_check} Topup bonus!\n\n<b>Topped up:</b> {amount} {emoji_coin} ({amount_rub}₽)\n<b>Bonus (+20%):</b> {bonus} {emoji_coin}\n<b>Total credited:</b> {total} {emoji_coin}",
        "select_amount": "{label} — choose topup amount:",
        "topup_balance": "{emoji_balance} Topup {amount} {emoji_coin}\n\n<i>{emoji_timer_info} Pay via button below</i>",
        "balance_topped_up": "{emoji_balance} Balance topped up by {amount} {emoji_coin}!\n\n",
        "payment_id": "{emoji_pay_id} Payment ID: {provider_ref}\n\n{emoji_balance} Topup {display_amount}",
        "payment_success": "{emoji_check} Successful payment!\n\n{coins} {emoji_coin} credited to balance",
        # Premium texts
        "premium_tier_info": "<b>{emoji_tier} {tier_name} • {daily} ✦/day</b>\n\n{perks_text}\n\n<b>Choose duration:</b>\n\n{emoji_tag} <b>Better value long term: week −20%, month −40%.</b>",
        "premium_choose_duration": "{emoji_premium_active} {tier_name} for {days} days\n\n<b>Cost: {price} {emoji_coin}</b>\n\n<b>Choose payment method:</b>",
        "topup_for_premium": "{emoji_wallet} Topup {missing} {emoji_coin}\n\n<b>For {tier_name} for {days} days missing {missing} {emoji_coin}</b>\n\nChoose payment method:",
        "stars_topup": "{emoji_deposit} Topup {price} {emoji_coin} via Stars\n\n",
        "select_topup_amount": "Choose topup amount:",
        "premium_choose_type": "{emoji_premium_active} Choose subscription type:\n\n{emoji_lite} {lite_name}\n{lite_perks}\n\n{emoji_premium} {premium_name}\n{premium_perks}\n\n{emoji_max} {max_name}\n{max_perks}",
        # Profile
        "no_profiles": "No profiles yet",
        # Author profile
        "author_profile_gender": "{gender_emoji} {gender_text}\n\n{emoji_girl} {display_desc}\n\n{emoji_rating} Rating: {emoji_like} {total_likes} • {emoji_dislike} {total_dislikes}\n{emoji_circle} Author's circles: {total_circles}\n\n{emoji_profile} Profile: {circle_price} {emoji_coin}\n{emoji_dm_label} DM: {dm_text}\n\n{emoji_purchases} Bought: {profile_purchases} times",
        # My purchases
        "my_purchases_header": "{emoji_purchases} My purchases\n\n{emoji_profile} Profile {profile_status} • {emoji_dm_label} DM {dm_status}\n\n{emoji_rating} Rating: {emoji_like} {author_likes} • {emoji_dislike} {author_dislikes}\n{emoji_circle} Author's circles: {author_circles}\n{emoji_purchases} Bought profile: {author_profile_purchases} times\n\n{emoji_calendar} Bought: {created_str}",
        # Circle comments
        "circle_comments": "{emoji_dm_label} Circle comments\n\n",
        "write_comment": "{emoji_dm_label} Write your comment:\n\n",
        "comment_added": "Comment added!",
        # Withdrawal
        "withdraw_title": "{emoji_withdraw} Withdrawal\n\n",
        "withdraw_success": "{emoji_check} Withdrawal processed!\n\n",
        "partial_withdraw_title": "{emoji_withdraw} Partial withdrawal\n\n",
        "partial_withdraw_success": "{emoji_check} Partial withdrawal processed!\n\n",
        # Profile edit
        "profile_edit_title": "✏️ Profile edit request\n\n{sec_prof}\n\n{sec_changes}",
        "profile_edit_approved": "✅ Your profile changes approved!",
        "profile_edit_rejected": "❌ Profile edit request rejected.\n\n<b>Reason: photo or description off-topic</b>\n\n<b>Your profile remains unchanged.</b>",
        # Price edit
        "price_invalid": "❌ Invalid input\n\n<b>Price must be 30–1000</b>\n\n<b>Try again</b>",
        # Admin
        "admin_save_error": "{emoji_check_close} Error saving author application\n\nUser: <code>{user_id}</code>\nError: {e}",
        "admin_notify_error": "{emoji_check_close} Error notifying admin about application\n\nUser: <code>{user_id}</code>\nError: {e}",
        "new_application": "🟢 New application\n{sec_prof}",
        "application_approved": "✅ Your profile approved!\n\nRecord your first circles and wait for purchases",
        "application_rejected": "❌ Profile rejected by moderator.\n\n<b>Reason: photo or description off-topic</b>\n\n<b>Fill it again — takes a minute. Without profile you can't upload circles or earn.</b>",
        # DM purchase results
        "dm_purchased": "DM purchased\n\nAuthor: {author_link}\n\nAuthor DM available in profile, «My purchases» button",
        "dm_purchased_head": "{head}\n\nAuthor: {author_link}\n\nAuthor DM available in profile, «My purchases» button",
        # Offadd
        "offadd_success": "{emoji_check} Mandatory sponsor subscription disabled for 30 days\n\n<b>Ad broadcast also disabled.</b>",
        # Admin user actions
        "balance_topped_up_admin": "{emoji_check} Balance topped up!\n\n<b>User:</b> <code>{target_id}</code>\n<b>Amount:</b> {amount} {emoji_coin} ({amount_rub}₽)",
        "premium_granted_admin": "{emoji_check} Premium granted!\n\n<b>User:</b> <code>{target_id}</code>\n<b>Tier:</b> {tier}\n<b>Duration:</b> {days} days",
        "user_banned_admin": "{emoji_check} User <code>{target_id}</code> banned\n<b>Reason:</b> {reason}",
        # Admin panel
        "admin_panel": "{emoji_stats} Admin panel\n\n",
        "stats_users": "{emoji_user} Users  {health}\n\n",
        "stats_transactions": "{emoji_money} Transaction stats\n\n{sec_tx}",
        "admin_panel_short": "{emoji_stats} Admin panel\n\n",
        "stats_general": "{emoji_stats} Stats  Ref: {ref_health}  Mod: {mod_health}\n\n",
        "stats_content": "{emoji_circle} Content  {mod_health}\n\n",
        "stats_finance": "{emoji_money} Finance: {period_label}  {health}\n\n",
        "stats_referral": "{emoji_referral_title} Referral  {ref_health}\n\n",
        "stats_moderation": "🔨 Moderation\n\n",
        # Sponsors admin
        "sponsors_stats": "{emoji_stats} Sponsors\n\n",
        "sponsor_edit": "⚙️ Editing sponsor\n\n<b>ID:</b> {sid}\n<b>Title:</b> {title}\n<b>Link:</b> {url}\n<b>Chat ID:</b> {chat_id or '—'}\n<b>Status:</b> {status}\n<b>Check:</b> {check}\n\n<b>Choose field:</b>",
        "sponsor_field_edit": "⚙️ Editing field\n\n<b>Sponsor ID:</b> {sponsor_id}\n<b>Field:</b> {field_name}\n\n",
        "invalid_url": "Invalid URL",
        "field_updated": "✅ Field {field} updated",
        # Tasks admin
        "tasks_stats": "{emoji_stats} Tasks: Stats\n\n",
        "tasks_config": "⚙️ Tasks: Config\n\n<b>Choose category to manage:</b>",
        "task_category": "⚙️ {cat_emoji} {cat_name}\n\n<b>Click task to edit</b>",
        # Tops
        "tops_header": "{emoji_fire1} Tops\n\n",
        "top_balance": "{emoji_fire1} Top-30: Balance\n\n{sec_coins}\n\n{sec_views}\n\n{sec_author}",
        "top_views": "{emoji_fire1} Top-30: Views\n\n{sec_circles}\n\n{sec_authors}",
        "top_buyers": "{emoji_fire1} Top-30: Buyers\n\n{sec_deposits}\n\n{sec_profile}\n\n{sec_dm}",
        "top_referral": "{emoji_fire1} Top-30: Referral\n\n{sec_refs}\n\n{sec_invited}",
        "top_tasks": "{emoji_fire1} Top-30: Tasks\n\n{sec_tasks}\n\n{sec_cats}",
        "top_authors": "{emoji_fire1} Top-30: Authors\n\n{sec_circles}\n\n{sec_views}\n\n{sec_earn}\n\n{sec_likes}\n\n{sec_dislikes}\n\n{sec_arpu}",
        "top_sponsors": "{emoji_fire1} Top-30: Sponsors (by completed subscriptions)\n\n{sec_combined}\n\n{sec_own}\n\n{sec_pf}",
        "top_free_earn": "{emoji_fire1} Top-30: Free earnings\n\n{sec_combined}\n\n{sec_sponsors}\n\n{sec_tasks}\n\n{sec_refs}",
        # Checks admin
        "checks_manage": "🎁 Check management\n\n",
        "check_create": "🎁 Create check\n\n<b>Choose reward type:</b>",
        "no_checks": "{emoji_gift} No checks",
        "checks_list": "{emoji_gift} Managing checks: (page {page}/{total_pages})\n",
        "check_stats": "{emoji_gift} Check stats\n\n{sec_info}\n\n{sec_act}",
        # Broadcast
        "broadcast_title": "📢 Broadcast\n\n",
        "broadcast_done": "✅ Broadcast completed\n\n",
        # Ban/Unban
        "ban_title": "🔨 Ban / Unban\n\n",
        "ban_result": "✅ User <code>{target_id}</code> {action_text}",
        # Top balances
        "top_balances": "{emoji_balance} Top balances (page {page}/{total_pages})\n\n<b>Top:</b>\n",
        # Check user
        "check_user": "🔍 Check user\n\n",
        "user_profile": "👤 User profile\n\n{sec_prof}\n\n{sec_bal}\n\n{sec_act}\n\n{sec_ref}\n\n{sec_fin}",
        "user_profile_author": "👤 User profile\n\n{sec_prof}\n\n{sec_bal}\n\n{sec_act}\n\n{sec_ref}\n\n{sec_fin}\n\n{author_text}",
        "user_transactions": "📋 User transactions\n\n",
        "user_transactions_header": "{emoji_purchases} Transactions for user {name} {username} (ID: {target_id})\n\n",
        # Task edit
        "task_edit": "⚙️ Editing task\n\n<b>ID:</b> <code>{task_id}</code>\n<b>Title:</b> {name_display}\n<b>Description:</b> {description or '—'}\n<b>Target:</b> {target}\n<b>Reward:</b> {reward}\n<b>Weight:</b> {weight}\n<b>Status:</b> {status}\n\n<b>Choose field to edit:</b>",
        "task_field_edit": "{emoji_settings} Editing field\n\n<b>Task:</b> <code>{task_id}</code>\n<b>Field:</b> {field_name}\n\n",
        "invalid_field_value": "Invalid value for field {field}",
        # File ID restore
        "restoring_file_id": "{emoji_check} Restoring file_id: {i}/{total}\n",
        "restore_done": "{emoji_check} Restore completed\n\n",
        # Promo codes
        "promo_created": "{emoji_check} Promo code created!\n\n<b>Code:</b> <code>{code}</code>\n<b>Type:</b> {ptype}\n<b>Value:</b> {value}\n<b>Max uses:</b> {max_uses}\n<b>Expires:</b> {expires}",
        "promo_deleted": "{emoji_check} Promo code <code>{code}</code> deleted",
        "promo_activated": "{emoji_check} Promo code activated!\n\n<b>Reward:</b> {reward_text}\n<b>Uses:</b> {used_count}/{max_uses}",
        "no_promos": "No promo codes",
        "promo_list": "Promo codes list",
        # Check creation wizard
        "check_create_title": EMOJI['gift'] + " Create check",
        "check_amount_prompt": "<b>Enter amount in {unit} (min. 10):</b>",
        "check_max_uses_prompt": "<b>Enter number of activations (1–100):</b>",
        "check_amount_invalid": EMOJI['cross'] + " Invalid amount. Enter amount in coins (min. 10):",
        "check_max_uses_invalid": EMOJI['cross'] + " Invalid count. Enter (1-100):",
        "check_created_final": EMOJI['check_btn'] + " Check created!\n\n<b>Type:</b> {type_text}\n<b>Amount:</b> {reward_text}\n<b>Activations:</b> {max_uses}\n<b>Link:</b> <code>{check_link}</code>\n\n",
        # Log channel
        "log_channel_saved": "Log channel saved: <code>{chat_id}</code>",
        "log_channel_error": "Error: can only save main log channel (<code>{main_id}</code>) or already configured (<code>{current_id}</code>). Forwarded channel: <code>{chat_id}</code>",
        # Callback answers
        "insufficient_funds": "Insufficient funds\n\nTop up balance, invite referrals or complete tasks",
        "no_sponsors_now": "No sponsors right now, come back in 5 minutes",
        "sponsors_check_success": "✅ Check passed!",
        "sponsors_check_fail": "❌ You are not subscribed to all resources",
        "views_granted": "You received +{views_granted} views!",
        "not_subscribed_all": "You didn't subscribe to all resources!",
        "no_sponsors": "No sponsors",
        "access_denied": "No access",
        "check_not_found": "Check not found",
        "check_deleted": "Check {code} deleted",
        "broadcast_text_required": "Text is required for broadcast",
        "bot_not_admin": "{emoji_check_close} Bot is not admin in chat <code>{chat_id}</code>. Add bot as admin and try again.",
        "admin_check_failed": "{emoji_check_close} Failed to check admin status: {e}",
        "invalid_id": "Invalid ID",
        "sponsor_not_found": "Sponsor #{sid} not found",
        "sponsor_deleted": "Sponsor #{sid} deleted. OWN sponsors left: <b>{count}</b>",
        "sponsor_disabled": "Sponsor #{sid} disabled. OWN sponsors left: <b>{count}</b>",
        "sponsor_enabled": "Sponsor #{sid} enabled. Total OWN sponsors: <b>{count}</b>",
        "no_own_sponsors": "No OWN sponsors yet",
        "invalid_type": "Invalid type. Valid: {valid_types}",
        "invalid_tier": "Invalid tier. Valid: lite, premium, max",
        "promo_exists": "Promo code with this code already exists",
        "promo_not_found": "Promo code not found",
        "promo_expired": "Promo code expired",
        "promo_exhausted": "Promo code exhausted",
        "unknown_promo_type": "Unknown promo type",
        "temporarily_unavailable": "Temporarily unavailable",
        "sbp_unavailable": "SBP temporarily unavailable",
        "payment_external_wip": "External payment in development",
        "unknown_tier": "Unknown tier",
        "insufficient_funds_short": "Insufficient funds\n\nTop up balance or invite referrals",
        "invalid_format": "Invalid format",
        "application_pending": "Your application is under review",
        "check_invalid": EMOJI['cross'] + " Check not found or invalid",
        "check_expired": EMOJI['cross'] + " Check has expired",
        "tasks_refresh_in": "New tasks in",
        "thanks_for_support": "Thanks for supporting the bot {emoji_premium_active}",
        "payment_unknown": "<b>Payment error: unknown payment</b>",
        "payment_failed": "Failed to create invoice, try later",
        "dm_not_selling": "DM is not being sold",
        "dm_selling_disabled": "DM selling disabled",
        "profile_pending": "Your profile is under review",
        "price_already_set": "Price already set: {price} ✦",
        "circle_price_updated": "Circle price updated: {price} ✦",
        "submitted_for_moderation": "Submitted for moderation",
        "application_not_found": "Application not found",
        "approved": "Approved",
        "rejected": "Rejected",
        "dm_price_updated": "DM price updated: {price} ✦",
        "price_must_be_50_1000": "Price must be 50-1000. Try again.",
        "no_approved_profile": "No approved profile. Create author profile first.",
        "circle_sent_for_moderation": "Circle sent for moderation",
        "circle_not_found": "Circle not found",
        "deleted_circle_restored": "✅ This was a deleted circle\n\nNow shown in bot again",
        "video_save_error": "Error saving video",
        "like_removed": "Like removed",
        "like_added": "Like added!",
        "dislike_removed": "Dislike removed",
        "dislike_added": "Dislike added!",
        "no_views_left": "No views left\n\nTop up balance, invite referrals or complete tasks",
        "circle_not_found_buy": "Circle not found",
        "profile_not_found_buy": "Profile not found",
        "access_already_active": "Access already active",
        "no_circles_yet": "You don't have circles yet",
        "author_no_circles": "This author has no circles yet",
        "author_no_more_circles": "Author has no more circles",
        "profile_not_found": "Profile not found",
        "invalid_format_user_amount": "<b>Invalid format. user_id and amount must be numbers.</b>",
        "usage_set_premium": "<b>Usage:</b> /set_premium <user_id> <tier> <days>\n\nTiers: lite, premium, max",
        "invalid_format_user_days": "<b>Invalid format. user_id and days must be numbers.</b>",
        "invalid_tier": "<b>Invalid tier.</b> Valid: lite, premium, max",
        "usage_ban": "<b>Usage:</b> /ban <user_id> [reason]",
        "invalid_user_id": "<b>Invalid user_id</b>",
        "user_not_found": "<b>User not found</b>",
        "payment_data_error": "<b>Error: invalid payment data</b>",
        "invalid_tier_admin": "<b>Error: invalid tier</b>",
        "feature_wip": "Feature in development",
        "no_changes_to_save": "No changes to save",
        "partial_withdraw_success": "{emoji_check} Partial withdrawal processed!\n\nAmount: {amount:.2f}₽ ({coins_amount} coins)\n\nWait for transfer to specified details.",
        "admin_save_error": "{emoji_check_close} Error saving author application\n\nUser: <code>{user_id}</code>\nError: {e}",
        "admin_notify_error": "{emoji_check_close} Error notifying admin about application\n\nUser: <code>{user_id}</code>\nError: {e}",
        "application_submit_error": "Error submitting application. Try later.",
        "profile_pending_circles": "<b>Your profile application is under review. Circles will be reviewed after profile approval.</b>",
        "no_approved_profile_circles": "<b>You don't have an approved profile. Create author profile first.</b>",
        "no_approved_profile_circles_alert": "No approved profile",
        "circle_submit_error": "Error",
        "circle_moderated": "Circle sent for moderation",
        "deleted_circle_restored_alert": "✅ This was a deleted circle\n\nNow shown in bot again",
        "video_save_error_alert": "Error saving video",
        "like_removed_alert": "Like removed",
        "like_added_alert": "Like added!",
        "dislike_removed_alert": "Dislike removed",
        "dislike_added_alert": "Dislike added!",
        "no_views_left_alert": "No views left\n\nTop up balance, invite referrals or complete tasks",
        "circle_not_found_alert": "Circle not found",
        "profile_not_found_alert": "Profile not found",
        "access_already_active_alert": "Access already active",
        "no_circles_yet_alert": "You don't have circles yet",
        "author_no_circles_text": "<b>This author has no circles yet</b>",
        "author_no_more_circles_alert": "Author has no more circles",
        "profile_not_found_admin": "Profile not found",
        "withdraw_enter_valid_amount": "<b>{emoji_info} <i>Enter a valid number (e.g. 500 or 500.50)</i></b>",
        "withdraw_min_amount": "<b>{emoji_info} <i>Minimum withdrawal amount — {min_amount}₽</i></b>",
        "withdraw_max_amount": "<b>{emoji_info} <i>Maximum amount — {max_amount}₽</i></b>",
        "stars_enter_valid_number": "<b>{emoji_info} <i>Enter a valid number</i></b>",
        "stars_min_amount": "<b>{emoji_info} <i>Minimum amount — {min_stars} {stars_emoji}</i></b>",
        "stars_max_amount": "<b>{emoji_info} <i>Maximum amount — {max_stars} {stars_emoji}</i></b>",
        "stars_insufficient": "<b>{emoji_info} <i>Insufficient Stars for purchase ({price} {coin_emoji} needed)</i></b>",
        "stars_invoice_error": "<b>{emoji_info} <i>Failed to create invoice, try later</i></b>",
        "invalid_format_user_amount_admin": "<b>Invalid format. user_id and amount must be numbers.</b>",
        "usage_set_premium_admin": "<b>Usage:</b> /set_premium <user_id> <tier> <days>\n\nTiers: lite, premium, max",
        "invalid_format_user_days_admin": "<b>Invalid format. user_id and days must be numbers.</b>",
        "invalid_tier_admin_text": "<b>Invalid tier.</b> Valid: lite, premium, max",
        "usage_ban_admin": "<b>Usage:</b> /ban <user_id> [reason]",
        "invalid_user_id_admin": "<b>Invalid user_id</b>",
        "user_not_found_admin": "<b>User not found</b>",
        "payment_data_error_admin": "<b>Error: invalid payment data</b>",
        "invalid_tier_admin_admin": "<b>Error: invalid tier</b>",
        # Missing translations for hardcoded strings
        "topup_amount_prompt": "<b>Choose topup amount:</b>",
        "invalid_input_price_30_1000": "<b>Invalid input</b>\n\n<b>Price must be 30-1000</b>\n\n<b>Try again</b>",
        "invalid_input_price_50_1000": "<b>Invalid input</b>\n\n<b>Price must be 50-1000</b>\n\n<b>Try again</b>",
        "profile_purchased": "<b>Profile purchased\n\nAuthor: {author_link}\n\nAuthor's circles available in profile, \"My purchases\" button</b>",
        "dm_purchased_head": "<b>{head}\n\nAuthor: {author_link}\n\nAuthor DM available in profile, \"My purchases\" button</b>",
        "my_purchases_empty": "<b>My purchases\n\nPurchase history is empty.</b>",
        "comment_length_error": "<b>Comment must be 1-500 characters</b>",
        "ad_broadcast_disabled": "<b>Ad broadcast also disabled.</b>",
        "amount_must_be_positive": "<b>Amount must be greater than 0</b>",
        "days_must_be_1_365": "<b>Days must be 1-365</b>",
        "no_transactions": "<b>No transactions found</b>",
        "enter_start_date": "<b>Enter start date (YYYY-MM-DD):</b>",
        "enter_end_date": "<b>Enter end date (YYYY-MM-DD):</b>",
        "sponsor_added": "<b>✅ Sponsor added successfully</b>",
        "select_field": "<b>Select field:</b>",
        "invalid_link": "<b>Invalid link</b>\nLink must start with http:// or https://",
        "select_category": "<b>Select category to manage:</b>",
        "click_task_to_edit": "<b>Click task to edit</b>",
        "select_reward_type": "<b>Choose reward type:</b>",
        "need_user_id": "<b>user_id required</b>",
        "invalid_id_format": "<b>Invalid ID format</b>",
        "user_action_done": "<b>✅ User <code>{target_id}</code> {action_text}</b>",
        "select_field_edit": "<b>Select field to edit:</b>",
        "restoring_file_ids": "{emoji_check} Starting file_id restore: {i}/{total}\n",
        "all_circles_have_file_id": "<b>{emoji_check} All circles already have file_id</b>",
        "enter_amount": "<b>Enter amount in {unit} (min. 10):</b>",
        "invalid_amount": "<b>" + EMOJI['cross'] + " Invalid amount. Enter amount in coins (min. 10):</b>",
        "invalid_count": "<b>" + EMOJI['cross'] + " Invalid count. Enter (1-100):</b>",
        "no_circles_for_viewing": "<b>No circles available for viewing</b>",
        "need_author_profile": "<b>To upload circles you need an author profile — tap \"Author Profile\"</b>",
        "no_circles_yet_send": "<b>You don't have circles yet — You can send circles to chat anytime</b>",
        "earn_intro": "<b>Want to earn in Kruzhki?</b>\n\n<b>1. {emoji_profile} Set up your profile beautifully and attractively!</b>\n<b>— Set a fair price</b>\n<b>— Add a beautiful photo</b>\n<b>— Write an attractive description</b>\n\n<b>2. {emoji_18} Upload interesting circles to attract more people</b>\n\n<b>3. {emoji_question} How does it work?</b>\n<b>Users will see your circles and have access to view your profile. So make a very attractive profile and lots of interesting circles</b>\n\n<b>4. Available withdrawal methods {emoji_money}</b>\n<b>{emoji_crypto_usdt} Crypto</b>\n<b>{emoji_star} TG Stars</b>\n<b>{emoji_card} Card transfer</b>\n\n<b>From every purchase you earn 50% in coins {coin}</b>\n\n<b>Press the agreement button to start setting up your profile.</b>",
        "btn_no": "<b>No</b>",
        "checking_subscriptions": "<b><i>Checking subscriptions...</i></b>",
        "author_no_circles_text": "<b>This author has no circles yet</b>",
        # Payment and premium texts used in code
        "balance_topped_up": "<b>{emoji_balance} Balance topped up by {amount} {emoji_coin}!</b>\n\n",
        "choose_payment_method": "<b>Choose payment method:</b>",
        "premium_choose_duration": "{emoji_premium_active} {tier_name} for {days} days\n\n<b>Cost: {price} {emoji_coin}</b>\n\n<b>Choose payment method:</b>",
        "premium_tier_info": "<b>{emoji_tier} {tier_name} • {daily} ✦/day</b>\n\n{perks_text}\n\n<b>Choose duration:</b>\n\n{emoji_tag} <b>Better value long term: week −20%, month −40%.</b>",
        "promo_deleted": "{emoji_check} Promo code <code>{code}</code> deleted",
        "select_amount": "{label} — choose topup amount:",
        "stars_topup": "{emoji_deposit} Topup {price} {emoji_coin} via Stars\n\n",
        "thanks_for_support": "Thanks for supporting the bot {emoji_premium_active}",
        "topup_bonus": "{emoji_check} Topup bonus!\n\n<b>Topped up:</b> {amount} {emoji_coin} ({amount_rub}₽)\n<b>Bonus (+20%):</b> {bonus} {emoji_coin}\n<b>Total credited:</b> {total} {emoji_coin}",
        "topup_for_premium": "{emoji_wallet} Topup {missing} {emoji_coin}\n\n<b>For {tier_name} for {days} days missing {missing} {emoji_coin}</b>\n\nChoose payment method:",
        "k_b_p0_b": "<b>{p0}</b>\n\n<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Balance</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Coins: {p1} {p2} </b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Views: {p3} {p4} </b></blockquote>\n\n<tg-emoji emoji-id='5258096772776991776'>📋</tg-emoji> <b>{p5}: {p6} {p7} </b>",
        "k_p0_ch_p1": "{p0} h {p1} m",
        "k_tg_emoji_emoji": "<tg-emoji emoji-id='6032693626394382504'>👤</tg-emoji> <b>Your profile — {p0}</b>\n\n<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Balance</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Coins: {p1} {p2} </b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Views: {p3} {p4} </b></blockquote>\n\n<b>{p5} {p6}: {p7}</b>\n\n<b>{p8} {p9}: {p10}</b>\n<b>{p11} {p12}: {p13}</b>\n\n<b>{p14}</b>",
        "k_b_p0_popolnenie": "<b>{p0} Replenishment on {p1} {p2} </b>\n\n<b><i>{p3} Pay using the button below</i></b>",
        "k_b_p0_id": "<b>{p0} Payment ID: {p1}</b>\n\n<b>{p2} Replenishment on {p3}</b>\n<blockquote><b><i>{p4} Payment active for 15 minutes</i></b></blockquote>",
        "k_b_p0_p1": "<b>{p0} {p1} </b>\n\n<b>{p2} {p3} </b>\n\n<b>{p4} Rating: {p5} {p6} • {p7} {p8} </b>\n<b>{p9} Circles from the author: {p10}</b>\n\n<b>{p11} Profile: {p12} {p13} </b>\n<b>{p14} Personal: {p15}</b>\n\n<b>{p16} Bought: {p17} times</b>\n\n<i>After saving, the application will be sent to the admin. Change the photo and description immediately before sending.</i>",
        "k_b_zayavka_na": "<b>✏️ Application to edit profile</b>\n\n{p0}\n\n {p1}",
        "k_b_p0_p1_2": "<b>{p0} {p1} </b>\n\n<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Balance</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Coins: {p2} {p3} </b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Views: {p4} {p5} </b></blockquote>\n\n<b>{p6} {p7}: {p8}</b>\n\n<b>{p9} {p10}: {p11}</b>\n<b>{p12} {p13}: {p14}</b>\n\n<b>{p15}</b>",
        "k_b_novaya_zayavka": "<b>🟢 New application</b>\n{p0}",
        "k_b_p0_pro": "<b>{p0} PRO Mugs (page {p1}/{p2})</b>",
        "k_b_vsego_pro": "<b>Total PRO circles: {p0}</b>",
        "k_i_minimum_50": "<i>Minimum 50 likes to get into PRO</i>",
        "k_p0_ocenka_p1": "{p0} Rating: {p1} {p2} • {p3} {p4}",
        "k_p0_kruzhochkov_u": "{p0} Circles from the author: {p1}",
        "k_p0_profil_p1": "{p0} Profile: {p1} {p2}",
        "k_p0_lichka_p1": "{p0} Personal: {p1}",
        "k_p0_kupili_p1": "{p0} Bought: {p1} times",
        "k_pre_b_p0": "<b>{p0} </b>\n\n<b>{p1}</b>\n\n<b>{p2}</b>\n<b>{p3}</b>\n\n<b>{p4}</b>\n<b>{p5}</b>\n\n<b>{p6}</b>\n\n<b><i>{p7} Purchasing a profile opens all circles for this author</i></b>",
        "k_b_p0_moi": "<b>{p0} My purchases</b>\n\n<b>{p1}/{p2} • Author's profile</b>\n<b>{p3} Profile {p4} • {p5} Personal {p6}</b>\n\n<b>{p7} {p8} </b>\n\n<b>{p9} {p10} </b>\n\n<b>{p11} Rating: {p12} {p13} • {p14} {p15} </b>\n<b>{p16} Circles from the author: {p17}</b>\n<b>{p18} Profile purchased: {p19} times</b>\n\n<b>{p20} Purchased: {p21}</b>\n{p22}",
        "k_b_p0_kommentarii": "<b>{p0} Comments to the circle</b>",
        "k_b_p0_p1_3": "<b>{p0} {p1} </b>\n\n<b>{p2} {p3} </b>\n\n<b>{p4} Rating: {p5} {p6} • {p7} {p8} </b>\n<b>{p9} Circles from the author: {p10}</b>\n\n<b>{p11} Profile: {p12} {p13} </b>\n<b>{p14} Personal: {p15}</b>\n\n<b>{p16} Bought: {p17} times</b>\n\n<b><i>{p18} Purchasing a profile opens all circles for this author</i></b>",
        "k_b_p0_admin": "<h1>{p0} Admin panel</h1><br><blockquote>{p0} Select section</blockquote>",
        "k_b_p0_profil": "<b>{p0} User profile</b>\n\n {p1} <b>Name:</b> {p2} ({p3})\n {p4} <b>ID:</b> <code>{p5}</code>\n {p6} <b>Language:</b> {p7}\n {p8} <b>Premium:</b> {p9}\n\n {p10} <b>Balance:</b>\n├ {p11} <b>Coins:</b> {p12:,} {p13} ({p14:,}₽)\n\n {p15} <b>Mugs viewed:</b> {p16:,}\n {p17} <b>Profiles viewed:</b> {p18:,}\n {p19} <b>Mugs uploaded:</b> {p20:,} (under moderation: {p21:,})\n {p22} <b>Like:</b> {p23:,} | {p24} <b>Dislikes:</b> {p25:,}\n {p26} <b>Profile viewed:</b> {p27:,}\n {p28} <b>Profiles purchased:</b> {p29:,} | {p30} <b>Personal purchase:</b> {p31:,}\n {p32} <b>Earned:</b> {p33:,} {p34} ({p35:,}₽)\n\n {p36} <b>Referrals:</b>\n├ {p37} <b>Invited:</b> {p38:,}\n├ {p39} <b>Completed:</b> {p40:,}\n└ {p41} <b>Earned:</b> {p42:,} {p43} ({p44:,}₽)\n\n {p45} <b>Finance:</b>\n├ {p46} <b>Replenishment of balance:</b> {p47:,}₽\n├ {p48} <b>Premium purchased:</b> {p49:,}₽\n└ {p50} <b>Ref. earnings:</b> {p51:,} ₽\n {p52}\n\n {p53} <b>Operation history:</b>\n {p54}",
        "k_b_p0_tranzakcii": "<b>{p0} User transactions {p1} {p2} (ID: {p3})</b>",
        "k_b_p0_polzovateli": "<b>{p0} Users</b> {p1}\n\n {p2}\n\n {p3}\n\n {p4}\n\n {p5}",
        "k_b_p0_statistika": "<b>{p0} Transaction statistics</b>\n\n {p1}",
        "k_b_p0_statistika_2": "<b>{p0} Statistics</b> Ref: {p1} Mod: {p2}\n\n {p3}\n\n {p4}\n\n {p5}\n\n {p6}\n\n {p7}\n\n {p8}\n\n {p9}",
        "k_b_p0_kontent": "<b>{p0} Content</b> {p1}\n\n {p2}\n\n {p3}\n\n {p4}\n\n {p5}\n\n {p6}",
        "k_b_p0_finansy": "<b>{p0} Finance: {p1}</b> {p2}\n\n {p3}\n\n {p4}\n\n {p5}",
        "k_b_p0_referalka": "<b>{p0} Referral</b> {p1}\n\n {p2}\n\n {p3}\n\n {p4}",
        "k_b_moderaciya_b": "<b>🔨 Moderation</b>\n\nSelect a tool:",
        "k_p0_podpiski_own": "{p0} OWN SUBSCRIPTIONS\nTotal: {p1}\n  ├─ Active: {p2}\n  ├─ Not counted: {p3}\n  └─ completed: {p4}",
        "k_p0_podpiski_piarflow": "{p0} PIARFLOW SUBSCRIPTIONS\nTotal: {p1}\n  ├─ Subscribed: {p2}\n  └─ Not counted: {p3}\n\nSubscriptions: {p4}\n  ├─ Active Subscribed: {p5}\n  ├─ Active Not counted: {p6}\n  └─ completed: {p7}\n\n {p8}",
        "k_b_p0_sponsory": "<b>{p0} Sponsors</b>\n\n{p1}",
        "k_b_redaktirovanie_sponsora": "<b>⚙️ Editing sponsor</b>\n\n<b>ID:</b> {p0}\n<b>Name:</b> {p1}\n<b>Link:</b> {p2}\n<b>Chat ID:</b> {p3}\n<b>Status:</b> {p4}\n<b>Check:</b> {p5}\n\n {p6}",
        "k_b_p0_zadaniya": "<b>{p0} Tasks: Statistics</b>\n\n {p1}",
        "k_b_zadaniya_konfiguraciya": "<b>⚙️Tasks: Configuration</b>\n\n {p0}\n\n {p1}",
        "k_b_p0_topy": "<b>{p0} Tops</b>\n\nSelect category (top 30):",
        "k_b_p0_top": "<b>{p0} Top 30: Balance</b>\n\n{p1}\n\n {p2}\n\n {p3}",
        "k_b_p0_top_2": "<b>{p0} Top 30: Views</b>\n\n{p1}\n\n {p2}",
        "k_b_p0_top_3": "<b>{p0} Top 30: Buyers</b>\n\n{p1}\n\n {p2}\n\n {p3}",
        "k_b_p0_top_4": "<b>{p0} Top 30: Referral</b>\n\n{p1}\n\n {p2}",
        "k_b_p0_top_5": "<b>{p0} Top 30: Tasks</b>\n\n{p1}\n\n {p2}\n\n {p3}",
        "k_b_p0_top_6": "<b>{p0} Top 30: Authors</b>\n\n{p1}\n\n {p2}\n\n {p3}\n\n {p4}\n\n {p5}\n\n {p6}",
        "k_b_p0_top_7": "<b>{p0} Top 30: Sponsors (by active subscriptions)</b>\n\n{p1}\n\n {p2}",
        "k_b_p0_top_8": "<b>{p0} Top 30: Earning money for free</b>\n\n{p1}\n\n {p2}\n\n {p3}\n\n {p4}",
        "k_b_p0_statistika_3": "<b>{p0} Receipt statistics</b>\n\n{p1}\n\n {p2}",
        "k_b_rassylka_zavershena": "<b>✅ Mailing complete</b>\n\n✅ Sent by: {p0}\n❌ Errors: {p1}\n👤 Total users: {p2}",
        "k_b_p0_top_9": "<b>{p0} Top balances</b> (page {p1}/ {p2})\n\n {p3} <b>Total coins:</b> {p4:,}\n {p5} <b>Total views:</b> {p6:,}\n {p7} <b>Total author's balance:</b> {p8:,.2f}₽\n\n<b>Top:</b>",
        "k_b_profil_polzovatelya": "<b>👤 User profile</b>\n\n{p0}\n\n {p1}\n\n {p2}\n\n {p3}\n\n {p4}",
        "k_b_redaktirovanie_zadaniya": "<b>⚙️ Editing a task</b>\n\n {p0} <b>Category:</b> {p1}\n<b>ID:</b> <code>{p2}</code>\n<b>Name:</b> {p3}\n<b>Description:</b> {p4}\n<b>Target:</b> {p5}\n<b>Reward:</b> {p6}\n<b>Weight:</b> {p7}\n<b>Status:</b> {p8}\n\n {p9}",
        "k_klikni": "Click",
        "k_p0_own_sponsor": "{p0} OWN sponsor added:\nType: <b>{p1}</b>\nURL: {p2}\nchat_id: <code>{p3}</code>\nCheck: {p4}\nTask ID: <code>{p5} </code>\nTarget: <code>{p6} </code>\n\n {p7}\n\nTotal OWN sponsors: <b>{p8}</b>",
        "k_b_own_sponsory": "<b>OWN-sponsors:</b>",
        "k_b_promokody_b": "<b>📋 Promo codes:</b>",
        "k_b_cheki_b": "<b>🎁 Checks:</b>",
        "k_b_net_b": "<b>No</b>",
        "k_anketa_ne_naydena": "Profile not found",
        "k_dostup_uzhe_aktiven": "Access is already active",
        "k_lichka_kupлена": "DM purchased",
        "k_premium_uspeh": "Thanks for your purchase!\n\nPremium active until {date}",
        "k_nedostatochno_sredstv_popolnite": "Insufficient funds\n\nTop up your balance or invite referrals",
        "k_tg_emoji_emoji_2": "<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Balance</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Coins: {p0} {p1} </b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Views: {p2} {p3} </b></blockquote>\n\n<blockquote><b>{p4} </b></blockquote>\n\n {p5}",
        "k_net_opisaniya": "No description",
        "k_devushka": "Young woman",
        "k_ne_prodaetsya": "Not for sale",
        "k_i_posle_sohraneniya": "<i>After saving, the application will be sent to the admin. Change the photo and description immediately before sending.</i>",
        "k_b_p0_p1_4": "<b>{p0} {p1} </b>\n\n<b>{p2} {p3} </b>\n\n<b>{p4} Rating: {p5} {p6} • {p7} {p8} </b>\n<b>{p9} Circles from the author: {p10}</b>\n\n<b>{p11} Profile: {p12} {p13} • Sold: {p14} {p15} {p16:g} {p17} </b>\n<b>{p18} Personal: {p19} • Sold: {p20} {p21} {p22:g} {p23} </b>\n\n<b>{p24} Bought: {p25} times • Earned: {p26} {p27} ({p28})</b>\n\n<b>{p29} Author's balance: {p30:g} {p31} ({p32})</b>",
        "k_b_p0_p1_5": "<b>{p0} {p1} </b>\n\n<b>{p2} {p3} </b>\n\n<b>{p4} Rating: {p5} {p6} • {p7} {p8} </b>\n<b>{p9} Circles from the author: {p10}</b>\n\n<b>{p11} Profile: {p12} {p13} </b>\n<b>{p14} Personal: {p15}</b>\n\n<b>{p16} Bought: {p17} times</b>",
        "k_net": "No",
        "k_profil": "Profile",
        "k_izmeneniya": "Changes",
        "k_paren": "Boy",
        "k_ne_prodavat": "Do not sell",
        "k_anketa": "Questionnaire",
        "k_i_kommentariev_poka": "<i>No comments yet</i>",
        "k_i_net_operaciy": "└ <i>No operations</i>",
        "k_p0_b_avtor": "{p0} <b>Author:</b>\n├ {p1} <b>Mug:</b> {p2:,} (active: {p3:,})\n├ {p4} <b>Like:</b> {p5:,} | {p6} <b>Dislikes:</b> {p7:,}\n└ {p8} <b>Views:</b> {p9:,}",
        "k_b_p0_istoriya": "<b>{p0} Transaction history</b>\n\n<i>{p1}</i>",
        "k_b_p0_istoriya_2": "<b>{p0} Transaction history</b> (page {p1}/ {p2})",
        "k_polzovateli": "👥 Users",
        "k_yazyki": "🌐 Languages",
        "k_lenta": "📋 Tape",
        "k_premium_po_tire": "💎Dash Premium",
        "k_statistika_tranzakciy": "💰 Transaction statistics",
        "k_kruzhki": "🎬 Mugs",
        "k_finansy_za_vse": "💰 Finance (all time)",
        "k_zadaniya": "📋Tasks",
        "k_referalka": "🔗 Referral",
        "k_sponsory_own": "📋 Mandatory subscriptions",
        "k_sponsory_piarflow": "🤝 Sponsors: PIARFLOW",
        "k_sponsory_all": "🌐 Sponsors",
        "k_sponsory_flyer": "📣 Sponsors: FLYER",
        "k_sponsory_mgram": "💰 Sponsors: MGRAM",
        "k_sponsory_tgrass": "🌿 Sponsors: TGRASS",
        "k_sponsory_botohub": "🤖 Sponsors: BOTOHUB",
        "k_sponsory_trafsly": "🚗 Sponsors: TRAFSLY",
        "k_sponsory_traffy": "💸 Sponsors: TRAFFY (USD)",
        "k_sponsory_linkni": "🔗 Sponsors: LINKNI",
        "k_moderaciya": "Moderation",
        "k_aktivnye": "Active",
        "k_otpisok": "Unsubscribes",
        "k_aktivnyh_shtrafov": "Active penalties",
        "k_po_servisam": "By service",
        "k_otklonennye": "Rejected",
        "k_udalennye": "Deleted",
        "k_avtory": "👤 Authors",
        "k_dohod_avtorov": "💰 Authors' income",
        "k_top_5_avtorov": "🏆 Top 5 earning authors",
        "k_segodnya": "Today",
        "k_dohod": "💳 Income",
        "k_dohod_popolneniya": "💳 Top-up revenue",
        "k_dohod_sponsory": "🌐 Sponsor revenue",
        "k_metod_sbp": "SBP",
        "k_metod_cryptobot": "CryptoBot",
        "k_metod_xrocket": "xRocket",
        "k_metod_direct": "Direct transfer",
        "k_metod_stars": "Stars",
        "k_rashod": "💸 Consumption",
        "k_pribyl": "💰 Profit",
        "k_obschaya_statistika": "📊 General statistics",
        "k_top_30_refovodov": "🏆 Top 30 referral guides",
        "k_otpiski_p0_bez": "Unsubscribes: {p0}\n  ├─ No penalty: {p1}\n  ├─ With penalty: {p2}\n  ├─ Returned: {p3}\n  └─ Active penalties: {p4}",
        "k_otpiski_p0_vernul": "Unsubscribes: {p0}\n  ├─ Returned: {p1}\n  └─ Active penalties: {p2}",
        "k_piarflow_shtrafy_otpiski": "⚠️ PIARFLOW Fines / Unsubscribes / Refunds",
        "k_b_upravlenie_own": "<b>⚙️ OWN sponsor management</b>\n\nThere are no sponsors. Add via /add",
        "k_vkl": "✅ On",
        "k_vykl": "❌ Off",
        "k_obyaz": "🔒 Obligation.",
        "k_ne_obyaz": "🔓 Not obligatory.",
        "k_nazvanie_tekst": "title (text)",
        "k_ssylka_https": "link (https://...)",
        "k_chat_id_kanala": "chat_id of the channel (number, for example -1001234567890)",
        "k_donatnye": "Donate",
        "k_tyazhelye": "Heavy",
        "k_srednie": "Average",
        "k_legkie": "Lungs",

        "k_monety_p0": "Coins {p0}",
        "k_prosmotry_p0": "Views {p0}",
        "k_avtorskiy_balans_p0": "Author's balance {p0}",
        "k_kruzhki_p0": "Mugs {p0}",
        "k_ankety_p0": "Profiles {p0}",
        "k_top_po_popolneniyam": "Top replenishments {p0}",
        "k_kupleno_profiley_p0": "Purchased profiles {p0}",
        "k_kupleno_lichek_p0": "Purchased personal {p0}",
        "k_po_zarabotku_p0": "By earnings {p0}",
        "k_po_priglashennym_p0": "By invitees {p0}",
        "k_vypolneno_zadaniy_p0": "Completed tasks {p0}",
        "k_kategorii_za_24ch": "Categories for 24 hours {p0}",
        "k_top_zadaniy_p0": "Top tasks {p0}",
        "k_top_yuzerov_p0": "Top users {p0}",
        "k_cat_donation": "Donations",
        "k_cat_hard": "Hard",
        "k_cat_medium": "Medium",
        "k_cat_easy": "Easy",
        "k_cat_special": "Special",
        "k_task_special_all": "Special reward (all tasks)",
        "k_kruzhkov_p0": "Kruzhkov {p0}",
        "k_prosmotrov_p0": "Views {p0}",
        "k_zarabotok_p0": "Earnings {p0}",
        "k_laykov_p0": "Likes {p0}",
        "k_dizlaykov_p0": "Dislikes {p0}",
        "k_obschiy_zarabotok_p0": "Total earnings {p0}",
        "k_sponsory_p0": "Sponsors {p0}",
        "k_zadaniya_p0": "Quests {p0}",
        "k_referalka_p0": "Referral {p0}",
        "k_b_p0_chekov": "<b>{p0} No receipts</b>",
        "k_b_p0_upravlenie": "<b>{p0} Receipt management:</b> (page {p1}/ {p2})\n {p3}\n\n {p4}",
        "k_aktiven": EMOJI['check_btn'] + " Active",
        "k_neaktiven": EMOJI['cross'] + " Inactive",
        "k_monetki": "Coins",
        "k_prosmotry": "Views",
        "k_bessrochno": "indefinitely",
        "k_informaciya": "Information",
        "k_aktivacii": "Activations",
        "k_balans": "Balance",
        "k_aktivnost": "Activity",
        "k_referaly": "Referrals",
        "k_finansy": "Finance",
        "k_net_profilya_avtora": "No author profile",
        "k_b_profil_polzovatelya_2": "<b>👤 User profile</b>\n\n{p0}\n\n {p1}\n\n {p2}\n\n {p3}\n\n {p4}\n\n {p5}",
        "k_vklyucheno": "✅ Included",
        "k_vyklyucheno": "❌ Off",
        "k_cel_chislo": "target (number)",
        "k_nagrada_v_monetah": "reward in coins (number)",
        "k_nagrada_v_prosmotrah": "reward in views (number)",
        "k_ves_chislo_chem": "weight (number, the more, the more often it falls)",
        "k_kategoriya_donation_hard": "category (donation/hard/medium/easy)",
        "k_otobrazhaemoe_nazvanie_tekst": "display title (text)",
        "k_opisanie_tekst": "description (text)",
        "k_b_veb_app": "⚠️ <b>Web App</b>: the transition CANNOT be checked - get_chat_member does not see the opening of the Mini App. The sponsor was added by trust (check=0).",
        "k_code_p0_code": "<code>{p0}</code> | {p1}={p2} | max: {p3} | Meas: {p4} | total activations: {p5} | to: {p6} |  {p7}",
        "k_monetkah": "coins",
        "k_prosmotrah": "views",
        "k_code_p0_code_2": "<code>{p0}</code> | {p1} {p2} {p3} | max: {p4} | Meas.: {p5} | to: {p6} |  {p7}",
        "k_ne_zadan": "not specified",
        "k_kruzhkam": "mugs",
        "k_lichke": "PM",
        "k_ne_ukazano": "Not specified",
        "k_b_p0_vyvod": "<b>{p0} Withdrawal</b>\n\nAvailable: {p1:.2f}₽ ({p2} coins)\n\nMinimum withdrawal: 300₽\nSelect action:",
        "k_b_p0_vyvod_2": "<b>{p0} Withdrawal successfully completed!</b>\n\nAmount: {p1:.2f}₽ ({p2} coins)\n\nExpect a transfer to the specified details.",
        "k_vyvod_oformlen": "The conclusion is issued",
        "k_b_p0_chastichnyy": "<b>{p0} Partial output</b>\n\nAvailable: {p1:.2f}₽ ({p2} coins)\n\nEnter the amount in rubles (minimum 300₽):",
        "k_izmeneniya_otmeneny": "Changes canceled",
        "k_polzovatel": "User:",
        "k_yuzerneym": "Username:",
        "k_balans_2": "Balance:",
        "k_staroe_foto": "Old photo:",
        "k_novoe_foto": "New photo:",
        "k_staroe_opisanie": "Old description:",
        "k_novoe_opisanie": "New description:",
        "k_net_opisaniya_2": "no description",
        "k_premium": "Premium:",
        "k_pol": "Floor:",
        "k_cena_kruzhkov": "Price of circles:",
        "k_cena_lichki": "Personal price:",
        "k_opisanie": "Description:",
        "k_otmeneno": "Canceled",
        "k_p0_profil_aktiven": "{p0} Profile active until {p1}",
        "k_p0_lichka_aktivna": "{p0} Personal is active until {p1}",
        "k_p0_srok_dostupa": "{p0} Access has expired",
        "k_dostup_do": "<b>{p0} Access until {p1}</b>",
        "k_b_p0_napishite": "<b>{p0} Write your comment:</b>\n\n<i>Maximum 500 characters</i>",
        "k_v_razrabotke": "In development",
        "k_b_profil_kuplen": "<b>Profile purchased\n\nThe author's mugs are available in the profile, the \"My purchases\" button</b>",
        "k_b_p0_balans": "<b>{p0} Balance replenished!</b>\n\n<b>User:</b> <code>{p1}</code>\n<b>Amount:</b> {p2} {p3} ({p4}₽)",
        "k_b_p0_premium": "<b>{p0} Premium issued!</b>\n\n<b>User:</b> <code>{p1}</code>\n<b>Tariff:</b> {p2}\n<b>Duration:</b> {p3} days",
        "k_b_p0_oplata": "<b>{p0} Payment Premium {p1} for {p2} days</b>\n\n<blockquote>{p3} Course: 1{p4}={p5} {p6} </blockquote>\n\n {p7} Click the button below to pay",
        "k_p0_bonus": "+{p0} bonus",
        "k_filtry_sbrosheny": "Filters reset",
        "k_7_dney": "7 days",
        "k_30_dney": "30 days",
        "k_vse": "All",
        "k_b_upravlenie_own_2": "<b>⚙️ OWN sponsor management</b>",
        "k_sponsory_perezagruzheny": "Sponsors reloaded ✅",
        "k_b_dobavlenie_own": "<b>➕ Adding an OWN sponsor</b>\n\nEnter the name of the sponsor (for example: 'Click'):",
        "k_b_dobavlenie_own_2": "<b>➕ Adding an OWN sponsor</b>\n\nName: <b>{p0}</b>\n\nEnter the link (https://t.me/...):",
        "k_b_dobavlenie_own_3": "<b>➕ Adding an OWN sponsor</b>\n\nName: <b>{p0} </b>\nLink: <b>{p1} </b>\n\nEnter the channel's chat_id (for example: -1001234567890) or click Skip:",
        "k_b_redaktirovanie_polya": "<b>⚙️ Editing a field</b>\n\n<b>Sponsor ID:</b> {p0}\n<b>Field:</b> {p1}\n\nEnter a new value:",
        "k_sponsor_udalen": "Sponsor removed ✅",
        "k_b_upravlenie_chekami": "<b>" + EMOJI['gift'] + " Receipt management</b>\n\nSelect action:",
        "k_chek_p0_udalyon": "Receipt {p0} deleted",
        "k_kod": "Code:",
        "k_tip": "Type:",
        "k_summa": "Sum:",
        "k_maks_aktivaciy": "Max. activations:",
        "k_ispolzovano": "Used:",
        "k_status": "Status:",
        "k_sozdan": "Created by:",
        "k_istekaet": "Expires:",
        "k_b_rassylka_b": "<b>📢 Newsletter</b>\n\nSend the text of the message for distribution (HTML supported).\nYou can attach a photo/video/circle - they will be sent along with the text.",
        "k_b_ban_razban": "<b>🔨 Ban / Unban</b>\n\nSend the user ID for ban/unban.\nFormat: <code>user_id</code> (ban) or <code>user_id unban</code> (unban)",
        "k_b_proverit_yuzera": "<b>🔍 Check user</b>\n\nSend your user ID for verification.",
        "k_monety": "Coins:",
        "k_prosmotry_2": "Views:",
        "k_avtorskiy_balans": "Author's balance:",
        "k_kruzhek_prosmotreno": "Mugs viewed:",
        "k_anket_prosmotreno": "Profiles viewed:",
        "k_kruzhek_zagruzheno": "Cups loaded:",
        "k_na_moderacii": "For moderation:",
        "k_laykov": "Likes:",
        "k_dizlaykov": "Dislikes:",
        "k_profilya_prosmotreno": "Profile viewed:",
        "k_kupleno_profiley": "Profiles purchased:",
        "k_kupleno_lichek": "Personals purchased:",
        "k_zarabotano": "Earned:",
        "k_priglasheno": "Invited:",
        "k_zavershili": "Completed:",
        "k_popolneno": "Topped up:",
        "k_ref_zarabotok": "Ref. earnings:",
        "k_avtor": "Author",
        "k_imya": "Name:",
        "k_yazyk": "Language:",
        "k_b_tranzakcii_yuzera": "<b>📋 User transactions</b>\n\nSubmit your user ID to view transactions.",
        "k_b_p0_redaktirovanie": "<b>{p0} Editing a field</b>\n\n<b>Task:</b> <code>{p1}</code>\n<b>Field:</b> {p2}\n\nEnter a new value:",
        "k_sponsor_p0_udalyon": "Sponsor #{p0} has been removed. Remaining OWN sponsors: <b>{p1}</b>",
        "k_sponsor_p0_otklyuchyon": "Sponsor #{p0} has been disabled. Remaining OWN sponsors: <b>{p1}</b>",
        "k_sponsor_p0_vklyuchyon": "Sponsor #{p0} included. Total OWN sponsors: <b>{p1}</b>",
        "k_b_p0_vosstanovlenie": "<b>{p0} Recovery completed</b>\n\nTotal circles: {p1}\n {p2} Successfully restored: {p3}\n {p4} Errors: {p5}",
        "k_b_p0_promokod": "<b>{p0} Promo code created!</b>\n\n<b>Code:</b> <code>{p1}</code>\n<b>Type:</b> {p2}\n<b>Value:</b> {p3}\n<b>Max. uses:</b> {p4} \n<b>Term:</b> {p5}",
        "k_b_p0_promokod_2": "<b>{p0} Promo code activated!</b>\n\n<b>Reward:</b> {p1}\n<b>Uses:</b> {p2}/ {p3}",
        "k_b_log_media": "<b>Media channel log</b>\nID: {p0}\nChannel: {p1}\n\n<b>Settings:</b> The bot must be a channel admin. Send any message from the channel here - the ID will be saved. Also, the ID will be picked up automatically from any new post in the channel.",
        "k_zakryt": "Close",
        "k_proverit": "Check",
        "k_zakryt_2": "❌ Close",
        "k_b_kto_to": "<b>🎉 Someone bought access to your {p0}!\n\nPrice: {p1} {p2} \nYou earned: {p3} {p4} ({p5})\n\n {p6} Balance for withdrawal: updated</b>",
        "k_sbp": "SBP",
        "k_pryamoy_perevod_po": "Direct transfer to address",
        "k_oplatit": "Pay",
        "k_1_dn_p0": "1 day • {p0} ✦",
        "k_7_dn_p0": "7 days • {p0} ✦ (-20%)",
        "k_30_dn_p0": "30 days • {p0} ✦ (-40%)",
        "k_oplatit_monetkami_p0": "Pay with coins • {p0} ✦",
        "k_tg_emoji_emoji_3": "<tg-emoji emoji-id='5258204546391351475'>💰</tg-emoji> <b>Balance</b>\n<blockquote><tg-emoji emoji-id='5915786527857712756'>🪙</tg-emoji> <b>Coins: {p0} {p1} </b>\n<tg-emoji emoji-id='5915786527857712756'>👁</tg-emoji> <b>Views: {p2} {p3} </b></blockquote>",
        "k_zayavka_na_redaktirovanie": "Application for editing is already under consideration",
        "k_sohranit": "Save",
        "k_otmenit": "Cancel",
        "k_izmenit_foto": "Change photo",
        "k_izmenit_opisanie": "Change description",
        "k_profil_p0": "Profile: {p0} ✦",
        "k_vyvod_p0": "Output • {p0}",
        "k_vyvod_ot_500": "Withdrawal from 500₽\n\nYou have {p0}",
        "k_vyvesti_vsyo": "Output everything",
        "k_vyvesti_chast": "Output part",
        "k_nazad": "Back",
        "k_vyvod_ot_300": "Withdrawal from 300₽",
        "k_est": "Eat",
        "k_net_2": "No",
        "k_odobrit": "✅ Approve",
        "k_otklonit": "❌ Reject",
        "k_net_prav": "No rights",
        "k_ne_vashe_uvedomlenie": "Not your notice",
        "k_vremenno_nedostupno": "Temporarily unavailable",
        "k_menyu": "Menu",
        "k_otpravit_na_moderaciyu": "Submit for moderation",
        "k_oshibka": "Error",
        "k_odobrit_2": "Approve",
        "k_otklonit_2": "Reject",
        "k_eto_byl_udalennyy": "✅ This was a remote circle\n\nNow shown again in the bot",
        "k_profil_avtora": "Author profile",
        "k_sleduyuschiy_kruzhok": "Next circle",
        "k_kupit_profil_p0": "Buy profile • {p0} ✦",
        "k_b_moi_pokupki": "<b>My purchases\n\nYour purchase history is empty.</b>",
        "k_otmena": "Cancel",
        "k_sleduyuschaya_anketa": "Next profile",
        "k_premium_p0": "Premium {p0}",
        "k_p0_oplatit_p1": "{p0} Pay {p1}⭐",
        "k_statistika": "📊 Statistics",
        "k_kontent": "🎬 Content",
        "k_sponsory": "🤝 Sponsors",
        "k_finansy_2": "💰 Finance",
        "k_topy": "🏆 Tops",
        "k_moderaciya_2": "🔨 Moderation",
        "k_b_ispolzovanie_b": "<b>Usage:</b> /check <user_id>",
        "k_p0_b_popolnenie": "├ {p0} <b>Replenishment:</b> {p1:,} op. | {p2:,}₽ ({p3:,} {p4} )",
        "k_obnovit": "Update",
        "k_tranzakcii": "Transactions",
        "k_b_ispolzovanie_b_2": "<b>Usage:</b> /transactions <user_id>",
        "k_popolnenie": "Replenishment",
        "k_premium_2": "Premium",
        "k_premium_3": "💎 Premium",
        "k_prochee": "Other",
        "k_unik_pokupatelej": "Unique buyers",
        "k_lichka": "PM",
        "k_bonusy": "Bonuses",
        "k_data_ot": "Date from",
        "k_data_do": "Date until",
        "k_sbros_filtrov": "Resetting filters",
        "k_net_dostupa": "No access",
        "k_vsego": "Total",
        "k_za_24ch": "Last 24h",
        "k_boty": "Bots",
        "k_lyudi": "People",
        "k_avtory_2": "Authors",
        "k_net_dannyh": "No data",
        "k_popolneniya": "Replenishments",
        "k_p0_op_p1": "{p0:,} op. | {p1:,}₽",
        "k_profili": "Profiles",
        "k_vyvody_avtorov": "Authors' conclusions",
        "k_vsego_oborota": "Total turnover",
        "k_onlayn_5_min": "Online 5 min",
        "k_onlayn_24ch": "Online 24h",
        "k_onlayn_30_dn": "Online 30 days",
        "k_kruzhkov": "Kruzhkov",
        "k_prosmotrov": "Views",
        "k_ocenok": "Estimates",
        "k_piarflow_zarabotok": "Sponsor earnings",
        "k_vyplaty_avtoram": "Payments to authors",
        "k_pribyl_2": "Profit",
        "k_vsego_vypolneno": "Total completed",
        "k_vypolneno_24ch": "Last 24h",
        "k_nachali_vypolnenie": "Started execution",
        "k_osobyh_nagrad_5": "Special awards (5/5)",
        "k_prosmotrov_polucheno": "Views received",
        "k_monet_polucheno": "Coins received",
        "k_po_kategoriyam": "By category",
        "k_priglasheno_2": "Invited",
        "k_vypolnili_uslovie": "Condition met",
        "k_zarabotano_refovodami": "Earned by referrals",
        "k_refovodov": "Refovodov",
        "k_podpisok": "Subscriptions",
        "k_vydano_sponsorov": "Sponsors issued",
        "k_unikalnyh_yuzerov": "Unique users",
        "k_prodano_podpisok": "Subscriptions sold",
        "k_vydano_podpisok": "Subscriptions issued",
        "k_zarabotano_2": "Earned",
        "k_na_moderacii_2": "On moderation",
        "k_otkloneno": "Rejected",
        "k_dublikaty": "Duplicates",
        "k_prosmotry_24ch": "Views 24h",
        "k_layki": "Likes",
        "k_dizlayki": "Dislikes",
        "k_lichki": "Personals",
        "k_itogo": "Total",
        "k_povtornye_skidka": "Repeat −90%",
        "k_op_short": "op.",
        "k_sredniy_chek": "Avg check",
        "k_vse_vremya": "All the time",
        "k_vyplaty": "Payments",
        "k_vyruchka": "Revenue",
        "k_roi_invayt": "ROI/invite",
        "k_proverit_yuzera": "Check user",
        "k_ban_razban": "Ban / Unban",
        "k_rassylka": "Newsletter",
        "k_cheki": "Receipts",
        "k_tranzakcii_yuzera": "User transactions",
        "k_ne_zaschitano": "Not counted",
        "k_dostupno_k_vyvodu": "Available to withdraw",
        "k_otpisalos": "Unsubscribed",
        "k_shtrafov": "Fines",
        "k_vernulis": "We're back",
        "k_aktivnyh_shtrafov": "Active penalties",
        "k_dobavit": "➕Add",
        "k_perezagruzit": "🔄 Reboot",
        "k_propustit": "Skip",
        "k_sponsor_ne_nayden": "Sponsor not found",
        "k_nazvanie": "📝 Title",
        "k_ssylka": "🔗 Link",
        "k_statistika_2": "Statistics ●",
        "k_konfig": "Config",
        "k_konfig_2": "Config ●",
        "k_legkie_2": "🟢 Lungs",
        "k_srednie_2": "🟡 Average",
        "k_tyazhelye_2": "🔴 Heavy",
        "k_donatnye_2": "💎 Donate",
        "k_net_zadaniy": "No tasks",
        "k_balans_3": "💰 Balance",
        "k_prosmotry_3": "Views",
        "k_pokupateli": "🛒 Buyers",
        "k_avtory_3": "👥 Authors",
        "k_sponsory_2": "🔑 Sponsors",
        "k_zarabotok": "🆓 Earnings",
        "k_p0_inv": "{p0} inv",
        "k_p0_got": "{p0} goth",
        "k_sozdat_chek": "Create a check",
        "k_upravlenie_chekami": "Receipt management",
        "k_monetki_2": "Coins",
        "k_vsego_chekov_sozdano": "Total checks created:",
        "k_aktivnyh_seychas": "Active now:",
        "k_vsego_aktivaciy_tekuschie": "Total activations (current receipts):",
        "k_vsego_aktivaciy_za": "Total activations for ALL TIME:",
        "k_vydano_monet_za": "Coins issued for all time:",
        "k_vydano_prosmotrov_za": "Views issued for all time:",
        "k_v_menyu": "On the menu",
        "k_net_aktivaciy": "No activations",
        "k_tekst_obyazatelen_dlya": "Text required for mailing",
        "k_kruzhek": "Mug:",
        "k_prosmotrov_2": "Views:",
        "k_zadanie_ne_naydeno": "Job not found",
        "k_p0_vkl_vykl": "{p0} On/Off",
        "k_cel_p0": "🎯 Goal ({p0})",
        "k_monety_p0_2": "🪙Coins ({p0})",
        "k_prosmotry_p0_2": "🎬 Views ({p0})",
        "k_ves_p0": "⚖️ Weight ({p0})",
        "k_kategoriya_p0": "📦 Category ({p0})",
        "k_opisanie_2": "📄 Description",
        "k_ispolzovanie_code_add": "Usage:\n<code>/add URL [chat_id] [--title T] [--limit N] [--task_id ID] [--target N]</code>\n\nExamples:\n<code>/add https://t.me/MyChannel</code> - channel (chat_id will be determined by itself)\n<code>/add https://t.me/+invite -100123456789</code> - private channel\n<code>/add https://t.me/SomeBot?start=ref</code> - bot (by trust)\n<code>/add https://t.me/SomeBot/app?startapp=xxx</code> - web app (by trust)\n<code>/add https://t.me/MyChannel --limit 100</code> - subscription limit\n\nControl: <code>/list_own</code> • <code>/off ID</code> • <code>/on ID</code> • <code>/del ID</code>",
        "k_parametry_ne_mogut": "Parameters cannot be negative.",
        "k_privatnyy_invayt_bez": "⚠️ Private invite without <code>chat_id</code> - there is nothing to check, added by trust (check=0). Specify chat_id to check.",
        "k_vklyuchena": "included",
        "k_vyklyuchena_doverie": "off (trust)",
        "k_hist_title": "Transaction history",
        "k_hist_page": "(page {p0}/{p1})",
        "k_bonus_suff": " +{p0} bonus",
        "k_hist_topup": "Top-up",
        "k_hist_premium": "Premium",
        "k_hist_circles": "🎬 Circles",
        "k_hist_dm": "DM",
        "k_hist_refs": "Referrals",
        "k_hist_bonuses": "Bonuses",
        "k_hist_date_from": "Date from",
        "k_hist_date_to": "Date to",
        "k_hist_reset": "Reset filters",
        "k_hist_next": "Next",
        "k_payment_ok": "<b>{p0} Payment successful!\n\n{p1} {p2} credited to balance</b>",
        "k_premium_ok": "<b>{p0} {p1} Premium activated!\n\nActive until: {p2}</b>",
        "k_click": "Click",
        "k_forever": "forever",
        "k_days_suffix": " days",
        "k_stats_all": EMOJI['gift'] + " All-time statistics",
        "perk_view_all": "Free viewing of all circles",
        "perk_daily_views": "Up to {n} free circle views per day",
        "perk_forward": "Forwarding circles",
        "perk_download": "Downloading circles",
        "perk_no_ads": "No sponsor ads",
        "task_buy_profile_1": "Buy profile",
        "task_buy_dm_1": "Buy DM",
        "task_topup_any": "Top up 10+",
        "task_topup_20": "Top up 20+",
        "task_buy_2_profiles": "Buy 2 profiles",
        "task_buy_2_dm": "Buy 2 DMs",
        "task_view_30": "Watch 30 circles",
        "task_view_25": "Watch 25 circles",
        "task_ref_3": "Invite 3 referrals",
        "task_ref_5": "Invite 5 referrals",
        "task_like_25": "Like 25 circles",
        "task_like_30": "Like 30 circles",
        "task_view_15": "Watch 15 circles",
        "task_view_10": "Watch 10 circles",
        "task_ref_1": "Invite 1 referral",
        "task_ref_2": "Invite 2 referrals",
        "task_sponsor_5": "Subscribe to 5 sponsors",
        "task_like_10": "Like 10 circles",
        "task_view_5": "Watch 5 circles",
        "task_view_3": "Watch 3 circles",
        "task_like_3": "Like 3 circles",
        "task_like_2": "Like 2 circles",
        "task_sponsor_3": "Subscribe to 3 sponsors",
        "task_sponsor_2": "Subscribe to 2 sponsors",
        "k_task_completed_toast": "{p0} Task \"{p1}\" completed! +{p2} views",
        "k_all_tasks_completed_toast": "🎉 All 5 tasks completed! Special reward: +{p0} coins",
        "tx_buy_profile": "Author profile purchase {p0}",
        "tx_buy_dm": "Author DM purchase {p0}",
        "tx_topup": "Balance top-up ({p0})",
        "tx_premium": "{p0} Premium for {p1} days",
        "tx_premium_admin": "{p0} Premium for {p1} days (admin)",
        "tx_withdraw": "Author withdrawal",
        "tx_withdraw_partial": "Partial author withdrawal",
        "tx_admin_topup": "Admin balance top-up",
        "tt_balance_topup": "Top-up",
        "tt_premium_purchase": "Premium",
        "tt_circle_purchase": "Profile purchase",
        "tt_dm_purchase": "DM",
        "tt_ref_earning": "Referral",
        "tt_ref_bonus": "Bonus",
        "tt_author_withdraw": "Withdrawal",
        "k_ispolzovanie_code_del": "Usage: <code>/del ID</code> (ID is from <code>/list_own</code>)",
        "k_ispolzovanie_code_off": "Usage: <code>/off ID</code> · <code>/off ID krug</code>",
        "k_own_off_bot": "Sponsor #{p0} disabled for <b>{p1}</b> (active in other bots).",
        "k_ispolzovanie_code_on": "Usage: <code>/on ID</code> · <code>/on ID krug</code>",
        "k_own_on_bot": "Sponsor #{p0} enabled for <b>{p1}</b>.",
        "k_own_sponsorov_poka": "There are no OWN sponsors yet.",
        "k_b_ispolzovanie_b_3": "<b>Usage:</b>\n<code>/add_promo &lt;type&gt; &lt;value&gt; [max_uses] [days]</code>\n\n<b>Types:</b>\n<code>coins</code> - coins (for example: 500)\n<code>views</code> - views (for example: 100)\n<code>premium_days</code> - premium days (for example: 7)\n<code>premium_tier</code> - tariff (lite/premium/max)\n\n<b>Parameters:</b>\n<code>max_uses</code> - max. uses (default: 1)\n<code>days</code> - validity period in days (default: unlimited)",
        "k_b_nevernyy_tip": "<b>Invalid type.</b> Valid: {p0}",
        "k_b_ispolzovanie_b_4": "<b>Usage:</b> <code>/del_promo &lt;code&gt;</code>",
        "k_b_ispolzovanie_b_5": "<b>Usage:</b> <code>/promo &lt;code&gt;</code>\n\nEnter the promotional code to receive your reward.",
        "k_premium_na_p0": "Premium for {p0} days",
        "k_p0_b_aktiven": "{p0} <b>(Active until {p1})</b>",
        "k_russkiy": "Russian",
        "k_p0_monet": "{p0} coins",
        "k_popolnenie_balansa_na": "Top up your balance with {p0} coins",
        "k_prodavat": "Sell",
        "k_izmenit_cenu": "Change price",
        "k_lichka_p0": "Personal: {p0} ✦",
        "k_lichka_ne_prodaetsya": "Personal: Not for sale",
        "k_dublikat": "(duplicate)",
        "k_b_poka_net": "<b>There are no circles to view yet</b>",
        "k_dalee": "Next",
        "k_napisat_v_ls": "Send me a PM • {p0} ✦",
        "k_napisat_v_ls_2": "Write to PM",
        "k_kruzhok_ne_nayden": "Circle not found",
        "k_pokazat_kruzhki": "Show mugs",
        "k_dokupit_kruzhki_p0": "Buy additional mugs • {p0} ✦",
        "k_dobavit_kommentariy": "Add a comment",
        "k_premium_p0_na": "Premium {p0} for {p1} days",
        "k_p0_b_premium": "├ {p0} <b>Premium:</b> {p1:,} op. | {p2:,}₽ ({p3:,} {p4} )",
        "k_vperyod": "Forward",
        "k_devochki": "Girls",
        "k_malchiki": "Boys",
        "k_lyubye": "Any",
        "k_p0_inv_p1": "{p0}{e_user} {p1}{e_check} {p2:,}{e_circle}",
        "k_p0_inv_p1_2": "{p0}{e_user} {p1}{e_check} ({p2:.1f}%) {p3:,}{e_circle}",
        "k_arpu_p0_1f": "ARPU: {p0:.1f} CTR: {p1:.2f}% | R: {p2} L: {p3}",
        "k_statistika_za_vsyo": "📊 Statistics for all time",
        "k_statistika_3": "Statistics",
        "k_chek_ne_nayden": "Receipt not found",
        "k_i_eschyo_p0": "...and also {p0}",
        "k_p0_b_bot": "{p0} <b>Bot</b>: the transition cannot be checked - it is counted by trust (check=0).",
        "k_p0_ne_udalos": "{p0} Could not determine the link type - added as a bot (by trust, check=0).",
        "k_nekorrektnyy_id": "Invalid ID.",
        "k_sponsor_p0_ne": "Sponsor #{p0} not found.",
        "k_b_oshibka_b": "<b>Error:</b> value must be a number",
        "k_b_nevernyy_tarif": "<b>Invalid tariff.</b> Acceptable: lite, premium, max",
        "k_b_oshibka_b_2": "<b>Error:</b> a promotional code with the same code already exists",
        "k_podrobnee": "More details",
        "k_video_dublikat_eto": "⚠️ Video duplicate! This video is already in the system.",
        "k_odobreno": "Approved",
        "k_dokupit_lichku_p0": "Buy additional personal account • {p0} ✦",
        "k_p0_b_referaly": "├ {p0} <b>Referrals:</b> {p1:,} beginning. | {p2:,}₽ ({p3:,} {p4} )",
        "k_vkl_2": "On",
        "k_vykl_2": "Off",
        "k_vklyucheno_2": "Included",
        "k_vyklyucheno_2": "Off",
        "k_nekorrektnoe_chislo_v": "Incorrect number in parameters.",
        "k_b_p0_vosstanovlenie_2": "<b>{p0} Restoring file_id: {p1}/{p2}\n {p3} Success: {p4}\n {p5} Errors: {p6}</b>",
        "k_b_oshibka_b_3": "<b>Error:</b> max_uses must be a number",
        "k_b_oshibka_b_4": "<b>Error:</b> days must be a number",
        "k_p0_b_ref": "├ {p0} <b>Ref. bonus:</b> {p1:,} beginning | {p2:,}₽ ({p3:,} {p4} )",
        "k_dney": "days",
        "k_p0_b_pokupka": "├ {p0} <b>Purchase profile:</b> {p1:,} op. | {p2:,}₽ ({p3:,} {p4} )",
        "k_p0_bot_ne": "{p0} The bot is not a member of the chat administrators <code>{p1}</code>. Add the bot as admin and try again.",
        "k_p0_ne_udalos_2": "{p0} Failed to check administrator status: {p1}",
        "k_b_p0_vyberite": "<b>{p0} Select subscription type:</b>\n\n<b>{p1} {p2} </b>",
        "k_p0_b_pokupka_2": "├ {p0} <b>Purchase personal information:</b> {p1:,} op. | {p2:,}₽ ({p3:,} {p4} )",
        "k_b_p0_uspeshnaya": "<b>{p0} Successful payment!\n\n {p1} {p2} credited to balance</b>",
        "k_p0_b_vyvod": "├ {p0} <b>Output:</b> {p1:,} op. | {p2:,}₽",
    }}


class _LangDict(dict):
    """Fallback dict: missing key -> en translation -> key itself. Never raises KeyError."""
    def __init__(self, data, fallback):
        super().__init__(data)
        self._fallback = fallback

    def __missing__(self, key):
        val = self._fallback.get(key, key)
        self[key] = val
        return val

    def get(self, key, default=None):
        try:
            return self[key]
        except Exception:
            return default


_FALLBACK_EN = dict(TEXTS.get('en', {}))
_FALLBACK_RU = dict(TEXTS.get('ru', {}))
TEXTS = {lang: _LangDict(vals, _FALLBACK_EN if lang != 'en' else _FALLBACK_RU)
         for lang, vals in TEXTS.items()}


def get_user_prefs_sync(user_id: int) -> dict:
    return {"language": 'ru', "notifications": 1, "feed_type": 'girl'}

def t(user_id: int, key: str, **kwargs) -> str:
    prefs = get_user_prefs_sync(user_id)
    lang = prefs.get('language', 'ru') if prefs else 'ru'
    text = TEXTS.get(lang, TEXTS['ru']).get(key, TEXTS['ru'].get(key, key))
    if isinstance(text, str):
        return text.format(**kwargs)
    return text

async def get_coins_balance(user_id: int) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT coins_balance FROM users WHERE user_id = ?", (user_id,))
        result = await cursor.fetchone()
        return result[0] if result else 0

async def get_views_balance(user_id: int) -> int:
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT views_balance FROM users WHERE user_id = ?", (user_id,))
        result = await cursor.fetchone()
        return result[0] if result else 3

async def get_author_balance(user_id: int) -> float:
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT author_balance FROM users WHERE user_id = ?", (user_id,))
        result = await cursor.fetchone()
        return result[0] if result else 0.0

# Legacy compatibility
async def get_user_balance(user_id: int) -> int:
    return await get_coins_balance(user_id)


def parse_json_list(value, default=None):
    """Парсит JSON список из строки."""
    if default is None:
        default = []
    try:
        result = json.loads(value or "[]")
        return result if isinstance(result, list) else default
    except (json.JSONDecodeError, TypeError):
        return default


def parse_json_dict(value, default=None):
    """Парсит JSON словарь из строки."""
    if default is None:
        default = {}
    try:
        result = json.loads(value or "{}")
        return result if isinstance(result, dict) else default
    except (json.JSONDecodeError, TypeError):
        return default


async def has_active_penalty(user_id: int) -> bool:
    """Возвращает True, если у пользователя активен штраф за отписку (ядро)."""
    return await sponsor_penalty.is_active(get_db_path(), 'krug', user_id)


async def build_penalty_keyboard(bot, user_id: int, chat_id: int = 0):
    """Собирает клавиатуру штрафа ТОЛЬКО для PiarFlow спонсоров.
    - отписанные спонсоры PiarFlow,
    - новые спонсоры (если PiarFlow их выдал).
    Own-спонсоры НЕ попадают в штрафы — они работают через обязательную подписку.
    Возвращает InlineKeyboardMarkup."""
    lang = (await get_user_prefs(user_id))['language']
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute(
            "SELECT sponsor_links, unsubscribed_links, pending_sponsor_links, "
            "sponsor_statuses, sponsors_completed_links FROM users WHERE user_id=?",
            (user_id,)
        )
        row = await cur.fetchone()
    sl_json, unsub_json, pending_json, statuses_json, completed_json = row if row else ('[]', '[]', '[]', '{}', '[]')
    unsub_links = [l for l in parse_json_list(unsub_json)]
    statuses_dict = parse_json_dict(statuses_json)
    # not_counted-линки мертвы — не требуем переподписки
    unsub_links = [l for l in unsub_links if statuses_dict.get(l) != "not_counted"]
    # TGrass: один оффер может лежать несколькими url (разные of_id) — одна кнопка на оффер
    _seen_canon = set()
    unsub_links = [l for l in unsub_links
                   if not (sponsor_penalty.canon_url(l) in _seen_canon
                           or _seen_canon.add(sponsor_penalty.canon_url(l)))]
    unsub_set = set(unsub_links)

    # Штраф: только отписанные спонсоры. Новые не добавляем — иначе каждый
    # ребилд клавиатуры дёргал бы get_sponsors_for_user и жёг выдачу спонсоров.

    keyboard_flat = []
    for link in unsub_links:
        keyboard_flat.append(InlineKeyboardButton(
            text=TEXTS[lang]["k_click"], url=link, icon_custom_emoji_id=EMOJI['sub_click'].split('"')[1]
        ))
    # По 2 кнопки в ряд
    keyboard = [keyboard_flat[i:i + 2] for i in range(0, len(keyboard_flat), 2)]
    keyboard.append([
        InlineKeyboardButton(
            text=TEXTS[lang]["k_proverit"],
            callback_data="piarflow:check", icon_custom_emoji_id="5841383031272641845", style="success"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


async def show_penalty_prompt(user_id: int, lang: str):
    """Показывает штрафное сообщение с клавиатурой для подписки на спонсоров."""
    kb = await build_penalty_keyboard(bot, user_id)
    text = TEXTS[lang]['penalty_text'].format(
        emoji_net=EMOJI['net'],
        emoji_sub_lock=EMOJI['sub_lock']
    )
    await send_active_message(user_id, text, kb, parse_mode='HTML')


async def sponsor_penalty_loop():
    """Периодически обновляет штрафное сообщение для пользователей с sponsor_penalty_notified=1."""
    while True:
        try:
            await asyncio.sleep(60)
            # Зеркалируем активные штрафы ядра (user_penalties) в legacy-флаги users.db —
            # webhook-сервер в users.db больше не пишет. add_urls='all': у krug нет
            # detect-фазы, url нужен в unsubscribed_links для кнопок штрафа.
            await sponsor_penalty.sync_legacy_flags(get_db_path(), 'krug', add_urls='all')
            async with aiosqlite.connect(get_db_path()) as db:
                cur = await db.execute(
                    "SELECT user_id, language FROM users WHERE sponsor_penalty_notified = 1"
                )
                rows = await cur.fetchall()
            for user_id, lang in rows:
                lang = lang or 'ru'
                try:
                    await show_penalty_prompt(user_id, lang)
                except Exception:
                    pass
        except Exception:
            pass


async def _linkni_rewarded_keys(user_id: int) -> set:
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute(
            "SELECT link FROM subscription_stats WHERE user_id = ? AND type = 'linkni' AND action = 'completed'",
            (user_id,))
        return {r[0] for r in await cur.fetchall()}


async def linkni_check_and_grant(user_id: int) -> int:
    """Linkni: каждое новое subscribed-событие = +2 просмотра (дедуп по subscription_stats).
    Возвращает число засчитанных подписок."""
    try:
        events = await sponsor_linkni.subscribed_events(user_id, "krug")
    except Exception:
        return 0
    if not events:
        return 0
    rewarded = await _linkni_rewarded_keys(user_id)
    new_events = [e for e in events if sponsor_linkni.event_key(e) not in rewarded]
    if not new_events:
        return 0
    now = int(time.time())
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET views_balance = views_balance + ? WHERE user_id = ?",
            (len(new_events) * 2, user_id))
        for e in new_events:
            await db.execute(
                "INSERT OR IGNORE INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'linkni', 'completed', ?, ?)",
                (user_id, now, sponsor_linkni.event_key(e)))
        await db.commit()
    # Core stats (sponsors.db): событие + user_subscriptions для админки
    for e in new_events:
        try:
            url = f"linkni://{e.get('sub_code') or 'krug'}/{sponsor_linkni.event_key(e)}"
            await sponsors_core_db.upsert_sponsor(Sponsor(source="linkni", url=url, title="Linkni"))
            await sponsor_integration.record_subscription_event(
                SubscriptionEvent(source="linkni", user_id=user_id, action="subscribed", url=url))
        except Exception:
            pass
    return len(new_events)


def _linkni_kb_row(lang: str):
    return [InlineKeyboardButton(
        text=TEXTS[lang]["k_klikni"], url=u,
        icon_custom_emoji_id=emoji_id('sub_click'))
        for u in sponsor_linkni.links_for_bot("krug")]


async def _record_linkni_shown(user_id: int, surface: str):
    for u in sponsor_linkni.links_for_bot("krug"):
        try:
            await sponsors_core_db.record_shown("krug", user_id, "linkni", u, surface)
        except Exception:
            pass


async def _sponsor_source_for_url(url: str) -> str:
    """source спонсора по url из sponsors.db (для apply_penalty)."""
    try:
        async with aiosqlite.connect(sponsors_core_db.DB_PATH) as d:
            cur = await d.execute("SELECT source FROM sponsors WHERE url = ? LIMIT 1", (url,))
            row = await cur.fetchone()
        return row[0] if row else "piarflow"
    except Exception:
        return "piarflow"


async def sponsor_verify_loop():
    """Фоновая проверка подписок на спонсоров (аналог detect-фазы miner/hearts).

    Для каждого юзера с активными sponsor_links опрашивает сервисы через ядро:
    переход subscribed->unsubscribed = штраф (user_penalties), зеркало в users.db
    сделает sponsor_penalty_loop через sync_legacy_flags. Юзеры без subscribed-
    статусов проверяются раз в 15 мин, остальные — каждые 60с.
    """
    slow_ts = {}
    SLOW_INTERVAL = 900
    while True:
        try:
            await asyncio.sleep(60)
            async with aiosqlite.connect(get_db_path()) as db:
                cur = await db.execute(
                    "SELECT user_id, sponsor_links, sponsor_statuses, sponsors_completed_links "
                    "FROM users WHERE sponsor_links IS NOT NULL AND sponsor_links != '' "
                    "AND sponsor_links != '[]'"
                )
                rows = await cur.fetchall()
            now = int(time.time())
            for user_id, sl_json, st_json, done_json in rows:
                statuses = parse_json_dict(st_json)
                # not_counted-линки мертвы — не проверяем
                links = [l for l in parse_json_list(sl_json) if statuses.get(l) != "not_counted"]
                if not links:
                    continue
                done_set = set(parse_json_list(done_json))
                # Быстрая полоса — есть subscribed-линки (риск отписки->штраф).
                # Иначе медленная.
                fast = any(v == "subscribed" for v in statuses.values())
                if fast:
                    slow_ts.pop(user_id, None)
                elif now - slow_ts.get(user_id, 0) < SLOW_INTERVAL:
                    continue
                else:
                    slow_ts[user_id] = now
                try:
                    det = await sponsor_detect.check_links(
                        sponsor_integration, user_id, links, statuses)
                except Exception:
                    continue
                smap = det["status_map"]
                if not smap:
                    continue
                # Write-back локальных статусов из API (completed не трогаем)
                changed = False
                for l, st in smap.items():
                    if l in done_set:
                        continue
                    if statuses.get(l) != st and st:
                        statuses[l] = st
                        changed = True
                # Штрафы за подтверждённые отписки subscribed-линков
                for url in det["penalty_unsub"]:
                    src = await _sponsor_source_for_url(url)
                    await sponsor_penalty.apply_penalty("krug", user_id, src, url)
                if changed or det["penalty_unsub"]:
                    async with aiosqlite.connect(get_db_path()) as db:
                        await db.execute(
                            "UPDATE users SET sponsor_statuses = ? WHERE user_id = ?",
                            (json.dumps(statuses, ensure_ascii=False), user_id))
                        await db.commit()
        except Exception:
            pass


async def get_user_profile(user_id: int):
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT user_id, coins_balance, views_balance, author_balance, premium_until, premium_tier, viewed_circles, viewed_authors, language, notifications, feed_type, referred_by, circles_watched, ref_earned, ref_notify, is_new, invited_count, completed_count, first_name, username, channel_subscribed, profile_photo, profile_desc, profile_gender, circle_price, dm_price, is_author_approved, total_circles, total_likes, total_dislikes, profile_views, profile_purchases, dm_purchases, total_earned, pending_circles, pending_profile_photo, pending_profile_desc, pending_profile_gender, profile_edit_status, lang_msg_id, show_details, ad_sponsors_json, sponsor_links, pending_sponsor_links, unsubscribed_links, sponsor_statuses, sponsors_completed_links, sponsor_penalty_notified FROM users WHERE user_id = ?",
            (user_id,))
        result = await cursor.fetchone()
        if result:
            return {
                "coins_balance": result[1] or 0,
                "views_balance": result[2] if result[2] is not None else 3,
                "author_balance": result[3] or 0.0,
                "premium_until": result[4],
                "premium_tier": result[5] or '',
                "viewed_circles": result[6] or 0,
                "viewed_authors": result[7] or 0,
                "language": result[8] or 'ru',
                "notifications": result[9] if result[9] is not None else 1,
                "feed_type": result[10] or 'girl',
                "referred_by": result[11] or 0,
                "circles_watched": result[12] or 0,
                "ref_earned": result[13] or 0,
                "ref_notify": result[14] if result[14] is not None else 1,
                "is_new": result[15] if result[15] is not None else 1,
                "invited_count": result[16] if result[16] is not None else 0,
                "completed_count": result[17] if result[17] is not None else 0,
                "first_name": result[18] or '',
                "username": result[19] or '',
                "channel_subscribed": result[20] if result[20] is not None else 0,
                "profile_photo": result[21] or '',
                "profile_desc": result[22] or '',
                "profile_gender": result[23] or '',
                "circle_price": result[24] or 0,
                "dm_price": result[25] or 0,
                "is_author_approved": result[26] or 0,
                "total_circles": result[27] or 0,
                "total_likes": result[28] or 0,
                "total_dislikes": result[29] or 0,
                "profile_views": result[30] or 0,
                "profile_purchases": result[31] or 0,
                "dm_purchases": result[32] or 0,
                "total_earned": result[33] or 0,
                "pending_circles": result[34] or 0,
                "pending_profile_photo": result[35] or '',
                "pending_profile_desc": result[36] or '',
                "pending_profile_gender": result[37] or '',
                "profile_edit_status": result[38] or 0,
                "lang_msg_id": result[39] or 0,
                "show_details": result[40] or 0,
                "ad_sponsors": json.loads(result[41] or '[]'),
                "sponsor_links": json.loads(result[42] or '[]'),
                "pending_sponsor_links": json.loads(result[43] or '[]'),
                "unsubscribed_links": json.loads(result[44] or '[]'),
                "sponsor_statuses": json.loads(result[45] or '{}'),
                "sponsors_completed_links": json.loads(result[46] or '[]'),
                "sponsor_penalty_notified": result[47] or 0,
                # Legacy compatibility
                "balance": result[0] or 0,
                "withdraw_balance": result[2] or 0.0,
            }
        return {"coins_balance": 5, "views_balance": 3, "author_balance": 0.0, "premium_until": None, "premium_tier": '', "viewed_circles": 0, "viewed_authors": 0, "language": 'ru', "notifications": 1, "feed_type": 'girl', "referred_by": 0, "circles_watched": 0, "ref_earned": 0, "ref_notify": 1, "is_new": 1, "invited_count": 0, "completed_count": 0, "profile_photo": '', "profile_desc": '', "profile_gender": '', "circle_price": 0, "dm_price": 0, "is_author_approved": 0, "total_circles": 0, "total_likes": 0, "total_dislikes": 0, "profile_views": 0, "profile_purchases": 0, "dm_purchases": 0, "total_earned": 0, "pending_circles": 0, "first_name": '', "username": '', "channel_subscribed": 0, "show_details": 0, "withdraw_balance": 0.0, "balance": 5}

async def update_coins_balance(user_id: int, delta: int):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            '''UPDATE users SET coins_balance = coins_balance + ? WHERE user_id = ?''',
            (delta, user_id))
        await db.commit()

async def update_views_balance(user_id: int, delta: int):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            '''UPDATE users SET views_balance = views_balance + ? WHERE user_id = ?''',
            (delta, user_id))
        await db.commit()

async def update_author_balance(user_id: int, delta: float):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            '''UPDATE users SET author_balance = author_balance + ? WHERE user_id = ?''',
            (delta, user_id))
        await db.commit()

# Legacy compatibility
async def update_user_balance(user_id: int, balance: int):
    await update_coins_balance(user_id, balance)

async def init_db():
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS fsm_states (
                bot_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                state TEXT,
                data TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY (bot_id, chat_id, user_id)
            )''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                coins_balance INTEGER DEFAULT 0,
                views_balance INTEGER DEFAULT 3,
                author_balance REAL DEFAULT 0.0,
                premium_until TEXT,
                premium_tier TEXT DEFAULT '',
                viewed_circles INTEGER DEFAULT 0,
                viewed_authors INTEGER DEFAULT 0,
                language TEXT DEFAULT 'ru',
                notifications INTEGER DEFAULT 1,
                feed_type TEXT DEFAULT 'girl',
                referred_by INTEGER DEFAULT 0,
                pending_referrer INTEGER DEFAULT 0,
                circles_watched INTEGER DEFAULT 0,
                ref_earned INTEGER DEFAULT 0,
                ref_notify INTEGER DEFAULT 1,
                is_new INTEGER DEFAULT 1,
                invited_count INTEGER DEFAULT 0,
                completed_count INTEGER DEFAULT 0,
                first_name TEXT DEFAULT '',
                username TEXT DEFAULT '',
                channel_subscribed INTEGER DEFAULT 0,
                profile_photo TEXT DEFAULT '',
                profile_desc TEXT DEFAULT '',
                profile_gender TEXT DEFAULT '',
                circle_price INTEGER DEFAULT 0,
                dm_price INTEGER DEFAULT 0,
                is_author_approved INTEGER DEFAULT 0,
                total_circles INTEGER DEFAULT 0,
                total_likes INTEGER DEFAULT 0,
                total_dislikes INTEGER DEFAULT 0,
                profile_views INTEGER DEFAULT 0,
                profile_purchases INTEGER DEFAULT 0,
                dm_purchases INTEGER DEFAULT 0,
                total_earned INTEGER DEFAULT 0,
                pending_circles INTEGER DEFAULT 0,
                pending_profile_photo TEXT DEFAULT '',
                pending_profile_desc TEXT DEFAULT '',
                pending_profile_gender TEXT DEFAULT '',
                profile_edit_status INTEGER DEFAULT 0,
                lang_msg_id INTEGER DEFAULT 0,
                show_details INTEGER DEFAULT 0,
                ad_sponsors_json TEXT DEFAULT '[]',
                piarflow_sponsors_json TEXT DEFAULT '{}',
                piarflow_sponsors_ts INTEGER DEFAULT 0,
                last_activity TEXT DEFAULT NULL,
                sponsor_penalty_notified INTEGER DEFAULT 0,
                sponsor_links TEXT DEFAULT '[]',
                pending_sponsor_links TEXT DEFAULT '[]',
                unsubscribed_links TEXT DEFAULT '[]',
                sponsor_statuses TEXT DEFAULT '{}',
                sponsors_completed_links TEXT DEFAULT '[]'
            )
        ''')
        await db.commit()

        # Migration: add last_activity column if missing
        cursor = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cursor.fetchall()]
        if 'last_activity' not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN last_activity TEXT DEFAULT NULL")
            await db.commit()

        # Migration: add penalty system columns if missing
        if "sponsor_penalty_notified" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN sponsor_penalty_notified INTEGER DEFAULT 0")
        if "unsubscribed_links" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN unsubscribed_links TEXT DEFAULT '[]'")
        if "sponsor_statuses" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN sponsor_statuses TEXT DEFAULT '{}'")
        if "sponsor_links" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN sponsor_links TEXT DEFAULT '[]'")
        if "pending_sponsor_links" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN pending_sponsor_links TEXT DEFAULT '[]'")
        if "sponsors_completed_links" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN sponsors_completed_links TEXT DEFAULT '[]'")
        if "ad_free_until" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN ad_free_until INTEGER DEFAULT 0")
        if "ad_msg_id" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN ad_msg_id INTEGER DEFAULT 0")
        if "ad_last_views" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN ad_last_views INTEGER DEFAULT -1")
        if "ad_grace_until_views" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN ad_grace_until_views INTEGER DEFAULT 0")
        await db.commit()

        # New tables for author system
        await db.execute('''
            CREATE TABLE IF NOT EXISTS author_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                photo_file_id TEXT NOT NULL,
                description TEXT NOT NULL,
                gender TEXT NOT NULL,
                circle_price INTEGER NOT NULL,
                dm_price INTEGER NOT NULL DEFAULT 0,
                status INTEGER DEFAULT 2,  -- 0=approved, 1=rejected, 2=pending, 3=needs_revision
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                admin_comment TEXT,
                admin_id INTEGER
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS profile_edit_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                old_photo TEXT NOT NULL,
                new_photo TEXT NOT NULL,
                old_desc TEXT NOT NULL,
                new_desc TEXT NOT NULL,
                status INTEGER DEFAULT 2,  -- 0=approved, 1=rejected, 2=pending
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                admin_id INTEGER,
                admin_comment TEXT
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS author_circles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                file_id TEXT NOT NULL,
                likes INTEGER DEFAULT 0,
                dislikes INTEGER DEFAULT 0,
                views INTEGER DEFAULT 0,
                status INTEGER DEFAULT 2,  -- 0=rejected, 1=active, 2=pending
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                approved_at TIMESTAMP,
                approved_by INTEGER
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS circles (
                id TEXT PRIMARY KEY,  -- UUID
                author_id INTEGER NOT NULL,
                filename TEXT NOT NULL,  -- just the filename, stored in author_id folder
                cached_file_id TEXT,  -- current file_id for quick access
                likes INTEGER DEFAULT 0,
                dislikes INTEGER DEFAULT 0,
                views INTEGER DEFAULT 0,
                status INTEGER DEFAULT 3,  -- 0=rejected (content), 1=active, 2=pending, 3=draft, 4=deleted, 5=duplicate
                video_hash TEXT,  -- SHA256 hash for duplicate detection
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                approved_at TIMESTAMP,
                approved_by INTEGER,
                deleted_at TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_circles_author ON circles(author_id)
        ''')

        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_circles_status ON circles(status)
        ''')

        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_circles_hash ON circles(video_hash)
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS media_log_sent (
                file_id TEXT PRIMARY KEY,
                file_hash TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Circle comments table
        await db.execute('''
            CREATE TABLE IF NOT EXISTS circle_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                circle_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (circle_id) REFERENCES circles(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_circle_comments_circle ON circle_comments(circle_id)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_circle_comments_user ON circle_comments(user_id)
        ''')

# Migration: add status=4 (deleted) and deleted_at columns if they don't exist
        cur = await db.execute("PRAGMA table_info(circles)")
        circle_cols = [row[1] for row in await cur.fetchall()]
        if 'deleted_at' not in circle_cols:
            await db.execute("ALTER TABLE circles ADD COLUMN deleted_at TIMESTAMP")

        # Migration: add video_hash column if it doesn't exist
        cur = await db.execute("PRAGMA table_info(circles)")
        circle_cols = [row[1] for row in await cur.fetchall()]
        if 'video_hash' not in circle_cols:
            await db.execute("ALTER TABLE circles ADD COLUMN video_hash TEXT")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_circles_hash ON circles(video_hash)")

        # Migrate data from author_circles to circles if needed
        cur = await db.execute("SELECT COUNT(*) FROM circles")
        if (await cur.fetchone())[0] == 0:
            # Migrate existing author_circles to circles table
            cur = await db.execute("SELECT id, author_id, file_id, likes, dislikes, views, status, created_at, approved_at, approved_by FROM author_circles WHERE status = 1")
            rows = await cur.fetchall()
            for row in rows:
                old_id, author_id, file_id, likes, dislikes, views, status, created_at, approved_at, approved_by = row
                circle_id = str(uuid.uuid4())
                filename = f"{circle_id}.mp4"
                # Ensure author folder exists
                author_dir = Path(f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}")
                author_dir.mkdir(parents=True, exist_ok=True)
                # We can't easily move the file without the actual file, but we can at least create the DB record
                # The actual file migration would need to be done manually or via a separate script
                await db.execute(
                    """INSERT INTO circles (id, author_id, filename, cached_file_id, likes, dislikes, views, status, created_at, approved_at, approved_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (circle_id, author_id, filename, file_id, likes, dislikes, views, status, created_at, approved_at, approved_by)
                )

        await db.execute('''
            CREATE TABLE IF NOT EXISTS circle_purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                circle_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                price INTEGER NOT NULL,
                author_earned INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS dm_purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                price INTEGER NOT NULL,
                author_earned INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS profile_purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                price INTEGER NOT NULL,
                author_earned INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS viewed_circles (
                user_id INTEGER NOT NULL,
                circle_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, circle_id)
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS profile_views (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                viewer_id INTEGER NOT NULL,
                is_purchase INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        try:
            await db.execute("ALTER TABLE profile_views ADD COLUMN is_purchase INTEGER DEFAULT 0")
        except Exception:
            pass
        await db.execute("DELETE FROM profile_views WHERE id NOT IN (SELECT MIN(id) FROM profile_views GROUP BY author_id, viewer_id)")
        await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_profile_views_pair ON profile_views(author_id, viewer_id)")
        await db.execute("UPDATE users SET viewed_authors = COALESCE((SELECT COUNT(DISTINCT author_id) FROM profile_views WHERE viewer_id = users.user_id AND is_purchase = 1), 0)")
        await db.execute("UPDATE users SET profile_views = COALESCE((SELECT COUNT(DISTINCT viewer_id) FROM profile_views WHERE author_id = users.user_id), 0)")

        await db.execute('''
            CREATE TABLE IF NOT EXISTS profile_desc_tr (
                author_id INTEGER NOT NULL,
                lang TEXT NOT NULL,
                src_text TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (author_id, lang)
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS i18n_daily (
                day TEXT PRIMARY KEY,
                words INTEGER DEFAULT 0
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS circle_views (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                circle_id INTEGER NOT NULL,
                viewer_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TRIGGER IF NOT EXISTS trg_viewed_circles_view
            AFTER INSERT ON viewed_circles
            BEGIN
                INSERT INTO circle_views (circle_id, viewer_id) VALUES (NEW.circle_id, NEW.user_id);
                UPDATE circles SET views = views + 1 WHERE id = NEW.circle_id;
            END
        ''')

        cur = await db.execute("SELECT COUNT(*) FROM circle_views")
        if (await cur.fetchone())[0] == 0:
            await db.execute("""
                INSERT INTO circle_views (circle_id, viewer_id, created_at)
                SELECT circle_id, user_id, datetime('now') FROM viewed_circles
            """)
            await db.execute("""
                UPDATE circles SET views = (
                    SELECT COUNT(*) FROM viewed_circles vc WHERE vc.circle_id = circles.id
                )
            """)

        await db.execute('''
            CREATE TABLE IF NOT EXISTS circle_likes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                circle_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                type INTEGER NOT NULL,  -- 1=like, -1=dislike
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS pending_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,  -- coins, premium
                payload TEXT NOT NULL,  -- coins amount or tier name
                provider TEXT NOT NULL,  -- stars, cryptobot, xrocket
                provider_ref TEXT,
                amount_fiat REAL,
                status TEXT DEFAULT 'pending',  -- pending, paid, expired
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_ts REAL,
                pay_chat_id INTEGER,
                pay_message_id INTEGER
            )
        ''')

        cur = await db.execute("PRAGMA table_info(pending_payments)")
        pp_columns = [row[1] for row in await cur.fetchall()]
        if "created_ts" not in pp_columns:
            await db.execute("ALTER TABLE pending_payments ADD COLUMN created_ts REAL")
        if "pay_chat_id" not in pp_columns:
            await db.execute("ALTER TABLE pending_payments ADD COLUMN pay_chat_id INTEGER")
        if "pay_message_id" not in pp_columns:
            await db.execute("ALTER TABLE pending_payments ADD COLUMN pay_message_id INTEGER")

        # Drop UNIQUE(user_id,provider,payload,status): second paid/expired row with same
        # payload violated it, _mark_payment failed and worker re-credited coins every cycle
        cur = await db.execute("PRAGMA index_list(pending_payments)")
        pp_indexes = await cur.fetchall()
        if any(str(r[1]).startswith("sqlite_autoindex_pending_payments") for r in pp_indexes):
            await db.execute("ALTER TABLE pending_payments RENAME TO pending_payments_old")
            await db.execute('''
                CREATE TABLE pending_payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    provider_ref TEXT,
                    amount_fiat REAL,
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    created_ts REAL,
                    pay_chat_id INTEGER,
                    pay_message_id INTEGER
                )''')
            await db.execute("INSERT INTO pending_payments SELECT * FROM pending_payments_old")
            await db.execute("DROP TABLE pending_payments_old")

        # Локальная таблица own_sponsors остаётся только как источник одноразовой
        # миграции в общую БД (init_own_sponsors_db); актуальные данные — в SPONSORS_DB.
        await db.execute('''
            CREATE TABLE IF NOT EXISTS own_sponsors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sponsor_type TEXT NOT NULL DEFAULT 'channel',
                title TEXT NOT NULL DEFAULT 'Кликни',
                url TEXT NOT NULL,
                chat_id TEXT DEFAULT '',
                check_required INTEGER NOT NULL DEFAULT 1,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at INTEGER NOT NULL DEFAULT 0,
                added_by INTEGER NOT NULL DEFAULT 0
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,  -- balance_topup, premium_purchase, circle_purchase, dm_purchase, ref_earning, ref_bonus
                amount INTEGER NOT NULL,  -- amount in coins
                amount_rub INTEGER DEFAULT 0,  -- amount in rubles (for premium/balance)
                bonus_amount INTEGER DEFAULT 0,  -- bonus coins (for topup bonuses)
                discount_percent INTEGER DEFAULT 0,  -- discount percent (for premium)
                description TEXT,  -- description of transaction
                related_id INTEGER,  -- related entity ID (premium tier, circle id, etc.)
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Indexes for faster queries
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_transactions_user_id ON transactions(user_id)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions(type)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_transactions_created_at ON transactions(created_at)
        ''')

        # Daily tasks table
        await db.execute('''
            CREATE TABLE IF NOT EXISTS daily_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                date TEXT NOT NULL,  -- YYYY-MM-DD
                task_pool_json TEXT NOT NULL,  -- JSON array of task objects
                completed_json TEXT NOT NULL DEFAULT '[]',  -- JSON array of completed task indices
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, date)
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_daily_tasks_user_date ON daily_tasks(user_id, date)
        ''')

        # Task configs table (for admin configuration)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS task_configs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL UNIQUE,  -- e.g., view_30, ref_3, sponsor_5
                category TEXT NOT NULL,  -- donation, hard, medium, easy
                name TEXT NOT NULL,
                target INTEGER NOT NULL,
                reward_coins INTEGER DEFAULT 0,
                reward_views INTEGER DEFAULT 0,
                weight INTEGER DEFAULT 0,
                enabled INTEGER DEFAULT 1,
                display_name TEXT,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_task_configs_category ON task_configs(category)
        ''')

        # Daily task completions table (for detailed tracking)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS daily_task_completions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                task_id TEXT NOT NULL,
                category TEXT NOT NULL,
                reward_coins INTEGER DEFAULT 0,
                reward_views INTEGER DEFAULT 0,
                completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_daily_task_completions_user ON daily_task_completions(user_id)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_daily_task_completions_date ON daily_task_completions(completed_at)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_daily_task_completions_task ON daily_task_completions(task_id)
        ''')

        # Migrate default task configs if table is empty
        cursor = await db.execute("SELECT COUNT(*) FROM task_configs")
        if (await cursor.fetchone())[0] == 0:
            # Insert default configs
            default_tasks = [
                # donation
                ("buy_profile_1", "donation", "Купить профиль автора", 1, 12, 0, 10, 1, "Купить 1 профиль", "Покупка профиля автора за монеты"),
                ("buy_dm_1", "donation", "Купить доступ к личке", 1, 15, 0, 12, 1, "Купить 1 личку", "Покупка доступа к ЛС автора"),
                ("topup_any", "donation", "Пополнить баланс на 10+ монет", 10, 10, 0, 8, 1, "Пополнить 10+", "Пополнение баланса от 10 монет"),
                ("topup_20", "donation", "Пополнить баланс на 20+ монет", 20, 15, 0, 12, 1, "Пополнить 20+", "Пополнение баланса от 20 монет"),
                ("buy_2_profiles", "donation", "Купить 2 профиля авторов", 2, 25, 0, 15, 1, "Купить 2 профиля", "Покупка 2 профилей авторов"),
                ("buy_2_dm", "donation", "Купить 2 доступа к личке", 2, 30, 0, 18, 1, "Купить 2 лички", "Покупка 2 доступов к ЛС авторов"),
                # hard
                ("view_30", "hard", "Посмотреть 30 кружков", 30, 0, 15, 25, 1, "30 кружков", "Просмотр 30 кружков за день"),
                ("view_25", "hard", "Посмотреть 25 кружков", 25, 0, 12, 20, 1, "25 кружков", "Просмотр 25 кружков за день"),
                ("ref_3", "hard", "Пригласить 3 реферала", 3, 25, 0, 28, 1, "3 реферала", "Приглашение 3 друзей (выполнили условие)"),
                ("ref_5", "hard", "Пригласить 5 рефералов", 5, 40, 0, 22, 1, "5 рефералов", "Приглашение 5 друзей (выполнили условие)"),
                ("like_25", "hard", "Поставить 25 лайков", 25, 15, 0, 18, 1, "25 лайков", "Постановка 25 лайков кружкам"),
                ("like_30", "hard", "Поставить 30 лайков", 30, 18, 0, 16, 1, "30 лайков", "Постановка 30 лайков кружкам"),
                # medium
                ("view_15", "medium", "Посмотреть 15 кружков", 15, 0, 8, 12, 1, "15 кружков", "Просмотр 15 кружков за день"),
                ("view_10", "medium", "Посмотреть 10 кружков", 10, 0, 6, 8, 1, "10 кружков", "Просмотр 10 кружков за день"),
                ("ref_1", "medium", "Пригласить 1 реферала", 1, 10, 0, 10, 1, "1 реферал", "Приглашение 1 друга"),
                ("ref_2", "medium", "Пригласить 2 реферала", 2, 15, 0, 14, 1, "2 реферала", "Приглашение 2 друзей"),
                ("sponsor_5", "medium", "Подписаться на 5 спонсоров", 5, 10, 0, 10, 1, "5 спонсоров", "Подписка на 5 спонсоров PiarFlow"),
                ("like_10", "medium", "Поставить 10 лайков", 10, 6, 0, 8, 1, "10 лайков", "Постановка 10 лайков"),
                # easy
                ("view_5", "easy", "Посмотреть 5 кружков", 5, 0, 3, 4, 1, "5 кружков", "Просмотр 5 кружков"),
                ("view_3", "easy", "Посмотреть 3 кружка", 3, 0, 2, 3, 1, "3 кружка", "Просмотр 3 кружков"),
                ("like_3", "easy", "Поставить 3 лайка", 3, 3, 0, 4, 1, "3 лайка", "Постановка 3 лайков"),
                ("like_2", "easy", "Поставить 2 лайка", 2, 2, 0, 3, 1, "2 лайка", "Постановка 2 лайков"),
                ("sponsor_3", "easy", "Подписаться на 3 спонсора", 3, 5, 0, 5, 1, "3 спонсора", "Подписка на 3 спонсора"),
                ("sponsor_2", "easy", "Подписаться на 2 спонсора", 2, 4, 0, 4, 1, "2 спонсора", "Подписка на 2 спонсора"),
            ]
            for task in default_tasks:
                await db.execute('''
                    INSERT INTO task_configs (task_id, category, name, target, reward_coins, reward_views, weight, enabled, display_name, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', task)
            await db.commit()

        # Migration: add show_details column to users if it doesn't exist
        cur = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cur.fetchall()]
        if "show_details" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN show_details INTEGER DEFAULT 0")
        if "withdraw_balance" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN withdraw_balance REAL DEFAULT 0.0")
        if "offadd_until" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN offadd_until TIMESTAMP")
        if "premium_views_today" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN premium_views_today INTEGER DEFAULT 0")
        if "premium_views_date" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN premium_views_date TEXT")
        if "circles_watched_today" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN circles_watched_today INTEGER DEFAULT 0")
        if "circles_watched_date" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN circles_watched_date TEXT")
        if "piarflow_sponsors_json" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN piarflow_sponsors_json TEXT DEFAULT '{}'")
        if "piarflow_sponsors_ts" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN piarflow_sponsors_ts INTEGER DEFAULT 0")
        if "created_at" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN created_at TEXT")
            await db.execute("UPDATE users SET created_at = COALESCE(last_activity, datetime('now')) WHERE created_at IS NULL")
        # Migration: rename balance -> coins_balance, add views_balance, rename withdraw_balance -> author_balance
        async def column_exists(table: str, column: str) -> bool:
            cur = await db.execute(f"SELECT 1 FROM pragma_table_info('{table}') WHERE name = ?", (column,))
            return await cur.fetchone() is not None
        
        # balance -> coins_balance
        if await column_exists("users", "balance") and not await column_exists("users", "coins_balance"):
            await db.execute("ALTER TABLE users ADD COLUMN coins_balance INTEGER DEFAULT 0")
            await db.execute("UPDATE users SET coins_balance = balance WHERE coins_balance = 0")
            await db.execute("ALTER TABLE users DROP COLUMN balance")
        
        # views_balance
        if not await column_exists("users", "views_balance"):
            await db.execute("ALTER TABLE users ADD COLUMN views_balance INTEGER DEFAULT 3")
        
        # withdraw_balance -> author_balance
        if await column_exists("users", "withdraw_balance") and not await column_exists("users", "author_balance"):
            try:
                await db.execute("ALTER TABLE users ADD COLUMN author_balance REAL DEFAULT 0.0")
            except Exception as e:
                if "duplicate column name" not in str(e):
                    raise
            await db.execute("UPDATE users SET author_balance = withdraw_balance WHERE author_balance = 0.0")
            await db.execute("ALTER TABLE users DROP COLUMN withdraw_balance")

        # Migration: add expires_at to dm_purchases if it doesn't exist
        cur = await db.execute("PRAGMA table_info(dm_purchases)")
        dm_cols = [row[1] for row in await cur.fetchall()]
        if 'expires_at' not in dm_cols:
            await db.execute("ALTER TABLE dm_purchases ADD COLUMN expires_at TIMESTAMP")

        # Migration: add active_msg_id column for unified message management
        cur = await db.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in await cur.fetchall()]
        if "active_msg_id" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN active_msg_id INTEGER DEFAULT 0")

        # Migration: add pending_referrer column
        if "pending_referrer" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN pending_referrer INTEGER DEFAULT 0")

        # Migration: add first_name, username, channel_subscribed columns
        if "first_name" not in columns:
            await db.execute("ALTER TABLE users ADD COLUMN first_name TEXT DEFAULT ''")
            await db.execute("ALTER TABLE users ADD COLUMN username TEXT DEFAULT ''")
            await db.execute("ALTER TABLE users ADD COLUMN channel_subscribed INTEGER DEFAULT 0")

        await db.commit()

# Checks (чеки) table - 24h expiring coins/views links
        await db.execute('''
            CREATE TABLE IF NOT EXISTS checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                type TEXT NOT NULL DEFAULT 'coins',  -- 'coins' or 'views'
                amount INTEGER NOT NULL,  -- amount in coins or views
                max_uses INTEGER DEFAULT 1,  -- max activations
                used_count INTEGER DEFAULT 0,
                expires_at TEXT NOT NULL,  -- ISO format timestamp
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_by INTEGER NOT NULL  -- admin user_id who created it
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_checks_code ON checks(code)
        ''')
        
        # Check activations table - tracks which users activated which checks
        await db.execute('''
            CREATE TABLE IF NOT EXISTS check_activations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                check_code TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                activated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(check_code, user_id)
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_check_activations_code ON check_activations(check_code)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_check_activations_user ON check_activations(user_id)
        ''')

        # Subscription stats table (like miner.py) - tracks subscription events for PiarFlow sponsors
        await db.execute('''
            CREATE TABLE IF NOT EXISTS subscription_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,  -- 'piarflow'
                action TEXT NOT NULL,  -- 'subscribed', 'not_counted', 'completed', 'unsubscribed', 'unsubscribed_free', 'returned'
                created_at INTEGER DEFAULT 0,
                link TEXT DEFAULT '',
                task_id INTEGER DEFAULT 0
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_subscription_stats_user_type ON subscription_stats(user_id, type)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_subscription_stats_link ON subscription_stats(link)
        ''')

        # Promo codes table (deprecated, kept for backward compatibility)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS promocodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                type TEXT NOT NULL,  -- 'coins', 'views', 'premium_days', 'premium_tier'
                value INTEGER NOT NULL,  -- amount of coins/views/premium_days or tier name
                max_uses INTEGER DEFAULT 1,  -- max total uses
                used_count INTEGER DEFAULT 0,
                expires_at TEXT,  -- ISO format timestamp, NULL = no expiry
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_by INTEGER NOT NULL  -- admin user_id who created it
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_promocodes_code ON promocodes(code)
        ''')
        
        # Promo code activations table - tracks which users activated which promos (for stats persistence)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS promo_activations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                promo_code TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                activated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(promo_code, user_id)
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_promo_activations_code ON promo_activations(promo_code)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_promo_activations_user ON promo_activations(user_id)
        ''')

        # Daily snapshots table for delta calculations (admin panel)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS daily_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,  -- YYYY-MM-DD
                metric TEXT NOT NULL,  -- metric name
                value REAL NOT NULL,   -- metric value
                UNIQUE(date, metric)
            )
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_daily_snapshots_date_metric ON daily_snapshots(date, metric)
        ''')

        await db.commit()

def format_premium(premium_until: str | None, lang: str, premium_tier: str = '') -> tuple[str, str]:
    if premium_until and premium_tier:
        try:
            dt = datetime.fromisoformat(premium_until)
            if dt > datetime.now():
                tier_name = (PREMIUM_TIERS.get(premium_tier) or {}).get('name') or premium_tier.upper()
                if lang == 'en':
                    return EMOJI["premium_active"], f"{tier_name} <b>(Active until {dt.strftime('%d.%m.%y')})</b>"
                return EMOJI["premium_active"], TEXTS[lang]["k_p0_b_aktiven"].format(p0=tier_name, p1=dt.strftime('%d.%m.%y'))
        except Exception:
            pass
    if lang == 'en':
        return EMOJI["premium_none"], "<b>No</b>"
    return EMOJI["premium_none"], TEXTS[lang]["k_b_net_b"]

def get_feed_label(feed_type: str, lang: str) -> tuple[str, str]:
    labels = TEXTS[lang]["feed_labels"]
    if feed_type == 'girl':
        return '<tg-emoji emoji-id="5834515786588229330">👧</tg-emoji>', labels['girl']
    elif feed_type == 'boy':
        return '<tg-emoji emoji-id="5390950002551954897">👦</tg-emoji>', labels['boy']
    elif feed_type == 'any':
        return '<tg-emoji emoji-id="6032609071373226027">👫</tg-emoji>', labels['any']
    return '<tg-emoji emoji-id="5834515786588229330">👧</tg-emoji>', labels['girl']


async def send_active_message(user_id: int, text: str, kb=None, parse_mode='HTML', disable_web_page_preview=False, is_lang_selection=False):
    """Отправляет сообщение, удаляя предыдущее активное, и сохраняет его id"""
    # Ensure user exists
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id, created_at) VALUES (?, datetime('now'))", (user_id,))
        await db.commit()

    # Read both message IDs
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT active_msg_id, lang_msg_id FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
    old_msg_id = row[0] if row else None
    lang_msg_id = row[1] if row else None

    # Delete BOTH old messages (active + language selection) - use set to avoid double-delete
    for msg_id in {old_msg_id, lang_msg_id}:
        if msg_id:
            try:
                await bot.delete_message(chat_id=user_id, message_id=msg_id)
            except Exception:
                pass

    reply_markup = kb.as_markup() if hasattr(kb, 'as_markup') else kb

    sent = await bot.send_message(
        chat_id=user_id, text=text,
        reply_markup=reply_markup,
        parse_mode=parse_mode,
        disable_web_page_preview=disable_web_page_preview
    )

    async with aiosqlite.connect(get_db_path()) as db:
        if is_lang_selection:
            # Language selection: store in lang_msg_id, clear active_msg_id
            await db.execute("UPDATE users SET lang_msg_id = ?, active_msg_id = 0 WHERE user_id = ?", (sent.message_id, user_id))
        else:
            # Regular message: store in active_msg_id, ALWAYS clear lang_msg_id
            await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (sent.message_id, user_id))
        await db.commit()

    return sent


async def delete_tracked_messages(user_id: int, keep_msg_id: int = None):
    """Удаляет сохранённые в БД active_msg_id/lang_msg_id юзера (если они ещё живы и не равны keep_msg_id)."""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT active_msg_id, lang_msg_id FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
    if not row:
        return
    for msg_id in (row[0], row[1]):
        if msg_id and msg_id != keep_msg_id:
            try:
                await bot.delete_message(chat_id=user_id, message_id=msg_id)
            except Exception:
                pass


async def edit_active_message(message: Message, text: str, kb=None, parse_mode='HTML', disable_web_page_preview=False):
    """Редактирует сообщение. Если текущее сообщение с фото — всегда удаляет и шлёт новое (фото нельзя превратить в текст)."""
    user_id = message.from_user.id if hasattr(message, 'from_user') else message.chat.id
    reply_markup = kb.as_markup() if hasattr(kb, 'as_markup') else kb
    rich = "<table" in (text or "")

    # If message has photo -> always delete + send new (edit_caption keeps the photo)
    if message.photo:
        try:
            await message.delete()
        except:
            pass
        await delete_tracked_messages(user_id, keep_msg_id=message.message_id)
        if rich:
            sent = await bot.send_rich_message(message.chat.id, InputRichMessage(html=text), reply_markup=reply_markup)
        else:
            sent = await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode,
                                        disable_web_page_preview=disable_web_page_preview)
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?",
                (sent.message_id, user_id)
            )
            await db.commit()
        return

    # Text message -> try to edit
    try:
        if rich:
            await message.edit_text(rich_message=InputRichMessage(html=text), reply_markup=reply_markup,
                                    disable_web_page_preview=disable_web_page_preview)
        else:
            await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode,
                                   disable_web_page_preview=disable_web_page_preview)
    except Exception:
        try:
            await message.delete()
        except:
            pass
        await delete_tracked_messages(user_id, keep_msg_id=message.message_id)
        if rich:
            sent = await bot.send_rich_message(message.chat.id, InputRichMessage(html=text), reply_markup=reply_markup)
        else:
            sent = await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode,
                                        disable_web_page_preview=disable_web_page_preview)
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?",
                (sent.message_id, user_id)
            )
            await db.commit()
        return

    # Success - update DB
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?",
            (message.message_id, user_id)
        )
        await db.commit()


class AdminStates(StatesGroup):
    broadcast = State()
    ban_user = State()
    check_user = State()
    user_transactions = State()
    task_edit_field = State()
    task_edit_value = State()
    own_sponsor_add_title = State()
    own_sponsor_add_url = State()
    own_sponsor_add_chat_id = State()
    own_sponsor_edit_field = State()
    own_sponsor_edit_value = State()


class AuthorProfileStates(StatesGroup):
    waiting_photo = State()
    waiting_description = State()
    waiting_gender = State()
    waiting_circle_price = State()
    waiting_dm_price = State()
    waiting_confirmation = State()
    editing_circle_price = State()
    editing_dm_price = State()
    editing_photo = State()
    editing_description = State()
    editing_profile_confirm = State()  # Save/Cancel confirmation
    editing_price = State()  # Manual price input


class WithdrawStates(StatesGroup):
    waiting_for_amount = State()


class CommentStates(StatesGroup):
    waiting_for_text = State()


class CheckStates(StatesGroup):
    waiting_for_type = State()
    waiting_for_amount = State()
    waiting_for_max_uses = State()


class PaymentStates(StatesGroup):
    stars_for_amount = State()


async def get_user_prefs(user_id: int):
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT language, notifications, feed_type, ref_notify, is_new FROM users WHERE user_id = ?",
            (user_id,))
        result = await cursor.fetchone()
        if result:
            return {"language": result[0] or 'ru', "notifications": result[1] if result[1] is not None else 1, "feed_type": result[2] or 'girl', "ref_notify": result[3] if result[3] is not None else 1, "is_new": result[4] if result[4] is not None else 1}
        return {"language": 'ru', "notifications": 1, "feed_type": 'girl', "ref_notify": 1, "is_new": 1}

async def set_user_pref(user_id: int, field: str, value):
    async with aiosqlite.connect(get_db_path()) as db:
        # First ensure user exists, then update
        await db.execute("INSERT OR IGNORE INTO users (user_id, created_at) VALUES (?, datetime('now'))", (user_id,))
        await db.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
        await db.commit()

def get_clickable_name(user_id: int, first_name: str, username: str | None) -> str:
    if username:
        return f"<a href='https://t.me/{username}'><b>{first_name}</b></a>"
    return f"<a href='tg://user?id={user_id}'><b>{first_name}</b></a>"

async def process_referral(user_id: int):
    """Process referral - count invited_count. Вызывается сразу при /start
    по реф-ссылке (pending_referrer уже записан)."""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT pending_referrer, referred_by FROM users WHERE user_id = ?",
            (user_id,))
        result = await cursor.fetchone()
        if not result or not result[0] or result[0] == 0:
            return  # No pending referrer

        ref_id = result[0]
        if result[1]:
            # Реферер уже привязан — повторная ссылка не считается
            await db.execute("UPDATE users SET pending_referrer = 0 WHERE user_id = ?", (user_id,))
            await db.commit()
            return
        await db.execute(
            "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
            (ref_id, user_id))
        await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (ref_id,))
        await db.commit();


def _fmt_check(text: str, **kw) -> str:
    base = dict(
        emoji_tasks_title=EMOJI['tasks_title'],
        emoji_tasks_checked=EMOJI['tasks_checked'],
        emoji_cross=EMOJI['cross'],
        emoji_check=EMOJI['check'],
    )
    base.update(kw)
    return text.format(**base)


async def _check_loading(message: Message, lang: str):
    """Одно сообщение с поэтапным редактированием: 'Активация чека..' -> 'Активация чека...'"""
    loading_msg = await message.answer(_fmt_check(TEXTS[lang]['check_activating_short']), parse_mode='HTML')
    await asyncio.sleep(0.7)
    await loading_msg.edit_text(_fmt_check(TEXTS[lang]['check_activating']), parse_mode='HTML')
    return loading_msg


async def activate_check(message: Message, check_code: str):
    """Activate a check (чек) - gives coins or views to user"""
    user_id = message.from_user.id
    
    # Get user prefs for language
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Try to activate the check
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT code, type, amount, max_uses, used_count, expires_at, created_at FROM checks WHERE code = ?",
            (check_code,)
        )
        check = await cursor.fetchone()
    
    if not check:
        await message.answer(f"<b>{TEXTS[lang]['check_invalid']}</b>", parse_mode='HTML')
        return
    
    code, check_type, amount, max_uses, used_count, expires_at, created_at = check
    
    # Check if expired
    if expires_at and expires_at < datetime.now(timezone.utc).replace(tzinfo=None).isoformat():
        await message.answer(f"<b>{TEXTS[lang]['check_expired']}</b>", parse_mode='HTML')
        return
    
    # Check if user already used this check
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT 1 FROM check_activations WHERE check_code = ? AND user_id = ?",
            (code, user_id)
        )
        already_used = await cursor.fetchone()
    
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    if already_used:
        loading_msg = await _check_loading(message, lang)
        await asyncio.sleep(0.8)
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt_2"], callback_data=f"check_close_{message.message_id}", icon_custom_emoji_id="5774077015388852135"))
        await loading_msg.edit_text(
            _fmt_check(TEXTS[lang]['check_already_used']),
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
        return
    
    # Check max uses
    if used_count >= max_uses:
        loading_msg = await _check_loading(message, lang)
        await asyncio.sleep(0.8)
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt_2"], callback_data=f"check_close_{message.message_id}", icon_custom_emoji_id="5774077015388852135"))
        await loading_msg.edit_text(
            _fmt_check(TEXTS[lang]['check_activations_ended']),
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
        return
    
    # Activate check - add reward and record activation
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE checks SET used_count = used_count + 1 WHERE code = ?",
            (code,)
        )
        await db.execute(
            "INSERT INTO check_activations (check_code, user_id, activated_at) VALUES (?, ?, datetime('now'))",
            (code, user_id)
        )
        await db.commit()
    
    # Add reward to user based on type
    if check_type == 'coins':
        await credit_coins(user_id, amount, "check")
        reward_text = f"+{amount} {EMOJI['coin']}"
    else:  # views
        await update_views_balance(user_id, amount)
        reward_text = f"+{amount} {EMOJI['circle']}"
    
    # Show loading message
    loading_msg = await _check_loading(message, lang)
    await asyncio.sleep(0.8)
    
    # Edit to success message with close button
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt"], callback_data=f"check_close_{message.message_id}", icon_custom_emoji_id="5774077015388852135"))
    await loading_msg.edit_text(
        _fmt_check(TEXTS[lang]['check_activated'], reward_text=reward_text, amount=amount,
                   emoji=EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']),
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )




@dp.message(Command('start'))
async def start_command(message: Message):
    user_id = message.from_user.id
    lang = (await get_user_prefs(message.from_user.id))['language']

    # 1. Handle check link activation - check_ prefix
    args = message.text.split()
    if len(args) > 1 and args[1].startswith('check_'):
        check_code = args[1][6:]  # Remove 'check_' prefix
        await activate_check(message, check_code)
        return

    # 2. Handle referral link - store temporarily (ensure user exists first)
    if len(args) > 1 and args[1].isdigit():
        referrer_id = int(args[1])
        if referrer_id != user_id:
            # Ensure user exists, then store referrer temporarily
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute("INSERT OR IGNORE INTO users (user_id, created_at) VALUES (?, datetime('now'))", (user_id,))
                await db.execute(
                    "UPDATE users SET pending_referrer = ? WHERE user_id = ? AND (pending_referrer = 0 OR pending_referrer IS NULL)",
                    (int(args[1]), user_id))
                await db.commit()
            await process_referral(user_id)

    # Update first_name and username on every start
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET first_name = ?, username = ? WHERE user_id = ?",
            (message.from_user.first_name or '', message.from_user.username or '', user_id)
        )
        await db.commit()

    # Удаляем сообщение пользователя /start ВСЕГДА
    try:
        await message.delete()
    except:
        pass

    # Get fresh prefs after all updates
    prefs = await get_user_prefs(user_id)

    # Force delete ALL previous bot messages (active + language) to prevent spam
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT active_msg_id, lang_msg_id FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        if row:
            for msg_id in (row[0], row[1]):
                if msg_id:
                    try:
                        await bot.delete_message(chat_id=user_id, message_id=msg_id)
                    except Exception:
                        pass
            # Clear both in DB
            await db.execute("UPDATE users SET active_msg_id = 0, lang_msg_id = 0 WHERE user_id = ?", (user_id,))
            await db.commit()

    # 1. Если новый пользователь - выбор языка
    if prefs.get('is_new'):
        kb = InlineKeyboardBuilder()
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["k_russkiy"], callback_data="lang_ru", icon_custom_emoji_id=emoji_id('lang_ru')),
            InlineKeyboardButton(text="English", callback_data="lang_en", icon_custom_emoji_id=emoji_id('lang_en')),
        )

        # Отправляем через хелпер (уничтожит старое, сохранит новый ID в lang_msg_id)
        await send_active_message(
            user_id,
            f"<b>{TEXTS['ru']['lang_select_title'].format(emoji_lang=EMOJI['lang_globe'])}</b>",
            kb.as_markup(),
            is_lang_selection=True
        )
        return

    # Для остальных — главное меню через хелпер
    await show_main_menu(message, prefs)


async def show_main_menu(message: Message, prefs: dict):
    lang = prefs['language']
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", icon_custom_emoji_id=emoji_id('tab_tasks'))
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = (TEXTS[lang]["k_b_p0_b"].format(p0=TEXTS[lang]['main_title'].format(emoji_circles_18=EMOJI['circles_18']), p1=await get_coins_balance(message.from_user.id), p2=EMOJI['coin'], p3=await get_views_balance(message.from_user.id), p4=EMOJI['circle'], p5=TEXTS[lang]['feed_label'], p6=feed_emoji, p7=feed_label))
    await send_active_message(message.from_user.id, text, keyboard, parse_mode='HTML')


async def show_subscribe_prompt(user_id: int, lang: str):
    """Subscription gate: показывает только те каналы, на которые пользователь НЕ подписан"""
    unsubscribed = await get_unsubscribed_channels(user_id)
    
    if not unsubscribed:
        # Все подписки выполнены — показываем главное меню
        prefs = await get_user_prefs(user_id)
        feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)
        keyboard = InlineKeyboardBuilder()
        keyboard.add(InlineKeyboardButton(text=TEXTS[lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
        keyboard.row(
            InlineKeyboardButton(text=TEXTS[lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
            InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", icon_custom_emoji_id=emoji_id('tab_tasks'))
        )
        keyboard.row(
            InlineKeyboardButton(text=TEXTS[lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
            InlineKeyboardButton(text=TEXTS[lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
        )
        keyboard.row(InlineKeyboardButton(text=TEXTS[lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))
        text = (TEXTS[lang]["k_b_p0_b"].format(p0=TEXTS[lang]['main_title'].format(emoji_circles_18=EMOJI['circles_18']), p1=await get_coins_balance(user_id), p2=EMOJI['coin'], p3=await get_views_balance(user_id), p4=EMOJI['circle'], p5=TEXTS[lang]['feed_label'], p6=feed_emoji, p7=feed_label))
        await send_active_message(user_id, text, keyboard, parse_mode='HTML')
        return

    async with aiosqlite.connect(get_db_path()) as db:
        for c in unsubscribed:
            link = c.get("url") or ""
            cur = await db.execute(
                "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'own' AND action = 'issued' AND link = ? AND date(created_at, 'unixepoch') = date('now')",
                (user_id, link))
            if not await cur.fetchone():
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'own', 'issued', ?, ?)",
                    (user_id, time.time(), link))
        await db.commit()

    text = TEXTS[lang]['sub_only_text'].format(
        emoji_sub_lock=EMOJI['sub_lock'],
        emoji_sub_hint=EMOJI['sub_hint'],
        emoji_gift=EMOJI['gift'],
        emoji_circle=EMOJI['circle'],
        emoji_ad_info=EMOJI['ad_info'],
        remaining_count=len(unsubscribed)
    )
    kb = InlineKeyboardBuilder()
    for i in range(0, len(unsubscribed), 2):
        row = [InlineKeyboardButton(text=TEXTS[lang]["k_klikni"], url=c["url"], icon_custom_emoji_id=emoji_id('sub_click')) for c in unsubscribed[i:i + 2]]
        kb.row(*row)
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_proverit"], callback_data="check_subscription", icon_custom_emoji_id=emoji_id('check_btn'), style="success"))
    await send_active_message(user_id, text, kb, parse_mode='HTML')

VIEW_FEE = 1

# ==================== DAILY TASK POOLS (NEW DESIGN) ====================
# Categories: donation (1), hard (1), medium (1), easy (2)
# Each task has: id, name, type, target, reward, weight (for special reward calculation)
# Types must not repeat across the 5 selected tasks


def render_perks(tier: dict, lang: str) -> list:
    out = []
    for p in tier["perks"]:
        if p == "perk_daily_views":
            out.append(TEXTS[lang][p].format(n=tier["views"]))
        else:
            out.append(TEXTS[lang][p])
    return out


def premium_period_price(daily: int, days: int) -> int:
    """1 день — базовая цена, неделя −20%, месяц −40%, округление до 10"""
    mult = 1.0 if days == 1 else 0.8 if days == 7 else 0.6
    return int(round(daily * days * mult / 10.0)) * 10

async def is_premium_active(user_id: int) -> bool:
    profile = await get_user_profile(user_id)
    until = profile.get('premium_until')
    if not until:
        return False
    try:
        return datetime.fromisoformat(str(until)) > datetime.now(timezone.utc).replace(tzinfo=None)
    except Exception:
        return False

async def premium_perks(user_id: int) -> dict | None:
    """Active tier config or None"""
    if not await is_premium_active(user_id):
        return None
    return PREMIUM_TIERS.get((await get_user_profile(user_id)).get('premium_tier') or "")

async def can_forward_circles(user_id: int) -> bool:
    """Perks with protect=False allow forwarding/saving"""
    perks = await premium_perks(user_id)
    return bool(perks and not perks.get("protect", True))

async def charge_view_fee(callback_query: CallbackQuery, show_alert: bool = True) -> bool:
    """Premium: free views up to daily cap; otherwise VIEW_FEE from views_balance then coins_balance. 
    Returns False if insufficient (shows alert if show_alert=True)"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    user_id = callback_query.from_user.id
    today = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d")
    perks = await premium_perks(user_id)
    async with aiosqlite.connect(get_db_path()) as db:
        if perks:
            cursor = await db.execute("SELECT premium_views_today, premium_views_date FROM users WHERE user_id = ?", (user_id,))
            row = await cursor.fetchone()
            used = row[0] if row and row[1] == today else 0
            if used < perks["views"]:
                await db.execute(
                    "UPDATE users SET viewed_circles = viewed_circles + 1, premium_views_today = ?, premium_views_date = ? WHERE user_id = ?",
                    (used + 1, today, user_id))
                await db.commit()
                return True
        # Non-premium: try views_balance first, then coins_balance
        cursor = await db.execute("SELECT views_balance, coins_balance FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        views_bal = row[0] if row else 3
        coins_bal = row[1] if row else 0
        
        if views_bal >= VIEW_FEE:
            await db.execute("UPDATE users SET views_balance = views_balance - ?, viewed_circles = viewed_circles + 1 WHERE user_id = ?", (VIEW_FEE, user_id))
            await db.commit()
            return True
        elif coins_bal >= VIEW_FEE:
            await db.execute("UPDATE users SET coins_balance = coins_balance - ?, viewed_circles = viewed_circles + 1 WHERE user_id = ?", (VIEW_FEE, user_id))
            await db.commit()
            return True
        else:
            if show_alert:
                prefs = await get_user_prefs(user_id)
                lang = prefs['language']
                await callback_query.answer(TEXTS[lang]["insufficient_funds"], show_alert=True)
            return False
    return True


async def can_user_view_circle(user_id: int) -> bool:
    """Check if user has enough views or coins to watch a circle (without charging)"""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT views_balance, coins_balance FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        if not row:
            return False
        views_bal = row[0] if row[0] is not None else 3
        coins_bal = row[1] if row[1] is not None else 0
        return (views_bal >= VIEW_FEE) or (coins_bal >= VIEW_FEE)


# ==================== DAILY TASKS ====================

import random
import json

def tx_desc(desc: str, lang: str) -> str:
    if not desc:
        return desc
    m = re.match(r"Покупка профиля автора (\d+)", desc)
    if m:
        return TEXTS[lang]["tx_buy_profile"].format(p0=m.group(1))
    m = re.match(r"Покупка лички автора (\d+)", desc)
    if m:
        return TEXTS[lang]["tx_buy_dm"].format(p0=m.group(1))
    m = re.match(r"Пополнение баланса \((.+)\)", desc)
    if m:
        return TEXTS[lang]["tx_topup"].format(p0=m.group(1))
    m = re.match(r"Премиум (\w+) на (\d+) дн\. \(админ\)", desc)
    if m:
        return TEXTS[lang]["tx_premium_admin"].format(p0=m.group(1), p1=m.group(2))
    m = re.match(r"Премиум (\w+) на (\d+) дн\.", desc)
    if m:
        return TEXTS[lang]["tx_premium"].format(p0=m.group(1), p1=m.group(2))
    m = re.match(r"Premium (\w+) for (\d+) days \(admin\)", desc)
    if m:
        return TEXTS[lang]["tx_premium_admin"].format(p0=m.group(1), p1=m.group(2))
    m = re.match(r"Premium (\w+) for (\d+) days", desc)
    if m:
        return TEXTS[lang]["tx_premium"].format(p0=m.group(1), p1=m.group(2))
    if desc == "Вывод средств автора":
        return TEXTS[lang]["tx_withdraw"]
    if desc == "Частичный вывод автора":
        return TEXTS[lang]["tx_withdraw_partial"]
    if desc == "Админское пополнение баланса":
        return TEXTS[lang]["tx_admin_topup"]
    return desc


def tx_type_label(tx_type: str, lang: str) -> str:
    key = f"tt_{tx_type}"
    return TEXTS[lang][key] if key in _FALLBACK_EN else tx_type


def _task_action_type(task_id: str) -> str:
    for prefix, t in (("buy_profile", "buy_profile"), ("buy_dm", "buy_dm"),
                      ("sponsor", "subscribe_sponsors"), ("view", "view_circles"),
                      ("like", "like_circles"), ("ref", "invite_refs"),
                      ("invite", "invite_refs"), ("topup", "topup"),
                      ("upload", "upload_circles")):
        if task_id == prefix or task_id.startswith(prefix + "_"):
            return t
    return task_id


def task_name(task_id: str, lang: str, fallback: str) -> str:
    key = f"task_{task_id}"
    return TEXTS[lang][key] if key in _FALLBACK_EN else fallback


async def _load_task_pools() -> dict:
    """Load task pools from DB (task_configs table), grouped by category"""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT task_id, category, name, target, reward_coins, reward_views, weight, enabled, display_name, description "
            "FROM task_configs WHERE enabled = 1 ORDER BY category, weight DESC"
        )
        rows = await cursor.fetchall()
    
    pools = {"donation": [], "hard": [], "medium": [], "easy": []}
    for row in rows:
        task_id, category, name, target, reward_coins, reward_views, weight, enabled, display_name, description = row
        if category not in pools:
            pools[category] = []
        pools[category].append({
            "id": task_id,
            "name": name,
            "type": _task_action_type(task_id),
            "target": target,
            "reward": reward_views if reward_views > 0 else reward_coins,  # backward compat: views preferred
            "reward_coins": reward_coins,
            "reward_views": reward_views,
            "weight": weight,
            "display_name": display_name or name,
            "description": description,
        })
    return pools


async def _select_daily_tasks() -> list:
    """Select 5 tasks from DB: 1 donation, 1 hard, 1 medium, 2 easy — no duplicate types"""
    pools = await _load_task_pools()
    used_types = set()
    selected = []
    
    # 1. Donation task (must pick 1)
    donation_pool = [t for t in pools.get("donation", []) if t["type"] not in used_types]
    if not donation_pool:
        donation_pool = pools.get("donation", [])
    if donation_pool:
        donation = random.choice(donation_pool)
        selected.append(donation)
        used_types.add(donation["type"])
    
    # 2. Hard task (type not in used_types)
    hard_candidates = [t for t in pools.get("hard", []) if t["type"] not in used_types]
    if not hard_candidates:
        hard_candidates = pools.get("hard", [])  # fallback
    if hard_candidates:
        hard = random.choice(hard_candidates)
        selected.append(hard)
        used_types.add(hard["type"])
    
    # 3. Medium task (type not in used_types)
    medium_candidates = [t for t in pools.get("medium", []) if t["type"] not in used_types]
    if not medium_candidates:
        medium_candidates = pools.get("medium", [])
    if medium_candidates:
        medium = random.choice(medium_candidates)
        selected.append(medium)
        used_types.add(medium["type"])
    
    # 4. Two easy tasks (types not in used_types, and not duplicate each other)
    easy_candidates = [t for t in pools.get("easy", []) if t["type"] not in used_types]
    if len(easy_candidates) < 2:
        # fallback: allow type repetition if not enough unique types
        easy_candidates = pools.get("easy", [])
    easy_selected = random.sample(easy_candidates, min(2, len(easy_candidates)))
    for task in easy_selected:
        selected.append(task)
        used_types.add(task["type"])
    
    # If we got less than 5, fill from remaining
    if len(selected) < 5:
        all_remaining = []
        for pool in pools.values():
            for t in pool:
                if t not in selected:
                    all_remaining.append(t)
        random.shuffle(all_remaining)
        for t in all_remaining:
            if len(selected) >= 5:
                break
            selected.append(t)
    
    random.shuffle(selected)
    return selected


async def get_daily_tasks(user_id: int):
    """Get or generate today's daily tasks for user"""
    today = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d")
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT task_pool_json, completed_json FROM daily_tasks WHERE user_id = ? AND date = ?",
            (user_id, today))
        row = await cursor.fetchone()
        
        if row:
            task_pool = json.loads(row[0])
            for t in task_pool:
                t["type"] = _task_action_type(t.get("id", ""))
            completed = set(json.loads(row[1]))
            # Validate cached tasks match current pool structure (version check)
            pools = await _load_task_pools()
            current_task_ids = {t["id"] for pool in pools.values() for t in pool}
            cached_ids = {t.get("id") for t in task_pool}
            if not cached_ids.issubset(current_task_ids):
                # Cached tasks outdated - regenerate
                pass
            else:
                return task_pool, completed, today
        
        # Generate new task pool using new selection logic
        task_pool = await _select_daily_tasks()
        
        # Save to DB
        await db.execute(
            "INSERT OR REPLACE INTO daily_tasks (user_id, date, task_pool_json, completed_json) VALUES (?, ?, ?, ?)",
            (user_id, today, json.dumps(task_pool), json.dumps([])))
        await db.commit()
        
        return task_pool, set(), today


async def check_task_progress(user_id: int, task_type: str, increment: int = 1, callback_query: CallbackQuery = None):
    """Check and update task progress for a user. Optionally send toast/alert via callback_query."""
    lang = (await get_user_prefs(user_id))['language']
    today = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d")
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT task_pool_json, completed_json FROM daily_tasks WHERE user_id = ? AND date = ?",
            (user_id, today))
        row = await cursor.fetchone()
        if not row:
            return
        
        task_pool = json.loads(row[0])
        completed = set(json.loads(row[1]))
        rewards_granted = 0
        all_were_completed = len(completed) == len(task_pool)
        newly_completed = []
        special_reward_granted = 0
        
        # Find matching incomplete tasks
        for i, task in enumerate(task_pool):
            if i in completed:
                continue
            if task["type"] != task_type:
                continue
            
            task_completed = False
            
            if task_type == "view_circles":
                today = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d")
                cursor2 = await db.execute("SELECT circles_watched_today, circles_watched_date FROM users WHERE user_id = ?", (user_id,))
                user_row = await cursor2.fetchone()
                current = user_row[0] if user_row and user_row[1] == today else 0
                if current >= task["target"]:
                    task_completed = True
            elif task_type == "like_circles":
                cursor2 = await db.execute(
                    "SELECT COUNT(*) FROM circle_likes WHERE user_id = ? AND type = 1 AND date(created_at) = date('now')", 
                    (user_id,))
                count_row = await cursor2.fetchone()
                if count_row and count_row[0] >= task["target"]:
                    task_completed = True
            elif task_type == "buy_profile":
                cursor2 = await db.execute(
                    "SELECT COUNT(*) FROM profile_purchases WHERE buyer_id = ? AND date(created_at) = date('now')",
                    (user_id,))
                count_row = await cursor2.fetchone()
                if count_row and count_row[0] >= task["target"]:
                    task_completed = True
            elif task_type == "buy_dm":
                cursor2 = await db.execute(
                    "SELECT COUNT(*) FROM dm_purchases WHERE buyer_id = ? AND date(created_at) = date('now')",
                    (user_id,))
                count_row = await cursor2.fetchone()
                if count_row and count_row[0] >= task["target"]:
                    task_completed = True
            elif task_type == "topup":
                cursor2 = await db.execute(
                    "SELECT SUM(amount) FROM transactions WHERE user_id = ? AND type = 'balance_topup' AND date(created_at) = date('now')",
                    (user_id,))
                count_row = await cursor2.fetchone()
                current = count_row[0] if count_row and count_row[0] else 0
                if current >= task["target"]:
                    task_completed = True
            elif task_type == "upload_circles":
                cursor2 = await db.execute(
                    "SELECT COUNT(*) FROM circles WHERE author_id = ? AND date(created_at) = date('now') AND status = 1",
                    (user_id,))
                count_row = await cursor2.fetchone()
                if count_row and count_row[0] >= task["target"]:
                    task_completed = True
            elif task_type == "invite_refs":
                cursor2 = await db.execute("SELECT completed_count FROM users WHERE user_id = ?", (user_id,))
                count_row = await cursor2.fetchone()
                current = count_row[0] if count_row else 0
                if current >= task["target"]:
                    task_completed = True
            elif task_type == "subscribe_sponsors":
                cursor2 = await db.execute(
                    "SELECT COUNT(*) FROM subscription_stats WHERE user_id = ? AND type = 'piarflow' AND action = 'subscribed' AND date(created_at, 'unixepoch') = date('now')",
                    (user_id,))
                count_row = await cursor2.fetchone()
                if count_row and count_row[0] >= task["target"]:
                    task_completed = True
            
            if task_completed:
                completed.add(i)
                await db.execute(
                    "UPDATE daily_tasks SET completed_json = ? WHERE user_id = ? AND date = ?",
                    (json.dumps(list(completed)), user_id, today))
                await db.commit()
                # Grant reward — все задания дают просмотры (кроме special_all — монеты)
                await db.execute(
                    "UPDATE users SET views_balance = views_balance + ? WHERE user_id = ?",
                    (task["reward"], user_id))
                await db.commit()
                rewards_granted += task["reward"]
                # Insert into daily_task_completions for detailed tracking
                await db.execute(
                    "INSERT INTO daily_task_completions (user_id, task_id, category, reward_coins, reward_views, completed_at) VALUES (?, ?, ?, ?, ?, datetime('now'))",
                    (user_id, task["id"], task.get("category", ""), 0, task["reward"]))
                await db.commit()
                # Track completed task for notification
                newly_completed.append({"id": task.get("id", ""), "name": task["name"], "reward": task["reward"]})
        
        # Check if all tasks completed now (and weren't before)
        if not all_were_completed and len(completed) == len(task_pool):
            # Grant special reward
            special_reward = calculate_special_reward(task_pool)
            await db.execute(
                "UPDATE users SET coins_balance = coins_balance + ? WHERE user_id = ?",
                (special_reward, user_id))
            await db.execute(
                "INSERT INTO daily_task_completions (user_id, task_id, category, reward_coins, reward_views, completed_at) VALUES (?, 'special_all', 'special', ?, 0, datetime('now'))",
                (user_id, special_reward))
            await db.commit()
            special_reward_granted = special_reward
        
        result = {
            "newly_completed": newly_completed,
            "special_reward": special_reward_granted,
            "all_completed": (not all_were_completed and len(completed) == len(task_pool))
        }
        
        # Send notifications if callback_query provided
        if callback_query:
            prefs = await get_user_prefs(callback_query.from_user.id)
            lang = prefs['language']
            for task_info in newly_completed:
                try:
                    await callback_query.answer(
                        TEXTS[lang]["k_task_completed_toast"].format(
                            p0='✅',
                            p1=task_name(task_info.get('id', ''), lang, task_info['name']),
                            p2=task_info['reward']),
                        show_alert=False
                    )
                except:
                    pass
            if result["all_completed"]:
                try:
                    await callback_query.answer(
                        TEXTS[lang]["k_all_tasks_completed_toast"].format(p0=special_reward_granted),
                        show_alert=True
                    )
                except:
                    pass
        
        return result


async def get_daily_tasks_status(user_id: int):
    """Get formatted daily tasks for display"""
    task_pool, completed, today = await get_daily_tasks(user_id)
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    # Calculate time until next task refresh (every 12 hours)
    from datetime import datetime, timedelta
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    # Next 12h boundary (00:00 or 12:00 UTC)
    if now.hour < 12:
        next_refresh = now.replace(hour=12, minute=0, second=0, microsecond=0)
    else:
        next_refresh = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    time_left = next_refresh - now
    hours_left = time_left.seconds // 3600
    minutes_left = (time_left.seconds % 3600) // 60
    new_tasks_time = TEXTS[lang]["k_p0_ch_p1"].format(p0=hours_left, p1=minutes_left)

    # Calculate smart progress (with partial progress)
    progress_percent, completed_weight, total_weight = await calculate_completion_progress(user_id, task_pool, completed)
    progress_bar = create_daily_tasks_progress_bar(progress_percent)
    special_reward = calculate_special_reward(task_pool)
    all_completed = len(completed) == len(task_pool)

    lines = [
        TEXTS[lang]['daily_tasks_title'],
        f"<blockquote><b>{EMOJI['tasks_refresh']} {TEXTS[lang]['tasks_refresh_in']} {new_tasks_time}</b></blockquote>",
        ""
    ]
    
    for i, task in enumerate(task_pool):
        is_completed = i in completed
        if is_completed:
            status_emoji = EMOJI['tasks_checked']
            progress = f"({task['target']}/{task['target']})"
        else:
            status_emoji = EMOJI['tasks_unchecked']
            # Get current progress for trackable tasks
            progress = await get_task_progress(user_id, task)
        
        lines.append(f"<b>{status_emoji} {task_name(task.get('id', ''), lang, task['name'])} — +{task['reward']} {EMOJI['circle']} {progress}</b>")
    
    lines.append("")
    lines.append(TEXTS[lang]['special_reward'].format(special_reward=special_reward, emoji_coin=EMOJI['coin'], emoji_special_reward=EMOJI['emoji_special_reward']))
    lines.append(f"<blockquote><b>{progress_bar}</b></blockquote>")
    lines.append(TEXTS[lang]['progress_text'].format(emoji_progress_icon=EMOJI['progress_icon'], progress_percent=progress_percent))
    
    if all_completed:
        lines.append("")
        lines.append(TEXTS[lang]['all_completed'].format(special_reward=special_reward, emoji_coin=EMOJI['coin'], emoji_special_reward=EMOJI['emoji_special_reward'], emoji_completed=EMOJI['completed']))
    
    lines.append("")
    lines.append(f"<b>{TEXTS[lang]['tasks_footer'].format(emoji_tasks_footer=EMOJI['tasks_footer'])}</b>")
    return "\n".join(lines)


async def get_task_progress(user_id: int, task: dict) -> str:
    """Get current progress for a task"""
    task_type = task["type"]
    target = task["target"]
    
    try:
        async with aiosqlite.connect(get_db_path()) as db:
            if task_type == "view_circles":
                today = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d")
                cursor = await db.execute("SELECT circles_watched_today, circles_watched_date FROM users WHERE user_id = ?", (user_id,))
                row = await cursor.fetchone()
                current = row[0] if row and row[1] == today else 0
                return f"({min(current, target)}/{target})"
            elif task_type == "like_circles":
                cursor = await db.execute(
                    "SELECT COUNT(*) FROM circle_likes WHERE user_id = ? AND type = 1 AND date(created_at) = date('now')",
                    (user_id,))
                row = await cursor.fetchone()
                current = row[0] if row else 0
                return f"({min(current, target)}/{target})"
            elif task_type == "buy_profile":
                cursor = await db.execute(
                    "SELECT COUNT(*) FROM profile_purchases WHERE buyer_id = ? AND date(created_at) = date('now')",
                    (user_id,))
                row = await cursor.fetchone()
                current = row[0] if row else 0
                return f"({min(current, target)}/{target})"
            elif task_type == "buy_dm":
                cursor = await db.execute(
                    "SELECT COUNT(*) FROM dm_purchases WHERE buyer_id = ? AND date(created_at) = date('now')",
                    (user_id,))
                row = await cursor.fetchone()
                current = row[0] if row else 0
                return f"({min(current, target)}/{target})"
            elif task_type == "topup":
                cursor = await db.execute(
                    "SELECT SUM(amount) FROM transactions WHERE user_id = ? AND type = 'balance_topup' AND date(created_at) = date('now')",
                    (user_id,))
                row = await cursor.fetchone()
                current = row[0] if row and row[0] else 0
                return f"({min(current, target)}/{target})"
            elif task_type == "upload_circles":
                cursor = await db.execute(
                    "SELECT COUNT(*) FROM circles WHERE author_id = ? AND date(created_at) = date('now') AND status = 1",
                    (user_id,))
                row = await cursor.fetchone()
                current = row[0] if row else 0
                return f"({min(current, target)}/{target})"
            elif task_type == "invite_refs":
                cursor = await db.execute(
                    "SELECT completed_count FROM users WHERE user_id = ?", (user_id,))
                row = await cursor.fetchone()
                # Count refs who completed the condition (watched 10 circles)
                current = row[0] if row else 0
                return f"({min(current, target)}/{target})"
            elif task_type == "subscribe_sponsors":
                # Count subscribed sponsors today via subscription_stats
                cursor = await db.execute(
                    "SELECT COUNT(*) FROM subscription_stats WHERE user_id = ? AND type = 'piarflow' AND action = 'subscribed' AND date(created_at, 'unixepoch') = date('now')",
                    (user_id,))
                row = await cursor.fetchone()
                current = row[0] if row else 0
                return f"({min(current, target)}/{target})"
    except Exception:
        pass
    return f"(0/{target})"


def calculate_task_weight(task: dict) -> int:
    """Calculate weight of a task for special reward calculation"""
    return task.get("weight", task["target"])


def calculate_total_weight(task_pool: list) -> int:
    """Calculate total weight of all tasks in pool"""
    return sum(calculate_task_weight(t) for t in task_pool)


async def calculate_completion_progress(user_id: int, task_pool: list, completed: set) -> tuple:
    """
    Calculate smart completion progress based on task weights including partial progress.
    Returns: (progress_percent, completed_weight, total_weight)
    """
    total_weight = calculate_total_weight(task_pool)
    completed_weight = 0
    
    for i, task in enumerate(task_pool):
        if i in completed:
            completed_weight += calculate_task_weight(task)
        elif i < len(task_pool):
            # Add partial progress for incomplete tasks
            progress_str = await get_task_progress(user_id, task)
            # Parse "(current/target)" format
            try:
                current = int(progress_str.split("(")[1].split("/")[0])
                target = task["target"]
                if target > 0:
                    partial = (current / target) * calculate_task_weight(task)
                    completed_weight += partial
            except:
                pass
    
    if total_weight == 0:
        return 0, 0, 0
    
    progress_percent = int((completed_weight / total_weight) * 100)
    return progress_percent, int(completed_weight), total_weight


def create_daily_tasks_progress_bar(progress_percent: int, segments: int = 10) -> str:
    """Create progress bar for daily tasks using custom emojis"""
    START = EMOJI['pb_start']
    MID_EMPTY = EMOJI['pb_mid_empty']
    MID_HALF = EMOJI['pb_mid_half']
    MID_FULL = EMOJI['pb_mid_full']
    END_EMPTY = EMOJI['pb_end_empty']
    END_HALF = EMOJI['pb_end_half']
    END_FULL = EMOJI['pb_end_full']
    
    progress_percent = max(0, min(progress_percent, 100))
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


def calculate_special_reward(task_pool: list) -> int:
    """Calculate special reward (10-30 coins) based on total task difficulty"""
    total_weight = calculate_total_weight(task_pool)
    # Map weight to 10-30 coins range
    # Min weight ~20 (easy tasks only) -> 10 coins
    # Max weight ~100 (hard tasks) -> 30 coins
    min_weight = 20
    max_weight = 100
    min_reward = 10
    max_reward = 30
    
    if total_weight <= min_weight:
        return min_reward
    elif total_weight >= max_weight:
        return max_reward
    else:
        # Linear interpolation
        ratio = (total_weight - min_weight) / (max_weight - min_weight)
        return min_reward + int(ratio * (max_reward - min_reward))


async def show_daily_tasks_main(callback_query: CallbackQuery):
    """Show main daily tasks screen"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    tasks_text = await get_daily_tasks_status(user_id)
    
    kb = InlineKeyboardBuilder()
    # Bottom tabs only: "Задания, Спонсоры" / "Назад"
    # "Задания" is active - use style='primary'
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", 
                            icon_custom_emoji_id=emoji_id('tab_tasks'), style="primary"),
        InlineKeyboardButton(text=TEXTS[lang]["sponsors_tab"], callback_data="daily_tasks_sponsors", 
                            icon_custom_emoji_id=emoji_id('tab_sponsors'))
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", 
                                icon_custom_emoji_id=emoji_id('back')))
    
    try:
        await callback_query.message.edit_text(tasks_text, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception as e:
        if "message is not modified" not in str(e):
            raise


async def show_daily_tasks_sponsors(callback_query: CallbackQuery):
    """Show sponsors tab in daily tasks - fetch from PiarFlow API"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Fetch sponsors from PiarFlow API
    sponsors = await get_piarflow_sponsors(user_id)

    # Отбрасываем мёртвые линки (not_counted — сервис отказал в зачёте)
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT sponsor_statuses FROM users WHERE user_id = ?", (user_id,))
        srow = await cur.fetchone()
    dead = {l for l, st in parse_json_dict(srow[0] if srow else '{}').items() if st == "not_counted"}
    if dead:
        sponsors = [s for s in sponsors if s.get("link", "") not in dead]

    # Record issued sponsors (shown to user) as views in subscription_stats
    now = int(time.time())
    async with aiosqlite.connect(get_db_path()) as db:
        for sponsor in sponsors:
            link = sponsor.get("link", "")
            if link:
                # Check if already tracked as issued today
                cursor = await db.execute(
                    "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'piarflow' AND action = 'issued' AND link = ? AND date(created_at, 'unixepoch') = date('now')",
                    (user_id, link)
                )
                exists = await cursor.fetchone()
                if not exists:
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'piarflow', 'issued', ?, ?)",
                        (user_id, now, link)
                    )
        await db.commit()
    
    # Build text with custom emojis from EMOJI dict
    # Linkni-кнопки показываются всегда — «нет спонсоров» не бывает
    sponsor_count = len(sponsors) + sponsor_linkni.SLOTS
    views_per_sponsor = 2
    total_views = sponsor_count * views_per_sponsor
    
    text = TEXTS[lang]['sponsors_subscribe_text'].format(
        emoji_ad_warning=EMOJI['ad_warning'],
        emoji_ad_info=EMOJI['ad_info'],
        emoji_ad_premium=EMOJI['ad_premium'],
        emoji_circle=EMOJI['circle'],
        views_per_sponsor=views_per_sponsor,
        sponsor_count=sponsor_count,
        total_views=total_views
    )

    kb = InlineKeyboardBuilder()

    # "Проверить" button at top with icon from EMOJI dict
    kb.row(InlineKeyboardButton(
        text=TEXTS[lang]["k_proverit"], 
        callback_data="piarflow:check", 
        icon_custom_emoji_id=emoji_id('check_btn'),
        style = "success"
    ))
    
    # Sponsor "Кликни" buttons - 2 per row with icon from EMOJI dict
    sponsor_btns = [
        InlineKeyboardButton(text=TEXTS[lang]["k_klikni"], url=s.get("link", ""),
                             icon_custom_emoji_id=emoji_id('sub_click'))
        for s in sponsors
    ] + _linkni_kb_row(lang)
    for i in range(0, len(sponsor_btns), 2):
        kb.row(*sponsor_btns[i:i+2])

    await _record_linkni_shown(user_id, "tab")
    
    # Bottom tabs: "Задания, Спонсоры" / "Назад"
    # "Спонсоры" is active - use style='primary'
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", 
                            icon_custom_emoji_id=emoji_id('tab_tasks')),
        InlineKeyboardButton(text=TEXTS[lang]["sponsors_tab"], callback_data="daily_tasks_sponsors", 
                            icon_custom_emoji_id=emoji_id('tab_sponsors'), style="primary")
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", 
                                icon_custom_emoji_id=emoji_id('back')))
    
    try:
        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception as e:
        if "message is not modified" not in str(e):
            raise

    # Лог показов вкладки «Спонсоры» (surface='tab') — только для аналитики
    for s in sponsors:
        try:
            await sponsors_core_db.record_shown("krug", user_id, s.get("source") or "", s.get("link") or "", "tab")
        except Exception:
            pass


async def handle_sponsor_click(callback_query: CallbackQuery):
    """Handle sponsor click - just track the click, URL opens in browser"""
    # The URL button handles the actual click, this is for any additional tracking
    await callback_query.answer()


async def handle_sponsors_check(callback_query: CallbackQuery):
    """Handle check button - verify subscription to all sponsors (legacy for own_sponsors)"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    await load_own_sponsors()
    
    all_subscribed = True
    unsubscribed_channels = []
    
    # Record issued OWN sponsors when shown
    now = int(time.time())
    async with aiosqlite.connect(get_db_path()) as db:
        for sponsor in OWN_CHANNELS:
            if not sponsor.get("enabled", 1) or not sponsor.get("check") or not _is_own_channel_id(sponsor.get("chat_id")):
                continue
            chat_id = str(sponsor.get("chat_id", ""))
            if chat_id:
                cursor = await db.execute(
                    "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'own' AND action = 'issued' AND link = ? AND date(created_at, 'unixepoch') = date('now')",
                    (user_id, chat_id)
                )
                exists = await cursor.fetchone()
                if not exists:
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'own', 'issued', ?, ?)",
                        (user_id, now, chat_id)
                    )
        await db.commit()
    
    for sponsor in OWN_CHANNELS:
        if not sponsor.get("enabled", 1) or not sponsor.get("check") or not _is_own_channel_id(sponsor.get("chat_id")):
            continue
        try:
            member = await bot.get_chat_member(sponsor["chat_id"], user_id)
            if member.status in ("left", "kicked"):
                all_subscribed = False
                unsubscribed_channels.append(sponsor)
        except Exception:
            # If can't check, don't count as unsubscribed
            pass
    
    if all_subscribed:
        # Record subscribed events for OWN in subscription_stats
        now = int(time.time())
        async with aiosqlite.connect(get_db_path()) as db:
            for sponsor in OWN_CHANNELS:
                if not sponsor.get("enabled", 1) or not sponsor.get("check") or not _is_own_channel_id(sponsor.get("chat_id")):
                    continue
                chat_id = str(sponsor.get("chat_id", ""))
                if not chat_id:
                    continue
                cursor = await db.execute(
                    "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'own' AND action = 'subscribed' AND link = ?",
                    (user_id, chat_id)
                )
                exists = await cursor.fetchone()
                if not exists:
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'own', 'subscribed', ?, ?)",
                        (user_id, now, chat_id)
                    )
            await db.commit()
        
        await callback_query.answer(TEXTS[lang]["sponsors_check_success"], show_alert=True)
        # Switch back to main daily tasks screen
        await show_daily_tasks_main(callback_query)
    else:
        await callback_query.answer(TEXTS[lang]["sponsors_check_fail"], show_alert=True)
        # Stay on sponsors screen but could optionally highlight unsubscribed
        await show_daily_tasks_sponsors(callback_query)


@dp.callback_query(F.data == "piarflow:check")
async def piarflow_check_callback(callback_query: CallbackQuery):
    """Handle PiarFlow check button - verify subscription to PiarFlow sponsors (hearts-style)"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    now = int(time.time())

    # Show loading
    try:
        await callback_query.message.edit_text(
            TEXTS[lang]["checking_subscriptions"],
            parse_mode="HTML"
        )
    except Exception:
        pass

    # Read sponsor links from local DB (unsubscribed + pending + active) + cached split
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT unsubscribed_links, pending_sponsor_links, sponsor_links, piarflow_sponsors_json, sponsor_statuses FROM users WHERE user_id = ?",
            (user_id,))
        row = await cursor.fetchone()

    import json
    if row:
        unsub_json, pending_json, sponsor_json, cached_json, statuses_json = row
        unsub_links = parse_json_list(unsub_json)
        pending_links = parse_json_list(pending_json)
        sponsor_links = parse_json_list(sponsor_json)
        statuses_stored = parse_json_dict(statuses_json)
        cached = json.loads(cached_json) if cached_json else {}
        tab_sponsors = cached.get('tab', [])
        ad_sponsors = cached.get('ad', [])
    else:
        unsub_links = pending_links = sponsor_links = []
        tab_sponsors = ad_sponsors = []
        statuses_stored = {}

    # Combine all unique links
    all_links = list(dict.fromkeys(unsub_links + pending_links + sponsor_links))
    for s in tab_sponsors + ad_sponsors:
        link = s.get("link", "")
        if link and link not in all_links:
            all_links.append(link)
    # not_counted-линки мертвы (сервис отказал в зачёте) — не проверяем и не показываем
    all_links = [l for l in all_links if statuses_stored.get(l) != "not_counted"]

    # Нечего проверять — linkni может дать награду; иначе алерт «нет спонсоров»
    if not all_links:
        ln_n = await linkni_check_and_grant(user_id)
        if ln_n:
            await callback_query.answer(TEXTS[lang]["views_granted"].format(views_granted=ln_n * 2), show_alert=True)
        else:
            await callback_query.answer(TEXTS[lang]["no_sponsors_now"], show_alert=True)
        await show_daily_tasks_main(callback_query)
        return

    # Check subscriptions via PiarFlow API for ALL sponsors
    check_results = await check_piarflow_subscriptions(user_id, all_links)
    status_map = {r.get("link"): r.get("status") for r in check_results if r.get("link")}
    print(f"piarflow:check user={user_id} links={len(all_links)} results={len(check_results)} statuses={status_map}")
    if all_links and not status_map:
        await callback_query.answer(TEXTS[lang]["k_oshibka"], show_alert=True)
        return
    # Linkni: награда за каждую новую подписку (дедуп внутри)
    ln_n = await linkni_check_and_grant(user_id)
    subscribed_links = [l for l, st in status_map.items() if st == "subscribed"]
    # Возвраты: был в unsubscribed_links и сейчас подписан
    returned = [l for l in unsub_links if l in subscribed_links]
    # Осталось неподписанных: только с явным негативным статусом (unknown не блокируют)
    remaining_links = [l for l in all_links
                       if status_map.get(l) is not None and status_map.get(l) not in ("subscribed", "not_counted")]
    # Отписанные, которые вернулись — снимаем с отписок
    unsub_left = [l for l in unsub_links if l not in subscribed_links
                  and statuses_stored.get(l) != "not_counted" and status_map.get(l) != "not_counted"]

    async with aiosqlite.connect(get_db_path()) as db:
        for link in subscribed_links:
            cursor = await db.execute(
                "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'piarflow' AND action = 'subscribed' AND link = ? AND date(created_at, 'unixepoch') = date('now')",
                (user_id, link)
            )
            if not await cursor.fetchone():
                await db.execute(
                    "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'piarflow', 'subscribed', ?, ?)",
                    (user_id, now, link)
                )
        for link in returned:
            await db.execute(
                "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'piarflow', 'returned', ?, ?)",
                (user_id, now, link)
            )
        # Write-back статусов (включая not_counted — мёртвые линки больше не проверяются)
        statuses_new = dict(statuses_stored)
        for l, st in status_map.items():
            if st:
                statuses_new[l] = st
        # Обновляем unsubscribed_links (вернувшиеся убираем)
        await db.execute(
            "UPDATE users SET unsubscribed_links = ?, sponsor_statuses = ? WHERE user_id = ?",
            (json.dumps(unsub_left, ensure_ascii=False), json.dumps(statuses_new, ensure_ascii=False), user_id)
        )
        await db.commit()

    # Check daily task progress for subscribe_sponsors
    await check_task_progress(user_id, "subscribe_sponsors", callback_query=callback_query)

    if not remaining_links:
        # Все подписаны — снимаем штраф, начисляем просмотры только за спонсоров
        # текущей выдачи (tab+ad кэш + pending), а не за все исторические ссылки
        pool_links = set(pending_links)
        for s in tab_sponsors + ad_sponsors:
            pl = s.get("link", "")
            if pl:
                pool_links.add(pl)
        reward_links = {l for l in subscribed_links if l in pool_links}
        views_granted = len(reward_links) * 2
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE users SET views_balance = views_balance + ? WHERE user_id = ?",
                (views_granted, user_id)
            )
            for link in reward_links:
                await db.execute(
                    "INSERT OR IGNORE INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'piarflow', 'completed', ?, ?)",
                    (user_id, now, link)
                )
            # Полная переподписка — штраф снят
            await db.execute(
                "UPDATE users SET sponsor_penalty_notified = 0, unsubscribed_links = '[]', piarflow_sponsors_json = '{}', piarflow_sponsors_ts = 0 WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()

        await callback_query.answer(TEXTS[lang]["views_granted"].format(views_granted=views_granted + ln_n * 2), show_alert=True)
        await show_daily_tasks_main(callback_query)
    else:
        # Некоторые ещё не подписаны — показываем оставшихся
        await callback_query.answer(TEXTS[lang]["not_subscribed_all"], show_alert=True)

        remaining_sponsors = [{"link": l} for l in remaining_links]
        sponsor_count = len(remaining_sponsors)
        views_per_sponsor = 2
        total_views = sponsor_count * views_per_sponsor

        text = TEXTS[lang]['sponsors_subscribe_text'].format(
            emoji_ad_warning=EMOJI['ad_warning'],
            emoji_ad_info=EMOJI['ad_info'],
            emoji_ad_premium=EMOJI['ad_premium'],
            emoji_circle=EMOJI['circle'],
            views_per_sponsor=views_per_sponsor,
            sponsor_count=sponsor_count,
            total_views=total_views
        )
        
        kb = InlineKeyboardBuilder()
        
        # "Проверить" button at top
        kb.row(InlineKeyboardButton(
            text=TEXTS[lang]["k_proverit"], 
            callback_data="piarflow:check", 
            icon_custom_emoji_id=emoji_id('check_btn'),
            style="success"
        ))
        
        # Sponsor "Кликни" buttons - 2 per row
        sponsor_btns = [
            InlineKeyboardButton(text=TEXTS[lang]["k_klikni"], url=s.get("link", ""),
                                 icon_custom_emoji_id=emoji_id('sub_click'))
            for s in remaining_sponsors
        ] + _linkni_kb_row(lang)
        for i in range(0, len(sponsor_btns), 2):
            kb.row(*sponsor_btns[i:i+2])

        await _record_linkni_shown(user_id, "tab")
        
        # Bottom tabs - "Спонсоры" is active
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", 
                                icon_custom_emoji_id=emoji_id('tab_tasks')),
            InlineKeyboardButton(text=TEXTS[lang]["sponsors_tab"], callback_data="daily_tasks_sponsors", 
                                icon_custom_emoji_id=emoji_id('tab_sponsors'), style="primary")
        )
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", 
                                    icon_custom_emoji_id=emoji_id('back')))
        
        try:
            await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
        except Exception as e:
            if "message is not modified" not in str(e):
                raise


# ==================== AD MESSAGE (shown after every 3 views) ====================

async def is_ad_free(user_id: int) -> bool:
    """True, если реклама отключена: /offadd (offadd_until, 30 дней), оплаченный
    час после ad-подписки (ad_free_until) + грейс в 3 просмотра после его конца
    (ad_grace_until_views — армируется при первом обращении после экспирации).
    PREMIUM/MAX подписка отключает рекламу на всё время действия."""
    perks = await premium_perks(user_id)
    if perks and "perk_no_ads" in perks.get("perks", []):
        return True
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute(
            "SELECT ad_free_until, offadd_until, circles_watched, ad_grace_until_views FROM users WHERE user_id = ?",
            (user_id,))
        row = await cur.fetchone()
    if not row:
        return False
    now = int(time.time())
    if row[0] and row[0] > now:
        return True
    if row[1]:
        try:
            if datetime.fromisoformat(row[1]) > datetime.now():
                return True
        except (ValueError, TypeError):
            pass
    watched = row[2] or 0
    grace_until = row[3] or 0
    if grace_until:
        return watched < grace_until
    if row[0]:
        # ad_free_until истёк — даём 3 просмотра без рекламы, потом ad снова работает
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET ad_grace_until_views = ? WHERE user_id = ?",
                             (watched + 3, user_id))
            await db.commit()
        return True
    return False


async def feed_ad_due(user_id: int, circles_watched: int) -> bool:
    """True if feed ad should show: every 3 views, once per boundary, not ad-free.
    First ad shows at 3 views, then 6, 9, etc. (not on first view)."""
    if circles_watched < 3 or circles_watched % 3 != 0:
        return False
    if await is_ad_free(user_id):
        return False
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT ad_last_views FROM users WHERE user_id = ?", (user_id,))
        r = await cur.fetchone()
    return not r or (r[0] if r[0] is not None else -1) != circles_watched


async def pending_feed_ad(user_id: int) -> bool:
    """True if unchecked feed ad is pending (ad_sponsors_json) and ads not disabled.
    While pending, every watch attempt reshows the ad until subscribe or ad-free."""
    if await is_ad_free(user_id):
        return False
    profile = await get_user_profile(user_id)
    return bool(profile.get('ad_sponsors'))


async def show_ad_message(callback_query: CallbackQuery):
    """Show ad message with reserved sponsors after every 3 views"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    # Delete previous ad message - only the latest ad stays in chat
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT ad_msg_id FROM users WHERE user_id = ?", (user_id,))
        r = await cur.fetchone()
        old_ad_id = r[0] if r else 0
    if old_ad_id:
        try:
            await bot.delete_message(user_id, old_ad_id)
        except Exception:
            pass

    # Consume current active screen - ad replaces it visually
    await delete_tracked_messages(user_id, keep_msg_id=callback_query.message.message_id)

    # Reuse pending ad sponsors if any - gate reshow shows the SAME sponsors
    profile = await get_user_profile(user_id)
    ad_sponsors = profile.get('ad_sponsors') or []
    if not ad_sponsors:
        # Get ad sponsors (40% reserved)
        ad_sponsors = await get_piarflow_ad_sponsors(user_id)

    # Отбрасываем мёртвые линки (not_counted) и уже подтверждённые (subscribed/completed)
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT sponsor_statuses FROM users WHERE user_id = ?", (user_id,))
        srow = await cur.fetchone()
        cur = await db.execute(
            "SELECT link FROM subscription_stats WHERE user_id = ? AND action IN ('subscribed','completed')",
            (user_id,))
        done_rows = await cur.fetchall()
    dead = {l for l, st in parse_json_dict(srow[0] if srow else '{}').items() if st == "not_counted"}
    dead |= {r[0] for r in done_rows}
    if dead:
        ad_sponsors = [s for s in ad_sponsors if s.get("link", "") not in dead]

    # Linkni-кнопки показываются всегда — «нет спонсоров» не бывает
    # Save ad sponsors to user profile for check callback
    import json
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET ad_sponsors_json = ? WHERE user_id = ?",
            (json.dumps(ad_sponsors), user_id)
        )
        await db.commit()
    
    sponsor_count = len(ad_sponsors) + sponsor_linkni.SLOTS
    views_per_sponsor = 2
    views_reward = sponsor_count * views_per_sponsor

    text = TEXTS[lang]['ad_sponsors_text'].format(
        emoji_ad_warning=EMOJI['ad_warning'],
        emoji_ad_info=EMOJI['ad_info'],
        emoji_ad_premium=EMOJI['ad_premium'],
        emoji_circle=EMOJI['circle'],
        views_per_sponsor=views_per_sponsor,
        sponsor_count=sponsor_count,
        views_reward=views_reward
    )
    
    kb = InlineKeyboardBuilder()
    
    # "Проверить" button at top
    kb.row(InlineKeyboardButton(
        text=TEXTS[lang]["k_proverit"],
        callback_data="ad_sponsors:check",
        icon_custom_emoji_id=emoji_id('check_btn'),
        style="success"
    ))
    
    # Sponsor "Кликни" buttons - 2 per row
    sponsor_btns = [
        InlineKeyboardButton(text=TEXTS[lang]["k_klikni"], url=s.get("link", ""),
                             icon_custom_emoji_id=emoji_id('sub_click'))
        for s in ad_sponsors
    ] + _linkni_kb_row(lang)
    for i in range(0, len(sponsor_btns), 2):
        kb.row(*sponsor_btns[i:i+2])

    await _record_linkni_shown(user_id, "ad")
    
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="ad_back",
                                icon_custom_emoji_id=emoji_id('back')))

    ad_msg_id = callback_query.message.message_id
    try:
        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception:
        # If can't edit (e.g., video_note -> text), delete and send new
        try:
            await callback_query.message.delete()
        except:
            pass
        sent = await callback_query.message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML')
        ad_msg_id = sent.message_id
    # Ad живёт отдельным сообщением: не трекаем как active, чтобы навигация её не затирала
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET ad_msg_id = ?, active_msg_id = 0, ad_last_views = (SELECT circles_watched FROM users WHERE user_id = ?) WHERE user_id = ?",
            (ad_msg_id, user_id, user_id))
        await db.commit()

    # Лог показов ad-сообщения после 3 кружков (surface='ad') — только для аналитики
    for s in ad_sponsors:
        try:
            await sponsors_core_db.record_shown("krug", user_id, s.get("source") or "", s.get("link") or "", "ad")
        except Exception:
            pass


@dp.callback_query(F.data == "ad_sponsors:check")
async def ad_sponsors_check_callback(callback_query: CallbackQuery):
    """Handle check button in ad message - verify subscription to reserved sponsors"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Show loading
    try:
        await callback_query.message.edit_text(
            TEXTS[lang]["checking_subscriptions"],
            parse_mode="HTML"
        )
    except Exception:
        pass
    
    # Get ad sponsors from user profile
    profile = await get_user_profile(user_id)
    ad_sponsors = profile.get('ad_sponsors', [])
    
    # Check subscriptions via PiarFlow API
    links = [s.get("link", "") for s in ad_sponsors if s.get("link")]
    check_results = await check_piarflow_subscriptions(user_id, links) if links else []
    # Linkni: награда за каждую новую подписку (дедуп внутри)
    ln_n = await linkni_check_and_grant(user_id)
    if not links and ln_n == 0:
        await callback_query.answer(TEXTS[lang]["no_sponsors"], show_alert=True)
        await send_random_circle(callback_query, lang)
        return
    print(f"ad_sponsors:check user={user_id} links={len(links)} results={len(check_results)} statuses={[(r.get('link'), r.get('status')) for r in check_results]}")

    # Build set of subscribed links (only "subscribed" status, not "not_counted")
    subscribed_links = set()
    not_counted_links = set()
    for result in check_results:
        st = result.get("status")
        if st == "subscribed":
            subscribed_links.add(result.get("link"))
        elif st == "not_counted":
            not_counted_links.add(result.get("link"))
    
    # Filter out subscribed + мёртвые not_counted sponsors (не блокируют и не показываются повторно)
    remaining_sponsors = [s for s in ad_sponsors
                          if s.get("link") not in subscribed_links and s.get("link") not in not_counted_links]
    
    # Track subscription stats in DB
    now = int(time.time())
    async with aiosqlite.connect(get_db_path()) as db:
        for sponsor in ad_sponsors:
            link = sponsor.get("link", "")
            if link in subscribed_links:
                cursor = await db.execute(
                    "SELECT 1 FROM subscription_stats WHERE user_id = ? AND type = 'piarflow' AND action = 'subscribed' AND link = ? AND date(created_at, 'unixepoch') = date('now')",
                    (user_id, link)
                )
                exists = await cursor.fetchone()
                if not exists:
                    await db.execute(
                        "INSERT INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'piarflow', 'subscribed', ?, ?)",
                        (user_id, now, link)
                    )
        await db.commit()
    
    # Check daily task progress for subscribe_sponsors
    await check_task_progress(user_id, "subscribe_sponsors", callback_query=callback_query)
    
    if not remaining_sponsors:
        # All subscribed - grant views and show next circle (только реально подписанные)
        views_granted = len(subscribed_links) * 2
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE users SET views_balance = views_balance + ? WHERE user_id = ?",
                (views_granted, user_id)
            )
            for link in subscribed_links:
                await db.execute(
                    "INSERT OR IGNORE INTO subscription_stats (user_id, type, action, created_at, link) VALUES (?, 'piarflow', 'completed', ?, ?)",
                    (user_id, now, link)
                )
            # Clear ad sponsors AND piarflow cache to force fresh 60/40 split on next ad
            # + 1 час без спонсорской рекламы после успешной подписки
            await db.execute("UPDATE users SET ad_sponsors_json = '[]', ad_free_until = ?, ad_grace_until_views = 0, ad_msg_id = 0 WHERE user_id = ?", (int(time.time()) + 3600, user_id))
            await db.commit()
        
        await callback_query.answer(TEXTS[lang]["views_granted"].format(views_granted=views_granted + ln_n * 2), show_alert=True)
        # Show next circle
        await send_random_circle(callback_query, lang)
    else:
        # Some still not subscribed - show updated ad message with remaining
        await callback_query.answer(TEXTS[lang]["not_subscribed_all"], show_alert=True)
        
        # Update ad_sponsors in profile
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE users SET ad_sponsors_json = ? WHERE user_id = ?",
                (json.dumps(remaining_sponsors), user_id)
            )
            await db.commit()
        
        sponsor_count = len(remaining_sponsors) + sponsor_linkni.SLOTS
        views_per_sponsor = 2
        views_reward = sponsor_count * views_per_sponsor

        text = TEXTS[lang]['ad_sponsors_text'].format(
            emoji_ad_warning=EMOJI['ad_warning'],
            emoji_ad_info=EMOJI['ad_info'],
            emoji_ad_premium=EMOJI['ad_premium'],
            emoji_circle=EMOJI['circle'],
            views_per_sponsor=views_per_sponsor,
            sponsor_count=sponsor_count,
            views_reward=views_reward
        )
        
        kb = InlineKeyboardBuilder()
        
        kb.row(InlineKeyboardButton(
            text=TEXTS[lang]["k_proverit"],
            callback_data="ad_sponsors:check",
            icon_custom_emoji_id=emoji_id('check_btn'),
            style="success"
        ))
        
        sponsor_btns = [
            InlineKeyboardButton(text=TEXTS[lang]["k_klikni"], url=s.get("link", ""),
                                 icon_custom_emoji_id=emoji_id('sub_click'))
            for s in remaining_sponsors
        ] + _linkni_kb_row(lang)
        for i in range(0, len(sponsor_btns), 2):
            kb.row(*sponsor_btns[i:i+2])

        await _record_linkni_shown(user_id, "ad")
        
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="ad_back",
                                    icon_custom_emoji_id=emoji_id('back')))

        try:
            await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
        except Exception:
            try:
                await callback_query.message.delete()
            except:
                pass
            await callback_query.message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML')


async def get_author_access(buyer_id: int, author_id: int):
    """Returns (has_active_profile, has_active_dm, ever_profile, ever_dm) — UTC-based 24h access"""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT 1 FROM profile_purchases WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now') LIMIT 1",
            (buyer_id, author_id))
        has_profile = bool(await cursor.fetchone())
        cursor = await db.execute(
            "SELECT 1 FROM dm_purchases WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now') LIMIT 1",
            (buyer_id, author_id))
        has_dm = bool(await cursor.fetchone())
        cursor = await db.execute(
            "SELECT 1 FROM profile_purchases WHERE buyer_id = ? AND author_id = ? LIMIT 1",
            (buyer_id, author_id))
        ever_profile = bool(await cursor.fetchone())
        cursor = await db.execute(
            "SELECT 1 FROM dm_purchases WHERE buyer_id = ? AND author_id = ? LIMIT 1",
            (buyer_id, author_id))
        ever_dm = bool(await cursor.fetchone())
    return has_profile, has_dm, ever_profile, ever_dm


def discounted_price(base: int, ever_bought: bool) -> int:
    """90% discount on every purchase after the first from the same author"""
    return base // 10 if ever_bought else base


async def track_profile_view(author_id: int, viewer_id: int):
    """Log author profile card view; increments author's profile_views once per (author, viewer) pair. Self-views ignored."""
    if author_id == viewer_id:
        return
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute(
            "INSERT OR IGNORE INTO profile_views (author_id, viewer_id) VALUES (?, ?)",
            (author_id, viewer_id))
        if cur.rowcount:
            await db.execute("UPDATE users SET profile_views = profile_views + 1 WHERE user_id = ?", (author_id,))
            await db.commit()


async def track_author_purchase(author_id: int, buyer_id: int):
    """Count unique purchased author once per buyer (profile or DM purchase). Self ignored."""
    if author_id == buyer_id:
        return
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute(
            "INSERT OR IGNORE INTO profile_views (author_id, viewer_id, is_purchase) VALUES (?, ?, 1)",
            (author_id, buyer_id))
        if cur.rowcount:
            await db.execute("UPDATE users SET viewed_authors = viewed_authors + 1 WHERE user_id = ?", (buyer_id,))
            await db.execute("UPDATE users SET profile_views = profile_views + 1 WHERE user_id = ?", (author_id,))
            await db.commit()
            return
        cur = await db.execute(
            "UPDATE profile_views SET is_purchase = 1 WHERE author_id = ? AND viewer_id = ? AND is_purchase = 0",
            (author_id, buyer_id))
        if cur.rowcount:
            await db.execute("UPDATE users SET viewed_authors = viewed_authors + 1 WHERE user_id = ?", (buyer_id,))
            await db.commit()


DESC_I18N_WORD_LIMIT = 1000


def _desc_translate_pair(text: str, lang: str):
    """Return 'ru|en' MyMemory langpair if desc needs translation for viewer lang, else None"""
    has_cyr = bool(re.search(r'[А-Яа-яЁё]', text))
    if lang == 'en' and has_cyr:
        return 'ru|EN'
    if lang == 'ru' and text.strip() and not has_cyr:
        return 'EN|ru'
    return None


async def _mymemory_translate(text: str, langpair: str):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.get("https://api.mymemory.translated.net/get",
                                   params={"q": text, "langpair": langpair}) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
        translated = data.get('responseData', {}).get('translatedText', '')
        if not translated or translated.upper().startswith('MYMEMORY WARNING'):
            return None
        return translated
    except Exception:
        return None


async def get_translated_desc(author_id: int, src_text: str, lang: str) -> str:
    """Translate author profile description to viewer lang via MyMemory, cached in DB. Daily word limit applies."""
    if not src_text:
        return src_text
    langpair = _desc_translate_pair(src_text, lang)
    if not langpair:
        return src_text
    async with aiosqlite.connect(get_db_path()) as db:
        row = await (await db.execute(
            "SELECT src_text, text FROM profile_desc_tr WHERE author_id = ? AND lang = ?",
            (author_id, lang))).fetchone()
        if row and row[0] == src_text:
            return row[1]
        day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        used_row = await (await db.execute(
            "SELECT words FROM i18n_daily WHERE day = ?", (day,))).fetchone()
        words = len(src_text.split())
        used = used_row[0] if used_row else 0
        if used + words > DESC_I18N_WORD_LIMIT:
            return src_text
        await db.execute(
            "INSERT INTO i18n_daily (day, words) VALUES (?, ?) ON CONFLICT(day) DO UPDATE SET words = words + ?",
            (day, words, words))
        await db.commit()
    translated = await _mymemory_translate(src_text, langpair)
    if not translated:
        return src_text
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR REPLACE INTO profile_desc_tr (author_id, lang, src_text, text) VALUES (?, ?, ?, ?)",
            (author_id, lang, src_text, translated))
        await db.commit()
    return translated


async def add_premium_days(user_id: int, days: int):
    """Add premium days to user"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    profile = await get_user_profile(user_id)
    current_until = profile.get('premium_until')
    
    if current_until:
        try:
            current_dt = datetime.fromisoformat(str(current_until))
            if current_dt > datetime.now(timezone.utc).replace(tzinfo=None):
                base = current_dt
            else:
                base = datetime.now(timezone.utc).replace(tzinfo=None)
        except Exception:
            base = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        base = datetime.now(timezone.utc).replace(tzinfo=None)
    
    new_until = base + timedelta(days=days)
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET premium_until = ?, premium_tier = ? WHERE user_id = ?",
            (new_until.isoformat(), 'lite', user_id)
        )
        await db.commit()
    
    return new_until


async def set_premium_tier(user_id: int, tier: str):
    """Set premium tier for user"""
    tier = tier.lower()
    if tier not in PREMIUM_TIERS:
        return False
    
    tier_config = PREMIUM_TIERS[tier]
    days = 30  # Default 30 days for tier promo
    
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    profile = await get_user_profile(user_id)
    current_until = profile.get('premium_until')
    
    if current_until:
        try:
            current_dt = datetime.fromisoformat(str(current_until))
            if current_dt > datetime.now(timezone.utc).replace(tzinfo=None):
                base = current_dt
            else:
                base = datetime.now(timezone.utc).replace(tzinfo=None)
        except Exception:
            base = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        base = datetime.now(timezone.utc).replace(tzinfo=None)
    
    new_until = base + timedelta(days=days)
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET premium_until = ?, premium_tier = ? WHERE user_id = ?",
            (new_until.isoformat(), tier, user_id)
        )
        await db.commit()
    
    return True


async def notify_author_purchase(author_id: int, price: int, what: str):
    """Notify author about a purchase with a dismiss button"""
    lang = (await get_user_prefs(author_id))['language']
    kb_a = InlineKeyboardBuilder()
    kb_a.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt_2"], callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))
    try:
        await bot.send_message(
            author_id,
            TEXTS[lang]["k_b_kto_to"].format(
                p0=what, p1=price, p2=EMOJI['coin'],
                p3=price // 2, p4=EMOJI['coin'], p5=format_rub(price // 2),
                p6=EMOJI['coin_rub']),
            reply_markup=kb_a.as_markup(), parse_mode='HTML')
    except Exception:
        pass


async def perform_profile_purchase(buyer_id: int, author_id: int, callback_query: CallbackQuery = None) -> str:
    """Full profile purchase flow. Returns '' on success or alert text on failure"""
    profile = await get_user_profile(author_id)
    lang = (await get_user_prefs(buyer_id))['language']
    if not profile or profile.get('is_author_approved') != 1:
        return TEXTS[lang]["k_anketa_ne_naydena"]
    has_profile, _, ever_profile, _ = await get_author_access(buyer_id, author_id)
    if has_profile:
        return TEXTS[lang]["k_dostup_uzhe_aktiven"]
    price = discounted_price(profile.get('circle_price', 0), ever_profile)
    buyer_profile = await get_user_profile(buyer_id)
    if buyer_profile['coins_balance'] < price:
        return TEXTS[lang]["k_nedostatochno_sredstv_popolnite"]

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT MAX(expires_at) FROM (
                   SELECT expires_at FROM profile_purchases WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now')
                   UNION ALL
                   SELECT expires_at FROM dm_purchases WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now'))""",
            (buyer_id, author_id, buyer_id, author_id))
        row = await cursor.fetchone()
        base = datetime.fromisoformat(row[0]) if row and row[0] else now
        expires = base + timedelta(hours=24)

        await db.execute("UPDATE users SET coins_balance = coins_balance - ? WHERE user_id = ?", (price, buyer_id))
        await db.execute("UPDATE users SET coins_balance = coins_balance + ?, profile_purchases = profile_purchases + 1, total_earned = total_earned + ?, author_balance = author_balance + ? WHERE user_id = ?",
                        (price // 2, price // 2, price // 2, author_id))
        await db.execute(
            """INSERT INTO profile_purchases (author_id, buyer_id, price, author_earned, expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (author_id, buyer_id, price, price // 2, expires.isoformat()))
        await db.execute(
            "UPDATE profile_purchases SET expires_at = ? WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now')",
            (expires.isoformat(), buyer_id, author_id))
        await db.execute(
            "UPDATE dm_purchases SET expires_at = ? WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now')",
            (expires.isoformat(), buyer_id, author_id))
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
               VALUES (?, 'circle_purchase', ?, ?, ?, ?, ?)""",
            (buyer_id, price, price // 2, f"Покупка профиля автора {author_id}", author_id, now.isoformat()))
        await db.commit()

    await notify_author_purchase(author_id, price, TEXTS[lang]["k_kruzhkam"])
    await track_author_purchase(author_id, buyer_id)
    # Check daily task progress for profile purchase
    await check_task_progress(buyer_id, "buy_profile", callback_query=callback_query)
    return ""


async def perform_dm_purchase(buyer_id: int, author_id: int, callback_query: CallbackQuery = None) -> str:
    """Full DM purchase flow. Returns '' on success or alert text on failure"""
    profile = await get_user_profile(author_id)
    lang = (await get_user_prefs(buyer_id))['language']
    if not profile or profile.get('is_author_approved') != 1:
        return TEXTS[lang]["k_anketa_ne_naydena"]
    _, has_dm, _, ever_dm = await get_author_access(buyer_id, author_id)
    if has_dm:
        return TEXTS[lang]["k_dostup_uzhe_aktiven"]
    price = discounted_price(profile.get('dm_price', 0), ever_dm)
    buyer_profile = await get_user_profile(buyer_id)
    if buyer_profile['coins_balance'] < price:
        return TEXTS[lang]["k_nedostatochno_sredstv_popolnite"]

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT MAX(expires_at) FROM (
                   SELECT expires_at FROM profile_purchases WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now')
                   UNION ALL
                   SELECT expires_at FROM dm_purchases WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now'))""",
            (buyer_id, author_id, buyer_id, author_id))
        row = await cursor.fetchone()
        base = datetime.fromisoformat(row[0]) if row and row[0] else now
        expires = base + timedelta(hours=24)

        await db.execute("UPDATE users SET coins_balance = coins_balance - ? WHERE user_id = ?", (price, buyer_id))
        await db.execute("UPDATE users SET coins_balance = coins_balance + ?, dm_purchases = dm_purchases + 1, total_earned = total_earned + ?, author_balance = author_balance + ? WHERE user_id = ?",
                        (price // 2, price // 2, price // 2, author_id))
        await db.execute(
            """INSERT INTO dm_purchases (author_id, buyer_id, price, author_earned, expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (author_id, buyer_id, price, price // 2, expires.isoformat()))
        await db.execute(
            "UPDATE profile_purchases SET expires_at = ? WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now')",
            (expires.isoformat(), buyer_id, author_id))
        await db.execute(
            "UPDATE dm_purchases SET expires_at = ? WHERE buyer_id = ? AND author_id = ? AND julianday(expires_at) > julianday('now')",
            (expires.isoformat(), buyer_id, author_id))
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
               VALUES (?, 'dm_purchase', ?, ?, ?, ?, ?)""",
            (buyer_id, price, price // 2, f"Покупка лички автора {author_id}", author_id, now.isoformat()))
        await db.commit()

    await notify_author_purchase(author_id, price, TEXTS[lang]["k_lichke"])
    await track_author_purchase(author_id, buyer_id)
    # Check daily task progress for DM purchase
    await check_task_progress(buyer_id, "buy_dm", callback_query=callback_query)
    return ""


async def get_author_link(author_id: int) -> str:
    """Clickable author link: text = first name, href = username or tg://user?id fallback"""
    profile = await get_user_profile(author_id)
    first_name = profile.get('first_name', '') or f"ID {author_id}"
    username = profile.get('username', '')
    if username:
        return f"<a href='https://t.me/{username}'>{first_name}</a>"
    return f"<a href='tg://user?id={author_id}'>{first_name}</a>"


async def my_purchases_index(user_id: int, author_id: int) -> int:
    """Index of author's page in user's My Purchases list"""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT author_id FROM (
                   SELECT author_id, created_at FROM profile_purchases WHERE buyer_id = ?
                   UNION ALL
                   SELECT author_id, created_at FROM dm_purchases WHERE buyer_id = ?
               ) GROUP BY author_id ORDER BY MAX(created_at) DESC""",
            (user_id, user_id))
        authors = await cursor.fetchall()
    for i, row in enumerate(authors):
        if row[0] == author_id:
            return i
    return 0


async def send_or_edit_result(callback_query: CallbackQuery, user_id: int, text: str, kb=None):
    """Circles (video notes) can't be edited — delete and send a new message instead"""
    markup = kb.as_markup() if kb else None
    msg = callback_query.message
    if msg and msg.video_note:
        try:
            await msg.delete()
        except:
            pass
        await bot.send_message(user_id, text, reply_markup=markup, parse_mode='HTML', disable_web_page_preview=True)
        return
    try:
        await msg.edit_text(text, reply_markup=markup, parse_mode='HTML', disable_web_page_preview=True)
    except Exception:
        try:
            await msg.delete()
        except:
            pass
        try:
            await bot.send_message(user_id, text, reply_markup=markup, parse_mode='HTML', disable_web_page_preview=True)
        except:
            pass


@dp.callback_query(F.data == "profile")
async def profile_callback(callback_query: CallbackQuery):
    user = callback_query.from_user
    prefs = await get_user_prefs(user.id)
    lang = prefs['language']
    profile = await get_user_profile(user.id)

    clickable_name = get_clickable_name(user.id, user.first_name, user.username)
    premium_emoji, premium_text = format_premium(profile["premium_until"], lang, profile.get("premium_tier", ""))

    text = (
        TEXTS[lang]["k_tg_emoji_emoji"].format(p0=clickable_name, p1=profile['coins_balance'], p2=EMOJI['coin'], p3=profile['views_balance'], p4=EMOJI['circle'], p5=premium_emoji, p6=TEXTS[lang]['premium'], p7=premium_text, p8=EMOJI['circle'], p9=TEXTS[lang]['viewed_circles'], p10=profile['viewed_circles'], p11=EMOJI['author'], p12=TEXTS[lang]['viewed_authors'], p13=profile['viewed_authors'], p14=TEXTS[lang]['earn_text'].format(emoji_earn_promo=EMOJI['earn_promo'], emoji_earn_arrow=EMOJI['earn_arrow']))
    )

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_add_balance"], callback_data="add_balance", icon_custom_emoji_id="5199552030615558774", style='success'))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_invite"], callback_data="invite_friend", icon_custom_emoji_id="6033108709213736873", style='primary'))
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_my_circles"], callback_data="my_circles", icon_custom_emoji_id="6030506650522096180"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_my_purchases"], callback_data="my_purchases", icon_custom_emoji_id="5805550320985578625")
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_author_profile"], callback_data="author_profile", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))

    await send_or_edit_result(callback_query, user.id, text, kb)
    await callback_query.answer()

async def _main_menu_content(user_id: int, lang: str):
    prefs = await get_user_prefs(user_id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", icon_custom_emoji_id=emoji_id('tab_tasks'))
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = (TEXTS[lang]["k_b_p0_b"].format(p0=TEXTS[lang]['main_title'].format(emoji_circles_18=EMOJI['circles_18']), p1=await get_coins_balance(user_id), p2=EMOJI['coin'], p3=await get_views_balance(user_id), p4=EMOJI['circle'], p5=TEXTS[lang]['feed_label'], p6=feed_emoji, p7=feed_label))
    return text, keyboard


@dp.callback_query(F.data == "back_to_main")
async def back_to_main_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    text, keyboard = await _main_menu_content(callback_query.from_user.id, lang)
    await edit_active_message(callback_query.message, text, keyboard, parse_mode='HTML')


@dp.callback_query(F.data == "ad_back")
async def ad_back_callback(callback_query: CallbackQuery):
    """Back from ad message - send main menu as NEW message, ad stays in chat.
    Reset ad_last_views so ad shows again on next attempt if not subscribed."""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    # Reset ad_last_views so ad shows again if user didn't subscribe
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET ad_last_views = -1 WHERE user_id = ?", (user_id,))
        await db.commit()
    text, keyboard = await _main_menu_content(user_id, lang)
    await send_active_message(user_id, text, keyboard, parse_mode='HTML')
    await callback_query.answer()

@dp.callback_query(F.data.in_(["shop", "add_balance"]))
async def shop_callback(callback_query: CallbackQuery):
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    coins_balance = await get_coins_balance(user_id)
    views_balance = await get_views_balance(user_id)
    from_add_balance = callback_query.data == "add_balance"
    await show_shop_menu(callback_query, coins_balance, views_balance, tab="balance", lang=lang, from_add_balance=from_add_balance)

@dp.callback_query(F.data.in_(["shop_balance", "shop_premium"]))
async def shop_tab_callback(callback_query: CallbackQuery):
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    coins_balance = await get_coins_balance(user_id)
    views_balance = await get_views_balance(user_id)
    tab = "balance" if callback_query.data == "shop_balance" else "premium"
    await show_shop_menu(callback_query, coins_balance, views_balance, tab, lang)

@dp.callback_query(F.data.regexp(r"^buy_\d+$"))
async def buy_amount_callback(callback_query: CallbackQuery):
    """Coins pack selected — choose payment provider (like premium purchase)"""
    amount = int(callback_query.data.split("_")[1])
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sbp"], callback_data=f"pay_sbp_{amount}", icon_custom_emoji_id="5363972466857252756", style="primary"))
    if CRYPTOBOT_TOKEN and XROCKET_TOKEN:
        kb.row(
            InlineKeyboardButton(text="CryptoBot", callback_data=f"pay_cryptobot_{amount}", icon_custom_emoji_id="5406612507034948020", style="success"),
            InlineKeyboardButton(text="xRocket", callback_data=f"pay_xrocket_{amount}", icon_custom_emoji_id="5415897719522744378", style="success"),
        )
    elif CRYPTOBOT_TOKEN:
        kb.row(InlineKeyboardButton(text="CryptoBot", callback_data=f"pay_cryptobot_{amount}", icon_custom_emoji_id="5406612507034948020", style="success"))
    elif XROCKET_TOKEN:
        kb.row(InlineKeyboardButton(text="xRocket", callback_data=f"pay_xrocket_{amount}", icon_custom_emoji_id="5415897719522744378", style="success"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_pryamoy_perevod_po"], callback_data=f"pay_direct_{amount}", icon_custom_emoji_id="5312014881677934423", style="success"))
    kb.row(InlineKeyboardButton(text="Stars", callback_data=f"pay_stars_{amount}", icon_custom_emoji_id="5433623560654441414", style="primary"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="shop", icon_custom_emoji_id="5258236805890710909"))

    text = TEXTS[lang]["k_popolnenie_balansa_na"].format(p0=amount) + "\n\n" + TEXTS[lang]['choose_payment_method']
    try:
        await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    except:
        pass
    await callback_query.answer()


async def credit_coins(user_id: int, amount: int, provider: str):
    """Credit purchased coins + transaction record with bonus for large amounts"""
    lang = (await get_user_prefs(user_id))['language']
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    
    # Calculate bonus: +20% for amounts >= 1000 coins (2000₽), +20% for >= 2000 coins (4000₽)
    bonus = 0
    if amount >= 2000:
        bonus = int(amount * 0.2)
    elif amount >= 1000:
        bonus = int(amount * 0.2)
    
    total_amount = amount + bonus
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET coins_balance = coins_balance + ? WHERE user_id = ?", (total_amount, user_id))
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, bonus_amount, description, related_id, created_at)
               VALUES (?, 'balance_topup', ?, ?, ?, ?, 0, ?)""",
            (user_id, total_amount, amount * 2, bonus, f"Пополнение баланса ({provider})", now.isoformat()))
        await db.commit()
    
    # Check daily task progress for topup
    await check_task_progress(user_id, "topup")
    
    if bonus > 0:
        try:
            prefs = await get_user_prefs(user_id)
            lang = prefs['language']
            await bot.send_message(user_id, 
                TEXTS[lang]['topup_bonus'].format(
                    emoji_check=EMOJI['check'],
                    emoji_coin=EMOJI['coin'],
                    amount=amount,
                    amount_rub=amount // 2,
                    bonus=bonus,
                    total=amount + bonus
                ),
                parse_mode='HTML')
        except:
            pass


def _pay_edit_markup(pay_url: str, provider: str = None, lang: str = "ru"):
    """Оплатить url button + back to shop, applied to the provider picker message"""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_oplatit"], url=pay_url, style="success", icon_custom_emoji_id="5890925363067886150"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="shop", icon_custom_emoji_id="5258236805890710909"))
    return kb.as_markup()


async def show_amount_selection(callback_query: CallbackQuery, provider: str, label: str, icon_id: str):
    """Show amount selection for a payment provider"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="10 ✦", callback_data=f"pay_{provider}_10"),
        InlineKeyboardButton(text="50 ✦", callback_data=f"pay_{provider}_50"),
        InlineKeyboardButton(text="100 ✦", callback_data=f"pay_{provider}_100"),
    )
    kb.row(
        InlineKeyboardButton(text="250 ✦", callback_data=f"pay_{provider}_250"),
        InlineKeyboardButton(text="500 ✦", callback_data=f"pay_{provider}_500"),
        InlineKeyboardButton(text="1000 ✦", callback_data=f"pay_{provider}_1000"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_pryamoy_perevod_po"], callback_data="pay_direct", icon_custom_emoji_id="5312014881677934423", style="success"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="shop", icon_custom_emoji_id="5258236805890710909"))
    await callback_query.message.edit_text(
        TEXTS[lang]['select_amount'].format(label=label),
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.callback_query(F.data == "pay_direct")
async def pay_direct_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["temporarily_unavailable"], show_alert=True)


@dp.callback_query(F.data == "pay_sbp")
async def pay_sbp_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["sbp_unavailable"], show_alert=True)


@dp.callback_query(F.data.startswith("pay_sbp_"))
async def pay_sbp_amount_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["sbp_unavailable"], show_alert=True)


@dp.callback_query(F.data == "pay_cryptobot")
async def pay_cryptobot_select_callback(callback_query: CallbackQuery):
    await show_amount_selection(callback_query, "cryptobot", "CryptoBot", "5406612507034948020")


@dp.callback_query(F.data == "pay_xrocket")
async def pay_xrocket_select_callback(callback_query: CallbackQuery):
    await show_amount_selection(callback_query, "xrocket", "xRocket", "5415897719522744378")


@dp.callback_query(F.data == "pay_stars")
async def pay_stars_select_callback(callback_query: CallbackQuery):
    await show_amount_selection(callback_query, "stars", "Stars", "5409294383398818032")


@dp.callback_query(F.data == "pay_direct")
async def pay_direct_select_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["temporarily_unavailable"], show_alert=True)


@dp.callback_query(F.data.startswith("pay_direct_"))
async def pay_direct_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["temporarily_unavailable"], show_alert=True)


@dp.callback_query(F.data.startswith("sponsor_click_"))
async def sponsor_click_callback(callback_query: CallbackQuery):
    """Handle sponsor click callback - URL opens in browser"""
    await callback_query.answer()


@dp.callback_query(F.data.startswith("pay_stars_"))
async def pay_stars_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    amount = int(callback_query.data.split("_")[2])
    stars_price = max(1, int(amount * 2))
    try:
        # Разовый инвойс-линк (не подписка) — можно повесить на url-кнопку
        link = await bot.create_invoice_link(
            title=TEXTS[lang]["k_p0_monet"].format(p0=amount),
            description=TEXTS[lang]["k_popolnenie_balansa_na"].format(p0=amount),
            payload=f"coins:{amount}",
            currency="XTR",
            prices=[LabeledPrice(label=TEXTS[lang]["k_p0_monet"].format(p0=amount), amount=stars_price)],
        )
    except Exception as e:
        print(f"Stars invoice link error: {e}")
        prefs = await get_user_prefs(callback_query.from_user.id)
        lang = prefs['language']
        await callback_query.answer(TEXTS[lang]["payment_failed"], show_alert=True)
        return

    try:
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                """INSERT INTO pending_payments (user_id, kind, payload, provider, provider_ref, status, created_ts, pay_chat_id, pay_message_id)
                   VALUES (?, 'coins', ?, 'stars', '', 'pending', ?, ?, ?)""",
                (callback_query.from_user.id, str(amount), time.time(),
                 callback_query.message.chat.id, callback_query.message.message_id))
            await db.commit()
    except Exception:
        pass

    text = (
        TEXTS[lang]["k_b_p0_popolnenie"].format(p0=EMOJI['balance'], p1=amount, p2=EMOJI['coin'], p3=EMOJI['timer_info'])
    )
    try:
        await callback_query.message.edit_text(text, reply_markup=_pay_edit_markup(link, "stars", lang=lang), parse_mode='HTML')
    except:
        pass
    await callback_query.answer()


@dp.pre_checkout_query()
async def pre_checkout_handler(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def successful_payment_handler(message: Message):
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    sp = message.successful_payment
    payload = sp.invoice_payload or ""

    async def _find_pending(pp_payload: str, kind: str):
        async with aiosqlite.connect(get_db_path()) as db:
            return await (await db.execute(
                """SELECT id, pay_chat_id, pay_message_id, status FROM pending_payments
                   WHERE user_id = ? AND provider = 'stars' AND kind = ? AND payload = ?
                   ORDER BY id DESC LIMIT 1""",
                (user_id, kind, pp_payload))).fetchone()

    async def _mark_paid(row_id: int):
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE pending_payments SET status = 'paid', provider_ref = ?, amount_fiat = ? WHERE id = ?",
                (sp.telegram_payment_charge_id, float(sp.total_amount), row_id))
            await db.commit()

    async def _reply_or_edit(text: str):
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))
        markup = kb.as_markup()
        row = await _find_pending(_reply_or_edit.pp_payload, _reply_or_edit.kind)
        if row and row[1] and row[2]:
            try:
                await bot.edit_message_text(chat_id=row[1], message_id=row[2], text=text,
                                            reply_markup=markup, parse_mode='HTML')
                return
            except Exception:
                pass
        await message.answer(text, reply_markup=markup, parse_mode='HTML')

    if payload.startswith("coins:"):
        try:
            amount = int(payload.split(":")[1])
        except Exception:
            await message.answer(TEXTS[lang]["payment_unknown"], parse_mode='HTML')
            return

        # Дубль successful_payment (повторная оплата той же ссылки) — не зачисляем дважды
        dup = await _find_pending(str(amount), "coins")
        if dup and dup[3] == 'paid':
            await message.answer(TEXTS[lang]['balance_topped_up'].format(emoji_balance=EMOJI['balance'], amount=amount, emoji_coin=EMOJI['coin']), parse_mode='HTML')
            return

        await credit_coins(user_id, amount, "stars")
        row = dup
        if row:
            await _mark_paid(row[0])
        else:
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute(
                    """INSERT INTO pending_payments (user_id, kind, payload, provider, provider_ref, amount_fiat, status)
                       VALUES (?, 'coins', ?, 'stars', ?, ?, 'paid')""",
                    (user_id, str(amount), sp.telegram_payment_charge_id, float(sp.total_amount)))
                await db.commit()

        _reply_or_edit.pp_payload = str(amount)
        _reply_or_edit.kind = "coins"
        await _reply_or_edit(
            TEXTS[lang]['balance_topped_up'].format(emoji_balance=EMOJI['balance'], amount=amount, emoji_coin=EMOJI['coin']) +
            TEXTS[lang]['thanks_for_support'].format(emoji_premium_active=EMOJI['premium_active']))
        return

    if payload.startswith("premium_"):
        parts = payload.split("_")
        if len(parts) != 3:
            await message.answer(TEXTS[lang]["payment_unknown"], parse_mode='HTML')
            return
        _, tier, days_s = parts
        try:
            days = int(days_s)
        except ValueError:
            await message.answer(TEXTS[lang]["payment_unknown"], parse_mode='HTML')
            return
        tier_config = PREMIUM_TIERS.get(tier)
        if not tier_config:
            await message.answer(TEXTS[lang]["payment_unknown"], parse_mode='HTML')
            return

        price = premium_period_price(tier_config["daily"], days)

        # Дубль successful_payment — премиум уже выдан, не продлеваем дважды
        dup = await _find_pending(payload, "premium")
        if dup and dup[3] == 'paid':
            await message.answer(TEXTS[lang]["k_premium_ok"].format(
                p0=EMOJI['premium_active'], p1=tier_config["name"], p2="—"), parse_mode='HTML')
            return

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        profile = await get_user_profile(user_id)
        base = now
        current_until = profile.get('premium_until')
        if current_until:
            try:
                cu = datetime.fromisoformat(str(current_until))
                if cu > now:
                    base = cu
            except Exception:
                pass
        new_until = base + timedelta(days=days)

        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET premium_until = ?, premium_tier = ? WHERE user_id = ?",
                             (new_until.isoformat(), tier, user_id))
            await db.execute(
                """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
                   VALUES (?, 'premium_purchase', ?, ?, ?, 0, ?)""",
                (user_id, price, price // 2, f"Premium {tier} for {days} days (Stars)", now.isoformat()))
            await db.commit()

        row = dup
        if row:
            await _mark_paid(row[0])
        else:
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute(
                    """INSERT INTO pending_payments (user_id, kind, payload, provider, provider_ref, amount_fiat, status)
                       VALUES (?, 'premium', ?, 'stars', ?, ?, 'paid')""",
                    (user_id, payload, sp.telegram_payment_charge_id, float(sp.total_amount)))
                await db.commit()

        _reply_or_edit.pp_payload = payload
        _reply_or_edit.kind = "premium"
        await _reply_or_edit(
            TEXTS[lang]["k_premium_ok"].format(
                p0=EMOJI['premium_active'], p1=tier_config["name"],
                p2=new_until.strftime('%d.%m.%Y %H:%M')))
        return

    await message.answer(TEXTS[lang]["payment_unknown"], parse_mode='HTML')


@dp.callback_query(F.data.startswith("pay_cryptobot_"))
async def pay_cryptobot_callback(callback_query: CallbackQuery):
    """CryptoBot (CryptoPay) invoice — RUB fiat"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    if not CRYPTOBOT_TOKEN:
        await callback_query.answer(TEXTS[lang]["payment_external_wip"], show_alert=True)
        return
    user_id = callback_query.from_user.id
    amount = int(callback_query.data.split("_")[2])
    rub_amount = amount * 2
    import aiohttp
    
    # Check for existing pending invoice for THIS AMOUNT
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT provider_ref, pay_chat_id, pay_message_id, created_ts
               FROM pending_payments 
               WHERE user_id = ? AND provider = 'cryptobot' AND status = 'pending' AND payload = ?""",
            (user_id, str(amount)))
        existing = await cursor.fetchone()
    
    if existing:
        provider_ref, chat_id, msg_id, created_ts = existing
        # Check if still valid (15 min TTL)
        if time.time() - created_ts < INVOICE_TTL:
            # Get fresh pay_url from provider
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.get(
                        "https://pay.crypt.bot/api/getInvoices",
                        params={"invoice_ids": provider_ref},
                        headers={"Crypto-Pay-API-Token": CRYPTOBOT_TOKEN},
                    ) as resp:
                        data = await resp.json()
                if data.get("ok"):
                    items = (data.get("result", {}) or {}).get("items", [])
                    if items and items[0].get("status") == "active":
                        r = items[0]
                        pay_url = r.get("mini_app_invoice_url") or r.get("miniAppInvoiceUrl") or r.get("bot_invoice_url") or r.get("botInvoiceUrl") or r.get("pay_url") or r.get("payUrl")
                        if pay_url:
                            display_amount = f"{amount} {EMOJI['coin']}"
                            text = (
                                TEXTS[lang]["k_b_p0_id"].format(p0=EMOJI['pay_id'], p1=provider_ref, p2=EMOJI['balance'], p3=display_amount, p4=EMOJI['timer_info'])
                            )
                            try:
                                await callback_query.message.edit_text(text, reply_markup=_pay_edit_markup(pay_url, "cryptobot", lang=lang), parse_mode='HTML')
                            except:
                                pass
                            await callback_query.answer()
                            return
            except Exception:
                pass  # Fall through to create new invoice
        else:
            # Expired - mark as expired and continue to create new
            async with aiosqlite.connect(get_db_path()) as db:
                row = await db.execute(
                    "SELECT id FROM pending_payments WHERE user_id = ? AND provider = 'cryptobot' AND status = 'pending' AND payload = ?",
                    (user_id, str(amount))
                )
                row = await row.fetchone()
                if row:
                    await _mark_payment(row[0], "expired")
    
    # Create new invoice in USD (converted from RUB via live USDT/RUB rate)
    rub_amount = amount * 2
    # Get live USDT/RUB rate from CryptoBot (USDT ≈ USD)
    rate = await get_usdt_rub_rate()
    usd_amount = round(rub_amount / rate, 2)
    
    import aiohttp
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                "https://pay.crypt.bot/api/createInvoice",
                headers={"Crypto-Pay-API-Token": CRYPTOBOT_TOKEN},
                json={
                    "currency_type": "fiat",
                    "fiat": "USD",
                    "amount": f"{usd_amount:.2f}",
                    "description": TEXTS[lang]["k_p0_monet"].format(p0=amount),
                    "payload": f"coins:{amount}:user:{callback_query.from_user.id}",
                    "expires_in": 900,
                },
            ) as resp:
                data = await resp.json()
        if not data.get("ok"):
            raise RuntimeError(data.get("error", {}).get("name", "unknown"))
        r = data["result"]
        pay_url = r.get("mini_app_invoice_url") or r.get("miniAppInvoiceUrl") or r.get("bot_invoice_url") or r.get("botInvoiceUrl") or r.get("pay_url") or r.get("payUrl")
        invoice_id = str(r["invoice_id"])
    except Exception as e:
        print(f"CryptoBot invoice error: {e}")
        prefs = await get_user_prefs(callback_query.from_user.id)
        lang = prefs['language']
        await callback_query.answer(TEXTS[lang]["payment_failed"], show_alert=True)
        return

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO pending_payments (user_id, kind, payload, provider, provider_ref, status, created_ts, pay_chat_id, pay_message_id)
               VALUES (?, 'coins', ?, 'cryptobot', ?, 'pending', ?, ?, ?)""",
            (callback_query.from_user.id, str(amount), invoice_id, time.time(),
             callback_query.message.chat.id, callback_query.message.message_id))
        await db.commit()

    display_amount = f"{amount} {EMOJI['coin']}"
    
    text = (
        TEXTS[lang]["k_b_p0_id"].format(p0=EMOJI['pay_id'], p1=invoice_id, p2=EMOJI['balance'], p3=display_amount, p4=EMOJI['timer_info'])
    )
    try:
        await callback_query.message.edit_text(text, reply_markup=_pay_edit_markup(pay_url, "cryptobot", lang=lang), parse_mode='HTML')
    except:
        pass
    await callback_query.answer()


async def get_usdt_rub_rate():
    """Get live USDT-RUB rate from CryptoBot API, cached for 5 minutes"""
    global USDT_RUB_RATE_CACHE
    now = time.time()
    if USDT_RUB_RATE_CACHE["rate"] and now - USDT_RUB_RATE_CACHE["ts"] < 300:
        return USDT_RUB_RATE_CACHE["rate"]
    
    async with aiohttp.ClientSession() as s:
        async with s.get(
            "https://pay.crypt.bot/api/getExchangeRates",
            headers={"Crypto-Pay-API-Token": CRYPTOBOT_TOKEN},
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


@dp.callback_query(F.data.startswith("pay_xrocket_"))
async def pay_xrocket_callback(callback_query: CallbackQuery):
    """xRocket Pay invoice (New Pay API) — POST /api/v1/invoices, Bearer token.
    xRocket only supports crypto assets, so we use USDT with live rate from CryptoBot."""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    user_id = callback_query.from_user.id
    amount = int(callback_query.data.split("_")[2])
    rub_amount = amount * 2
    import aiohttp
    
    # Check for existing pending invoice for THIS AMOUNT
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT provider_ref, pay_chat_id, pay_message_id, created_ts
               FROM pending_payments 
               WHERE user_id = ? AND provider = 'xrocket' AND status = 'pending' AND payload = ?""",
            (user_id, str(amount)))
        existing = await cursor.fetchone()
    
    if existing:
        provider_ref, chat_id, msg_id, created_ts = existing
        # Check if still valid (15 min TTL)
        if time.time() - created_ts < INVOICE_TTL:
            # Get fresh pay_url from provider
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.get(
                        f"{XROCKET_API_URL}/api/v1/invoice",
                        params={"invoiceId": provider_ref},
                        headers={"Authorization": f"Bearer {XROCKET_TOKEN}"},
                    ) as resp:
                        data = await resp.json()
                if resp.status == 200:
                    status = str(data.get("status", "")).lower()
                    if status == "active":
                        links = data.get("links") or {}
                        pay_url = links.get("telegramBotLink") or links.get("webAppLink") or links.get("hostedLink")
                        if pay_url:
                            display_amount = f"{amount} {EMOJI['coin']}"
                            text = (
                                TEXTS[lang]["k_b_p0_id"].format(p0=EMOJI['pay_id'], p1=provider_ref, p2=EMOJI['balance'], p3=display_amount, p4=EMOJI['timer_info'])
                            )
                            try:
                                await callback_query.message.edit_text(text, reply_markup=_pay_edit_markup(pay_url, "xrocket", lang=lang), parse_mode='HTML')
                            except:
                                pass
                            await callback_query.answer()
                            return
            except Exception:
                pass  # Fall through to create new invoice
        else:
            # Expired - mark as expired and continue to create new
            async with aiosqlite.connect(get_db_path()) as db:
                pid_row = await db.execute(
                    "SELECT id FROM pending_payments WHERE user_id = ? AND provider = 'xrocket' AND status = 'pending' AND payload = ?",
                    (user_id, str(amount))
                )
                pid = (await pid_row.fetchone())
                if pid:
                    await _mark_payment(pid[0], "expired")
    
    # 1 монета = 2 RUB, конвертируем в USD через живой курс USDT/RUB
    rub_amount = amount * 2
    rate = await get_usdt_rub_rate()
    usdt_amount = round(rub_amount / rate, 2)  # USDT ≈ USD 1:1
    
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                f"{XROCKET_API_URL}/api/v1/invoices",
                headers={"Authorization": f"Bearer {XROCKET_TOKEN}", "Content-Type": "application/json"},
                json={
                    "priceAmount": f"{usdt_amount:.2f}",
                    "priceCurrency": "USDT",
                    "description": TEXTS[lang]["k_p0_monet"].format(p0=amount),
                    "payload": f"coins:{amount}:user:{callback_query.from_user.id}",
                    "expiresIn": 900000,
                },
            ) as resp:
                data = await resp.json()
        print(f"XRocket create invoice response: {data}")
        if resp.status != 201:
            error_msg = data.get("message", str(data))
            raise RuntimeError(f"API error ({resp.status}): {error_msg}")
        
        # New Pay API: pay link is in links.telegramBotLink
        links = data.get("links") or {}
        pay_url = links.get("telegramBotLink") or links.get("webAppLink") or links.get("hostedLink")
        invoice_id = str(data.get("id", ""))
        
        if not pay_url:
            print(f"XRocket: no pay link in response: {data}")
            raise RuntimeError(f"no pay_url in response: {data}")
    except Exception as e:
        print(f"XRocket invoice error: {e}")
        await callback_query.answer(TEXTS[lang]["payment_failed"], show_alert=True)
        return

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """INSERT OR IGNORE INTO pending_payments (user_id, kind, payload, provider, provider_ref, status, created_ts, pay_chat_id, pay_message_id)
               VALUES (?, 'coins', ?, 'xrocket', ?, 'pending', ?, ?, ?)""",
            (callback_query.from_user.id, str(amount), invoice_id, time.time(),
             callback_query.message.chat.id, callback_query.message.message_id))
        await db.commit()
        
        # If insert was ignored, another invoice for same amount exists - fetch it
        if cursor.rowcount == 0:
            cursor = await db.execute(
                """SELECT provider_ref, pay_chat_id, pay_message_id, created_ts
                   FROM pending_payments 
                   WHERE user_id = ? AND provider = 'xrocket' AND status = 'pending' AND payload = ?""",
                (user_id, str(amount)))
            existing = await cursor.fetchone()
            if existing:
                provider_ref, chat_id, msg_id, created_ts = existing
                if time.time() - created_ts < INVOICE_TTL:
                    async with aiohttp.ClientSession() as s:
                        async with s.get(
                            f"{XROCKET_API_URL}/api/v1/invoice",
                            params={"invoiceId": provider_ref},
                            headers={"Authorization": f"Bearer {XROCKET_TOKEN}"},
                        ) as resp:
                            data = await resp.json()
                    if resp.status == 200:
                        status = str(data.get("status", "")).lower()
                        if status == "active":
                            links = data.get("links") or {}
                            pay_url = links.get("telegramBotLink") or links.get("webAppLink") or links.get("hostedLink")
                            if pay_url:
                                display_amount = f"{amount} {EMOJI['coin']}"
                                text = (
                                    TEXTS[lang]["k_b_p0_id"].format(p0=EMOJI['pay_id'], p1=provider_ref, p2=EMOJI['balance'], p3=display_amount, p4=EMOJI['timer_info'])
                                )
                                try:
                                    await callback_query.message.edit_text(text, reply_markup=_pay_edit_markup(pay_url, "xrocket", lang=lang), parse_mode='HTML')
                                except:
                                    pass
                                await callback_query.answer()
                                return

    display_amount = f"{amount} {EMOJI['coin']}"
    
    text = (
        TEXTS[lang]["k_b_p0_id"].format(p0=EMOJI['pay_id'], p1=invoice_id, p2=EMOJI['balance'], p3=display_amount, p4=EMOJI['timer_info'])
    )
    try:
        await callback_query.message.edit_text(text, reply_markup=_pay_edit_markup(pay_url, "xrocket", lang=lang), parse_mode='HTML')
    except:
        pass
    await callback_query.answer()


async def _mark_payment(payment_id: int, status: str):
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE pending_payments SET status = ? WHERE id = ?", (status, payment_id))
        await db.commit()


async def _edit_payment_message(chat_id: int, message_id: int, text: str, menu: bool, lang: str = "ru"):
    kb = None
    if menu:
        b = InlineKeyboardBuilder()
        b.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))
        kb = b.as_markup()
    try:
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text,
                                    reply_markup=kb, parse_mode='HTML')
    except Exception as e:
        print(f"Payment message edit error: {e}")


async def payments_worker():
    """Проверяет pending-инвойсы CryptoBot и XRocket каждые CHECK_INTERVAL секунд.
    Оплачен -> зачисление + «Успешная оплата!». Прошло INVOICE_TTL -> «Срок истёк».
    Проверяет ТОЛЬКО инвойсы, которые были показаны пользователю (pay_message_id не NULL)."""
    import aiohttp
    while True:
        try:
            # Свежий кеш спонсоров: другой бот мог добавить/убрать через общую БД
            await load_own_sponsors()
            async with aiosqlite.connect(get_db_path()) as db:
                cursor = await db.execute(
                    """SELECT id, user_id, payload, provider, provider_ref, created_ts, pay_chat_id, pay_message_id
                       FROM pending_payments WHERE status = 'pending' AND pay_message_id IS NOT NULL
                       AND provider IN ('cryptobot', 'xrocket')""")
                rows = await cursor.fetchall()

            now_ts = time.time()
            for pid, user_id, payload, provider, ref, created_ts, chat_id, msg_id in rows:
                try:
                    coins = int(payload)

                    # --- TTL ---
                    if not created_ts or now_ts - float(created_ts) > INVOICE_TTL:
                        await _mark_payment(pid, "expired")
                        continue

                    # --- CryptoBot ---
                    if provider == "cryptobot":
                        async with aiohttp.ClientSession() as s:
                            async with s.get(
                                "https://pay.crypt.bot/api/getInvoices",
                                params={"invoice_ids": ref},
                                headers={"Crypto-Pay-API-Token": CRYPTOBOT_TOKEN},
                            ) as resp:
                                data = await resp.json()
                        items = (data.get("result", {}) or {}).get("items", []) if data.get("ok") else []
                        status = (items[0].get("status", "active") if items else "active").lower()

                        if status == "paid":
                            await credit_coins(user_id, coins, "cryptobot")
                            await _mark_payment(pid, "paid")
                            if chat_id and msg_id:
                                lang = (await get_user_prefs(user_id))['language']
                                await _edit_payment_message(
                                    chat_id, msg_id,
                                    TEXTS[lang]["k_payment_ok"].format(p0=EMOJI['check'], p1=coins, p2=EMOJI['coin']),
                                    menu=True, lang=lang)

                    # --- XRocket ---
                    elif provider == "xrocket":
                        async with aiohttp.ClientSession() as s:
                            async with s.get(
                                f"{XROCKET_API_URL}/api/v1/invoice",
                                params={"invoiceId": ref},
                                headers={"Authorization": f"Bearer {XROCKET_TOKEN}"},
                            ) as resp:
                                data = await resp.json()
                        if resp.status != 200:
                            raise RuntimeError(f"API error ({resp.status}): {data.get('message', str(data))}")
                        status = str(data.get("status", "active")).lower()

                        if status == "paid":
                            await credit_coins(user_id, coins, "xrocket")
                            await _mark_payment(pid, "paid")
                            if chat_id and msg_id:
                                lang = (await get_user_prefs(user_id))['language']
                                await _edit_payment_message(
                                    chat_id, msg_id,
                                    TEXTS[lang]["k_payment_ok"].format(p0=EMOJI['check'], p1=coins, p2=EMOJI['coin']),
                                    menu=True, lang=lang)
                        elif status in ("expired", "cancelled"):
                            await _mark_payment(pid, "expired")

                except Exception as e:
                    print(f"Invoice check error ({provider} {ref}): {e}")
        except Exception as e:
            print(f"Payments worker db error: {e}")

        await asyncio.sleep(CHECK_INTERVAL)


@dp.callback_query(F.data.startswith("premtier_"))
async def prem_tier_callback(callback_query: CallbackQuery):
    """Premium tier page: perks + period buttons"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    name = callback_query.data.split("_")[1]
    tier = PREMIUM_TIERS.get(name)
    if not tier:
        await callback_query.answer(TEXTS[lang]["unknown_tier"], show_alert=True)
        return
    coins_balance = await get_coins_balance(callback_query.from_user.id)
    views_balance = await get_views_balance(callback_query.from_user.id)
    p1 = premium_period_price(tier["daily"], 1)
    p7 = premium_period_price(tier["daily"], 7)
    p30 = premium_period_price(tier["daily"], 30)

    perks_text = "\n".join(f"<b>  — {p}</b>" for p in render_perks(tier, lang))
    text = TEXTS[lang]['premium_tier_info'].format(
        emoji_tier=EMOJI[tier['emoji']],
        tier_name=tier['name'],
        daily=tier['daily'],
        perks_text=perks_text,
        emoji_tag=EMOJI['premium_tag']
    )
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_1_dn_p0"].format(p0=p1), callback_data=f"prembuy_{name}_1", style="primary"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_7_dn_p0"].format(p0=p7), callback_data=f"prembuy_{name}_7", style="primary"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_30_dn_p0"].format(p0=p30), callback_data=f"prembuy_{name}_30", style="primary"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="shop_premium", icon_custom_emoji_id="5258236805890710909"))

    try:
        await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    except:
        pass
    await callback_query.answer()


@dp.callback_query(F.data.startswith("prembuy_"))
async def prem_buy_page_callback(callback_query: CallbackQuery):
    """Period selected — show payment methods"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    _, name, days_s = callback_query.data.split("_")
    days = int(days_s)
    tier = PREMIUM_TIERS.get(name)
    if not tier:
        await callback_query.answer(TEXTS[lang]["unknown_tier"], show_alert=True)
        return
    price = premium_period_price(tier["daily"], days)

    text = TEXTS[lang]['premium_choose_duration'].format(
        emoji_premium_active=EMOJI['premium_active'],
        tier_name=tier['name'],
        days=days,
        price=price,
        emoji_coin=EMOJI['coin']
    )
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_oplatit_monetkami_p0"].format(p0=price), callback_data=f"prempay_coins_{name}_{days}", icon_custom_emoji_id="5433923851882874823", style="primary"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data=f"premtier_{name}", icon_custom_emoji_id="5258236805890710909"))

    try:
        await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    except:
        pass
    await callback_query.answer()


@dp.callback_query(F.data.startswith("prempay_"))
async def prem_pay_callback(callback_query: CallbackQuery):
    """Pay for premium with coins or show payment method selection"""
    user_id = callback_query.from_user.id
    parts = callback_query.data.split("_")
    
    # Handle coins payment: prempay_coins_{name}_{days}
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    if len(parts) == 4 and parts[1] == "coins":
        _, _, name, days_s = parts
        days = int(days_s)
        tier = PREMIUM_TIERS.get(name)
        if not tier:
            await callback_query.answer(TEXTS[lang]["unknown_tier"], show_alert=True)
            return
        price = premium_period_price(tier["daily"], days)

        profile = await get_user_profile(user_id)
        if profile['coins_balance'] < price:
            # Show balance topup screen with info about missing coins
            missing = price - profile['coins_balance']
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sbp"], callback_data=f"pay_sbp_{missing}", icon_custom_emoji_id="5363972466857252756", style="primary"))
            if CRYPTOBOT_TOKEN and XROCKET_TOKEN:
                kb.row(
                    InlineKeyboardButton(text="CryptoBot", callback_data=f"pay_cryptobot_{missing}", icon_custom_emoji_id="5406612507034948020", style="success"),
                    InlineKeyboardButton(text="xRocket", callback_data=f"pay_xrocket_{missing}", icon_custom_emoji_id="5415897719522744378", style="success"),
                )
            elif CRYPTOBOT_TOKEN:
                kb.row(InlineKeyboardButton(text="CryptoBot", callback_data=f"pay_cryptobot_{missing}", icon_custom_emoji_id="5406612507034948020", style="success"))
            elif XROCKET_TOKEN:
                kb.row(InlineKeyboardButton(text="xRocket", callback_data=f"pay_xrocket_{missing}", icon_custom_emoji_id="5415897719522744378", style="success"))
            kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_pryamoy_perevod_po"], callback_data=f"pay_direct_{missing}", icon_custom_emoji_id="5312014881677934423", style="success"))
            kb.row(InlineKeyboardButton(text="Stars", callback_data=f"pay_stars_{missing}", icon_custom_emoji_id="5433623560654441414", style="primary"))
            kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="shop", icon_custom_emoji_id="5258236805890710909"))

            text = TEXTS[lang]['topup_for_premium'].format(
                emoji_wallet=EMOJI['wallet'],
                missing=missing,
                emoji_coin=EMOJI['coin'],
                tier_name=tier['name'],
                days=days
            )
            try:
                await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
            except:
                pass
            return

        # Sufficient balance - purchase premium
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        base = now
        current_until = profile.get('premium_until')
        if current_until:
            try:
                cu = datetime.fromisoformat(str(current_until))
                if cu > now:
                    base = cu
            except Exception:
                pass
        new_until = base + timedelta(days=days)

        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET coins_balance = coins_balance - ?, premium_until = ?, premium_tier = ? WHERE user_id = ?",
                            (price, new_until.isoformat(), name, user_id))
            await db.execute(
                """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
                   VALUES (?, 'premium_purchase', ?, ?, ?, 0, ?)""",
                (user_id, price, price // 2, f"Premium {tier['name']} for {days} days", now.isoformat()))
            await db.commit()

        # Редактируем сообщение в главное меню
        await back_to_main_callback(callback_query)
        await callback_query.answer(
            TEXTS[lang]["k_premium_uspeh"].format(date=new_until.strftime('%d.%m.%Y %H:%M')),
            show_alert=True)
        return
    
# Handle Stars payment for premium
    if len(parts) == 4 and parts[1] == "stars":
        # Stars payment for premium
        await state.set_state(PaymentStates.stars_for_amount)
        await state.update_data(
            payment_method="stars",
            premium_tier=tier,
            days=days,
            original_message_id=callback_query.message.message_id
        )
        
        # Show amount selection for stars (user enters amount in coins)
        await callback_query.message.edit_text(
            TEXTS[lang]['stars_topup'].format(
                emoji_deposit=EMOJI['deposit'],
                price=price,
                emoji_coin=EMOJI['coin']
            ),
            parse_mode="HTML",
            reply_markup=types.InlineKeyboardMarkup(
                inline_keyboard=[[types.InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data=f"prembuy_{parts[2]}_{parts[3]}",
                                                            icon_custom_emoji_id="5258236805890710909")]]
            )
        )
        await callback_query.answer()
        return
    
    # Handle other payment methods (sbp, cryptobot, xrocket) - show not available
    if len(parts) == 4 and parts[1] in ("sbp", "cryptobot", "xrocket"):
        await callback_query.answer(TEXTS[lang]["payment_external_wip"], show_alert=True)
        return
    
    if len(parts) == 4 and parts[1] == "direct":
        await callback_query.answer(TEXTS[lang]["temporarily_unavailable"], show_alert=True)
        return
    
    # Original coins payment: prempay_{name}_{days} - legacy support
    elif len(parts) == 3:
        _, name, days_s = parts
        days = int(days_s)
        tier = PREMIUM_TIERS.get(name)
        if not tier:
            await callback_query.answer(TEXTS[lang]["unknown_tier"], show_alert=True)
            return
        price = premium_period_price(tier["daily"], days)

        profile = await get_user_profile(user_id)
        if profile['coins_balance'] < price:
            await callback_query.answer(TEXTS[lang]["insufficient_funds_short"], show_alert=True)
            return

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        base = now
        current_until = profile.get('premium_until')
        if current_until:
            try:
                cu = datetime.fromisoformat(str(current_until))
                if cu > now:
                    base = cu
            except Exception:
                pass
        new_until = base + timedelta(days=days)

        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET coins_balance = coins_balance - ?, premium_until = ?, premium_tier = ? WHERE user_id = ?",
                            (price, new_until.isoformat(), name, user_id))
            await db.execute(
                """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
                   VALUES (?, 'premium_purchase', ?, ?, ?, 0, ?)""",
                (user_id, price, price // 2, f"Премиум {tier['name']} на {days} дн.", now.isoformat()))
            await db.commit()

        # Редактируем сообщение в главное меню
        await back_to_main_callback(callback_query)
        await callback_query.answer(
            TEXTS[lang]["k_premium_uspeh"].format(date=new_until.strftime('%d.%m.%Y %H:%M')),
            show_alert=True)
    else:
        await callback_query.answer(TEXTS[lang]["invalid_format"], show_alert=True)

async def show_shop_menu(
    callback_query: CallbackQuery,
    coins_balance: int,
    views_balance: int,
    tab: str = "balance",
    lang: str = "ru",
    from_add_balance: bool = False
):
    back_callback = "profile" if from_add_balance else "back_to_main"

    lite = PREMIUM_TIERS["lite"]
    premium = PREMIUM_TIERS["premium"]
    max_tier = PREMIUM_TIERS["max"]

    kb = InlineKeyboardBuilder()

    if tab == "balance":
        text = (
            TEXTS[lang]["k_tg_emoji_emoji_2"].format(p0=coins_balance, p1=EMOJI['coin'], p2=views_balance, p3=EMOJI['circle'], p4=TEXTS[lang]['shop_rate'].format(coin=EMOJI['coin']), p5=TEXTS[lang]['topup_amount_prompt'])
        )

        kb.row(
            InlineKeyboardButton(text="10 ✦", callback_data="buy_10"),
            InlineKeyboardButton(text="50 ✦", callback_data="buy_50"),
            InlineKeyboardButton(text="100 ✦", callback_data="buy_100"),
        )
        kb.row(
            InlineKeyboardButton(text="250 ✦", callback_data="buy_250"),
            InlineKeyboardButton(text="500 ✦", callback_data="buy_500"),
            InlineKeyboardButton(text="1000 ✦", callback_data="buy_1000"),
        )

    elif tab == "premium":
        text = (
            TEXTS[lang]["k_b_p0_vyberite"].format(p0=EMOJI['premium_active'], p1=EMOJI[lite['emoji']], p2=lite['name'])
            + "\n".join(f"<b>  — {p}</b>" for p in render_perks(lite, lang)) + "\n\n"
            f"<b>{EMOJI[premium['emoji']]} {premium['name']}</b>\n"
            + "\n".join(f"<b>  — {p}</b>" for p in render_perks(premium, lang)) + "\n\n"
            f"<b>{EMOJI[max_tier['emoji']]} {max_tier['name']}</b>\n"
            + "\n".join(f"<b>  — {p}</b>" for p in render_perks(max_tier, lang)) + TEXTS[lang]["k_tg_emoji_emoji_3"].format(p0=coins_balance, p1=EMOJI['coin'], p2=views_balance, p3=EMOJI['circle'])
        )

        kb.row(
            InlineKeyboardButton(
                text="LITE",
                callback_data="premtier_lite",
                icon_custom_emoji_id=EMOJI['fire1'].split('"')[1]
            )
        )
        kb.row(
            InlineKeyboardButton(
                text="PRIME",
                callback_data="premtier_premium",
                icon_custom_emoji_id=EMOJI['fire2'].split('"')[1]
            )
        )
        kb.row(
            InlineKeyboardButton(
                text="MAX",
                callback_data="premtier_max",
                icon_custom_emoji_id=EMOJI['fire3'].split('"')[1]
            )
        )

    else:
        return

    # Общие кнопки для обеих вкладок
    kb.row(
        InlineKeyboardButton(
            text=TEXTS[lang]["tab_balance"],
            callback_data="shop_balance",
            style="primary" if tab == "balance" else None,
            icon_custom_emoji_id=EMOJI['wallet'].split('"')[1]
        ),
        InlineKeyboardButton(
            text=TEXTS[lang]["tab_premium"],
            callback_data="shop_premium",
            style="primary" if tab == "premium" else None,
            icon_custom_emoji_id=EMOJI['premium_active'].split('"')[1]
        )
    )

    kb.row(
        InlineKeyboardButton(
            text=TEXTS[lang]["btn_back"],
            callback_data=back_callback,
            icon_custom_emoji_id=EMOJI['back'].split('"')[1]
        )
    )

    await edit_active_message(
        callback_query.message,
        text,
        kb,
        parse_mode='HTML',
        disable_web_page_preview=True
    )

@dp.callback_query(F.data.in_(["view_circles", "view_profiles", "more", "invite_friend", "my_circles", "my_purchases", "author_profile", "edit_author_photo", "edit_author_desc", "edit_author_circles_price", "edit_author_dm_price", "save_profile_edit", "cancel_profile_edit", "back_to_author_profile", "back_to_author_profile_from_edit", "set_circle_price_30", "set_circle_price_50", "author_profile_details", "daily_tasks", "daily_tasks_sponsors", "sponsors_check"]))
async def button_callback(callback_query: CallbackQuery, state: FSMContext):
    data = callback_query.data
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    if data == "view_circles":
        # Единый gate (ядро): штраф + own-каналы. Штраф — приоритетный экран.
        gate = await sponsor_gate.check(
            bot, user_id, bot_name='krug', user_db_path=get_db_path(),
            channels=OWN_CHANNELS)
        if gate.penalized:
            await show_penalty_prompt(user_id, lang)
            await callback_query.answer()
            return

        # Проверка подписки перед показом кружков
        if not gate.own_ok:
            await show_subscribe_prompt(user_id, lang)
            await callback_query.answer()
            return

        # Pending ad gate - reshow until subscribed or ad-free
        if await pending_feed_ad(user_id):
            await show_ad_message(callback_query)
            return

        # Show random circle from pool (view tracking inside send_random_circle after payment)
        await send_random_circle(callback_query, lang)
        return
    elif data == "view_profiles":
        # Show approved author profiles sorted by (likes + purchases) descending, excluding own profile
        async with aiosqlite.connect(get_db_path()) as db:
            cursor = await db.execute(
                """SELECT user_id, profile_photo, profile_desc, profile_gender, circle_price, dm_price,
                          total_likes, total_dislikes, profile_purchases, total_circles
                   FROM users
                   WHERE is_author_approved = 1 AND user_id != ?
                   ORDER BY (total_likes + profile_purchases) DESC, total_likes DESC""", (callback_query.from_user.id,))
            profiles = await cursor.fetchall()

        if not profiles:
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))
            await callback_query.message.edit_text(TEXTS[lang]["no_profiles"], reply_markup=kb.as_markup(), parse_mode='HTML')
            return

        # Show first profile with navigation
        await show_profile_card(callback_query, profiles, 0, lang)
        return
    elif data == "invite_friend":
        kb = InlineKeyboardBuilder()
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["invite_btn_call"], url=TEXTS[lang]["invite_ref_link"].format(user_id=callback_query.from_user.id, BOT_USERNAME=BOT_USERNAME), icon_custom_emoji_id=emoji_id('sub_click'), style='success'),
            InlineKeyboardButton(text=TEXTS[lang]["invite_btn_copy"], style="primary", copy_text=CopyTextButton(text=TEXTS[lang]["invite_ref_link_clean"].format(user_id=callback_query.from_user.id, BOT_USERNAME=BOT_USERNAME))),
        )
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["invite_btn_where"], callback_data="invite_where", icon_custom_emoji_id="5258328383183396223"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))

        profile = await get_user_profile(callback_query.from_user.id)

        text = TEXTS[lang]["invite_text"].format(
            coin=EMOJI['coin'],
            circle=EMOJI['circle'],
            user_id=callback_query.from_user.id,
            emoji_referral_link=EMOJI['referral_link'],
            invited_count=profile.get('invited_count', 0),
            completed_count=profile.get('completed_count', 0),
            ref_earned=profile.get('ref_earned', 0),
            referral_title=EMOJI['referral_title'],
            referral_count=EMOJI['referral_count'],
            BOT_USERNAME=BOT_USERNAME
        )
        await edit_active_message(callback_query.message, text, kb, parse_mode='HTML', disable_web_page_preview=True)
        await callback_query.answer()
        return
    elif data == "my_circles":
        profile = await get_user_profile(callback_query.from_user.id)
        is_approved = profile.get('is_author_approved', 0)

        if is_approved == 2:
            await callback_query.answer(TEXTS[lang]["profile_pending"], show_alert=True)
            return

        if is_approved == 1:
            await show_my_circles(callback_query, 0)
            return

        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_profil_avtora"], callback_data="author_profile", icon_custom_emoji_id="6032693626394382504", style="primary"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))
        await callback_query.message.edit_text(f"<b>{TEXTS[lang]['my_circles_text_no_profile']}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        await callback_query.answer()
        return
    elif data == "my_circles_nav":
        index = int(callback_query.data.split("_")[-1])
        await show_my_circles(callback_query, index)
        return
    elif data == "my_purchases":
        await show_my_purchases(callback_query, 0)
        return
    elif data == "my_purchases_nav":
        index = int(callback_query.data.split("_")[-1])
        await show_my_purchases(callback_query, index)
        return
    elif data == "open_purchase":
        index = int(callback_query.data.split("_")[-1])
        await open_purchase_circles(callback_query, index)
        return
    elif data == "author_profile":
        prefs = await get_user_prefs(callback_query.from_user.id)
        lang = prefs['language']
        profile = await get_user_profile(callback_query.from_user.id)
        is_approved = profile.get('is_author_approved', 0)
        profile_edit_status = profile.get('profile_edit_status', 0)

        if is_approved == 2:
            # Profile pending moderation
            await callback_query.answer(TEXTS[lang]["profile_pending"], show_alert=True)
            return

        if is_approved != 1:
            # No profile or rejected - show setup screen
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_agree"], callback_data="start_author_setup", icon_custom_emoji_id="6032693626394382504", style="primary"))
            kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))

            text = TEXTS[lang]["author_profile_text"].format(
                emoji_profile=EMOJI["profile"],
                emoji_18=EMOJI["emoji_18"],
                emoji_question=EMOJI["emoji_question"],
                emoji_money=EMOJI["emoji_money"],
                emoji_star=EMOJI["emoji_star"],
                emoji_card=EMOJI["emoji_card"],
                emoji_crypto=EMOJI["emoji_crypto"],
                emoji_crypto_usdt=EMOJI["emoji_crypto_usdt"],
                coin=EMOJI["coin"]
            )
            await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
            return

        # Check if profile edit is pending admin approval
        if profile_edit_status == 1:
            await callback_query.answer(TEXTS[lang]["profile_pending"], show_alert=True)
            return

        # Profile approved - show author profile menu with save/cancel if there are pending changes
        has_pending = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))
        await show_author_profile_unified(callback_query, state=None, show_save=has_pending, from_edit=False)
        return
    elif data == "more":
        await show_more_menu(callback_query)
        await callback_query.answer()
        return
    elif data == "edit_author_circles_price":
        await edit_author_circles_price(callback_query, state)
        await callback_query.answer()
        return
    elif data == "edit_author_dm_price":
        await edit_author_dm_price(callback_query, state)
        await callback_query.answer()
        return
    elif data == "set_circle_price_30":
        await set_circle_price_callback(callback_query, state, 30)
        return
    elif data == "set_circle_price_50":
        await set_circle_price_callback(callback_query, state, 50)
        return
    elif data == "edit_author_photo":
        await edit_author_photo(callback_query, state)
        await callback_query.answer()
        return
    elif data == "edit_author_desc":
        await edit_author_desc(callback_query, state)
        await callback_query.answer()
        return
    elif data == "save_profile_edit":
        await save_profile_edit(callback_query, state)
        await callback_query.answer()
        return
    elif data == "cancel_profile_edit":
        await cancel_profile_edit(callback_query, state)
        await callback_query.answer()
        return
    elif data == "author_profile_details":
        await toggle_author_profile_details(callback_query, state)
        return
    elif data == "daily_tasks":
        await show_daily_tasks_main(callback_query)
        await callback_query.answer()
        return
    elif data == "daily_tasks_sponsors":
        await show_daily_tasks_sponsors(callback_query)
        await callback_query.answer()
        return
    elif data.startswith("sponsor_click_"):
        await handle_sponsor_click(callback_query)
        await callback_query.answer()
        return
    elif data == "sponsors_check":
        await handle_sponsors_check(callback_query)
        await callback_query.answer()
        return
    elif data == "back_to_author_profile":
        await back_to_author_profile_callback(callback_query, state)
        return
    elif data == "back_to_author_profile_from_edit":
        await back_to_author_profile_from_edit_callback(callback_query, state)
        return
    else:
        # Unknown callback data - just answer
        try:
            await callback_query.answer(TEXTS[lang]["feature_wip"], show_alert=True)
        except:
            pass
        return


async def edit_author_circles_price(callback_query: CallbackQuery, state: FSMContext):
    """Show circle price editing screen - quick prices + manual input"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    await state.set_state(AuthorProfileStates.editing_circle_price)
    await state.update_data(editing_message_id=callback_query.message.message_id)

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["price_30"], callback_data="set_circle_price_30"),
        InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="set_circle_price_50"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="back_to_author_profile"))

    text = TEXTS[lang]["author_circle_price_prompt"].format(coin=EMOJI["coin"])
    try:
        msg = await safe_edit_message(callback_query, text, kb, photo=None, return_msg=True)
        if msg:
            await state.update_data(editing_message_id=msg.message_id)
    finally:
        await callback_query.answer()


async def set_circle_price_callback(callback_query: CallbackQuery, state: FSMContext, price: int):
    """Process circle price selection from quick buttons"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    profile = await get_user_profile(user_id)
    current_price = profile.get('circle_price', 0)
    
    # If price is the same, just show alert and return
    if current_price == price:
        await callback_query.answer(TEXTS[lang]["price_already_set"].format(price=price), show_alert=True)
        return
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET circle_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()
    
    await callback_query.answer(TEXTS[lang]["circle_price_updated"].format(price=price), show_alert=True)
    # Check for pending profile changes to show save/cancel
    profile = await get_user_profile(callback_query.from_user.id)
    has_pending = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))
    await show_author_profile_screen(callback_query, state, show_save=has_pending)


async def edit_author_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Show DM price editing screen - first show sell/no sell buttons"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    profile = await get_user_profile(user_id)
    dm_price = profile.get('dm_price', 0)

    await state.set_state(AuthorProfileStates.editing_dm_price)
    await state.update_data(editing_message_id=callback_query.message.message_id)

    kb = InlineKeyboardBuilder()

    # Always show sell/no sell buttons first
    if dm_price == 0:
        # Currently not selling
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["k_ne_prodavat"], callback_data="dm_price_no_sell", icon_custom_emoji_id="5774022692642492953"),
            InlineKeyboardButton(text=TEXTS[lang]["k_prodavat"], callback_data="dm_price_start_sell", icon_custom_emoji_id="5258336354642697821"),
        )
    else:
        # Currently selling - show toggle and change price option
        kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_ne_prodavat"], callback_data="dm_price_stop_sell", icon_custom_emoji_id="5774077015388852135"),
        InlineKeyboardButton(text=TEXTS[lang]["k_izmenit_cenu"], callback_data="dm_price_change", icon_custom_emoji_id="5258336354642697821"),
    )

    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="back_to_author_profile"))

    text = TEXTS[lang]["author_dm_prompt"]
    try:
        msg = await safe_edit_message(callback_query, text, kb, photo=None, return_msg=True)
        if msg:
            await state.update_data(editing_message_id=msg.message_id)
    finally:
        await callback_query.answer()


async def safe_edit_message(callback_query: CallbackQuery, text: str, kb, parse_mode='HTML', return_msg=False, photo: str = None, disable_web_page_preview: bool = False):
    """Safely edit message - handles photo/text transitions properly, saves new message_id to active_msg_id"""
    msg = callback_query.message
    chat_id = msg.chat.id
    message_id = msg.message_id
    user_id = callback_query.from_user.id
    has_photo = bool(msg.photo)
    
    # Normalize photo parameter - treat empty string, int, or non-string as None
    if not isinstance(photo, str) or not photo:
        photo = None
    
    # If we want to show a photo
    if photo:
        if has_photo:
            # photo -> photo: use edit_message_caption to update caption while keeping same photo
            try:
                await bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=text, reply_markup=kb.as_markup(), parse_mode=parse_mode)
                if return_msg:
                    return msg
                return
            except Exception as e:
                # If message not modified, that's OK - just return
                if "message is not modified" in str(e).lower():
                    if return_msg:
                        return msg
                    return
                # Otherwise fall through to other methods
        else:
            # text -> photo: delete and send photo
            try:
                await msg.delete()
            except Exception:
                pass
            await delete_tracked_messages(user_id, keep_msg_id=message_id)
            new_msg = await bot.send_photo(chat_id, photo, caption=text, reply_markup=kb.as_markup(), parse_mode=parse_mode)
            # Save new message ID to active_msg_id
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (new_msg.message_id, user_id))
                await db.commit()
            if return_msg:
                return new_msg
            return
    
    # No photo to show (photo=None explicitly passed or empty string)
    if photo is None:
        if has_photo:
            # photo -> text: MUST delete and send new, edit won't work
            try:
                await msg.delete()
            except Exception:
                pass
            await delete_tracked_messages(user_id, keep_msg_id=message_id)
            new_msg = await bot.send_message(chat_id, text, reply_markup=kb.as_markup(), parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
            # Save new message ID to active_msg_id
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (new_msg.message_id, user_id))
                await db.commit()
            if return_msg:
                return new_msg
            return
        else:
            # text -> text: use edit_text
            try:
                await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=kb.as_markup(), parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
                if return_msg:
                    return msg
                return
            except Exception:
                pass
    
    # Fallback: delete and send new
    try:
        await msg.delete()
    except Exception:
        pass
    await delete_tracked_messages(user_id, keep_msg_id=message_id)

    if photo:
        new_msg = await bot.send_photo(chat_id, photo, caption=text, reply_markup=kb.as_markup(), parse_mode=parse_mode)
    else:
        new_msg = await bot.send_message(chat_id, text, reply_markup=kb.as_markup(), parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
    
    # Save new message ID to active_msg_id
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (new_msg.message_id, user_id))
        await db.commit()
    
    if return_msg:
        return new_msg


async def edit_author_photo(callback_query: CallbackQuery, state: FSMContext):
    """Show photo editing screen - replaces photo message with text prompt"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    profile = await get_user_profile(user_id)
    
    # Check if there's a pending edit application
    if profile.get('profile_edit_status') == 1:
        await callback_query.answer(TEXTS[lang]["k_zayavka_na_redaktirovanie"], show_alert=True)
        return
    
    await state.set_state(AuthorProfileStates.editing_photo)
    await state.update_data(editing_message_id=callback_query.message.message_id)
    
    # Store original values for cancel
    await state.update_data(
        original_photo=profile.get('profile_photo', ''),
        original_desc=profile.get('profile_desc', '')
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="back_to_author_profile"))
    
    text = TEXTS[lang]["author_photo_prompt"]
    
    # Use safe_edit_message with photo=None to handle photo->text transition
    msg = await safe_edit_message(callback_query, text, kb, parse_mode='HTML', photo=None, return_msg=True)
    if msg:
        await state.update_data(photo_prompt_msg_id=msg.message_id)
    await callback_query.answer()


async def edit_author_desc(callback_query: CallbackQuery, state: FSMContext):
    """Show description editing screen - replaces photo message with text prompt"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    profile = await get_user_profile(user_id)
    
    # Check if there's a pending edit application
    if profile.get('profile_edit_status') == 1:
        await callback_query.answer(TEXTS[lang]["k_zayavka_na_redaktirovanie"], show_alert=True)
        return
    
    await state.set_state(AuthorProfileStates.editing_description)
    await state.update_data(editing_message_id=callback_query.message.message_id)
    
    # Store original values for cancel
    await state.update_data(
        original_photo=profile.get('profile_photo', ''),
        original_desc=profile.get('profile_desc', '')
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="back_to_author_profile"))
    
    text = TEXTS[lang]["author_desc_prompt"]
    
    # Use safe_edit_message with photo=None to handle photo->text transition
    msg = await safe_edit_message(callback_query, text, kb, parse_mode='HTML', photo=None, return_msg=True)
    if msg:
        await state.update_data(desc_prompt_msg_id=msg.message_id)
    await callback_query.answer()


@dp.message(AuthorProfileStates.editing_photo, F.photo)
async def process_edit_author_photo(message: Message, state: FSMContext):
    """Process new photo for profile edit"""
    user_id = message.from_user.id
    photo_id = message.photo[-1].file_id
    
    # Delete user's message
    try:
        await message.delete()
    except:
        pass
    
    data = await state.get_data()
    editing_msg_id = data.get('editing_message_id')
    original_photo = data.get('original_photo', '')
    original_desc = data.get('original_desc', '')
    
    # Update pending fields in DB (don't set profile_edit_status yet)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET pending_profile_photo = ? WHERE user_id = ?",
            (photo_id, user_id)
        )
        await db.commit()
    
    # Also update state for save_profile_edit
    await state.update_data(pending_photo=photo_id)
    
    # Get lang for text
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Get the pending photo to display
    profile = await get_user_profile(user_id)
    display_photo = profile.get('pending_profile_photo', '') or profile.get('profile_photo', '')
    if not isinstance(display_photo, str) or not display_photo:
        display_photo = ''
    display_desc = profile.get('pending_profile_desc', '') or profile.get('profile_desc', '')
    display_desc = html.escape(display_desc) or TEXTS[lang]["k_net_opisaniya"]
    
    circle_price = profile.get('circle_price', 0)
    dm_price = profile.get('dm_price', 0)
    total_circles = profile.get('total_circles', 0)
    total_likes = profile.get('total_likes', 0)
    total_dislikes = profile.get('total_dislikes', 0)
    profile_purchases = profile.get('profile_purchases', 0)
    dm_purchases = profile.get('dm_purchases', 0)
    total_earned = profile.get('total_earned', 0)
    balance = profile.get('coins_balance', 0)
    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = (TEXTS[lang]["k_devushka"] if gender == "girl" else TEXTS[lang]["k_paren"] if gender == "boy" else TEXTS[lang]["k_ne_ukazano"])
    dm_text = f"{dm_price} {EMOJI['coin']}" if dm_price else TEXTS[lang]["k_ne_prodaetsya"]
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_sohranit"], callback_data="save_profile_edit", style="success", icon_custom_emoji_id=emoji_id('check')),
        InlineKeyboardButton(text=TEXTS[lang]["k_otmenit"], callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=emoji_id('cross')),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_izmenit_foto"], callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_izmenit_opisanie"], callback_data="edit_author_desc", icon_custom_emoji_id="5850309953293653168"))
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_profil_p0"].format(p0=circle_price), callback_data="edit_author_circles_price", icon_custom_emoji_id="6032693626394382504"),
        InlineKeyboardButton(text=TEXTS[lang]["k_lichka_p0"].format(p0=dm_price) if dm_price else TEXTS[lang]["k_lichka_ne_prodaetsya"], callback_data="edit_author_dm_price", icon_custom_emoji_id="5927118708873892465"),
    )
    # Withdraw balance in rubles
    author_balance = profile.get('author_balance', 0.0)
    withdraw_rub = author_balance / 2
    withdraw_str = f"{int(withdraw_rub)}₽" if withdraw_rub == int(withdraw_rub) else f"{withdraw_rub:.1f}₽"
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_vyvod_p0"].format(p0=withdraw_str), callback_data="author_withdraw", icon_custom_emoji_id=emoji_id('withdraw')))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_author_profile", icon_custom_emoji_id=emoji_id('back')))
    
    text = (
        TEXTS[lang]["k_b_p0_p1"].format(p0=gender_emoji, p1=gender_text, p2=EMOJI['girl_emoji'], p3=display_desc, p4=EMOJI['rating'], p5=EMOJI['like'], p6=total_likes, p7=EMOJI['dislike'], p8=total_dislikes, p9=EMOJI['circle'], p10=total_circles, p11=EMOJI['profile'], p12=circle_price, p13=EMOJI['coin'], p14=EMOJI['dm_label'], p15=dm_text, p16=EMOJI['purchases'], p17=profile_purchases)
    )
    
    # Delete the old prompt message and send fresh profile message
    # photo_prompt_msg_id is the NEW prompt message (created by safe_edit_message)
    # editing_msg_id is the OLD photo message (already deleted by safe_edit_message)
    target_msg_id = data.get('photo_prompt_msg_id') if data.get('photo_prompt_msg_id') else editing_msg_id
    if target_msg_id:
        try:
            await bot.delete_message(message.chat.id, target_msg_id)
        except:
            pass
    
    # Send new profile message
    if display_photo:
        new_msg = await bot.send_photo(message.chat.id, display_photo, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
    else:
        new_msg = await bot.send_message(message.chat.id, text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    
    # Update active_msg_id
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (new_msg.message_id, user_id))
        await db.commit()


@dp.message(AuthorProfileStates.editing_description, F.text)
async def process_edit_author_desc(message: Message, state: FSMContext):
    """Process new description for profile edit"""
    user_id = message.from_user.id
    new_desc = message.text.strip()
    
    if new_desc == "-":
        new_desc = ""
    
    # Delete user's message
    try:
        await message.delete()
    except:
        pass
    
    data = await state.get_data()
    editing_msg_id = data.get('editing_message_id')
    desc_prompt_msg_id = data.get('desc_prompt_msg_id')
    original_photo = data.get('original_photo', '')
    original_desc = data.get('original_desc', '')
    
    # Update pending fields in DB (don't set profile_edit_status yet)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET pending_profile_desc = ? WHERE user_id = ?",
            (new_desc, user_id)
        )
        await db.commit()
    
    # Also update state for save_profile_edit
    await state.update_data(pending_desc=new_desc)
    
    # Get lang for text
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Get the pending photo/desc to display
    profile = await get_user_profile(user_id)
    display_photo = profile.get('pending_profile_photo', '') or profile.get('profile_photo', '')
    # Ensure display_photo is a valid string file_id
    if not isinstance(display_photo, str) or not display_photo:
        display_photo = ''
    display_desc = profile.get('pending_profile_desc', '') or profile.get('profile_desc', '')
    display_desc = html.escape(display_desc) or TEXTS[lang]["k_net_opisaniya"]
    
    # Build profile text
    circle_price = profile.get('circle_price', 0)
    dm_price = profile.get('dm_price', 0)
    total_circles = profile.get('total_circles', 0)
    total_likes = profile.get('total_likes', 0)
    total_dislikes = profile.get('total_dislikes', 0)
    profile_purchases = profile.get('profile_purchases', 0)
    dm_purchases = profile.get('dm_purchases', 0)
    total_earned = profile.get('total_earned', 0)
    balance = profile.get('coins_balance', 0)
    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = (TEXTS[lang]["k_devushka"] if gender == "girl" else TEXTS[lang]["k_paren"] if gender == "boy" else TEXTS[lang]["k_ne_ukazano"])
    dm_text = f"{dm_price} {EMOJI['coin']}" if dm_price else TEXTS[lang]["k_ne_prodaetsya"]
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_sohranit"], callback_data="save_profile_edit", style="success", icon_custom_emoji_id=emoji_id('check')),
        InlineKeyboardButton(text=TEXTS[lang]["k_otmenit"], callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=emoji_id('cross')),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_izmenit_foto"], callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_izmenit_opisanie"], callback_data="edit_author_desc", icon_custom_emoji_id="5850309953293653168"))
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_profil_p0"].format(p0=circle_price), callback_data="edit_author_circles_price", icon_custom_emoji_id="6032693626394382504"),
        InlineKeyboardButton(text=TEXTS[lang]["k_lichka_p0"].format(p0=dm_price) if dm_price else TEXTS[lang]["k_lichka_ne_prodaetsya"], callback_data="edit_author_dm_price", icon_custom_emoji_id="5927118708873892465"),
    )
    # Withdraw balance in rubles
    author_balance = profile.get('author_balance', 0.0)
    withdraw_rub = author_balance / 2
    withdraw_str = f"{int(withdraw_rub)}₽" if withdraw_rub == int(withdraw_rub) else f"{withdraw_rub:.1f}₽"
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_vyvod_p0"].format(p0=withdraw_str), callback_data="author_withdraw", icon_custom_emoji_id=emoji_id('withdraw')))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_author_profile", icon_custom_emoji_id=emoji_id('back')))
    
    text = (
        TEXTS[lang]["k_b_p0_p1"].format(p0=gender_emoji, p1=gender_text, p2=EMOJI['girl_emoji'], p3=display_desc, p4=EMOJI['rating'], p5=EMOJI['like'], p6=total_likes, p7=EMOJI['dislike'], p8=total_dislikes, p9=EMOJI['circle'], p10=total_circles, p11=EMOJI['profile'], p12=circle_price, p13=EMOJI['coin'], p14=EMOJI['dm_label'], p15=dm_text, p16=EMOJI['purchases'], p17=profile_purchases)
    )
    
    # Delete the old prompt message and send fresh profile message
    # desc_prompt_msg_id is the NEW prompt message (created by safe_edit_message)
    # editing_msg_id is the OLD photo message (already deleted by safe_edit_message)
    target_msg_id = desc_prompt_msg_id if desc_prompt_msg_id else editing_msg_id
    if target_msg_id:
        try:
            await bot.delete_message(message.chat.id, target_msg_id)
        except:
            pass
    
    # Send new profile message
    if display_photo:
        new_msg = await bot.send_photo(message.chat.id, display_photo, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
    else:
        new_msg = await bot.send_message(message.chat.id, text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    
    # Update active_msg_id
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET active_msg_id = ?, lang_msg_id = 0 WHERE user_id = ?", (new_msg.message_id, user_id))
        await db.commit()


async def get_author_profile_data(user_id: int):
    """Get all data needed to display author profile"""
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    profile = await get_user_profile(user_id)
    
    circle_price = profile.get('circle_price', 0)
    dm_price = profile.get('dm_price', 0)
    total_circles = profile.get('total_circles', 0)
    total_likes = profile.get('total_likes', 0)
    total_dislikes = profile.get('total_dislikes', 0)
    profile_purchases = profile.get('profile_purchases', 0)
    dm_purchases = profile.get('dm_purchases', 0)
    total_earned = profile.get('total_earned', 0)
    balance = profile.get('coins_balance', 0)
    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = (TEXTS[lang]["k_devushka"] if gender == "girl" else TEXTS[lang]["k_paren"] if gender == "boy" else TEXTS[lang]["k_ne_ukazano"])
    
    # Read PENDING from DB (not from state params)
    display_photo = profile.get('pending_profile_photo', '') or profile.get('profile_photo', '')
    # Ensure display_photo is a valid string file_id, not an integer or other type
    if not isinstance(display_photo, str) or not display_photo:
        display_photo = ''
    display_desc = profile.get('pending_profile_desc', '') or profile.get('profile_desc', '')
    display_desc = html.escape(display_desc) or TEXTS[lang]["k_net_opisaniya"]
    dm_text = f"{dm_price} {EMOJI['coin']}" if dm_price else TEXTS[lang]["k_ne_prodaetsya"]
    
    # Check for unsaved changes (pending photo or desc in DB) - show save/cancel whenever there are pending changes
    has_unsaved_changes = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))
    
    return {
        'lang': lang,
        'profile': profile,
        'circle_price': circle_price,
        'dm_price': dm_price,
        'total_circles': total_circles,
        'total_likes': total_likes,
        'total_dislikes': total_dislikes,
        'profile_purchases': profile_purchases,
        'dm_purchases': dm_purchases,
        'total_earned': total_earned,
        'balance': balance,
        'gender': gender,
        'gender_emoji': gender_emoji,
        'gender_text': gender_text,
        'display_photo': display_photo,
        'display_desc': display_desc,
        'dm_text': dm_text,
        'has_unsaved_changes': has_unsaved_changes,
        'pending_photo': profile.get('pending_profile_photo', ''),
        'pending_desc': profile.get('pending_profile_desc', ''),
        'show_details': profile.get('show_details', 0) == 1,
        'withdraw_balance': profile.get('author_balance', 0.0),
    }


def build_author_profile_kb(data: dict, show_save: bool = True, from_edit: bool = False, show_details: bool = False):
    """Build keyboard for author profile"""
    lang = data['lang']
    kb = InlineKeyboardBuilder()
    
    if show_save and data['has_unsaved_changes']:
        kb.row(
                InlineKeyboardButton(text=TEXTS[lang]["k_sohranit"], callback_data="save_profile_edit", style="success", icon_custom_emoji_id=emoji_id('check')),
                InlineKeyboardButton(text=TEXTS[lang]["k_otmenit"], callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=emoji_id('cross')),
            )
    
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_izmenit_foto"], callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_izmenit_opisanie"], callback_data="edit_author_desc", icon_custom_emoji_id="5850309953293653168"))
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_profil_p0"].format(p0=data['circle_price']), callback_data="edit_author_circles_price", icon_custom_emoji_id="6032693626394382504"),
        InlineKeyboardButton(text=TEXTS[lang]["k_lichka_p0"].format(p0=data['dm_price']) if data['dm_price'] else TEXTS[lang]["k_lichka_ne_prodaetsya"], callback_data="edit_author_dm_price", icon_custom_emoji_id="5927118708873892465"),
    )
    # Withdraw balance in rubles
    withdraw_rub = data.get('withdraw_balance', 0.0) / 2
    withdraw_str = f"{int(withdraw_rub)}₽" if withdraw_rub == int(withdraw_rub) else f"{withdraw_rub:.1f}₽"
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_vyvod_p0"].format(p0=withdraw_str), callback_data="author_withdraw", icon_custom_emoji_id=emoji_id('withdraw')))
    
    # Back and Details buttons
    details_icon = "6037243349675544634" if data.get('show_details') else "6037397706505195857"
    if from_edit:
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_author_profile", icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text=TEXTS[lang].get("btn_details", TEXTS[lang]["k_podrobnee"]), callback_data="author_profile_details", 
                               style="primary" if data.get('show_details') else None, 
                               icon_custom_emoji_id=details_icon)
        )
    else:
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_author_profile", icon_custom_emoji_id="5258236805890710909"),
            InlineKeyboardButton(text=TEXTS[lang].get("btn_details", TEXTS[lang]["k_podrobnee"]), callback_data="author_profile_details", 
                               style="primary" if data.get('show_details') else None, 
                               icon_custom_emoji_id=details_icon)
        )
    
    return kb


def format_rub(amount_coins: float) -> str:
    """Format ruble amount: int if whole, .1f if fractional"""
    rub = amount_coins / 2
    if rub == int(rub):
        return f"{int(rub)}₽"
    return f"{rub:.1f}₽"


def build_author_profile_text(data: dict, lang: str = "ru"):
    """Build text for author profile (basic or detailed)"""
    admin_note = TEXTS[lang]["k_i_posle_sohraneniya"] if data['has_unsaved_changes'] else ""


    if data.get('show_details'):
        # Detailed view with earnings and statistics (fully bold)
        profile_earned = data.get('profile_purchases', 0) * data.get('circle_price', 0) / 2
        dm_earned = data.get('dm_purchases', 0) * data.get('dm_price', 0) / 2
        total_earned = data.get('total_earned', 0)
        author_balance = data.get('author_balance', 0.0)
        text = (
            TEXTS[lang]["k_b_p0_p1_4"].format(p0=data['gender_emoji'], p1=data['gender_text'], p2=EMOJI['girl_emoji'], p3=data['display_desc'], p4=EMOJI['rating'], p5=EMOJI['like'], p6=data['total_likes'], p7=EMOJI['dislike'], p8=data['total_dislikes'], p9=EMOJI['circle'], p10=data['total_circles'], p11=EMOJI['profile'], p12=data['circle_price'], p13=EMOJI['coin'], p14=data.get('profile_purchases', 0), p15=EMOJI['right'], p16=profile_earned, p17=EMOJI['coin'], p18=EMOJI['dm_label'], p19=data['dm_text'], p20=data.get('dm_purchases', 0), p21=EMOJI['right'], p22=dm_earned, p23=EMOJI['coin'], p24=EMOJI['purchases'], p25=data.get('profile_purchases', 0), p26=total_earned, p27=EMOJI['coin'], p28=format_rub(total_earned), p29=EMOJI['wallet'], p30=author_balance, p31=EMOJI['coin'], p32=format_rub(author_balance))
        )
    else:
        text = (
            TEXTS[lang]["k_b_p0_p1_5"].format(p0=data['gender_emoji'], p1=data['gender_text'], p2=EMOJI['girl_emoji'], p3=data['display_desc'], p4=EMOJI['rating'], p5=EMOJI['like'], p6=data['total_likes'], p7=EMOJI['dislike'], p8=data['total_dislikes'], p9=EMOJI['circle'], p10=data['total_circles'], p11=EMOJI['profile'], p12=data['circle_price'], p13=EMOJI['coin'], p14=EMOJI['dm_label'], p15=data['dm_text'], p16=EMOJI['purchases'], p17=data['profile_purchases'])
        )
    return text


async def show_author_profile_unified(callback_query: CallbackQuery, state: FSMContext = None, show_save: bool = True, from_edit: bool = False):
    """Unified function to show author profile with correct pending changes logic"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(user_id))['language']
    data = await get_author_profile_data(user_id)
    kb = build_author_profile_kb(data, show_save=show_save, from_edit=from_edit)
    text = build_author_profile_text(data, lang=lang)

    await safe_edit_message(callback_query, text, kb, photo=data['display_photo'])


@dp.callback_query(F.data == "save_profile_edit")
async def save_profile_edit(callback_query: CallbackQuery, state: FSMContext):
    """Save profile edit - submit to admin"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    profile = await get_user_profile(user_id)

    pending_photo = profile.get('pending_profile_photo', '')
    pending_desc = profile.get('pending_profile_desc', '')

    # Also check state for any pending changes not yet in DB
    data = await state.get_data()
    state_pending_photo = data.get('pending_photo', '')
    state_pending_desc = data.get('pending_desc', '')

    # Use state data if available, otherwise use DB
    final_photo = state_pending_photo or pending_photo
    final_desc = state_pending_desc or pending_desc

    # If user didn't change photo/desc, keep the current value
    if not final_photo:
        final_photo = profile.get('profile_photo', '')
    if not final_desc:
        final_desc = profile.get('profile_desc', '')

    # Check if there are actually any changes
    old_photo = profile.get('profile_photo', '')
    old_desc = profile.get('profile_desc', '')
    if final_photo == old_photo and final_desc == old_desc:
        await callback_query.answer(TEXTS[lang]["no_changes_to_save"], show_alert=True)
        return

    # Create admin application
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO profile_edit_applications 
               (user_id, old_photo, new_photo, old_desc, new_desc, status)
               VALUES (?, ?, ?, ?, ?, 2)""",
            (user_id, old_photo, final_photo, old_desc, final_desc)
        )
        await db.commit()

    # Update user status - keep pending data until admin approves/rejects
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET profile_edit_status = 1 WHERE user_id = ?",
            (user_id,)
        )
        await db.commit()

    # Notify admin
    await notify_admin_profile_edit(callback_query)

    await state.clear()

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_author_profile", icon_custom_emoji_id="5258236805890710909"))

    text = TEXTS[lang]["author_submitted"]
    await safe_edit_message(callback_query, f"<b>{text}</b>", kb, parse_mode='HTML', photo=None)
    await callback_query.answer(TEXTS[lang]["submitted_for_moderation"], show_alert=True)


async def toggle_author_profile_details(callback_query: CallbackQuery, state: FSMContext):
    """Toggle detailed view of author profile"""
    user_id = callback_query.from_user.id

    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT show_details FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        current_state = row[0] if row else 0

        new_state = 0 if current_state == 1 else 1

        await db.execute(
            "UPDATE users SET show_details = ? WHERE user_id = ?",
            (new_state, user_id)
        )
        await db.commit()

    await callback_query.answer()
    lang = (await get_user_prefs(user_id))['language']
    data = await get_author_profile_data(callback_query.from_user.id)
    kb = build_author_profile_kb(data, show_save=True, from_edit=False)
    text = build_author_profile_text(data, lang=lang)

    # Use safe_edit_message but force fallback if "message not modified"
    try:
        await safe_edit_message(
            callback_query,
            text,
            kb,
            photo=data['display_photo']
        )
    except Exception:
        # Force resend if edit fails
        try:
            await callback_query.message.delete()
        except Exception:
            pass
        if data['display_photo']:
            await bot.send_photo(
                callback_query.from_user.id,
                data['display_photo'],
                caption=text,
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
        else:
            await bot.send_message(
                callback_query.from_user.id,
                text,
                reply_markup=kb.as_markup(),
                parse_mode='HTML',
                disable_web_page_preview=True
            )


@dp.callback_query(F.data == "author_withdraw")
async def author_withdraw_callback(callback_query: CallbackQuery):
    """Author withdrawal - check minimum balance and show withdrawal options"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    profile = await get_user_profile(user_id)
    withdraw_balance = profile.get('author_balance', 0.0)
    withdraw_rub = withdraw_balance / 2

    if withdraw_rub < 500:
        # Format rubles: int if whole, .1f if fractional
        rub_amount = int(withdraw_rub) if withdraw_rub == int(withdraw_rub) else withdraw_rub
        rub_str = f"{rub_amount}₽" if isinstance(rub_amount, int) else f"{rub_amount:.1f}₽"
        await callback_query.answer(
            TEXTS[lang]["k_vyvod_ot_500"].format(p0=rub_str),
            show_alert=True
        )
        return

    # Show withdrawal options
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_vyvesti_vsyo"], callback_data="withdraw_all", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[lang]["k_vyvesti_chast"], callback_data="withdraw_partial", icon_custom_emoji_id="5258165702707125574")
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data="author_profile", icon_custom_emoji_id="5258236805890710909"))

    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_p0_vyvod"].format(p0=EMOJI['withdraw'], p1=withdraw_rub, p2=withdraw_balance),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback_query.answer()


@dp.callback_query(F.data == "withdraw_all")
async def withdraw_all_callback(callback_query: CallbackQuery):
    """Withdraw all author balance"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    profile = await get_user_profile(user_id)
    withdraw_balance = profile.get('author_balance', 0.0)
    withdraw_rub = withdraw_balance / 2

    if withdraw_rub < 300:
        await callback_query.answer(TEXTS[lang]["k_vyvod_ot_300"], show_alert=True)
        return

    # Process withdrawal
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET author_balance = 0 WHERE user_id = ?",
            (user_id,)
        )
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
               VALUES (?, 'author_withdraw', ?, ?, ?, 0, ?)""",
            (user_id, withdraw_balance, withdraw_rub, f"Вывод средств автора", datetime.now(timezone.utc).replace(tzinfo=None).isoformat())
        )
        await db.commit()

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data="author_profile", icon_custom_emoji_id="5258236805890710909"))

    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_p0_vyvod_2"].format(p0=EMOJI['check'], p1=withdraw_rub, p2=withdraw_balance),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback_query.answer(TEXTS[lang]["k_vyvod_oformlen"])


@dp.callback_query(F.data == "withdraw_partial")
async def withdraw_partial_callback(callback_query: CallbackQuery, state: FSMContext):
    """Start partial withdrawal - ask for amount"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    profile = await get_user_profile(user_id)
    withdraw_balance = profile.get('author_balance', 0.0)
    withdraw_rub = withdraw_balance / 2

    if withdraw_rub < 300:
        await callback_query.answer(TEXTS[lang]["k_vyvod_ot_300"], show_alert=True)
        return

    await state.set_state(WithdrawStates.waiting_for_amount)
    await state.update_data(withdraw_max=withdraw_rub)

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data="author_withdraw", icon_custom_emoji_id="5258236805890710909"))

    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_p0_chastichnyy"].format(p0=EMOJI['withdraw'], p1=withdraw_rub, p2=withdraw_balance),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )
    await callback_query.answer()


@dp.callback_query(F.data == "cancel_profile_edit")
async def cancel_profile_edit(callback_query: CallbackQuery, state: FSMContext):
    """Cancel profile edit - revert to original"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(callback_query.from_user.id))['language']

    # Revert pending fields
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET pending_profile_photo = '', pending_profile_desc = '', profile_edit_status = 0 WHERE user_id = ?",
            (user_id,)
        )
        await db.commit()

    await state.clear()
    await callback_query.answer(TEXTS[lang]["k_izmeneniya_otmeneny"], show_alert=True)

    # Delete current message and send fresh author profile (avoids edit issues)
    try:
        await callback_query.message.delete()
    except:
        pass
    await send_author_profile(user_id)


async def notify_admin_profile_edit(event: CallbackQuery | Message):
    """Send profile edit application to admin"""
    user_id = event.from_user.id
    lang = (await get_user_prefs(event.from_user.id))['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT id, user_id, old_photo, new_photo, old_desc, new_desc FROM profile_edit_applications WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,))
        app = await cursor.fetchone()

        cursor = await db.execute(
            "SELECT coins_balance, viewed_circles, viewed_authors, ref_earned, invited_count, completed_count, premium_tier, premium_until FROM users WHERE user_id = ?",
            (user_id,))
        user_stats = await cursor.fetchone()

    if not app:
        return

    app_id, uid, old_photo, new_photo, old_desc, new_desc = app

    # Get applicant info from DB (event.from_user is the admin, not the applicant)
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT first_name, username FROM users WHERE user_id = ?", (user_id,))
        urow = await cursor.fetchone()
    first_name = (urow[0] if urow else '') or str(user_id)
    username = urow[1] if urow else None
    clickable_name = f'<a href="https://t.me/{username}">{first_name}</a>' if username else f'<a href="tg://user?id={user_id}">{first_name}</a>'
    username_display = f"@{username}" if username else TEXTS[lang]["k_net"]

    balance = user_stats[0] if user_stats else 0

    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Profile section
    prof_rows = [
        fmt_row(TEXTS[lang]["k_polzovatel"], clickable_name),
        fmt_row(TEXTS[lang]["k_yuzerneym"], username_display),
        fmt_row("ID:", f"<code>{uid}</code>"),
        fmt_row(TEXTS[lang]["k_balans_2"], f"{balance:,} 🪙 ({balance // 2:,}₽)"),
    ]
    sec_prof = fmt_section(TEXTS[lang]["k_profil"], prof_rows)

    # Changes section
    changes_rows = [
        fmt_row(TEXTS[lang]["k_staroe_foto"], TEXTS[lang]["k_est"] if old_photo else TEXTS[lang]["k_net_2"]),
        fmt_row(TEXTS[lang]["k_novoe_foto"], TEXTS[lang]["k_est"] if new_photo else TEXTS[lang]["k_net_2"]),
        fmt_row(TEXTS[lang]["k_staroe_opisanie"], old_desc or TEXTS[lang]["k_net_2"]),
        fmt_row(TEXTS[lang]["k_novoe_opisanie"], new_desc or TEXTS[lang]["k_net_2"]),
    ]
    sec_changes = fmt_section(TEXTS[lang]["k_izmeneniya"], changes_rows)

    text = TEXTS[lang]["k_b_zayavka_na"].format(p0=sec_prof, p1=sec_changes)

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_odobrit"]), callback_data=f"approve_profile_edit_{app_id}", style="success"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otklonit"]), callback_data=f"reject_profile_edit_{app_id}", style="danger"),
    )

    # Send with new photo if available
    if new_photo:
        if "<table" in text:
            await bot.send_photo(ADMIN_ID, new_photo, reply_markup=kb.as_markup())
            await bot.send_rich_message(ADMIN_ID, InputRichMessage(html=text), reply_markup=kb.as_markup())
        else:
            await bot.send_photo(ADMIN_ID, new_photo, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
    else:
        await bot.send_message(ADMIN_ID, text, reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.callback_query(F.data.startswith("approve_profile_edit_"))
async def approve_profile_edit(callback_query: CallbackQuery):
    """Admin approves profile edit"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_prav"], show_alert=True)
        return

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    app_id = int(callback_query.data.split("_")[-1])

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT user_id, new_photo, new_desc FROM profile_edit_applications WHERE id = ?", (app_id,))
        app = await cursor.fetchone()
        if not app:
            await callback_query.answer(TEXTS[lang]["application_not_found"], show_alert=True)
            return

        user_id, new_photo, new_desc = app

        # Update application status
        await db.execute("UPDATE profile_edit_applications SET status = 0, admin_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (ADMIN_ID, app_id))

        # Update user profile - copy pending to main, clear pending
        await db.execute(
            "UPDATE users SET profile_photo = ?, profile_desc = ?, profile_edit_status = 2, pending_profile_photo = '', pending_profile_desc = '' WHERE user_id = ?",
            (new_photo, new_desc, user_id)
        )
        await db.commit()

    # Notify user
    try:
        prefs = await get_user_prefs(user_id)
        lang = prefs['language']

        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zakryt_2"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

        await bot.send_message(
            user_id,
            TEXTS[lang]["profile_edit_approved"],
            parse_mode='HTML',
            reply_markup=kb.as_markup()
        )
    except:
        pass

    # Update admin message - keep info and style, change only buttons to show status
    try:
        await callback_query.message.edit_reply_markup(
            reply_markup=InlineKeyboardBuilder().row(
                InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["approved"]), callback_data="noop", style="success")
            ).as_markup()
        )
    except:
        pass

    await callback_query.answer(TEXTS[lang]["approved"])


@dp.callback_query(F.data.startswith("reject_profile_edit_"))
async def reject_profile_edit(callback_query: CallbackQuery):
    """Admin rejects profile edit"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_prav"], show_alert=True)
        return

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    app_id = int(callback_query.data.split("_")[-1])

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT user_id FROM profile_edit_applications WHERE id = ?", (app_id,))
        app = await cursor.fetchone()
        if not app:
            await callback_query.answer(TEXTS[lang]["application_not_found"], show_alert=True)
            return
        user_id = app[0]
        await db.execute("UPDATE profile_edit_applications SET status = 1, admin_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (ADMIN_ID, app_id))
        # Clear pending on rejection
        await db.execute(
            "UPDATE users SET profile_edit_status = 3, pending_profile_photo = '', pending_profile_desc = '' WHERE user_id = ?",
            (user_id,)
        )
        await db.commit()

    try:
        prefs = await get_user_prefs(user_id)
        lang = prefs['language']

        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zakryt_2"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

        await bot.send_message(user_id, TEXTS[lang]["profile_edit_rejected"], reply_markup=kb.as_markup(), parse_mode='HTML')
    except:
        pass

    # Update admin message - keep info and style, change only buttons to show status
    try:
        await callback_query.message.edit_reply_markup(
            reply_markup=InlineKeyboardBuilder().row(
                InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["rejected"]), callback_data="noop", style="danger")
            ).as_markup()
        )
    except:
        pass

    await callback_query.answer(TEXTS[lang]["rejected"])


@dp.callback_query(F.data.in_(["set_dm_price_50", "set_dm_price_100"]))
async def process_set_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Process DM price selection"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    price = 50 if callback_query.data == "set_dm_price_50" else 100

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET dm_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()

    await state.clear()
    await callback_query.answer(TEXTS[lang]["dm_price_updated"].format(price=price), show_alert=True)
    # Check for pending profile changes to show save/cancel
    profile = await get_user_profile(callback_query.from_user.id)
    has_pending = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))
    await show_author_profile_screen(callback_query, show_save=has_pending)


@dp.callback_query(F.data == "dm_price_no_sell")
async def process_dm_price_no_sell(callback_query: CallbackQuery, state: FSMContext):
    """User chose not to sell DM - already not selling"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["dm_not_selling"], show_alert=True)


@dp.callback_query(F.data == "dm_price_start_sell")
async def process_dm_price_start_sell(callback_query: CallbackQuery, state: FSMContext):
    """User chose to start selling DM - show price buttons"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    try:
        user_id = callback_query.from_user.id
        prefs = await get_user_prefs(user_id)
        lang = prefs['language']

        await state.set_state(AuthorProfileStates.editing_dm_price)
        await state.update_data(editing_message_id=callback_query.message.message_id)

        kb = InlineKeyboardBuilder()
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="set_dm_price_50"),
            InlineKeyboardButton(text=TEXTS[lang]["price_100"], callback_data="set_dm_price_100"),
        )
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="back_to_author_profile"))

        text = TEXTS[lang]["author_dm_price_prompt"]
        msg = await safe_edit_message(callback_query, text, kb, photo=None, return_msg=True)
        if msg:
            await state.update_data(editing_message_id=msg.message_id)
    finally:
        await callback_query.answer()


@dp.callback_query(F.data == "dm_price_stop_sell")
async def process_dm_price_stop_sell(callback_query: CallbackQuery, state: FSMContext):
    """User chose to stop selling DM"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET dm_price = 0 WHERE user_id = ?", (user_id,))
        await db.commit()

    await state.clear()
    await callback_query.answer(TEXTS[lang]["dm_selling_disabled"], show_alert=True)
    # Check for pending profile changes to show save/cancel
    profile = await get_user_profile(callback_query.from_user.id)
    has_pending = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))
    await show_author_profile_screen(callback_query, show_save=has_pending)


@dp.callback_query(F.data == "dm_price_change")
async def process_dm_price_change(callback_query: CallbackQuery, state: FSMContext):
    """User chose to change DM price - show price buttons"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    try:
        user_id = callback_query.from_user.id
        prefs = await get_user_prefs(user_id)
        lang = prefs['language']

        await state.set_state(AuthorProfileStates.editing_dm_price)
        await state.update_data(editing_message_id=callback_query.message.message_id)

        kb = InlineKeyboardBuilder()
        kb.row(
            InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="set_dm_price_50"),
            InlineKeyboardButton(text=TEXTS[lang]["price_100"], callback_data="set_dm_price_100"),
        )
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="back_to_author_profile"))

        text = TEXTS[lang]["author_dm_price_prompt"]
        msg = await safe_edit_message(callback_query, text, kb, photo=None, return_msg=True)
        if msg:
            await state.update_data(editing_message_id=msg.message_id)
    finally:
        await callback_query.answer()


@dp.message(AuthorProfileStates.editing_circle_price, F.text)
async def process_edit_circle_price_text(message: Message, state: FSMContext):
    """Process manual circle price input"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    # Delete user's message
    try:
        await message.delete()
    except:
        pass

    data = await state.get_data()
    editing_msg_id = data.get('editing_message_id')

    try:
        price = int(message.text.strip())
        if price < 30 or price > 1000:
            raise ValueError
    except ValueError:
        # Invalid input - edit the price prompt message in place (photo stays)
        if editing_msg_id:
            await edit_price_error_by_id(
                user_id, editing_msg_id,
                TEXTS[lang]["invalid_input_price_30_1000"],
                "edit_author_circles_price", lang=lang
            )
        return

# Valid price - update
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET circle_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()

    # Delete price prompt message and show author profile fresh
    if editing_msg_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=editing_msg_id)
        except:
            pass

    # Check for pending profile changes to show save/cancel
    profile = await get_user_profile(user_id)
    has_pending = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))

    # Send fresh author profile (can't edit deleted message)
    await send_author_profile(user_id)
    # Note: send_author_profile uses show_author_profile_unified internally
    await state.clear()


@dp.message(WithdrawStates.waiting_for_amount)
async def process_withdraw_amount(message: Message, state: FSMContext):
    """Process partial withdrawal amount input"""
    if not await is_bot_active():
        return

    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    data = await state.get_data()
    withdraw_max = data.get('withdraw_max', 0)

    try:
        amount_text = message.text.strip().replace(',', '.')
        amount = float(amount_text)
    except ValueError:
        await message.reply(
            TEXTS[lang]["withdraw_enter_valid_amount"].format(emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    if amount < 300:
        await message.reply(
            TEXTS[lang]["withdraw_min_amount"].format(min_amount=300, emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    if amount > withdraw_max:
        await message.reply(
            TEXTS[lang]["withdraw_max_amount"].format(max_amount=f"{withdraw_max:.2f}", emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    # Convert rubles to coins (1 coin = 2 rubles)
    coins_amount = int(amount * 2)

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET withdraw_balance = withdraw_balance - ? WHERE user_id = ?",
            (coins_amount, user_id)
        )
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
               VALUES (?, 'author_withdraw', ?, ?, ?, 0, ?)""",
            (user_id, coins_amount, amount, f"Частичный вывод автора", datetime.now(timezone.utc).replace(tzinfo=None).isoformat())
        )
        await db.commit()

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data="author_profile", icon_custom_emoji_id="5258236805890710909"))

    await message.answer(
        TEXTS[lang]["partial_withdraw_success"].format(
            emoji_check=EMOJI['check'],
            amount=amount,
            coins_amount=coins_amount
        ),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )

    await state.clear()


@dp.message(AuthorProfileStates.editing_dm_price, F.text)
async def process_dm_price(message: types.Message, state: FSMContext):
    """Process manual DM price input"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    # Delete user's message
    try:
        await message.delete()
    except Exception:
        pass

    data = await state.get_data()
    editing_msg_id = data.get('editing_message_id')

    try:
        price = int(message.text.strip())
        if price < 50 or price > 1000:
            raise ValueError
    except ValueError:
        # Invalid input - edit the price prompt message in place (photo stays)
        if editing_msg_id:
            await edit_price_error_by_id(
                user_id, editing_msg_id,
                TEXTS[lang]["price_invalid"],
                "edit_author_dm_price", lang=lang
            )
        else:
            await message.answer(TEXTS[lang]["price_must_be_50_1000"])
        return

    # Valid price - update
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET dm_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()

    # Delete price prompt message and show author profile fresh
    if editing_msg_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=editing_msg_id)
        except Exception:
            pass

    # Send fresh author profile (can't edit deleted message)
    await send_author_profile(user_id)
    await state.clear()



async def show_author_profile_from_message(message: Message, state: FSMContext = None):
    """Show author profile from a message context (not callback query)"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    profile = await get_user_profile(user_id)
    is_approved = profile.get('is_author_approved', 0)

    if is_approved != 1:
        return

    # Use unified function but adapted for message context
    data = await get_author_profile_data(user_id)
    # For message context, back button goes to regular profile (not author profile)
    kb = build_author_profile_kb(data, show_save=True, from_edit=False)

    text = build_author_profile_text(data, lang=lang)

    try:
        if data['display_photo']:
            await message.edit_caption(caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
        else:
            await message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    except:
        if data['display_photo']:
            await message.answer_photo(data['display_photo'], caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
        else:
            await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


async def edit_author_profile_by_id(chat_id: int, message_id: int, user_id: int, lang: str):
    """Edit existing message into author profile view: keeps photo, no save/cancel buttons"""
    profile = await get_user_profile(user_id)

    # Check for unsaved changes
    pending_photo = profile.get('pending_profile_photo', '')
    pending_desc = profile.get('pending_profile_desc', '')
    has_unsaved_changes = bool(pending_photo or pending_desc)

    # Use pending photo if there are unsaved changes, else saved photo
    display_photo = pending_photo if has_unsaved_changes else profile.get('profile_photo', '')

    # Use unified data builder to respect show_details state
    data = await get_author_profile_data(user_id)
    data['pending_photo'] = pending_photo
    data['pending_desc'] = pending_desc
    if has_unsaved_changes:
        data['display_photo'] = display_photo
        data['display_desc'] = html.escape(pending_desc or profile.get('profile_desc', '')) or TEXTS[lang]["k_net_opisaniya_2"]

    kb = build_author_profile_kb(data, show_save=False, from_edit=False)
    text = build_author_profile_text(data, lang=lang)

    try:
        if display_photo:
            await bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
        else:
            await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    except Exception:
        try:
            if display_photo:
                await bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
            else:
                await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        except Exception:
            pass


async def edit_price_error_by_id(chat_id: int, message_id: int, err_text: str, back_data: str, lang: str = "ru"):
    """Edit price prompt message with error text: works for both photo and text messages"""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=back_data, icon_custom_emoji_id="5258236805890710909"))
    try:
        await bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=err_text, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception:
        try:
            await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=err_text, reply_markup=kb.as_markup(), parse_mode='HTML')
        except Exception:
            pass


@dp.callback_query(F.data == "back_to_author_profile")
async def back_to_author_profile_callback(callback_query: CallbackQuery, state: FSMContext):
    """Return to regular profile from author profile"""
    await state.clear()
    # Show regular profile
    user = callback_query.from_user
    prefs = await get_user_prefs(user.id)
    lang = prefs['language']
    profile = await get_user_profile(user.id)

    clickable_name = get_clickable_name(user.id, user.first_name, user.username)
    premium_emoji, premium_text = format_premium(profile["premium_until"], lang, profile.get("premium_tier", ""))

    text = (
        TEXTS[lang]["k_b_p0_p1_2"].format(p0=EMOJI['profile'], p1=TEXTS[lang]['profile_title'].format(name=clickable_name), p2=profile['coins_balance'], p3=EMOJI['coin'], p4=profile['views_balance'], p5=EMOJI['circle'], p6=premium_emoji, p7=TEXTS[lang]['premium'], p8=premium_text, p9=EMOJI['circle'], p10=TEXTS[lang]['viewed_circles'], p11=profile['viewed_circles'], p12=EMOJI['author'], p13=TEXTS[lang]['viewed_authors'], p14=profile['viewed_authors'], p15=TEXTS[lang]['earn_text'].format(emoji_earn_promo=EMOJI['earn_promo'], emoji_earn_arrow=EMOJI['earn_arrow']))
    )

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_add_balance"], callback_data="add_balance", icon_custom_emoji_id="5199552030615558774", style='success'))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_invite"], callback_data="invite_friend", icon_custom_emoji_id="6033108709213736873", style='primary'))
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_my_circles"], callback_data="my_circles", icon_custom_emoji_id="6030506650522096180"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_my_purchases"], callback_data="my_purchases", icon_custom_emoji_id="5805550320985578625")
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_author_profile"], callback_data="author_profile", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))

    await safe_edit_message(callback_query, text, kb, parse_mode='HTML', disable_web_page_preview=True)


@dp.callback_query(F.data == "back_to_author_profile_from_edit")
async def back_to_author_profile_from_edit_callback(callback_query: CallbackQuery, state: FSMContext):
    """Return to author profile from edit screens (photo, desc, prices)
    Shows author profile with save/cancel buttons if there are pending changes in DB"""
    await state.clear()
    user_id = callback_query.from_user.id
    profile = await get_user_profile(user_id)

    # Check if there are pending changes in DB (has_unsaved_changes)
    has_pending = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))

    # Show author profile with save/cancel if there are pending changes
    await show_author_profile_unified(callback_query, state=None, show_save=has_pending, from_edit=False)


@dp.callback_query(F.data == "copy_ref_link")
async def copy_ref_link_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    ref_link = f"https://t.me/{BOT_USERNAME}?start={callback_query.from_user.id}"
    await callback_query.answer(TEXTS[lang]["invite_link_copied"], show_alert=True)


@dp.callback_query(F.data == "invite_where")
async def invite_where_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["invite_btn_story"], style="primary", copy_text=CopyTextButton(text=TEXTS[lang]["invite_story_text"].format(user_id=callback_query.from_user.id, BOT_USERNAME=BOT_USERNAME))))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["invite_btn_friend"], style='primary', copy_text=CopyTextButton(text=TEXTS[lang]["invite_friend_text"].format(user_id=callback_query.from_user.id, BOT_USERNAME=BOT_USERNAME))))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="invite_friend", icon_custom_emoji_id="5258236805890710909"))

    text = f"<b>{TEXTS[lang]['invite_where_title']}</b>\n\n<b>{TEXTS[lang]['invite_where_text']}</b>"
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data == "copy_story_text")
async def copy_story_text_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    text = TEXTS[lang]["invite_story_text"].format(user_id=callback_query.from_user.id, BOT_USERNAME=BOT_USERNAME)
    await callback_query.answer(TEXTS[lang]["invite_story_copied"], show_alert=True)


@dp.callback_query(F.data == "copy_friend_text")
async def copy_friend_text_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    text = TEXTS[lang]["invite_friend_text"].format(user_id=callback_query.from_user.id, BOT_USERNAME=BOT_USERNAME)
    await callback_query.answer(TEXTS[lang]["invite_friend_copied"], show_alert=True)



async def track_circle_view(user_id: int):
    today = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d")
    async with aiosqlite.connect(get_db_path()) as db:
        # Update total counter
        await db.execute("UPDATE users SET circles_watched = circles_watched + 1 WHERE user_id = ?", (user_id,))

        # Update daily counter
        cursor = await db.execute("SELECT circles_watched_today, circles_watched_date FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        if row and row[1] == today:
            await db.execute("UPDATE users SET circles_watched_today = circles_watched_today + 1 WHERE user_id = ?", (user_id,))
        else:
            await db.execute("UPDATE users SET circles_watched_today = 1, circles_watched_date = ? WHERE user_id = ?", (today, user_id))

        await db.commit()

        # Check daily task progress for view_circles (no callback_query - background)
        await check_task_progress(user_id, "view_circles")

        cursor = await db.execute(
            "SELECT circles_watched, referred_by, pending_referrer, channel_subscribed FROM users WHERE user_id = ?",
            (user_id,))
        result = await cursor.fetchone()
        if not result:
            return

        circles_watched, referred_by, pending_referrer, channel_subscribed = result

        # Process referral when circles_watched reaches 10, channel is subscribed, and there's a pending referrer
        if circles_watched == 10 and pending_referrer and pending_referrer != 0:
            ref_id = pending_referrer
            await db.execute(
                "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
                (ref_id, user_id))
            await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (ref_id,))
            await db.commit()

            # Give referral bonus: 5 views
            await db.execute(
                "UPDATE users SET views_balance = views_balance + 5, ref_earned = ref_earned + 5, completed_count = completed_count + 1 WHERE user_id = ?",
                (ref_id,))
            await db.commit()

            # Check daily task progress for invite_refs (referrer) - no callback_query
            await check_task_progress(ref_id, "invite_refs")

            cursor = await db.execute("SELECT ref_notify, language FROM users WHERE user_id = ?", (ref_id,))
            ref_notify_result = await cursor.fetchone()
            if ref_notify_result and ref_notify_result[0]:
                await send_ref_bonus_notification(ref_id, ref_notify_result[1])

        # Also handle case where referral was already processed (referred_by is set)
        elif circles_watched == 10 and referred_by and referred_by != 0:
            await db.execute(
                "UPDATE users SET views_balance = views_balance + 5, ref_earned = ref_earned + 5, completed_count = completed_count + 1 WHERE user_id = ?",
                (referred_by,))
            await db.commit()

            # Check daily task progress for invite_refs (referrer) - no callback_query
            await check_task_progress(referred_by, "invite_refs")

            cursor = await db.execute("SELECT ref_notify, language FROM users WHERE user_id = ?", (referred_by,))
            ref_notify_result = await cursor.fetchone()
            if ref_notify_result and ref_notify_result[0]:
                await send_ref_bonus_notification(referred_by, ref_notify_result[1])


async def send_ref_bonus_notification(referrer_id: int, lang: str):
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["ref_bonus_btn_close"], callback_data=f"ref_notify_close_{referrer_id}", icon_custom_emoji_id="5774077015388852135"))

    text = f"<b>{TEXTS[lang]['ref_bonus_title']}</b>\n\n<b>{TEXTS[lang]['ref_bonus_text'].format(circle=EMOJI['circle'])}</b>"

    try:
        await bot.send_message(referrer_id, text, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception:
        pass


@dp.callback_query(F.data.startswith("ref_notify_disable_"))
async def ref_notify_disable_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    user_id = int(callback_query.data.split("_")[-1])
    if callback_query.from_user.id != user_id:
        await callback_query.answer(TEXTS[lang]["k_ne_vashe_uvedomlenie"], show_alert=True)
        return

    await set_user_pref(user_id, "ref_notify", 0)
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["ref_notify_disabled"])
    await callback_query.message.edit_text(
        f"<b>{TEXTS[lang]['ref_bonus_title']}</b>\n\n<b>{TEXTS[lang]['ref_bonus_text'].format(circle=EMOJI['circle'])}</b>\n\n<b>{TEXTS[lang]['ref_notify_disabled']}</b>",
        reply_markup=InlineKeyboardBuilder().row(
            InlineKeyboardButton(text=TEXTS[lang]["ref_notify_enabled"], callback_data=f"ref_notify_enable_{user_id}", icon_custom_emoji_id="5260325873688518261")
        ).as_markup(),
        parse_mode='HTML'
    )


@dp.callback_query(F.data.startswith("ref_notify_enable_"))
async def ref_notify_enable_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    user_id = int(callback_query.data.split("_")[-1])
    if callback_query.from_user.id != user_id:
        await callback_query.answer(TEXTS[lang]["k_ne_vashe_uvedomlenie"], show_alert=True)
        return

    await set_user_pref(user_id, "ref_notify", 1)
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["ref_notify_enabled"])
    await callback_query.message.edit_text(
        f"<b>{TEXTS[lang]['ref_bonus_title']}</b>\n\n<b>{TEXTS[lang]['ref_bonus_text'].format(circle=EMOJI['circle'])}</b>",
        reply_markup=InlineKeyboardBuilder().row(
            InlineKeyboardButton(text=TEXTS[lang]["ref_bonus_btn_disable"], callback_data=f"ref_notify_disable_{user_id}", icon_custom_emoji_id="5258267368877989660")
        ).as_markup(),
        parse_mode='HTML'
    )


@dp.callback_query(F.data.startswith("ref_notify_close_"))
async def ref_notify_close_callback(callback_query: CallbackQuery):
    user_id = int(callback_query.data.split("_")[-1])
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != user_id:
        await callback_query.answer(TEXTS[lang]["k_ne_vashe_uvedomlenie"], show_alert=True)
        return

    await callback_query.message.delete()


async def show_more_menu(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    lang_emoji_id = emoji_id('lang_ru') if prefs['language'] == 'ru' else emoji_id('lang_en')
    notify_emoji_id = "5260325873688518261" if prefs['notifications'] else "5258267368877989660"

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_feed"], callback_data="feed_settings", icon_custom_emoji_id='6030506650522096180', style='primary'))
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_lang"], callback_data="toggle_lang", icon_custom_emoji_id=lang_emoji_id),
        InlineKeyboardButton(text=TEXTS[lang]["btn_notify"], callback_data="toggle_notify", icon_custom_emoji_id=notify_emoji_id),
    )
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_support"], url="https://t.me/HETHETHETHETHETHETHETHETHET", icon_custom_emoji_id="6032994772321309200"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_rules"], callback_data="rules_faq", icon_custom_emoji_id="5258328383183396223"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))

    await callback_query.message.edit_text(
        f"<b>{TEXTS[lang]['more_title']}</b>",
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )


@dp.callback_query(F.data.in_(["lang_ru", "lang_en"]))
async def language_select_callback(callback_query: CallbackQuery):
    new_lang = 'ru' if callback_query.data == "lang_ru" else 'en'
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    user_id = callback_query.from_user.id

    await set_user_pref(user_id, "language", new_lang)
    await set_user_pref(user_id, "is_new", 0)

    # Update first_name and username (DO NOT clear lang_msg_id here — edit_active_message will handle it)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET first_name = ?, username = ? WHERE user_id = ?",
            (callback_query.from_user.first_name or '', callback_query.from_user.username or '', user_id)
        )
        await db.commit()

    await callback_query.answer(TEXTS[new_lang]["lang_ru"] if new_lang == 'ru' else TEXTS[new_lang]["lang_en"])

    prefs = await get_user_prefs(user_id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], new_lang)

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[new_lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_daily_tasks"], callback_data="daily_tasks", icon_custom_emoji_id="5938492039971737551")
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[new_lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = (TEXTS[lang]["k_b_p0_b"].format(p0=TEXTS[new_lang]['main_title'].format(emoji_circles_18=EMOJI['circles_18']), p1=await get_coins_balance(user_id), p2=EMOJI['coin'], p3=await get_views_balance(user_id), p4=EMOJI['circle'], p5=TEXTS[new_lang]['feed_label'], p6=feed_emoji, p7=feed_label))

    await edit_active_message(callback_query.message, text, keyboard, parse_mode='HTML')


@dp.callback_query(F.data == "check_subscription")
async def check_subscription_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    if not await check_sponsors_subscribed(callback_query.from_user.id):
        await callback_query.answer(TEXTS[lang]["sub_not_done"], show_alert=True)
        return

    # Mark channel as subscribed for referral tracking
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET channel_subscribed = 1 WHERE user_id = ?",
            (callback_query.from_user.id,))
        await db.commit()

    # If user has pending referrer and has watched 5 circles, process referral now
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT pending_referrer, circles_watched FROM users WHERE user_id = ?",
            (callback_query.from_user.id,))
        result = await cursor.fetchone()
        if result and result[0] and result[1] >= 5:
            ref_id = result[0]
            await db.execute(
                "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
                (ref_id, callback_query.from_user.id))
            await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (ref_id,))
            await db.commit()

    prefs = await get_user_prefs(callback_query.from_user.id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", icon_custom_emoji_id=emoji_id('tab_tasks'))
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = (TEXTS[lang]["k_b_p0_b"].format(p0=TEXTS[lang]['main_title'].format(emoji_circles_18=EMOJI['circles_18']), p1=await get_coins_balance(callback_query.from_user.id), p2=EMOJI['coin'], p3=await get_views_balance(callback_query.from_user.id), p4=EMOJI['circle'], p5=TEXTS[lang]['feed_label'], p6=feed_emoji, p7=feed_label))

    await edit_active_message(callback_query.message, text, keyboard, parse_mode='HTML')

@dp.callback_query(F.data == "feed_settings")
async def feed_settings_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)
    current_feed = prefs['feed_type']

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=f"{TEXTS[lang]['feed_girl_btn']}", callback_data="feed_girl", icon_custom_emoji_id="5834515786588229330", style="primary" if current_feed == 'girl' else None),
        InlineKeyboardButton(text=f"{TEXTS[lang]['feed_any_btn']}", callback_data="feed_any", icon_custom_emoji_id="6032609071373226027", style="primary" if current_feed == 'any' else None),
        InlineKeyboardButton(text=f"{TEXTS[lang]['feed_boy_btn']}", callback_data="feed_boy", icon_custom_emoji_id="6039789346159070623", style="primary" if current_feed == 'boy' else None),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="more", icon_custom_emoji_id="5258236805890710909"))

    await callback_query.message.edit_text(
        f"<b>{TEXTS[lang]['feed_settings_title']}</b>\n\n<b>{TEXTS[lang]['feed_current'].format(emoji=feed_emoji, label=feed_label)}</b>\n<b><blockquote>{TEXTS[lang]['feed_choose']}</blockquote></b>",
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )

@dp.callback_query(F.data.in_(["feed_girl", "feed_any", "feed_boy"]))
async def feed_type_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.data == "feed_boy":
        await callback_query.answer(TEXTS[lang]["k_vremenno_nedostupno"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    feed_map = {"feed_girl": "girl", "feed_any": "any", "feed_boy": "boy"}
    await set_user_pref(callback_query.from_user.id, "feed_type", feed_map[callback_query.data])
    await callback_query.answer(TEXTS[(await get_user_prefs(callback_query.from_user.id))['language']]["feed_labels"][feed_map[callback_query.data]])
    await feed_settings_callback(callback_query)

@dp.callback_query(F.data == "toggle_lang")
async def toggle_lang_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    prefs = await get_user_prefs(callback_query.from_user.id)
    new_lang = 'en' if prefs['language'] == 'ru' else 'ru'
    await set_user_pref(callback_query.from_user.id, "language", new_lang)
    await callback_query.answer(TEXTS[new_lang]["lang_en"] if new_lang == 'en' else TEXTS[new_lang]["lang_ru"])
    await show_more_menu(callback_query)

@dp.callback_query(F.data == "toggle_notify")
async def toggle_notify_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    new_notify = 0 if prefs['notifications'] else 1
    await set_user_pref(callback_query.from_user.id, "notifications", new_notify)
    lang = prefs['language']
    await callback_query.answer(TEXTS[lang]["notify_on_text"] if new_notify == 1 else TEXTS[lang]["notify_off_text"])
    await show_more_menu(callback_query)

@dp.callback_query(F.data == "rules_faq")
async def rules_faq_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_read_faq"], callback_data="read_faq", icon_custom_emoji_id="5258328383183396223"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="more", icon_custom_emoji_id="5258236805890710909"))

    rules = TEXTS[lang]["rules_list"]
    text = (
        f"<b>{EMOJI['rules']} {TEXTS[lang]['rules_title']}</b>\n\n"
        + "\n".join(f"<b>• {r}</b>" for r in rules) + "\n\n"
        f"<b>{TEXTS[lang]['rules_warning']}</b>\n\n"
        f"<b>{TEXTS[lang]['rules_agreement']}</b>"
    )
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML', disable_web_page_preview=True)

@dp.callback_query(F.data == "read_faq")
async def read_faq_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_read_rules"], callback_data="rules_faq", icon_custom_emoji_id="5258328383183396223"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="more", icon_custom_emoji_id="5258236805890710909"))

    t = TEXTS[lang]
    text = (
        f"<b>{t['faq_title']}</b>\n\n"
        f"<b>{t['faq_q1']}</b>\n<blockquote>{t['faq_a1']}</blockquote>\n\n"
        f"<b>{t['faq_q2']}</b>\n<blockquote>{t['faq_a2']}</blockquote>\n\n"
        f"<b>{t['faq_q3']}</b>\n<blockquote>{t['faq_a3']}</blockquote>\n\n"
        f"<b>{t['faq_q4']}</b>\n<blockquote>{t['faq_a4']}</blockquote>\n\n"
        f"<b>{t['faq_q5']}</b>\n<blockquote>{t['faq_a5']}</blockquote>\n\n"
        f"<b>{t['faq_q6']}</b>\n<blockquote>{t['faq_a6']}</blockquote>\n\n"
        f"<b>{t['faq_q7']}</b>\n<blockquote>{t['faq_a7']}</blockquote>\n\n"
        f"<b>{t['faq_q8']}</b>\n<blockquote>{t['faq_a8']}</blockquote>\n\n"
        f"<b>{t['faq_q9']}</b>\n<blockquote>{t['faq_a9']}</blockquote>\n\n"
        f"<b>{t['faq_q10']}</b>\n<blockquote>{t['faq_a10']}</blockquote>\n\n"
        f"<b>{t['faq_q11']}</b>\n<blockquote>{t['faq_a11']}</blockquote>\n\n"
        f"<b>{t['faq_q13']}</b>\n<blockquote>{t['faq_a13']}</blockquote>\n\n"
        f"<b>{t['faq_q14']}</b>\n<blockquote>{t['faq_a14']}</blockquote>\n\n"
        f"<b>{t['faq_q15']}</b>\n<blockquote>{t['faq_a15']}</blockquote>\n\n"
    )
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')




# ============================================================
# FSM Handlers for Author Profile Creation
# ============================================================

@dp.callback_query(F.data == "start_author_setup")
async def start_author_setup(callback_query: CallbackQuery, state: FSMContext):
    """Start the author profile creation - Step 1: Photo"""
    await state.clear()
    await state.set_state(AuthorProfileStates.waiting_photo)

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_photo_prompt"]
    msg = await callback_query.message.edit_text(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
    await state.update_data(photo_prompt_msg_id=msg.message_id)
    await callback_query.answer()


async def show_author_profile_screen(callback_query: CallbackQuery, state: FSMContext = None, show_save: bool = True):
    """Show author profile screen (setup or approved)"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    profile = await get_user_profile(callback_query.from_user.id)
    is_approved = profile.get('is_author_approved', 0)

    if is_approved == 2:
        # Profile under review - show pending status with menu button
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

        # Get profile data for display
        clickable_name = get_clickable_name(callback_query.from_user.id, callback_query.from_user.first_name, callback_query.from_user.username)
        gender = profile.get('profile_gender', '')
        gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
        gender_text = (TEXTS[lang]["k_devushka"] if gender == "girl" else TEXTS[lang]["k_paren"] if gender == "boy" else TEXTS[lang]["k_ne_ukazano"])
        total_circles = profile.get('total_circles', 0)
        total_likes = profile.get('total_likes', 0)
        total_dislikes = profile.get('total_dislikes', 0)
        circle_price = profile.get('circle_price', 0)
        dm_price = profile.get('dm_price', 0)
        profile_purchases = profile.get('profile_purchases', 0)

        dm_text = f"{dm_price} ✦" if dm_price else TEXTS[lang]["k_ne_prodaetsya"]

        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

        display_desc = html.escape(profile.get('profile_desc', '')) or TEXTS[lang]["k_net_opisaniya"]
        text = (
            TEXTS[lang]["k_b_p0_p1_5"].format(p0=gender_emoji, p1=gender_text, p2=EMOJI['girl_emoji'], p3=display_desc, p4=EMOJI['rating'], p5=EMOJI['like'], p6=total_likes, p7=EMOJI['dislike'], p8=total_dislikes, p9=EMOJI['circle'], p10=total_circles, p11=EMOJI['profile'], p12=circle_price, p13=EMOJI['coin'], p14=EMOJI['dm_label'], p15=dm_text, p16=EMOJI['purchases'], p17=profile_purchases)
        )
        await safe_edit_message(callback_query, text, kb)
        await callback_query.answer(TEXTS[lang]["profile_pending"], show_alert=True)
        return

    if is_approved != 1:
        # No profile or rejected - show setup screen
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_agree"], callback_data="start_author_setup", icon_custom_emoji_id="6032693626394382504", style="primary"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))

        text = TEXTS[lang]["author_profile_text"].format(
            emoji_profile=EMOJI["profile"],
            emoji_18=EMOJI["emoji_18"],
            emoji_question=EMOJI["emoji_question"],
            emoji_money=EMOJI["emoji_money"],
            emoji_star=EMOJI["emoji_star"],
            emoji_card=EMOJI["emoji_card"],
            emoji_crypto=EMOJI["emoji_crypto"],
            emoji_crypto_usdt=EMOJI["emoji_crypto_usdt"],
            coin=EMOJI["coin"]
        )
        await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
        return

    # Profile approved - show full author profile using unified function
    await show_author_profile_unified(callback_query, state=state, show_save=show_save, from_edit=False)
    return


async def send_author_profile(user_id: int):
    """Send fresh author profile message (not edit)"""
    try:
        prefs = await get_user_prefs(user_id)
        lang = prefs['language']
        profile = await get_user_profile(user_id)
        is_approved = profile.get('is_author_approved', 0)

        if is_approved != 1:
            return

        # Check for pending profile changes to show save/cancel
        has_pending = bool(profile.get('pending_profile_photo', '') or profile.get('pending_profile_desc', ''))

        # Use unified function data
        data = await get_author_profile_data(user_id)
        kb = build_author_profile_kb(data, show_save=has_pending, from_edit=False)
        text = build_author_profile_text(data, lang=lang)

        if data['display_photo']:
            await bot.send_photo(user_id, data['display_photo'], caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
        else:
            await bot.send_message(user_id, text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    except Exception as e:
        print(f"Error in send_author_profile: {e}")


@dp.callback_query(F.data == "cancel_author_setup")
async def cancel_author_setup(callback_query: CallbackQuery, state: FSMContext):
    """Cancel author profile setup - return to regular profile"""
    await state.clear()
    # Show regular profile by editing current message (no delete -> no duplicate)
    await profile_callback(callback_query)


@dp.message(AuthorProfileStates.waiting_photo, F.photo)
async def process_author_photo(message: Message, state: FSMContext):
    """Step 1: Receive photo, ask for description"""
    photo_file_id = message.photo[-1].file_id
    await state.update_data(profile_photo=photo_file_id)
    await state.set_state(AuthorProfileStates.waiting_description)

    # Delete user's photo message
    try:
        await message.delete()
    except:
        pass

    prefs = await get_user_prefs(message.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_desc_prompt"]
    # Edit the main message (photo prompt) to show description prompt
    data = await state.get_data()
    prompt_msg_id = data.get('photo_prompt_msg_id')
    if prompt_msg_id:
        try:
            # Use bot.edit_message_text directly since we're in a message handler (not callback)
            msg = await bot.edit_message_text(
                chat_id=message.from_user.id,
                message_id=prompt_msg_id,
                text=f"<b>{TEXTS[lang]['author_desc_prompt']}</b>",
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
            await state.update_data(desc_prompt_msg_id=msg.message_id)
        except:
            msg = await message.answer(f"<b>{TEXTS[lang]['author_desc_prompt']}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
            await state.update_data(desc_prompt_msg_id=msg.message_id)


@dp.message(AuthorProfileStates.waiting_description, F.text)
async def process_author_description(message: Message, state: FSMContext):
    """Step 2: Receive description, ask for gender"""
    desc = message.text.strip()
    if desc == "-":
        desc = ""
    await state.update_data(profile_desc=desc)
    await state.set_state(AuthorProfileStates.waiting_gender)

    # Delete user's message
    try:
        await message.delete()
    except:
        pass

    prefs = await get_user_prefs(message.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_girl"], callback_data="gender_girl", icon_custom_emoji_id="5834515786588229330"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_boy"], callback_data="gender_boy", icon_custom_emoji_id="6039789346159070623"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_gender_prompt"]
    # Edit the main message (description prompt) to show gender prompt
    data = await state.get_data()
    prompt_msg_id = data.get('desc_prompt_msg_id')
    if prompt_msg_id:
        try:
            await bot.edit_message_text(
                chat_id=message.from_user.id,
                message_id=prompt_msg_id,
                text=f"<b>{text}</b>",
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
        except:
            await message.answer(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.callback_query(F.data.in_(["gender_girl", "gender_boy"]), AuthorProfileStates.waiting_gender)
async def process_author_gender(callback_query: CallbackQuery, state: FSMContext):
    """Step 3: Receive gender, ask for circle price"""
    gender = "girl" if callback_query.data == "gender_girl" else "boy"
    await state.update_data(profile_gender=gender)
    await state.set_state(AuthorProfileStates.waiting_circle_price)

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["price_30"], callback_data="circle_price_30"),
        InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="circle_price_50"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_circle_price_prompt"].format(coin=EMOJI["coin"])
    msg = await safe_edit_message(callback_query, text, kb, parse_mode='HTML', photo=None, return_msg=True)
    await state.update_data(circle_price_prompt_msg_id=msg.message_id)
    await callback_query.answer()


@dp.callback_query(F.data.in_(["circle_price_30", "circle_price_50"]), AuthorProfileStates.waiting_circle_price)
async def process_author_circle_price(callback_query: CallbackQuery, state: FSMContext):
    """Step 4: Receive circle price, ask about DM"""
    price = 30 if callback_query.data == "circle_price_30" else 50
    await state.update_data(circle_price=price)

    # Update circle price in database
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET circle_price = ? WHERE user_id = ?", (price, callback_query.from_user.id))
        await db.commit()

    await state.set_state(AuthorProfileStates.waiting_dm_price)

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_sell_dm_yes"], callback_data="sell_dm_yes"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_sell_dm_no"], callback_data="sell_dm_no"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_dm_prompt"]
    msg = await safe_edit_message(callback_query, text, kb, parse_mode='HTML', photo=None, return_msg=True)
    await state.update_data(dm_price_prompt_msg_id=msg.message_id)
    await callback_query.answer()


@dp.callback_query(F.data == "sell_dm_no", AuthorProfileStates.waiting_dm_price)
async def process_author_no_dm(callback_query: CallbackQuery, state: FSMContext):
    """User chose not to sell DM - submit application"""
    await state.update_data(dm_price=0)

    # Edit current message to show success
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

    text = TEXTS[lang]["author_submitted"]
    await safe_edit_message(callback_query, f"<b>{text}</b>", kb, parse_mode='HTML', photo=None)

    # Submit application in background
    await submit_author_application(callback_query, state)
    await callback_query.answer()


@dp.callback_query(F.data == "sell_dm_yes_confirm", AuthorProfileStates.waiting_dm_price)
async def process_author_yes_dm_confirm(callback_query: CallbackQuery, state: FSMContext):
    """User confirmed selling DM - show price buttons"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="dm_price_50"),
        InlineKeyboardButton(text=TEXTS[lang]["price_100"], callback_data="dm_price_100"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_dm_price_prompt"]
    msg = await safe_edit_message(callback_query, text, kb, parse_mode='HTML', photo=None, return_msg=True)
    await state.update_data(dm_price_prompt_msg_id=msg.message_id)
    await callback_query.answer()


@dp.callback_query(F.data == "sell_dm_yes", AuthorProfileStates.waiting_dm_price)
async def process_author_yes_dm(callback_query: CallbackQuery, state: FSMContext):
    """User chose to sell DM - show price buttons"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="dm_price_50"),
        InlineKeyboardButton(text=TEXTS[lang]["price_100"], callback_data="dm_price_100"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_dm_price_prompt"]
    msg = await safe_edit_message(callback_query, text, kb, parse_mode='HTML', photo=None, return_msg=True)
    await state.update_data(dm_price_prompt_msg_id=msg.message_id)
    await callback_query.answer()


@dp.callback_query(F.data.in_(["dm_price_50", "dm_price_100"]), AuthorProfileStates.waiting_dm_price)
async def process_author_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Step 5: Receive DM price, submit application"""
    price = 50 if callback_query.data == "dm_price_50" else 100
    await state.update_data(dm_price=price)

    # Instead of submit_author_application which sends new message, edit current
    data = await state.get_data()
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

    text = TEXTS[lang]["author_submitted"]
    await safe_edit_message(callback_query, f"<b>{text}</b>", kb, parse_mode='HTML', photo=None)

    # Submit application in background
    await submit_author_application(callback_query, state)
    await callback_query.answer()


@dp.message(AuthorProfileStates.waiting_circle_price, F.text)
async def process_author_circle_price_text(message: Message, state: FSMContext):
    """Manual circle price input during initial setup"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    # Delete user's message regardless of input validity
    try:
        await message.delete()
    except:
        pass

    data = await state.get_data()
    prompt_msg_id = data.get('circle_price_prompt_msg_id')

    try:
        price = int(message.text.strip())
        if price < 30 or price > 1000:
            raise ValueError
    except ValueError:
        # Invalid input - show error by editing the prompt message with "Отменить" button
        if prompt_msg_id:
            try:
                kb = InlineKeyboardBuilder()
                kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_otmenit"], callback_data="cancel_author_setup"))
                await bot.edit_message_text(
                    chat_id=user_id,
                    message_id=prompt_msg_id,
                    text=TEXTS[lang]["invalid_input_price_30_1000"],
                    reply_markup=kb.as_markup(),
                    parse_mode='HTML'
                )
            except:
                pass
        return

    # Delete user's message
    try:
        await message.delete()
    except:
        pass

    # Valid price - continue
    await state.update_data(circle_price=price)
    await state.set_state(AuthorProfileStates.waiting_dm_price)

    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_sell_dm_yes"], callback_data="sell_dm_yes"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_sell_dm_no"], callback_data="sell_dm_no"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))

    text = TEXTS[lang]["author_dm_prompt"]
    # Edit the prompt message instead of deleting and sending new
    if prompt_msg_id:
        try:
            msg = await bot.edit_message_text(
                chat_id=user_id,
                message_id=prompt_msg_id,
                text=f"<b>{text}</b>",
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
            await state.update_data(dm_price_prompt_msg_id=msg.message_id)
        except:
            # Fallback: send new message
            await message.answer(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.message(AuthorProfileStates.waiting_dm_price, F.text)
async def process_author_dm_price_text(message: Message, state: FSMContext):
    """Manual DM price input during initial setup"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    # Delete user's message regardless of input validity
    try:
        await message.delete()
    except:
        pass

    data = await state.get_data()
    prompt_msg_id = data.get('dm_price_prompt_msg_id')

    try:
        price = int(message.text.strip())
        if price < 50 or price > 1000:
            raise ValueError
    except ValueError:
        # Invalid input - show error by editing the prompt message with "Отменить" button
        if prompt_msg_id:
            try:
                kb = InlineKeyboardBuilder()
                kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_otmenit"], callback_data="cancel_author_setup"))
                await bot.edit_message_text(
                    chat_id=user_id,
                    message_id=prompt_msg_id,
                    text=TEXTS[lang]["invalid_input_price_50_1000"],
                    reply_markup=kb.as_markup(),
                    parse_mode='HTML'
                )
            except:
                pass
        return

    await state.update_data(dm_price=price)

    # Delete the DM price prompt message, then submit sends the new "submitted" message
    if prompt_msg_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=prompt_msg_id)
        except:
            pass

    await submit_author_application(message, state)


async def submit_author_application(event: CallbackQuery | Message, state: FSMContext):
    """Submit the author application to admin for moderation"""
    data = await state.get_data()
    user_id = event.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    # Determine if event is callback_query or message
    is_callback = isinstance(event, CallbackQuery)

    # Save application to database
    photo_file_id = data.get('profile_photo', '') or ''
    try:
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                """INSERT INTO author_applications 
                   (user_id, photo_file_id, description, gender, circle_price, dm_price, status)
                   VALUES (?, ?, ?, ?, ?, ?, 2)""",
                (user_id, photo_file_id, data.get('profile_desc', ''),
                 data.get('profile_gender'), data.get('circle_price'), data.get('dm_price', 0))
            )
            await db.commit()
    except Exception as e:
        print(f"Error saving author application: {e}")
        # Notify admin of error
        try:
            await bot.send_message(ADMIN_ID, TEXTS['ru']["admin_save_error"].format(emoji_check_close=EMOJI['check_close'], user_id=user_id, e=e), parse_mode='HTML')
        except:
            pass
        # Notify user
        try:
            await event.answer(TEXTS[lang]["application_submit_error"], show_alert=True)
        except:
            pass
        return

    # Update user status to pending
    try:
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET is_author_approved = 2 WHERE user_id = ?", (user_id,))
            await db.commit()
    except Exception as e:
        print(f"Error updating user author status: {e}")

    # Notify admin
    try:
        await notify_admin_new_author_application(event)
    except Exception as e:
        print(f"Error notifying admin: {e}")
        try:
            await bot.send_message(ADMIN_ID, TEXTS['ru']["admin_notify_error"].format(emoji_check_close=EMOJI['check_close'], user_id=user_id, e=e), parse_mode='HTML')
        except:
            pass

    await state.clear()

    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_menyu"]), callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

    text = TEXTS[lang]["author_submitted"]
    if is_callback:
        try:
            await event.message.edit_text(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        except:
            await event.answer(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
    else:
        try:
            await event.answer(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        except:
            pass


async def notify_admin_new_author_application(event: CallbackQuery | Message):
    """Send new author application to admin"""
    is_callback = isinstance(event, CallbackQuery)
    lang = (await get_user_prefs(event.from_user.id))['language']
    user_id = event.from_user.id

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT id, user_id, photo_file_id, description, gender, circle_price, dm_price FROM author_applications WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,))
        app = await cursor.fetchone()

        # Get extended user stats
        cursor = await db.execute(
            "SELECT coins_balance, views_balance, author_balance, viewed_circles, viewed_authors, ref_earned, invited_count, completed_count, premium_tier, premium_until, total_circles, total_likes, total_dislikes, profile_views FROM users WHERE user_id = ?",
            (user_id,))
        user_stats = await cursor.fetchone()

        # Get transaction stats
        cursor = await db.execute(
            "SELECT SUM(amount) FROM transactions WHERE user_id = ? AND type IN ('balance_topup', 'premium_purchase')",
            (user_id,))
        total_spent = await cursor.fetchone()
        total_spent_rub = (total_spent[0] or 0) / 2

        # Ref earnings in rubles
        ref_earned_rub = (user_stats[3] or 0) / 2 if user_stats else 0

        # Premium purchases in rubles
        cursor = await db.execute(
            "SELECT SUM(amount) FROM transactions WHERE user_id = ? AND type = 'premium_purchase'",
            (user_id,))
        premium_spent = await cursor.fetchone()
        premium_spent_rub = (premium_spent[0] or 0) / 2 if premium_spent else 0

        # Balance topups in rubles
        cursor = await db.execute(
            "SELECT SUM(amount) FROM transactions WHERE user_id = ? AND type = 'balance_topup'",
            (user_id,))
        balance_topups = await cursor.fetchone()
        balance_topups_rub = (balance_topups[0] or 0) / 2 if balance_topups else 0

    if not app:
        return

    app_id, uid, photo_id, desc, gender, c_price, dm_price = app

    # Get applicant info from DB (event.from_user is the admin, not the applicant)
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT first_name, username FROM users WHERE user_id = ?", (user_id,))
        urow = await cursor.fetchone()
    first_name = (urow[0] if urow else '') or str(user_id)
    username = urow[1] if urow else None
    clickable_name = f'<a href="https://t.me/{username}">{first_name}</a>' if username else f'<a href="tg://user?id={user_id}">{first_name}</a>'
    username_display = f"@{username}" if username else TEXTS[lang]["k_net"]

    coins_balance = user_stats[0] if user_stats else 0
    views_balance = user_stats[1] if user_stats else 0
    author_balance = user_stats[2] if user_stats else 0
    viewed_circles = user_stats[3] if user_stats else 0
    viewed_authors = user_stats[4] if user_stats else 0
    ref_earned = user_stats[5] if user_stats else 0
    invited_count = user_stats[6] if user_stats else 0
    completed_count = user_stats[7] if user_stats else 0
    premium_tier = user_stats[8] if user_stats else ''
    premium_until = user_stats[9] if user_stats else ''
    total_circles = user_stats[10] if user_stats else 0
    total_likes = user_stats[11] if user_stats else 0
    total_dislikes = user_stats[12] if user_stats else 0
    profile_views = user_stats[13] if user_stats else 0

    gender_text = (TEXTS[lang]["k_devushka"] if gender == "girl" else TEXTS[lang]["k_paren"])
    dm_text = f"{dm_price:,} 🪙" if dm_price else TEXTS[lang]["k_ne_prodavat"]

    # Premium status
    premium_emoji, premium_text = format_premium(premium_until, 'ru', premium_tier)
    premium_line = f"{premium_text}" if premium_tier else TEXTS[lang]["k_b_net_b"]

    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Profile section (compact for photo caption limit 1024 chars)
    prof_rows = [
        fmt_row(TEXTS[lang]["k_polzovatel"], clickable_name),
        fmt_row(TEXTS[lang]["k_yuzerneym"], username_display),
        fmt_row("ID:", f"<code>{uid}</code>"),
        fmt_row(TEXTS[lang]["k_premium"], premium_line.replace("<b>", "").replace("</b>", "")),
        fmt_row(TEXTS[lang]["k_pol"], gender_text),
        fmt_row(TEXTS[lang]["k_cena_kruzhkov"], f"{c_price:,} 🪙"),
        fmt_row(TEXTS[lang]["k_cena_lichki"], dm_text),
        fmt_row(TEXTS[lang]["k_opisanie"], f"<i>{desc or TEXTS[lang]["k_net_2"]}</i>"),
    ]
    sec_prof = fmt_section(TEXTS[lang]["k_anketa"], prof_rows)

    # Ultra-compact for photo caption (1024 char limit)
    text = TEXTS[lang]["k_b_novaya_zayavka"].format(p0=sec_prof)

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_odobrit"]), callback_data=f"approve_author_{app_id}", style="success"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otklonit"]), callback_data=f"reject_author_{app_id}", style="danger"),
    )

    # Validate photo_id before sending - send with caption (must fit 1024 chars)
    if photo_id and isinstance(photo_id, str) and photo_id.strip():
        if "<table" in text:
            await bot.send_photo(ADMIN_ID, photo_id, reply_markup=kb.as_markup())
            await bot.send_rich_message(ADMIN_ID, InputRichMessage(html=text), reply_markup=kb.as_markup())
        else:
            try:
                await bot.send_photo(ADMIN_ID, photo_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
            except Exception as e:
                print(f"Failed to send photo to admin: {e}")
                await bot.send_message(ADMIN_ID, text, reply_markup=kb.as_markup(), parse_mode='HTML')
    else:
        await bot.send_message(ADMIN_ID, text, reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.callback_query(F.data.startswith("approve_author_"))
async def approve_author_application(callback_query: CallbackQuery):
    """Admin approves author application"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_prav"], show_alert=True)
        return

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    app_id = int(callback_query.data.split("_")[-1])

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT user_id, photo_file_id, description, gender, circle_price, dm_price FROM author_applications WHERE id = ?", (app_id,))
        app = await cursor.fetchone()
        if not app:
            await callback_query.answer(TEXTS[lang]["application_not_found"], show_alert=True)
            return

        user_id, photo_id, desc, gender, c_price, dm_price = app

        # Update application status
        await db.execute("UPDATE author_applications SET status = 0, admin_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (ADMIN_ID, app_id))

        # Update user as approved author
        await db.execute("""UPDATE users SET is_author_approved = 1, profile_photo = ?, profile_desc = ?, profile_gender = ?, circle_price = ?, dm_price = ? WHERE user_id = ?""",
                        (photo_id, desc, gender, c_price, dm_price, user_id))
        await db.commit()

    # Notify user
    try:
        prefs = await get_user_prefs(user_id)
        lang = prefs['language']
        await bot.send_message(
            user_id,
            TEXTS[lang]["application_approved"],
            reply_markup=InlineKeyboardBuilder().row(
                InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zakryt_2"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231")
            ).as_markup(),
            parse_mode='HTML'
        )
    except:
        pass

    # Update admin message - keep info and style, change only buttons to show status
    try:
        await callback_query.message.edit_reply_markup(
            reply_markup=InlineKeyboardBuilder().row(
                InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["approved"]), callback_data="noop", style="success")
            ).as_markup()
        )
    except:
        pass
    await callback_query.answer(TEXTS[lang]["approved"])


@dp.callback_query(F.data.startswith("reject_author_"))
async def reject_author_application(callback_query: CallbackQuery):
    """Admin rejects author application"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_prav"], show_alert=True)
        return

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    app_id = int(callback_query.data.split("_")[-1])

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT user_id FROM author_applications WHERE id = ?", (app_id,))
        app = await cursor.fetchone()
        if not app:
            await callback_query.answer(TEXTS[lang]["application_not_found"], show_alert=True)
            return
        user_id = app[0]
        await db.execute("UPDATE author_applications SET status = 1, admin_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (ADMIN_ID, app_id))
        await db.execute("UPDATE users SET is_author_approved = 0 WHERE user_id = ?", (user_id,))
        await db.commit()

    try:
        prefs = await get_user_prefs(user_id)
        lang = prefs['language']

        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["btn_agree"]), callback_data="start_author_setup"))
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["btn_close"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

        await bot.send_message(user_id, TEXTS[lang]["application_rejected"], reply_markup=kb.as_markup(), parse_mode='HTML')
    except:
        pass

    # Update admin message - keep info and style, change only buttons to show status
    try:
        await callback_query.message.edit_reply_markup(
            reply_markup=InlineKeyboardBuilder().row(
                InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["rejected"]), callback_data="noop", style="danger")
            ).as_markup()
        )
    except:
        pass
    await callback_query.answer(TEXTS[lang]["rejected"])


@dp.callback_query(F.data == "close_message")
async def close_message_callback(callback_query: CallbackQuery):
    """Close message"""
    await callback_query.message.delete()


@dp.callback_query(F.data.startswith("check_close_"))
async def check_close_callback(callback_query: CallbackQuery):
    """Close check result + delete the user's /start check_... message"""
    try:
        start_msg_id = int(callback_query.data.rsplit("_", 1)[-1])
        await bot.delete_message(chat_id=callback_query.from_user.id, message_id=start_msg_id)
    except Exception:
        pass
    await callback_query.message.delete()


@dp.callback_query(F.data == "close_with_circle")
async def close_with_circle_callback(callback_query: CallbackQuery):
    """Close message and delete previous circle message"""
    chat_id = callback_query.message.chat.id
    # Try to find and delete the previous message (the circle)
    prev_msg_id = callback_query.message.message_id - 1
    try:
        await bot.delete_message(chat_id, prev_msg_id)
    except:
        pass
    # Delete the limit message
    await callback_query.message.delete()


# ============================================================
# Circle Approval & Like/Dislike Handlers
# ============================================================

@dp.message(F.video_note)
async def handle_author_circle(message: Message):
    """Handle video note (circle) from author - show moderation buttons"""
    user_id = message.from_user.id
    profile = await get_user_profile(user_id)

    is_approved = profile.get('is_author_approved', 0)
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    if is_approved == 2:
        await message.answer(TEXTS[lang]["profile_pending_circles"], parse_mode='HTML')
        return

    if is_approved != 1:
        await message.answer(TEXTS[lang]["no_approved_profile_circles"], parse_mode='HTML')
        return

    # Check pending circles limit (max 5 on moderation at once) - TEMPORARILY DISABLED
    # async with aiosqlite.connect(get_db_path()) as db:
    #     cursor = await db.execute("SELECT COUNT(*) FROM circles WHERE author_id = ? AND status IN (2, 3)", (user_id,))
    #     pending_count = (await cursor.fetchone())[0]
    # if pending_count >= 5:
    #     kb = InlineKeyboardBuilder()
    #     kb.row(InlineKeyboardButton(text="Закрыть", callback_data="close_with_circle", icon_custom_emoji_id="5260342697075416641"))
    #     await message.answer(
    #         f"<b>Максимум 5 кружков одновременно\n\n"
    #         f"Дождитесь решения</b>",
    #         reply_markup=kb.as_markup(),
    #         parse_mode='HTML')
    #     return

    file_id = message.video_note.file_id

    # Record in media_log_sent immediately to prevent duplicates in log channel
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO media_log_sent (file_id) VALUES (?)",
            (file_id,)
        )
        await db.commit()

    # Delete user's original message (can't add buttons to user messages)
    try:
        await message.delete()
    except:
        pass

    # Create draft in circles table (status=3 for draft, before moderation)
    circle_id = str(uuid.uuid4())
    filename = f"{uuid.uuid4().hex}.mp4"

    # Save to circles table (draft status=3) with original file_id for proper video_note sending
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO circles (id, author_id, filename, cached_file_id, status) VALUES (?, ?, ?, ?, ?)""",
            (circle_id, user_id, filename, message.video_note.file_id, 3)
        )
        await db.commit()

    # Attach moderation buttons directly to the video note
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_otpravit_na_moderaciyu"], callback_data=f"submit_circle_{circle_id}", style="success"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_otmenit"], callback_data=f"cancel_circle_{circle_id}", style="danger"))

    try:
        await bot.send_video_note(
            chat_id=user_id,
            video_note=message.video_note.file_id,
            reply_markup=kb.as_markup()
        )
    except Exception as e:
        print(f"Error sending video note with buttons: {e}")


@dp.callback_query(F.data.startswith("submit_circle_"))
async def submit_circle_callback(callback_query: CallbackQuery):
    """Submit circle for moderation"""
    circle_id = callback_query.data.replace("submit_circle_", "")
    user_id = callback_query.from_user.id
    profile = await get_user_profile(user_id)
    lang = (await get_user_prefs(user_id))['language']

    if profile.get('is_author_approved') != 1:
        await callback_query.answer(TEXTS[lang]["no_approved_profile_circles_alert"], show_alert=True)
        return

    async with aiosqlite.connect(get_db_path()) as db:
        # Update draft to pending (status 2) - submitted for moderation
        await db.execute("UPDATE circles SET status = 2 WHERE id = ?", (circle_id,))
        await db.execute("UPDATE users SET pending_circles = pending_circles + 1 WHERE user_id = ?", (user_id,))
        await db.commit()

    # Delete circle with buttons
    try:
        await callback_query.message.delete()
    except:
        pass

    # Send the circle itself with approve/reject buttons to admin (author info is in the media log channel)
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT filename, cached_file_id FROM circles WHERE id = ?", (circle_id,))
        row = await cursor.fetchone()
        if row:
            filename, cached_file_id = row
        else:
            filename, cached_file_id = None, None

    if not filename:
        await callback_query.answer(TEXTS[lang]["k_oshibka"], show_alert=True)
        return

    admin_kb = InlineKeyboardBuilder()
    admin_kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_odobrit_2"]), callback_data=f"approve_circle_{circle_id}", style="success", icon_custom_emoji_id="5774022692642492953"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otklonit_2"]), callback_data=f"reject_circle_{circle_id}", style="danger", icon_custom_emoji_id="5774077015388852135"),
    )

    # Send video using cached file_id (original video_note) for proper format
    try:
        if cached_file_id:
            await bot.send_video_note(ADMIN_ID, video_note=cached_file_id, reply_markup=admin_kb.as_markup())
        else:
            filepath = f"C:/python/MilkGram/PROJECTS/krug/videos/{callback_query.from_user.id}/{filename}"
            await bot.send_video_note(ADMIN_ID, video_note=FSInputFile(filepath), reply_markup=admin_kb.as_markup())
    except Exception as e:
        print(f"Error sending to admin: {e}")

    await callback_query.answer(TEXTS[lang]["circle_moderated"], show_alert=True)


@dp.callback_query(F.data.startswith("cancel_circle_"))
async def cancel_circle_upload_callback(callback_query: CallbackQuery):
    """Cancel circle upload - delete draft from DB and delete message"""
    draft_circle_id = callback_query.data.replace("cancel_circle_", "")
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    user_id = callback_query.from_user.id

    # Delete draft from database
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("DELETE FROM circles WHERE id = ? AND author_id = ? AND status = 3", (draft_circle_id, user_id))
        await db.commit()

    # Delete the circle message with buttons
    try:
        await callback_query.message.delete()
    except:
        pass
    await callback_query.answer(TEXTS[lang]["k_otmeneno"])


@dp.callback_query(F.data.startswith("approve_circle_"))
async def approve_circle(callback_query: CallbackQuery):
    """Admin approves circle - saves video locally, checks for duplicates by hash.
    Handles re-approval of deleted circles (status=4) - reactivates without re-downloading."""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_prav"], show_alert=True)
        return

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    circle_id = callback_query.data.split("_")[-1]

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT author_id, filename, cached_file_id, status, video_hash FROM circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if not circle:
            await callback_query.answer(TEXTS[lang]["circle_not_found"], show_alert=True)
            return
        author_id, filename, cached_file_id, status, video_hash = circle

        # Check if this is a re-approval of a deleted circle (status=4)
        is_reapproval = (status == 4)

        # Check for duplicate by hash in active circles (excluding this one)
        if video_hash:
            cursor = await db.execute("SELECT id FROM circles WHERE video_hash = ? AND status = 1 AND id != ?", (video_hash, circle_id))
            duplicate = await cursor.fetchone()
            if duplicate:
                await callback_query.answer(TEXTS[lang]["k_video_dublikat_eto"], show_alert=True)
                return

    # If re-approval of deleted circle: just reactivate, no download needed
    if is_reapproval:
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE circles SET status = 1, approved_at = CURRENT_TIMESTAMP, approved_by = ?, deleted_at = NULL WHERE id = ?", (ADMIN_ID, circle_id))
            await db.execute("UPDATE users SET total_circles = total_circles + 1, pending_circles = pending_circles - 1 WHERE user_id = ?", (author_id,))
            await db.commit()

        # Edit buttons under the circle to a single status button
        try:
            done_kb = InlineKeyboardBuilder()
            done_kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_odobreno"]), callback_data="circle_done", style="success", icon_custom_emoji_id="5774022692642492953"))
            await callback_query.message.edit_reply_markup(reply_markup=done_kb.as_markup())
        except Exception as e:
            print(f"Error editing circle buttons: {e}")

        await callback_query.answer(TEXTS[lang]["k_eto_byl_udalennyy"], show_alert=True)
        return

    # Normal approval: download video, compute hash, save locally
    try:
        file = await bot.get_file(cached_file_id)
        file_bytes = await bot.download_file(file.file_path)
        video_data = file_bytes.read() if hasattr(file_bytes, 'read') else file_bytes

        import hashlib
        video_hash = hashlib.sha256(video_data).hexdigest()

        # Check for duplicate by hash in active circles
        async with aiosqlite.connect(get_db_path()) as db:
            cursor = await db.execute("SELECT id FROM circles WHERE video_hash = ? AND status = 1", (video_hash,))
            duplicate = await cursor.fetchone()
            if duplicate:
                await callback_query.answer(TEXTS[lang]["k_video_dublikat_eto"], show_alert=True)
                return

        # Save video locally
        author_dir = Path(f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}")
        author_dir.mkdir(parents=True, exist_ok=True)
        filepath = author_dir / filename
        filepath.write_bytes(video_data)

        # Update circle with hash and activate
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE circles SET status = 1, approved_at = CURRENT_TIMESTAMP, approved_by = ?, video_hash = ? WHERE id = ?", (ADMIN_ID, video_hash, circle_id))
            await db.execute("UPDATE users SET total_circles = total_circles + 1, pending_circles = pending_circles - 1 WHERE user_id = ?", (author_id,))
            await db.commit()

        # Check daily task progress for uploaded circle
        await check_task_progress(author_id, "upload_circles", callback_query=callback_query)
    except Exception as e:
        print(f"Error approving circle: {e}")
        await callback_query.answer(TEXTS[lang]["video_save_error_alert"], show_alert=True)
        return

    # Edit buttons under the circle to a single status button
    try:
        done_kb = InlineKeyboardBuilder()
        done_kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["approved"]), callback_data="circle_done", style="success", icon_custom_emoji_id="5774022692642492953"))
        await callback_query.message.edit_reply_markup(reply_markup=done_kb.as_markup())
    except Exception as e:
        print(f"Error editing circle buttons: {e}")

    await callback_query.answer(TEXTS[lang]["approved"])


@dp.callback_query(F.data.startswith("reject_circle_"))
async def reject_circle(callback_query: CallbackQuery):
    """Admin rejects circle - check for duplicates first"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_prav"], show_alert=True)
        return

    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    circle_id = callback_query.data.split("_")[-1]

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT author_id, video_hash, cached_file_id FROM circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if not circle:
            await callback_query.answer(TEXTS[lang]["circle_not_found"], show_alert=True)
            return

        author_id, video_hash, cached_file_id = circle
        await db.execute("UPDATE users SET pending_circles = pending_circles - 1 WHERE user_id = ?", (author_id,))

        # If no video_hash yet, compute it from cached_file_id
        if not video_hash and cached_file_id:
            try:
                file = await bot.get_file(cached_file_id)
                file_bytes = await bot.download_file(file.file_path)
                video_data = file_bytes.read() if hasattr(file_bytes, 'read') else file_bytes
                import hashlib
                video_hash = hashlib.sha256(video_data).hexdigest()
                # Save hash for future
                await db.execute("UPDATE circles SET video_hash = ? WHERE id = ?", (video_hash, circle_id))
            except Exception as e:
                print(f"Error computing hash for reject: {e}")
                video_hash = None

        # Check if this is a duplicate (hash exists in active circles)
        is_duplicate = False
        if video_hash:
            cursor = await db.execute("SELECT id FROM circles WHERE video_hash = ? AND status = 1 AND id != ?", (video_hash, circle_id))
            duplicate = await cursor.fetchone()
            if duplicate:
                is_duplicate = True

        # Status: 0 = rejected (content), 5 = duplicate
        new_status = 5 if is_duplicate else 0
        await db.execute("UPDATE circles SET status = ? WHERE id = ?", (new_status, circle_id))
        await db.commit()

    # Edit buttons under the circle to a single status button
    try:
        done_kb = InlineKeyboardBuilder()
        done_kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["rejected"]), callback_data="circle_done", style="danger", icon_custom_emoji_id="5774077015388852135"))
        await callback_query.message.edit_reply_markup(reply_markup=done_kb.as_markup())
    except Exception as e:
        print(f"Error editing circle buttons: {e}")

    await callback_query.answer(TEXTS[lang]["rejected"] + (TEXTS[lang]["k_dublikat"] if is_duplicate else ""))


@dp.callback_query(F.data == "circle_done")
async def circle_done_callback(callback_query: CallbackQuery):
    await callback_query.answer()


async def refresh_circle_rating_kb(callback_query: CallbackQuery, circle_id: str):
    """Update like/dislike counts under the circle after rating"""
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT COALESCE(SUM(CASE WHEN type = 1 THEN 1 ELSE 0 END), 0),
                      COALESCE(SUM(CASE WHEN type = -1 THEN 1 ELSE 0 END), 0)
               FROM circle_likes WHERE circle_id = ?""", (circle_id,))
        likes, dislikes = await cursor.fetchone()
        await db.execute("UPDATE circles SET likes = ?, dislikes = ? WHERE id = ?", (likes, dislikes, circle_id))
        await db.commit()
        cursor = await db.execute("SELECT filename FROM circles WHERE id = ?", (circle_id,))
        row = await cursor.fetchone()
    lang = (await get_user_prefs(callback_query.from_user.id))['language']

    like_btn = InlineKeyboardButton(text=f"{likes}", callback_data=f"like_circle_{circle_id}", icon_custom_emoji_id="6041720006973067267")
    dislike_btn = InlineKeyboardButton(text=f"{dislikes}", callback_data=f"dislike_circle_{circle_id}", icon_custom_emoji_id="6041716699848249286")

    # Keep the rest of the keyboard as-is (context-dependent back buttons), replace only the rating row
    old_kb = callback_query.message.reply_markup
    if old_kb and old_kb.inline_keyboard:
        rows = [list(r) for r in old_kb.inline_keyboard]
        rows[0] = [like_btn, dislike_btn]
        markup = InlineKeyboardMarkup(inline_keyboard=rows)
    else:
        kb = InlineKeyboardBuilder()
        kb.row(like_btn, dislike_btn)
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_profil_avtora"], callback_data=f"view_author_from_circle_{circle_id}", icon_custom_emoji_id="6032693626394382504"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sleduyuschiy_kruzhok"], callback_data=f"next_circle_{circle_id}", icon_custom_emoji_id="5193191330079062069"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))
        markup = kb.as_markup()

    try:
        await callback_query.message.edit_reply_markup(reply_markup=markup)
    except Exception as e:
        if "not modified" in str(e):
            return
        # Circles can't always be edited - delete and resend with updated counts
        msg = callback_query.message
        chat_id = msg.chat.id
        try:
            await msg.delete()
        except:
            pass
        try:
            async with aiosqlite.connect(get_db_path()) as db:
                cursor = await db.execute("SELECT cached_file_id, filename, author_id FROM circles WHERE id = ?", (circle_id,))
                row2 = await cursor.fetchone()
                if row2:
                    cached_file_id, filename, author_id = row2
                    protect = not await can_forward_circles(callback_query.from_user.id)
                    if cached_file_id:
                        await bot.send_video_note(chat_id, video_note=cached_file_id, reply_markup=markup, protect_content=protect)
                    else:
                        filepath = f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}/{filename}"
                        await bot.send_video_note(chat_id, video_note=FSInputFile(filepath), reply_markup=markup, protect_content=protect)
        except Exception as e2:
            print(f"Error resending circle: {e2}")


@dp.callback_query(F.data.startswith("like_circle_"))
async def like_circle(callback_query: CallbackQuery):
    """Like a circle - toggle (click again to remove)"""
    circle_id = callback_query.data.split("_")[-1]
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(user_id))['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT type FROM circle_likes WHERE circle_id = ? AND user_id = ?", (circle_id, user_id))
        existing = await cursor.fetchone()

        if existing:
            if existing[0] == 1:
                # Toggle off - remove like
                await db.execute("DELETE FROM circle_likes WHERE circle_id = ? AND user_id = ?", (circle_id, user_id))
                await db.commit()
                await callback_query.answer(TEXTS[lang]["like_removed_alert"])
            else:
                # Change from dislike to like
                await db.execute("UPDATE circle_likes SET type = 1 WHERE circle_id = ? AND user_id = ?", (circle_id, user_id))
                await db.commit()
                await callback_query.answer(TEXTS[lang]["like_added_alert"])
        else:
            await db.execute("INSERT INTO circle_likes (circle_id, user_id, type) VALUES (?, ?, 1)", (circle_id, user_id))
            await db.commit()
            await callback_query.answer(TEXTS[lang]["like_added_alert"])

        # Update author's total likes
        cursor = await db.execute("SELECT author_id FROM circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if circle:
            author_id = circle[0]
            cursor = await db.execute(
                """SELECT COUNT(*) FROM circle_likes cl 
                   JOIN circles c ON cl.circle_id = c.id 
                   WHERE c.author_id = ? AND cl.type = 1""",
                (author_id,))
            total_likes = (await cursor.fetchone())[0]
            cursor = await db.execute(
                """SELECT COUNT(*) FROM circle_likes cl 
                   JOIN circles c ON cl.circle_id = c.id 
                   WHERE c.author_id = ? AND cl.type = -1""",
                (author_id,))
            total_dislikes = (await cursor.fetchone())[0]
            await db.execute("UPDATE users SET total_likes = ?, total_dislikes = ? WHERE user_id = ?", (total_likes, total_dislikes, author_id))
            await db.commit()

    await refresh_circle_rating_kb(callback_query, circle_id)
    # Check daily task progress for likes
    await check_task_progress(user_id, "like_circles", callback_query=callback_query)


@dp.callback_query(F.data.startswith("dislike_circle_"))
async def dislike_circle(callback_query: CallbackQuery):
    """Dislike a circle - toggle (click again to remove)"""
    circle_id = callback_query.data.split("_")[-1]
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(user_id))['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT type FROM circle_likes WHERE circle_id = ? AND user_id = ?", (circle_id, user_id))
        existing = await cursor.fetchone()

        if existing:
            if existing[0] == -1:
                # Toggle off - remove dislike
                await db.execute("DELETE FROM circle_likes WHERE circle_id = ? AND user_id = ?", (circle_id, user_id))
                await db.commit()
                await callback_query.answer(TEXTS[lang]["dislike_removed_alert"])
            else:
                # Change from like to dislike
                await db.execute("UPDATE circle_likes SET type = -1 WHERE circle_id = ? AND user_id = ?", (circle_id, user_id))
                await db.commit()
                await callback_query.answer(TEXTS[lang]["dislike_added_alert"])
        else:
            await db.execute("INSERT INTO circle_likes (circle_id, user_id, type) VALUES (?, ?, -1)", (circle_id, user_id))
            await db.commit()
            await callback_query.answer(TEXTS[lang]["dislike_added_alert"])

        # Update author's total likes/dislikes
        cursor = await db.execute("SELECT author_id FROM circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if circle:
            author_id = circle[0]
            cursor = await db.execute(
                """SELECT COUNT(*) FROM circle_likes cl 
                   JOIN circles c ON cl.circle_id = c.id 
                   WHERE c.author_id = ? AND cl.type = 1""",
                (author_id,))
            total_likes = (await cursor.fetchone())[0]
            cursor = await db.execute(
                """SELECT COUNT(*) FROM circle_likes cl 
                   JOIN circles c ON cl.circle_id = c.id 
                   WHERE c.author_id = ? AND cl.type = -1""",
                (author_id,))
            total_dislikes = (await cursor.fetchone())[0]
            await db.execute("UPDATE users SET total_likes = ?, total_dislikes = ? WHERE user_id = ?", (total_likes, total_dislikes, author_id))
            await db.commit()

    await refresh_circle_rating_kb(callback_query, circle_id)


@dp.callback_query(F.data.startswith("next_circle_"))
async def next_circle_callback(callback_query: CallbackQuery):
    """Next random circle from feed - similar to send_random_circle but without subscription check"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    prev_msg_id = callback_query.message.message_id
    chat_id = callback_query.message.chat.id

    # Единый gate (ядро): штраф + own-каналы — как в view_circles
    gate = await sponsor_gate.check(
        bot, user_id, bot_name='krug', user_db_path=get_db_path(),
        channels=OWN_CHANNELS)
    if gate.penalized:
        await show_penalty_prompt(user_id, lang)
        await callback_query.answer()
        return
    if not gate.own_ok:
        await show_subscribe_prompt(user_id, lang)
        await callback_query.answer()
        return

    # Pending ad gate - reshow until subscribed or ad-free
    if await pending_feed_ad(user_id):
        await show_ad_message(callback_query)
        return

    # Check if we need to show ad message (every 3 views) — до списания просмотра
    profile = await get_user_profile(user_id)
    circles_watched = profile.get('circles_watched', 0)
    if await feed_ad_due(user_id, circles_watched):
        await show_ad_message(callback_query)
        return

    schedule_sponsor_prefetch(user_id)

    async with aiosqlite.connect(get_db_path()) as db:
        # Get all active circles not from this user
        cursor = await db.execute(
            """SELECT c.id, c.author_id, c.filename, c.likes, c.dislikes
               FROM circles c
               WHERE c.status = 1 AND c.author_id != ?
               ORDER BY RANDOM()""",
            (user_id,))
        all_circles = await cursor.fetchall()

        if not all_circles:
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text=TEXTS[(await get_user_prefs(user_id))['language']]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))
            await send_or_edit_result(callback_query, user_id, TEXTS[lang]["k_b_poka_net"], kb)
            await callback_query.answer()
            return

        # Get viewed circle IDs
        cursor = await db.execute("SELECT circle_id FROM viewed_circles WHERE user_id = ?", (user_id,))
        viewed_ids = set(row[0] for row in await cursor.fetchall())

        # Filter out viewed circles
        unseen = [c for c in all_circles if c[0] not in viewed_ids]

        # If all seen, reset viewed circles
        if not unseen:
            await db.execute("DELETE FROM viewed_circles WHERE user_id = ?", (user_id,))
            unseen = all_circles

        # Pick random circle
        circle = random.choice(unseen)
        circle_id, author_id, filename, likes, dislikes = circle

        # Get author info
        author_profile = await get_user_profile(author_id)

    # Плата за просмотр кружка (после того как кружок найден)
    if not await charge_view_fee(callback_query):
        return

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("INSERT OR IGNORE INTO viewed_circles (user_id, circle_id) VALUES (?, ?)", (user_id, circle_id))
        await db.commit()
    await track_circle_view(user_id)

    # Delete previous message
    try:
        await bot.delete_message(chat_id, prev_msg_id)
    except:
        pass

    # Build keyboard
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=f"{likes}", callback_data=f"like_circle_{circle_id}", icon_custom_emoji_id="6041720006973067267"),
        InlineKeyboardButton(text=f"{dislikes}", callback_data=f"dislike_circle_{circle_id}", icon_custom_emoji_id="6041716699848249286"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_profil_avtora"], callback_data=f"view_author_from_circle_{circle_id}", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sleduyuschiy_kruzhok"], callback_data=f"next_circle_{circle_id}", icon_custom_emoji_id="5193191330079062069"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

    # Try to edit with new video, if fails - resend
    await _edit_or_resend_video(callback_query, circle_id, reply_markup=kb.as_markup(), user_id=user_id, protect_content=not await can_forward_circles(user_id))


# ============================================================
# Circle Viewing System (legacy function for compatibility)
# ============================================================

async def send_random_circle(callback_query: CallbackQuery, lang: str):
    """Send a random circle from pool that user hasn't seen yet"""
    user_id = callback_query.from_user.id
    prev_msg_id = callback_query.message.message_id
    chat_id = callback_query.message.chat.id

    # Pending ad gate - reshow until subscribed or ad-free
    if await pending_feed_ad(user_id):
        await show_ad_message(callback_query)
        return

    # Check if we need to show ad message (every 3 views) — до списания просмотра
    profile = await get_user_profile(user_id)
    circles_watched = profile.get('circles_watched', 0)
    if await feed_ad_due(user_id, circles_watched):
        await show_ad_message(callback_query)
        return

    schedule_sponsor_prefetch(user_id)

    async with aiosqlite.connect(get_db_path()) as db:
        # Get all active circles not from this user
        cursor = await db.execute(
            """SELECT c.id, c.author_id, c.filename, c.likes, c.dislikes
               FROM circles c
               WHERE c.status = 1 AND c.author_id != ?
               ORDER BY RANDOM()""",
            (user_id,))
        all_circles = await cursor.fetchall()

        if not all_circles:
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))
            await send_or_edit_result(callback_query, user_id, TEXTS[lang]["k_b_poka_net"], kb)
            await callback_query.answer()
            return

        # Get viewed circle IDs
        cursor = await db.execute("SELECT circle_id FROM viewed_circles WHERE user_id = ?", (user_id,))
        viewed_ids = set(row[0] for row in await cursor.fetchall())

        # Filter out viewed circles
        unseen = [c for c in all_circles if c[0] not in viewed_ids]

        # If all seen, reset viewed circles
        if not unseen:
            await db.execute("DELETE FROM viewed_circles WHERE user_id = ?", (user_id,))
            unseen = all_circles

        # Pick random circle
        circle = random.choice(unseen)
        circle_id, author_id, filename, likes, dislikes = circle

        # Get author info
        author_profile = await get_user_profile(author_id)
        await db.commit()

    # Плата за просмотр кружка (после того как кружок найден)
    if not await charge_view_fee(callback_query, show_alert=False):
        # Not enough balance - show ad if sponsors available, else alert
        ad_sponsors = await get_ad_sponsors_filtered(user_id)
        if ad_sponsors and not await is_ad_free(user_id):
            await show_ad_message(callback_query)
        else:
            await callback_query.answer(TEXTS[lang]["no_views_left_alert"], show_alert=True)
        return

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("INSERT OR IGNORE INTO viewed_circles (user_id, circle_id) VALUES (?, ?)", (user_id, circle_id))
        await db.commit()

    # Track circle view
    await track_circle_view(user_id)

    # Check if user now has partial balance (not enough for next view)
    # If so, show ad message instead of alert on next attempt
    if not await can_user_view_circle(user_id):
        ad_sponsors = await get_ad_sponsors_filtered(user_id)
        if ad_sponsors and not await is_ad_free(user_id):
            await show_ad_message(callback_query)
            return
        # No ad sponsors - will show alert on next attempt

    # Delete previous message
    try:
        await bot.delete_message(chat_id, prev_msg_id)
    except:
        pass

    # Build keyboard
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=f"{likes}", callback_data=f"like_circle_{circle_id}", icon_custom_emoji_id="6041720006973067267"),
        InlineKeyboardButton(text=f"{dislikes}", callback_data=f"dislike_circle_{circle_id}", icon_custom_emoji_id="6041716699848249286"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_profil_avtora"], callback_data=f"view_author_from_circle_{circle_id}", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sleduyuschiy_kruzhok"], callback_data=f"next_circle_{circle_id}", icon_custom_emoji_id="5193191330079062069"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

    # Send video with cached_file_id fallback to local file, saving active_msg_id
    try:
        await send_circle_video(bot, chat_id, circle_id, user_id=user_id, reply_markup=kb.as_markup(), protect_content=not await can_forward_circles(user_id))
    except Exception as e:
        print(f"Error sending circle: {e}")



async def send_circle(callback_query: CallbackQuery, circle):
    """Отправка кружка с клавиатурой"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(user_id))['language']
    circle_id, author_id, filename, likes, dislikes = circle

    # Отметить кружок как просмотренный
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT OR IGNORE INTO viewed_circles (user_id, circle_id) VALUES (?, ?)",
            (user_id, circle_id),
        )
        await db.commit()

    # Плата за просмотр (после того как кружок найден)
    if not await charge_view_fee(callback_query, show_alert=False):
        # Not enough balance - show ad if sponsors available, else alert
        ad_sponsors = await get_ad_sponsors_filtered(user_id)
        if ad_sponsors and not await is_ad_free(user_id):
            await show_ad_message(callback_query)
        else:
            await callback_query.answer(TEXTS[lang]["no_views_left_alert"], show_alert=True)
        return

    # Удалить предыдущий кружок
    data = await get_state_data(callback_query)  # или откуда вы берёте prev_msg_id
    prev_msg_id = data.get('circle_message_id')
    if prev_msg_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=prev_msg_id)
        except Exception:
            pass

    # Клавиатура
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=f"{likes}", callback_data=f"like_circle_{circle_id}", icon_custom_emoji_id="6041720006973067267"),
        InlineKeyboardButton(text=f"{dislikes}", callback_data=f"dislike_circle_{circle_id}", icon_custom_emoji_id="6041716699848249286"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_profil_avtora"], callback_data=f"view_author_from_circle_{circle_id}", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sleduyuschiy_kruzhok"], callback_data=f"next_circle_{circle_id}", icon_custom_emoji_id="5193191330079062069"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

    # Отправка кружка
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT cached_file_id FROM circles WHERE id = ?", (circle_id,))
        row = await cursor.fetchone()
        cached_file_id = row[0] if row else None

    protect = not await can_forward_circles(user_id)

    try:
        await send_circle_video(bot, chat_id, circle_id, user_id=user_id, reply_markup=kb.as_markup(), protect_content=protect)
    except Exception as e:
        print(f"Error sending next circle: {e}")



@dp.callback_query(F.data.startswith("view_author_from_circle_"))
async def view_author_from_circle_callback(callback_query: CallbackQuery):
    """View author profile from circle - sends new message"""
    circle_id = callback_query.data.split("_")[-1]
    viewer_id = callback_query.from_user.id
    prefs = await get_user_prefs(viewer_id)
    lang = prefs['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT author_id FROM circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if not circle:
            await callback_query.answer(TEXTS[lang]["circle_not_found_alert"], show_alert=True)
            return
        author_id = circle[0]

    profile = await get_user_profile(author_id)
    if not profile or profile.get('is_author_approved') != 1:
        await callback_query.answer(TEXTS[lang]["profile_not_found_alert"], show_alert=True)
        return

    # Track profile view (unique per author+viewer)
    await track_profile_view(author_id, viewer_id)

    circle_price = profile.get('circle_price', 0)
    dm_price = profile.get('dm_price', 0)

    # Если доступ уже куплен и активен — показываем цену 0, чтобы не путать
    v_has_profile, v_has_dm, _, _ = await get_author_access(viewer_id, author_id)
    circle_price_show = 0 if v_has_profile else circle_price
    dm_price_show = 0 if v_has_dm else dm_price

    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = (TEXTS[lang]["k_devushka"] if gender == "girl" else TEXTS[lang]["k_paren"] if gender == "boy" else TEXTS[lang]["k_ne_ukazano"])
    raw_desc = profile.get('profile_desc', '')
    desc = html.escape((await get_translated_desc(author_id, raw_desc, lang) if raw_desc else '') or '') or TEXTS[lang]["k_net_opisaniya"]
    total_circles = profile.get('total_circles', 0)
    total_likes = profile.get('total_likes', 0)
    total_dislikes = profile.get('total_dislikes', 0)

    dm_text = f"{dm_price_show} {EMOJI['coin']}" if dm_price else TEXTS[lang]["k_ne_prodaetsya"]

    # Check if already purchased
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT id FROM profile_purchases WHERE author_id = ? AND buyer_id = ? AND julianday(expires_at) > julianday('now')",
            (author_id, viewer_id))
        has_profile = await cursor.fetchone()
        cursor = await db.execute(
            "SELECT id FROM dm_purchases WHERE author_id = ? AND buyer_id = ? AND julianday(expires_at) > julianday('now')",
            (author_id, viewer_id))
        has_dm = await cursor.fetchone()

    kb = InlineKeyboardBuilder()
    # Both buttons always present (same as anket card)
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_kupit_profil_p0"].format(p0=circle_price_show), callback_data=f"buy_profile_from_circle_{circle_id}",
                                style="success", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_napisat_v_ls"].format(p0=dm_price_show) if dm_price else TEXTS[lang]["k_napisat_v_ls_2"],
                                callback_data=f"card_write_author_{author_id}", style="success", icon_custom_emoji_id="5927118708873892465"))

    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt_2"], callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

    gender_line = f"{gender_emoji} {gender_text}"
    desc_line = f"{EMOJI['girl_emoji']} {desc}"
    rating_line = TEXTS[lang]["k_p0_ocenka_p1"].format(p0=EMOJI['rating'], p1=EMOJI['like'], p2=total_likes, p3=EMOJI['dislike'], p4=total_dislikes)
    circles_line = TEXTS[lang]["k_p0_kruzhochkov_u"].format(p0=EMOJI['circle'], p1=total_circles)
    profile_line = TEXTS[lang]["k_p0_profil_p1"].format(p0=EMOJI['profile'], p1=circle_price_show, p2=EMOJI['coin'])
    dm_line = TEXTS[lang]["k_p0_lichka_p1"].format(p0=EMOJI['dm_label'], p1=dm_text)
    purchases_line = TEXTS[lang]["k_p0_kupili_p1"].format(p0=EMOJI['purchases'], p1=profile.get('profile_purchases', 0))

    text = (
        TEXTS[lang]["k_pre_b_p0"].format(p0=gender_line, p1=desc_line, p2=rating_line, p3=circles_line, p4=profile_line, p5=dm_line, p6=purchases_line, p7=EMOJI['info']))

    photo_id = profile.get('profile_photo', '')
    try:
        await callback_query.answer()
    except:
        pass

    if photo_id:
        await bot.send_photo(viewer_id, photo_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
    else:
        await bot.send_message(viewer_id, text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("buy_profile_from_circle_author_"))
async def buy_profile_for_author_callback(callback_query: CallbackQuery):
    """Buy profile access by author_id (from My Purchases card)"""
    author_id = int(callback_query.data.split("_")[-1])
    buyer_id = callback_query.from_user.id
    lang = (await get_user_prefs(buyer_id))['language']

    err = await perform_profile_purchase(buyer_id, author_id, callback_query)
    if err:
        await callback_query.answer(err, show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"my_purchases_back_{author_id}", style="primary", icon_custom_emoji_id="5258236805890710909"))
    author_link = await get_author_link(author_id)
    await send_or_edit_result(callback_query, buyer_id, TEXTS[lang]["profile_purchased"].format(author_link=author_link), kb)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("my_purchases_back_"))
async def my_purchases_back_callback(callback_query: CallbackQuery):
    """Return to the My Purchases page of a specific author"""
    author_id = int(callback_query.data.split("_")[-1])
    await show_my_purchases(callback_query, await my_purchases_index(callback_query.from_user.id, author_id))


@dp.callback_query(F.data.startswith("buy_profile_from_circle_"))
async def buy_profile_from_circle_callback(callback_query: CallbackQuery):
    """Buy profile access from circle view"""
    circle_id = callback_query.data.split("_")[-1]
    buyer_id = callback_query.from_user.id
    lang = (await get_user_prefs(buyer_id))['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT author_id FROM circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if not circle:
            await callback_query.answer(TEXTS[lang]["k_kruzhok_ne_nayden"], show_alert=True)
            return
        author_id = circle[0]

    err = await perform_profile_purchase(buyer_id, author_id, callback_query)
    if err:
        await callback_query.answer(err, show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"my_purchases_back_{author_id}", style="primary", icon_custom_emoji_id="5258236805890710909"))
    author_link = await get_author_link(author_id)
    await send_or_edit_result(callback_query, buyer_id, TEXTS[lang]["profile_purchased"].format(author_link=author_link), kb)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("buy_dm_from_circle_"))
async def buy_dm_from_circle_callback(callback_query: CallbackQuery):
    """Buy DM access from circle view"""
    circle_id = callback_query.data.split("_")[-1]
    buyer_id = callback_query.from_user.id
    lang = (await get_user_prefs(buyer_id))['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT author_id FROM circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if not circle:
            await callback_query.answer(TEXTS[lang]["k_kruzhok_ne_nayden"], show_alert=True)
            return
        author_id = circle[0]

    err = await perform_dm_purchase(buyer_id, author_id, callback_query)
    if err:
        await callback_query.answer(err, show_alert=True)
        return

    author_link = await get_author_link(author_id)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"my_purchases_back_{author_id}", style="primary", icon_custom_emoji_id="5258236805890710909"))
    await send_or_edit_result(callback_query, buyer_id, TEXTS[lang]["dm_purchased_head"].format(head=TEXTS[lang]["k_lichka_kupлена"], author_link=author_link), kb)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("write_author_"))
async def write_author_callback(callback_query: CallbackQuery):
    """Write to author's DM: buy DM access if needed, show link"""
    author_id = int(callback_query.data.split("_")[-1])
    buyer_id = callback_query.from_user.id
    lang = (await get_user_prefs(buyer_id))['language']

    _, has_dm, _, _ = await get_author_access(buyer_id, author_id)
    err = "" if has_dm else await perform_dm_purchase(buyer_id, author_id)
    if err:
        await callback_query.answer(err, show_alert=True)
        return

    author_link = await get_author_link(author_id)
    head_key = "k_dostup_uzhe_aktiven" if has_dm else "k_lichka_kupлена"
    head = TEXTS[lang]["dm_purchased_head"].format(head=TEXTS[lang][head_key], author_link=author_link)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"my_purchases_back_{author_id}", style="primary", icon_custom_emoji_id="5258236805890710909"))

    await send_or_edit_result(callback_query, buyer_id, head, kb)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("feed_write_author_"))
async def feed_write_author_callback(callback_query: CallbackQuery):
    """Write to author's DM from profiles feed: back returns to the same profile"""
    parts = callback_query.data.split("_")
    index, author_id = int(parts[3]), int(parts[4])
    buyer_id = callback_query.from_user.id
    lang = (await get_user_prefs(buyer_id))['language']

    _, has_dm, _, _ = await get_author_access(buyer_id, author_id)
    if has_dm:
        await callback_query.answer(TEXTS[lang]["access_already_active_alert"], show_alert=True)
        return

    err = await perform_dm_purchase(buyer_id, author_id, callback_query)
    if err:
        await callback_query.answer(err, show_alert=True)
        return

    author_link = await get_author_link(author_id)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"profile_nav_{index}", style="primary", icon_custom_emoji_id="5258236805890710909"))

    result_text = TEXTS[lang]["dm_purchased_head"].format(head=TEXTS[lang]["k_lichka_kupлена"], author_link=author_link)
    await send_or_edit_result(callback_query, buyer_id, result_text, kb)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("card_write_author_"))
async def card_write_author_callback(callback_query: CallbackQuery):
    """Написать в ЛС from the circle-view author card: alert if active, buy if not"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    author_id = int(callback_query.data.split("_")[-1])
    buyer_id = callback_query.from_user.id

    _, has_dm, _, _ = await get_author_access(buyer_id, author_id)
    if has_dm:
        await callback_query.answer(TEXTS[lang]["access_already_active_alert"], show_alert=True)
        return

    err = await perform_dm_purchase(buyer_id, author_id, callback_query)
    if err:
        await callback_query.answer(err, show_alert=True)
        return

    author_link = await get_author_link(author_id)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"my_purchases_back_{author_id}", style="primary", icon_custom_emoji_id="5258236805890710909"))
    await send_or_edit_result(callback_query, buyer_id, TEXTS[lang]["dm_purchased_head"].format(head=TEXTS[lang]["k_lichka_kupлена"], author_link=author_link), kb)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("buy_dm_from_author_"))
async def buy_dm_from_author_callback(callback_query: CallbackQuery):
    await write_author_callback(callback_query)


@dp.callback_query(F.data.startswith("open_purchase_dm_"))
async def open_purchase_dm_callback(callback_query: CallbackQuery):
    await write_author_callback(callback_query)


@dp.callback_query(F.data.startswith("open_purchase_"))
async def open_purchase_callback(callback_query: CallbackQuery):
    author_id = int(callback_query.data.split("_")[-1])
    await open_purchase_circles(callback_query, author_id)


@dp.callback_query(F.data.startswith("my_circles_nav_"))
async def my_circles_nav_callback(callback_query: CallbackQuery):
    if callback_query.data == "my_circles_nav_info":
        await callback_query.answer()
        return
    await show_my_circles(callback_query, int(callback_query.data.split("_")[-1]))


@dp.callback_query(F.data.startswith("my_purchases_nav_"))
async def my_purchases_nav_callback(callback_query: CallbackQuery):
    if callback_query.data == "my_purchases_nav_info":
        await callback_query.answer()
        return
    await show_my_purchases(callback_query, int(callback_query.data.split("_")[-1]))


@dp.callback_query(F.data.startswith("delete_circle_"))
async def delete_circle_callback(callback_query: CallbackQuery):
    """Author deletes own circle: soft delete (status=4), keep video_hash for re-approval"""
    user_id = callback_query.from_user.id
    parts = callback_query.data.split("_")
    circle_id = parts[2]
    index = int(parts[3])

    async with aiosqlite.connect(get_db_path()) as db:
        # Soft delete: status=4, set deleted_at, keep video_hash and file
        await db.execute("UPDATE circles SET status = 4, deleted_at = CURRENT_TIMESTAMP WHERE id = ? AND author_id = ?", (circle_id, user_id))
        await db.execute("UPDATE users SET total_circles = MAX(total_circles - 1, 0) WHERE user_id = ?", (user_id,))
        await db.commit()

        cursor = await db.execute(
            "SELECT id FROM circles WHERE author_id = ? AND status = 1", (user_id,))
        remaining = await cursor.fetchall()

    if remaining:
        # show_my_circles deletes the old message and sends the next circle
        await show_my_circles(callback_query, index)
    else:
        # No circles left — show the profile screen
        await profile_callback(callback_query)


async def show_my_circles(callback_query: CallbackQuery, index: int):
    """Show author's own circles with navigation"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT id, filename, cached_file_id, likes, dislikes FROM circles WHERE author_id = ? AND status = 1 ORDER BY created_at",
            (user_id,))
        circles = await cursor.fetchall()

    if not circles:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))
        try:
            await callback_query.message.edit_text(TEXTS[lang]["no_circles_yet"], reply_markup=kb.as_markup(), parse_mode='HTML')
        except:
            pass
        await callback_query.answer()
        return

    # Wrap index
    index = index % len(circles)
    circle_id, filename, cached_file_id, likes, dislikes = circles[index]

    nav_text = f"{index + 1} / {len(circles)}"

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="‹", callback_data=f"my_circles_nav_{(index - 1) % len(circles)}"),
        InlineKeyboardButton(text=nav_text, callback_data="my_circles_nav_info"),
        InlineKeyboardButton(text="›", callback_data=f"my_circles_nav_{(index + 1) % len(circles)}"),
    )
    # TEMPORARILY HIDDEN: kb.row(InlineKeyboardButton(text="Удалить кружок", callback_data=f"delete_circle_{circle_id}_{index}", style="danger"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))

    # Delete previous message and send new video note (video notes can't be edited)
    try:
        await callback_query.message.delete()
    except:
        pass

    # Use cached_file_id first, fallback to local file
    try:
        if cached_file_id:
            await bot.send_video_note(user_id, video_note=cached_file_id, reply_markup=kb.as_markup())
        else:
            filepath = f"C:/python/MilkGram/PROJECTS/krug/videos/{user_id}/{filename}"
            await bot.send_video_note(user_id, video_note=FSInputFile(filepath), reply_markup=kb.as_markup())
    except Exception as e:
        print(f"Error sending my circle: {e}")
    await callback_query.answer()


async def show_my_purchases(callback_query: CallbackQuery, index: int):
    """Show user's purchases: one page per author, access status + buy buttons"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT author_id, MAX(created_at) FROM (
                   SELECT author_id, created_at FROM profile_purchases WHERE buyer_id = ?
                   UNION ALL
                   SELECT author_id, created_at FROM dm_purchases WHERE buyer_id = ?
               ) GROUP BY author_id ORDER BY MAX(created_at) DESC""",
            (user_id, user_id))
        authors = await cursor.fetchall()

    if not authors:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))
        await send_or_edit_result(callback_query, user_id, TEXTS[lang]["k_b_moi_pokupki"], kb)
        await callback_query.answer()
        return

    index = index % len(authors)
    author_id = authors[index][0]

    # Latest profile/dm purchase of this author
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT expires_at, created_at FROM profile_purchases WHERE buyer_id = ? AND author_id = ? ORDER BY id DESC LIMIT 1",
            (user_id, author_id))
        prow = await cursor.fetchone()
        cursor = await db.execute(
            "SELECT expires_at, created_at FROM dm_purchases WHERE buyer_id = ? AND author_id = ? ORDER BY id DESC LIMIT 1",
            (user_id, author_id))
        drow = await cursor.fetchone()

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    def _active(exp_str):
        try:
            return datetime.fromisoformat(exp_str) > now_dt
        except Exception:
            return False

    has_profile = bool(prow) and _active(prow[0])
    has_dm = bool(drow) and _active(drow[0])

    author_profile = await get_user_profile(author_id)
    author_gender = author_profile.get('profile_gender', '')
    author_gender_emoji = EMOJI["girl"] if author_gender == "girl" else EMOJI["boy"] if author_gender == "boy" else ""
    author_gender_text = (TEXTS[lang]["k_devushka"] if author_gender == "girl" else TEXTS[lang]["k_paren"] if author_gender == "boy" else TEXTS[lang]["k_ne_ukazano"])
    raw_author_desc = author_profile.get('profile_desc', '')
    author_desc = html.escape((await get_translated_desc(author_id, raw_author_desc, lang) if raw_author_desc else '') or '') or TEXTS[lang]["k_net_opisaniya"]
    author_circles = author_profile.get('total_circles', 0)
    author_likes = author_profile.get('total_likes', 0)
    author_dislikes = author_profile.get('total_dislikes', 0)
    author_profile_purchases = author_profile.get('profile_purchases', 0)

    profile_status = EMOJI['check'] if has_profile else EMOJI['cross']
    dm_status = EMOJI['check'] if has_dm else EMOJI['cross']

    active_exps = [row[0] for row in (prow, drow) if row and _active(row[0])]
    if active_exps:
        expiry_text = TEXTS[lang]["k_dostup_do"].format(p0=EMOJI['timer'], p1=max(active_exps)[:16].replace('T', ' '))
    else:
        expiry_text = TEXTS[lang]["k_p0_srok_dostupa"].format(p0=EMOJI['timer'])

    last_row = prow or drow
    created_str = str(last_row[1])[:16].replace("T", " ") if last_row else ""

    text = (
        TEXTS[lang]["k_b_p0_moi"].format(p0=EMOJI['purchases'], p1=index + 1, p2=len(authors), p3=EMOJI['profile'], p4=profile_status, p5=EMOJI['dm_label'], p6=dm_status, p7=author_gender_emoji, p8=author_gender_text, p9=EMOJI['girl_emoji'], p10=author_desc, p11=EMOJI['rating'], p12=EMOJI['like'], p13=author_likes, p14=EMOJI['dislike'], p15=author_dislikes, p16=EMOJI['circle'], p17=author_circles, p18=EMOJI['purchases'], p19=author_profile_purchases, p20=EMOJI['calendar'], p21=created_str, p22=expiry_text)
    )


    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="‹", callback_data=f"my_purchases_nav_{(index - 1) % len(authors)}"),
        InlineKeyboardButton(text=f"{index + 1} / {len(authors)}", callback_data="my_purchases_nav_info"),
        InlineKeyboardButton(text="›", callback_data=f"my_purchases_nav_{(index + 1) % len(authors)}"),
    )

    # Always two success-style buttons: open access or buy with 90% repeat discount (per purchase type)
    c_price = discounted_price(author_profile.get('circle_price', 0), bool(prow))
    dm_price = discounted_price(author_profile.get('dm_price', 0), bool(drow))

    if has_profile:
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_pokazat_kruzhki"], callback_data=f"open_purchase_{author_id}", style="success", icon_custom_emoji_id="6030506650522096180"))
    else:
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_dokupit_kruzhki_p0"].format(p0=c_price), callback_data=f"buy_profile_from_circle_author_{author_id}", style="success", icon_custom_emoji_id="6032693626394382504"))

    if has_dm:
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_napisat_v_ls_2"], callback_data=f"write_author_{author_id}", style="success", icon_custom_emoji_id="5927118708873892465"))
    elif author_profile.get('dm_price', 0) > 0:
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_dokupit_lichku_p0"].format(p0=dm_price), callback_data=f"buy_dm_from_author_{author_id}", style="success", icon_custom_emoji_id="5927118708873892465"))

    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))

    await send_or_edit_result(callback_query, user_id, text, kb)
    await callback_query.answer()


async def send_purchase_circle(callback_query: CallbackQuery, author_id: int, index: int):
    """Send author's circle at index with prev/next navigation (purchased profile access)"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(user_id))['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT id, filename, cached_file_id FROM circles WHERE author_id = ? AND status = 1 ORDER BY created_at",
            (author_id,))
        circles = await cursor.fetchall()

    if not circles:
        await bot.send_message(user_id, TEXTS[lang]["author_no_circles_text"], parse_mode='HTML')
        return

    index = index % len(circles)
    circle_id, filename, cached_file_id = circles[index]

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("INSERT OR IGNORE INTO viewed_circles (user_id, circle_id) VALUES (?, ?)", (user_id, circle_id))
        await db.commit()

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="‹", callback_data=f"purchase_circle_{author_id}_{(index - 1) % len(circles)}"),
        InlineKeyboardButton(text=f"{index + 1} / {len(circles)}", callback_data="purchase_circle_info"),
        InlineKeyboardButton(text="›", callback_data=f"purchase_circle_{author_id}_{(index + 1) % len(circles)}"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_profil_avtora"], callback_data=f"view_author_from_circle_{circle_id}", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"my_purchases_back_{author_id}", style="primary", icon_custom_emoji_id="5258236805890710909"))

    try:
        await callback_query.message.delete()
    except:
        pass

    protect = not await can_forward_circles(user_id)
    try:
        if cached_file_id:
            await bot.send_video_note(user_id, video_note=cached_file_id, reply_markup=kb.as_markup(), protect_content=protect)
        else:
            filepath = f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}/{filename}"
            await bot.send_video_note(user_id, video_note=FSInputFile(filepath), reply_markup=kb.as_markup(), protect_content=protect)
    except Exception as e:
        print(f"Error opening purchase circles: {e}")
    await callback_query.answer()


async def open_purchase_circles(callback_query: CallbackQuery, author_id: int):
    """Open purchased author's circles - send first circle"""
    await send_purchase_circle(callback_query, author_id, 0)


@dp.callback_query(F.data.startswith("purchase_circle_"))
async def purchase_circle_callback(callback_query: CallbackQuery):
    parts = callback_query.data.split("_")
    if len(parts) < 4:
        await callback_query.answer()
        return
    await send_purchase_circle(callback_query, int(parts[2]), int(parts[3]))



# ===== Circle Comments =====

@dp.callback_query(F.data.startswith("view_comments_"))
async def view_comments_callback(callback_query: CallbackQuery):
    """View comments for a circle"""
    circle_id = callback_query.data.split("_")[-1]
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    user_id = callback_query.from_user.id

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT cc.id, cc.user_id, cc.text, cc.created_at, u.first_name, u.username
               FROM circle_comments cc
               JOIN users u ON cc.user_id = u.user_id
               WHERE cc.circle_id = ?
               ORDER BY cc.created_at DESC LIMIT 20""",
            (circle_id,))
        comments = await cursor.fetchall()

        # Check if user already commented
        cursor = await db.execute(
            "SELECT 1 FROM circle_comments WHERE circle_id = ? AND user_id = ?",
            (circle_id, callback_query.from_user.id)
        )
        has_commented = await cursor.fetchone() is not None

        cursor = await db.execute("SELECT author_id FROM circles WHERE id = ?", (circle_id,))
        crow = await cursor.fetchone()
        back_cb = "my_purchases"
        if crow:
            cursor = await db.execute(
                "SELECT id FROM circles WHERE author_id = ? AND status = 1 ORDER BY created_at",
                (crow[0],))
            ids = [r[0] for r in await cursor.fetchall()]
            idx = ids.index(circle_id) if circle_id in ids else 0
            back_cb = f"purchase_circle_{crow[0]}_{idx}"

    kb = InlineKeyboardBuilder()
    if not has_commented:
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_dobavit_kommentariy"], callback_data=f"add_comment_{circle_id}", icon_custom_emoji_id="5927118708873892465"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=back_cb, icon_custom_emoji_id="5258236805890710909"))

    text = TEXTS[lang]["k_b_p0_kommentarii"].format(p0=EMOJI['dm_label'])
    if comments:
        for comment_id, comment_user_id, text, created_at, first_name, username in comments:
            name = first_name or f"ID {comment_user_id}"
            if username:
                name = f"@{username}"
            dt = datetime.fromisoformat(created_at).strftime('%d.%m %H:%M')
            text += f"<b>{name}</b> <i>({dt})</i>\n{text}\n\n"
    else:
        text += TEXTS[lang]["k_i_kommentariev_poka"]

    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.startswith("add_comment_"))
async def add_comment_callback(callback_query: CallbackQuery, state: FSMContext):
    """Start adding a comment"""
    circle_id = callback_query.data.split("_")[-1]
    lang = (await get_user_prefs(callback_query.from_user.id))['language']

    await state.set_state(CommentStates.waiting_for_text)
    await state.update_data(circle_id=circle_id, message_id=callback_query.message.message_id)

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_otmena"], callback_data=f"view_comments_{circle_id}", icon_custom_emoji_id="5258236805890710909"))

    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_p0_napishite"].format(p0=EMOJI['dm_label']),
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    await callback_query.answer()


class CommentStates(StatesGroup):
    waiting_for_text = State()


@dp.message(CommentStates.waiting_for_text)
async def process_comment(message: Message, state: FSMContext):
    """Process comment text"""
    if not await is_bot_active():
        return

    user_id = message.from_user.id
    data = await state.get_data()
    circle_id = data.get('circle_id')
    message_id = data.get('message_id')

    prefs = await get_user_prefs(message.from_user.id)
    lang = prefs['language']
    text = message.text.strip()
    if not text or len(text) > 500:
        await message.reply(TEXTS[lang]["comment_length_error"], parse_mode='HTML')
        return

    # Save comment
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO circle_comments (circle_id, user_id, text) VALUES (?, ?, ?)",
            (circle_id, user_id, text)
        )
        await db.commit()

    # Update message to show comments
    try:
        await bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=data['message_id'],
            text=f"<b>{EMOJI['check']} {TEXTS[lang]['comment_added']}</b>\n\n{text}",
            parse_mode='HTML'
        )
    except:
        await message.answer(f"<b>{EMOJI['check']} {TEXTS[lang]['comment_added']}</b>", parse_mode='HTML')

    await state.clear()
    await message.delete()


async def show_profile_card(callback_query: CallbackQuery, profiles: list, index: int, lang: str):
    """Show a single profile card with navigation"""
    if index < 0 or index >= len(profiles):
        return

    profile = profiles[index]
    user_id, photo_id, desc, gender, c_price, dm_price, total_likes, total_dislikes, profile_purchases, total_circles = profile

    # Get user info
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT first_name, username FROM users WHERE user_id = ?", (user_id,))
        user_info = await cursor.fetchone()

    name = user_info[0] if user_info else str(user_id)
    username = f"@{user_info[1]}" if user_info and user_info[1] else TEXTS[lang]["k_net"]
    clickable_name = f"<a href='https://t.me/{username}'><b>{name}</b></a>" if username != TEXTS[lang]["k_net"] else f"<a href='tg://user?id={user_id}'><b>{name}</b></a>"

    # Если доступ уже куплен и активен — показываем цену 0, чтобы не путать
    viewer_id = callback_query.from_user.id
    await track_profile_view(user_id, viewer_id)
    has_profile, has_dm, _, _ = await get_author_access(viewer_id, user_id)
    c_price_show = 0 if has_profile else c_price
    dm_price_show = 0 if has_dm else dm_price

    kb = InlineKeyboardBuilder()

    # Action buttons - one per row with correct styles
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_kupit_profil_p0"].format(p0=c_price_show), callback_data=f"buy_profile_{index}_{user_id}", style="success", icon_custom_emoji_id="6032693626394382504"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_napisat_v_ls"].format(p0=dm_price_show) if dm_price else TEXTS[lang]["k_napisat_v_ls_2"], callback_data=f"feed_write_author_{index}_{user_id}", style="success", icon_custom_emoji_id="5927118708873892465"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sleduyuschaya_anketa"], callback_data=f"profile_nav_{(index + 1) % len(profiles)}", style="primary", icon_custom_emoji_id="5193191330079062069"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_menyu"], callback_data="back_to_main", icon_custom_emoji_id="5766994197705921104"))

    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = (TEXTS[lang]["k_devushka"] if gender == "girl" else TEXTS[lang]["k_paren"] if gender == "boy" else TEXTS[lang]["k_ne_ukazano"])
    desc_text = html.escape((await get_translated_desc(user_id, desc, lang) if desc else '') or '') or TEXTS[lang]["k_net_opisaniya"]

    dm_text = f"{dm_price_show} {EMOJI['coin']}" if dm_price else TEXTS[lang]["k_ne_prodaetsya"]

    text = (
        TEXTS[lang]["k_b_p0_p1_3"].format(p0=gender_emoji, p1=gender_text, p2=EMOJI['girl_emoji'], p3=desc_text, p4=EMOJI['rating'], p5=EMOJI['like'], p6=total_likes, p7=EMOJI['dislike'], p8=total_dislikes, p9=EMOJI['circle'], p10=total_circles, p11=EMOJI['profile'], p12=c_price_show, p13=EMOJI['coin'], p14=EMOJI['dm_label'], p15=dm_text, p16=EMOJI['purchases'], p17=profile_purchases, p18=EMOJI['info']))

    if photo_id:
        try:
            await callback_query.message.delete()
            await bot.send_photo(callback_query.from_user.id, photo_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
        except:
            await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    else:
        await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data.startswith("profile_nav_"))
async def profile_nav_callback(callback_query: CallbackQuery):
    """Navigate between profiles"""
    data = callback_query.data
    if data == "profile_nav_info":
        await callback_query.answer()
        return

    index = int(data.split("_")[-1])
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            """SELECT user_id, profile_photo, profile_desc, profile_gender, circle_price, dm_price,
                      total_likes, total_dislikes, profile_purchases, total_circles
               FROM users
               WHERE is_author_approved = 1 AND user_id != ?
               ORDER BY (total_likes + profile_purchases) DESC, total_likes DESC""", (callback_query.from_user.id,))
        profiles = await cursor.fetchall()

    await show_profile_card(callback_query, profiles, index, lang)


@dp.callback_query(F.data.startswith("view_author_"))
async def view_author_callback(callback_query: CallbackQuery):
    """View full author profile"""
    author_id = int(callback_query.data.split("_")[-1])
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']

    profile = await get_user_profile(author_id)
    if not profile or profile.get('is_author_approved') != 1:
        await callback_query.answer(TEXTS[lang]["k_anketa_ne_naydena"], show_alert=True)
        return

    clickable_name = get_clickable_name(author_id, profile.get('first_name', ''), profile.get('username', ''))
    # ... (similar to author_profile callback but for viewing other's profile)
    # Simplified for now
    await callback_query.answer(TEXTS[lang]["k_v_razrabotke"], show_alert=True)


@dp.callback_query(F.data.startswith("buy_profile_"))
async def buy_profile_callback(callback_query: CallbackQuery):
    """Buy profile access from profiles feed (24h access); back returns to the same profile"""
    parts = callback_query.data.split("_")
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    index, author_id = int(parts[2]), int(parts[3])
    buyer_id = callback_query.from_user.id

    err = await perform_profile_purchase(buyer_id, author_id, callback_query)
    if err:
        await callback_query.answer(err, show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"profile_nav_{index}", style="primary", icon_custom_emoji_id="5258236805890710909"))
    await send_or_edit_result(callback_query, buyer_id, TEXTS[lang]["k_b_profil_kuplen"], kb)
    await callback_query.answer()


# ============================================================
# Admin Commands
# ============================================================

OFFADD_PRICES = {1: 19, 7: 49, 30: 99}
OFFADD_DAYS_KEYS = {1: "offadd_d1", 7: "offadd_d7", 30: "offadd_d30"}


def _offadd_text(lang: str) -> str:
    return TEXTS[lang]["offadd_text"].format(
        e_title=EMOJI['ad_off_title'], e_info=EMOJI['ad_off_info'],
        e_bonus=EMOJI['ad_off_bonus'], e_circle=EMOJI['circle'],
        e_timer=EMOJI['timer'])


def _offadd_periods_kb(lang: str):
    kb = InlineKeyboardBuilder()
    for d in (1, 7, 30):
        kb.row(InlineKeyboardButton(
            text=TEXTS[lang][OFFADD_DAYS_KEYS[d]],
            callback_data=f"offadd_period_{d}",
            icon_custom_emoji_id="5199552030615558774",
            style="primary"))
    kb.row(InlineKeyboardButton(
        text=TEXTS[lang]["k_zakryt"], callback_data="offadd_close",
        icon_custom_emoji_id="5774077015388852135"))
    return kb


@dp.callback_query(F.data == "offadd_close")
async def offadd_close_callback(callback_query: CallbackQuery):
    """Закрыть /offadd — вернуть активное сообщение на главное меню"""
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_daily_tasks"], callback_data="daily_tasks", icon_custom_emoji_id=emoji_id('tab_tasks'))
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = (TEXTS[lang]["k_b_p0_b"].format(p0=TEXTS[lang]['main_title'].format(emoji_circles_18=EMOJI['circles_18']), p1=await get_coins_balance(user_id), p2=EMOJI['coin'], p3=await get_views_balance(user_id), p4=EMOJI['circle'], p5=TEXTS[lang]['feed_label'], p6=feed_emoji, p7=feed_label))
    try:
        await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard.as_markup())
    except Exception:
        await show_main_menu(callback_query.message, prefs)
    await callback_query.answer()


@dp.message(Command("offadd"))
async def offadd_command(message: Message):
    """/offadd - покупка отключения рекламы на выбранный период"""
    prefs = await get_user_prefs(message.from_user.id)
    lang = prefs['language']
    await send_active_message(message.from_user.id, _offadd_text(lang),
                              _offadd_periods_kb(lang), parse_mode='HTML')
    try:
        await message.delete()
    except Exception:
        pass


@dp.callback_query(F.data == "offadd_main")
async def offadd_main_callback(callback_query: CallbackQuery):
    """Назад к выбору периода отключения рекламы"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    try:
        await callback_query.message.edit_text(
            _offadd_text(lang), parse_mode='HTML',
            reply_markup=_offadd_periods_kb(lang).as_markup())
    except Exception:
        pass
    await callback_query.answer()


@dp.callback_query(F.data.startswith("offadd_period_"))
async def offadd_period_callback(callback_query: CallbackQuery):
    """Период выбран — экран оплаты монетками / назад"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    days = int(callback_query.data.rsplit("_", 1)[1])
    price = OFFADD_PRICES.get(days)
    if not price:
        await callback_query.answer()
        return
    text = TEXTS[lang]['offadd_pay_text'].format(
        e_timer=EMOJI['timer'], days=days, price=price, e_coin=EMOJI['coin'])
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(
        text=TEXTS[lang]["k_oplatit_monetkami_p0"].format(p0=price),
        callback_data=f"offadd_pay_{days}",
        icon_custom_emoji_id="5433923851882874823", style="primary"))
    kb.row(InlineKeyboardButton(
        text=TEXTS[lang]["btn_back"], callback_data="offadd_main",
        icon_custom_emoji_id="5258236805890710909"))
    try:
        await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=kb.as_markup())
    except Exception:
        pass
    await callback_query.answer()


@dp.callback_query(F.data.startswith("offadd_pay_"))
async def offadd_pay_callback(callback_query: CallbackQuery):
    """Оплата отключения рекламы монетками; при нехватке — способы пополнения"""
    user_id = callback_query.from_user.id
    lang = (await get_user_prefs(user_id))['language']
    days = int(callback_query.data.rsplit("_", 1)[1])
    price = OFFADD_PRICES.get(days)
    if not price:
        await callback_query.answer()
        return

    profile = await get_user_profile(user_id)
    if profile['coins_balance'] < price:
        missing = price - profile['coins_balance']
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_sbp"], callback_data=f"pay_sbp_{missing}", icon_custom_emoji_id="5363972466857252756", style="primary"))
        if CRYPTOBOT_TOKEN and XROCKET_TOKEN:
            kb.row(
                InlineKeyboardButton(text="CryptoBot", callback_data=f"pay_cryptobot_{missing}", icon_custom_emoji_id="5406612507034948020", style="success"),
                InlineKeyboardButton(text="xRocket", callback_data=f"pay_xrocket_{missing}", icon_custom_emoji_id="5415897719522744378", style="success"),
            )
        elif CRYPTOBOT_TOKEN:
            kb.row(InlineKeyboardButton(text="CryptoBot", callback_data=f"pay_cryptobot_{missing}", icon_custom_emoji_id="5406612507034948020", style="success"))
        elif XROCKET_TOKEN:
            kb.row(InlineKeyboardButton(text="xRocket", callback_data=f"pay_xrocket_{missing}", icon_custom_emoji_id="5415897719522744378", style="success"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_pryamoy_perevod_po"], callback_data=f"pay_direct_{missing}", icon_custom_emoji_id="5312014881677934423", style="success"))
        kb.row(InlineKeyboardButton(text="Stars", callback_data=f"pay_stars_{missing}", icon_custom_emoji_id="5433623560654441414", style="primary"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data=f"offadd_period_{days}", icon_custom_emoji_id="5258236805890710909"))

        text = TEXTS[lang]['offadd_topup'].format(
            e_wallet=EMOJI['wallet'], missing=missing, e_coin=EMOJI['coin'], days=days)
        try:
            await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=kb.as_markup())
        except Exception:
            pass
        return

    # Достаточно монет — продлеваем offadd_until от текущей даты окончания (если активно)
    now = datetime.now()
    base = now
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT offadd_until FROM users WHERE user_id = ?", (user_id,))
        orow = await cur.fetchone()
    current_until = orow[0] if orow else None
    if current_until:
        try:
            cu = datetime.fromisoformat(str(current_until))
            if cu > now:
                base = cu
        except Exception:
            pass
    new_until = base + timedelta(days=days)

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET coins_balance = coins_balance - ?, offadd_until = ? WHERE user_id = ?",
                        (price, new_until.isoformat(), user_id))
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
               VALUES (?, 'offadd_purchase', ?, ?, ?, 0, ?)""",
            (user_id, price, price // 2, f"Offadd {days} days", now.isoformat()))
        await db.commit()

    text = TEXTS[lang]['offadd_success'].format(
        e_check=EMOJI['check'], date=new_until.strftime('%d.%m.%Y'),
        e_bonus=EMOJI['ad_off_bonus'], e_circle=EMOJI['circle'], emoji_check=EMOJI['emoji_check'])
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt"], callback_data="offadd_close",
                                icon_custom_emoji_id="5774077015388852135"))
    try:
        await callback_query.message.edit_text(text, parse_mode='HTML', reply_markup=kb.as_markup())
    except Exception:
        pass
    await callback_query.answer()


@dp.message(Command("add_balance"))
async def add_balance_command(message: Message):
    """Admin command: /add_balance {user_id} {amount} - add coins to user"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']

    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("<b>Usage:</b> /add_balance <user_id> <amount>", parse_mode='HTML')
        return

    try:
        target_id = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        await message.answer(TEXTS['ru']["invalid_format_user_amount_admin"], parse_mode='HTML')
        return

    if amount <= 0:
        await message.answer(TEXTS['ru']["amount_must_be_positive"], parse_mode='HTML')
        return

    await update_coins_balance(target_id, amount)

    # Log transaction
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
               VALUES (?, 'balance_topup', ?, ?, ?, 0, ?)""",
            (target_id, amount, amount * 2, f"Админское пополнение баланса", datetime.now(timezone.utc).replace(tzinfo=None).isoformat())
        )
        await db.commit()

    await message.answer(
        TEXTS[lang]["k_b_p0_balans"].format(p0=EMOJI['check'], p1=target_id, p2=amount, p3=EMOJI['coin'], p4=amount // 2),
        parse_mode='HTML'
    )


@dp.message(Command("set_premium"))
async def set_premium_command(message: Message):
    """Admin command: /set_premium {user_id} {tier} {days}"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']

    parts = message.text.split()
    if len(parts) < 4:
        await message.answer(TEXTS['ru']["usage_set_premium_admin"], parse_mode='HTML')
        return

    try:
        target_id = int(parts[1])
        tier = parts[2].lower()
        days = int(parts[3])
    except ValueError:
        await message.answer(TEXTS['ru']["invalid_format_user_days_admin"], parse_mode='HTML')
        return

    if tier not in PREMIUM_TIERS:
        await message.answer(TEXTS['ru']["invalid_tier_admin_text"], parse_mode='HTML')
        return

    if days <= 0 or days > 365:
        await message.answer(TEXTS['ru']["days_must_be_1_365"], parse_mode='HTML')
        return

    await add_premium_days(target_id, days)
    await set_premium_tier(target_id, tier)

    # Log transaction
    price = premium_period_price(PREMIUM_TIERS[tier]["daily"], days)
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO transactions (user_id, type, amount, amount_rub, description, related_id, created_at)
               VALUES (?, 'premium_purchase', ?, ?, ?, 0, ?)""",
            (target_id, price, price // 2, f"Премиум {tier} на {days} дн. (админ)", datetime.now(timezone.utc).replace(tzinfo=None).isoformat())
        )
        await db.commit()

    await message.answer(
        TEXTS[lang]["k_b_p0_premium"].format(p0=EMOJI['check'], p1=target_id, p2=tier, p3=days),
        parse_mode='HTML'
    )


@dp.message(Command("ban"))
async def ban_command(message: Message):
    """Admin command: /ban {user_id} [reason] - ban user"""
    if message.from_user.id != ADMIN_ID:
        return

    parts = message.text.split(maxsplit=2)
    if len(parts) < 2:
        await message.answer(TEXTS['ru']["usage_ban_admin"], parse_mode='HTML')
        return

    try:
        target_id = int(parts[1])
        reason = parts[2] if len(parts) > 2 else "Rule violation"
    except ValueError:
        await message.answer(TEXTS['ru']["invalid_user_id_admin"], parse_mode='HTML')
        return

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT is_new FROM users WHERE user_id = ?", (target_id,))
        user = await cursor.fetchone()

        if not user:
            await message.answer(TEXTS['ru']["user_not_found_admin"], parse_mode='HTML')
            return

        is_banned = True
        await db.execute("UPDATE users SET is_new = ? WHERE user_id = ?", (0 if is_banned else 1, target_id))
        await db.commit()

    await message.answer(
        f"<b>{EMOJI['check']} User <code>{target_id}</code> banned</b>\n"
        f"<b>Reason:</b> {reason}",
        parse_mode='HTML'
    )


@dp.message(PaymentStates.stars_for_amount)
async def process_stars_premium_amount(message: Message, state: FSMContext):
    """Process Stars payment amount for premium"""
    if not await is_bot_active():
        return

    user_id = message.from_user.id
    data = await state.get_data()
    tier = data.get('premium_tier')
    days = data.get('days')
    original_message_id = data.get('original_message_id')
    lang = (await get_user_prefs(user_id))['language']

    if not tier or not days:
        await message.answer(TEXTS['ru']["payment_data_error_admin"], parse_mode='HTML')
        await state.clear()
        return

    tier_config = PREMIUM_TIERS.get(tier)
    if not tier_config:
        await message.answer(TEXTS['ru']["invalid_tier_admin_admin"], parse_mode='HTML')
        await state.clear()
        return

    price = premium_period_price(tier_config["daily"], days)

    # Validate Stars amount
    try:
        amount_text = message.text.strip().replace(',', '.')
        amount = float(amount_text)
    except ValueError:
        await message.reply(
            TEXTS[lang]["stars_enter_valid_number"].format(emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    # Validate amount
    min_stars = int(price * 2)  # Minimum stars needed (1 coin = 2 stars)
    max_stars = 1000000  # Reasonable max

    if amount < min_stars:
        await message.reply(
            TEXTS[lang]["stars_min_amount"].format(min_stars=min_stars, stars_emoji=EMOJI['stars'], emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    if amount > max_stars:
        await message.reply(
            TEXTS[lang]["stars_max_amount"].format(max_stars=max_stars, stars_emoji=EMOJI['stars'], emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    # Calculate coins from stars (1 coin = 2 stars)
    coins_amount = int(amount / 2)

    if coins_amount < price:
        await message.reply(
            TEXTS[lang]["stars_insufficient"].format(price=price, coin_emoji=EMOJI['coin'], emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    # Create Stars invoice
    from aiogram.types import LabeledPrice
    prices = [LabeledPrice(label=TEXTS[lang]["k_premium_p0"].format(p0=tier), amount=amount)]

    try:
        invoice = await bot.create_invoice_link(
            title=TEXTS[lang]["k_premium_p0"].format(p0=tier),
            description=TEXTS[lang]["k_premium_p0_na"].format(p0=tier, p1=days),
            payload=f"premium_{tier}_{days}",
            currency="XTR",
            prices=prices,
        )
    except Exception as e:
        print(f"Stars invoice error: {e}")
        await message.answer(
            TEXTS[lang]["stars_invoice_error"].format(emoji_info=EMOJI['info']),
            parse_mode="HTML"
        )
        return

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(
            text=TEXTS[lang]["k_p0_oplatit_p1"].format(p0=EMOJI['starsgold'], p1=amount),
            url=invoice,
            icon_custom_emoji_id="5258165702707125574",
            style="primary"
        )
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data="shop_premium",
                                icon_custom_emoji_id="5258236805890710909"))

    # Save original message ID for editing after payment
    await state.update_data(original_message_id=message.message_id, stars_amount=amount)

    try:
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                """INSERT INTO pending_payments (user_id, kind, payload, provider, provider_ref, status, created_ts, pay_chat_id, pay_message_id)
                   VALUES (?, 'premium', ?, 'stars', '', 'pending', ?, ?, NULL)""",
                (user_id, f"premium_{tier}_{days}", time.time(), message.chat.id))
            await db.commit()
    except Exception:
        pass

    # Delete user's input message
    try:
        await message.delete()
    except:
        pass

    # Send payment message
    pay_msg = await message.answer(
        TEXTS[lang]["k_b_p0_oplata"].format(p0=EMOJI['deposit'], p1=tier, p2=days, p3=EMOJI['winrate'], p4=EMOJI['stars'], p5=EXCHANGE_RATE, p6=EMOJI['dollar'], p7=EMOJI['info']),
        reply_markup=kb.as_markup(),
        parse_mode="HTML"
    )

    try:
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE pending_payments SET pay_message_id = ? WHERE user_id = ? AND provider = 'stars' AND kind = 'premium' AND payload = ? AND status = 'pending'",
                (pay_msg.message_id, user_id, f"premium_{tier}_{days}"))
            await db.commit()
    except Exception:
        pass

    await state.clear()


@dp.message(Command("broadcast"))


@dp.message(Command("stats"))
async def stats_command(message: Message):
    """Admin command: /stats - unified admin menu"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']

    # Delete user's command message
    try:
        await message.delete()
    except:
        pass

    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_statistika"]), callback_data="admin_overview", icon_custom_emoji_id="5258330865674494479"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_polzovateli"]), callback_data="admin_users", icon_custom_emoji_id="5348085180965888383")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_kontent"]), callback_data="admin_content", icon_custom_emoji_id="5258508428212445001"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_referalka"]), callback_data="admin_refs", icon_custom_emoji_id="5345899231590789685")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zadaniya"]), callback_data="admin_tasks", icon_custom_emoji_id="5346207434148980520"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_sponsory"]), callback_data="admin_sponsors", icon_custom_emoji_id="5346047231868842344")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_finansy_2"]), callback_data="admin_finance", icon_custom_emoji_id="5260221883940347555"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_topy"]), callback_data="admin_tops", icon_custom_emoji_id="5348375383316146088")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_moderaciya_2"]), callback_data="admin_moderation", icon_custom_emoji_id="5348568648254529148")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zakryt_2"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

    text = (
        TEXTS[lang]["k_b_p0_admin"].format(p0=EMOJI['stats'])
    )
    # Send new message and save its ID for future edits
    sent_msg = await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET active_msg_id = ? WHERE user_id = ?", (sent_msg.message_id, ADMIN_ID))
        await db.commit()


@dp.message(Command("check"))
async def check_user_command(message: Message):
    """Admin command: /check {user_id} - detailed user stats"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']

    args = message.text.split()
    if len(args) < 2:
        await message.answer(TEXTS[lang]["k_b_ispolzovanie_b"], parse_mode='HTML')
        return

    try:
        target_id = int(args[1])
    except ValueError:
        await message.answer(TEXTS['ru']["invalid_user_id_admin"], parse_mode='HTML')
        return

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT balance, viewed_circles, viewed_authors, language, premium_tier, premium_until, "
            "ref_earned, invited_count, completed_count, is_author_approved, "
            "profile_photo, profile_desc, profile_gender, circle_price, dm_price, "
            "total_circles, total_likes, total_dislikes, profile_views, "
            "profile_purchases, dm_purchases, total_earned, pending_circles, "
            "first_name, username, referred_by, circles_watched, ref_notify, is_new "
            "FROM users WHERE user_id = ?",
            (target_id,)
        )
        user = await cursor.fetchone()

        if not user:
            await message.answer(TEXTS['ru']["user_not_found_admin"], parse_mode='HTML')
            return

        # Get transaction stats
        cursor = await db.execute(
            "SELECT type, SUM(amount), SUM(amount_rub), COUNT(*) FROM transactions "
            "WHERE user_id = ? GROUP BY type",
            (target_id,)
        )
        tx_stats = await cursor.fetchall()

        # Get author stats if approved
        author_stats = None
        if user[10] == 1:  # is_author_approved
            cursor = await db.execute(
                "SELECT COUNT(*), SUM(likes), SUM(dislikes), SUM(views), "
                "SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) "
                "FROM circles WHERE author_id = ?",
                (target_id,)
            )
            author_stats = await cursor.fetchone()

    # Format user info
    (balance, viewed_circles, viewed_authors, language, premium_tier, premium_until,
     ref_earned, invited_count, completed_count, is_author_approved,
     profile_photo, profile_desc, profile_gender, circle_price, dm_price,
     total_circles, total_likes, total_dislikes, profile_views,
     profile_purchases, dm_purchases, total_earned, pending_circles,
     first_name, username, referred_by, circles_watched, ref_notify, is_new) = user

    clickable_name = get_clickable_name(target_id, first_name or '', username)
    username_display = f"@{username}" if username else TEXTS[lang]["k_net"]

    premium_emoji, premium_text = format_premium(premium_until, 'ru', premium_tier)
    premium_line = f"{premium_emoji} {premium_text}" if premium_tier else TEXTS[lang]["k_b_net_b"]

    # Transaction summary
    tx_summary = []
    total_topup_rub = 0
    total_premium_rub = 0
    total_ref_rub = 0
    for tx_type, sum_amount, sum_rub, count in tx_stats:
        if tx_type == 'balance_topup':
            total_topup_rub = sum_rub or 0
            tx_summary.append(TEXTS[lang]["k_p0_b_popolnenie"].format(p0=EMOJI['buy'], p1=count, p2=sum_rub or 0, p3=sum_amount or 0, p4=EMOJI['coin']))
        elif tx_type == 'premium_purchase':
            total_premium_rub = sum_rub or 0
            tx_summary.append(TEXTS[lang]["k_p0_b_premium"].format(p0=EMOJI['fire2'], p1=count, p2=sum_rub or 0, p3=sum_amount or 0, p4=EMOJI['coin']))
        elif tx_type == 'ref_earning':
            total_ref_rub = sum_rub or 0
            tx_summary.append(TEXTS[lang]["k_p0_b_referaly"].format(p0=EMOJI['referral_title'], p1=count, p2=sum_rub or 0, p3=sum_amount or 0, p4=EMOJI['coin']))
        elif tx_type == 'ref_bonus':
            tx_summary.append(TEXTS[lang]["k_p0_b_ref"].format(p0=EMOJI['gift'], p1=count, p2=sum_rub or 0, p3=sum_amount or 0, p4=EMOJI['coin']))
        elif tx_type == 'circle_purchase':
            tx_summary.append(TEXTS[lang]["k_p0_b_pokupka"].format(p0=EMOJI['author'], p1=count, p2=sum_rub or 0, p3=sum_amount or 0, p4=EMOJI['coin']))
        elif tx_type == 'dm_purchase':
            tx_summary.append(TEXTS[lang]["k_p0_b_pokupka_2"].format(p0=EMOJI['dm_label'], p1=count, p2=sum_rub or 0, p3=sum_amount or 0, p4=EMOJI['coin']))
        elif tx_type == 'author_withdraw':
            tx_summary.append(TEXTS[lang]["k_p0_b_vyvod"].format(p0=EMOJI['withdraw'], p1=count, p2=sum_rub or 0))

    tx_text = "\n".join(tx_summary) if tx_summary else TEXTS[lang]["k_i_net_operaciy"]

    # Author stats
    author_text = ""
    if author_stats:
        circles_count, total_likes, total_dislikes, total_views, active_circles = author_stats
        author_text = (
            TEXTS[lang]["k_p0_b_avtor"].format(p0=EMOJI['author'], p1=EMOJI['circle'], p2=circles_count, p3=active_circles, p4=EMOJI['like'], p5=total_likes or 0, p6=EMOJI['dislike'], p7=total_dislikes or 0, p8=EMOJI['eye'], p9=total_views or 0)
        )

    gender_text = (TEXTS[lang]["k_devushka"] if user[12] == "girl" else TEXTS[lang]["k_paren"] if user[12] == "boy" else "—")
    dm_text = f"{dm_price:,} {EMOJI['coin']}" if dm_price else TEXTS[lang]["k_ne_prodavat"]

    text = (
        TEXTS[lang]["k_b_p0_profil"].format(p0=EMOJI['user'], p1=EMOJI['user'], p2=clickable_name, p3=username_display, p4=EMOJI['user'], p5=target_id, p6=EMOJI['lang_globe'], p7=language, p8=EMOJI['premium_active'], p9=premium_line, p10=EMOJI['balance'], p11=EMOJI['coin'], p12=balance, p13=EMOJI['coin'], p14=balance // 2, p15=EMOJI['circle'], p16=viewed_circles, p17=EMOJI['author'], p18=viewed_authors, p19=EMOJI['circle'], p20=total_circles or 0, p21=pending_circles or 0, p22=EMOJI['like'], p23=total_likes or 0, p24=EMOJI['dislike'], p25=total_dislikes or 0, p26=EMOJI['eye'], p27=profile_views or 0, p28=EMOJI['buy'], p29=profile_purchases or 0, p30=EMOJI['dm_label'], p31=dm_purchases or 0, p32=EMOJI['gift'], p33=total_earned or 0, p34=EMOJI['coin'], p35=(total_earned or 0) // 2, p36=EMOJI['referral_title'], p37=EMOJI['invite'], p38=invited_count or 0, p39=EMOJI['check'], p40=completed_count or 0, p41=EMOJI['coin'], p42=ref_earned or 0, p43=EMOJI['coin'], p44=ref_earned // 2, p45=EMOJI['money'], p46=EMOJI['buy'], p47=total_topup_rub, p48=EMOJI['fire2'], p49=total_premium_rub, p50=EMOJI['referral_title'], p51=total_ref_rub, p52=author_text, p53=EMOJI['purchases'], p54=tx_text)
    )

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data=f"admin_check_{target_id}", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_tranzakcii"]), callback_data=f"admin_tx_{target_id}", icon_custom_emoji_id="5890925363067886150"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zakryt_2"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

    await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


@dp.message(Command("transactions"))
async def transactions_command(message: Message):
    """Admin command: /transactions {user_id} - detailed transaction history"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']

    args = message.text.split()
    if len(args) < 2:
        await message.answer(TEXTS[lang]["k_b_ispolzovanie_b_2"], parse_mode='HTML')
        return

    try:
        target_id = int(args[1])
    except ValueError:
        await message.answer(TEXTS['ru']["invalid_user_id_admin"], parse_mode='HTML')
        return
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT type, amount, amount_rub, bonus_amount, discount_percent, description, related_id, created_at "
            "FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
            (target_id,)
        )
        txs = await cursor.fetchall()
        
        cursor = await db.execute("SELECT first_name, username FROM users WHERE user_id = ?", (target_id,))
        user_info = await cursor.fetchone()
    
    if not txs:
        await message.answer(TEXTS['ru']["no_transactions"], parse_mode='HTML')
        return
    
    name = user_info[0] if user_info else str(target_id)
    username = f"@{user_info[1]}" if user_info and user_info[1] else ""
    
    text = TEXTS[lang]["k_b_p0_tranzakcii"].format(p0=EMOJI['purchases'], p1=name, p2=username, p3=target_id)
    
    type_emoji_map = {
        'balance_topup': EMOJI['buy'],
        'premium_purchase': EMOJI['fire2'],
        'circle_purchase': EMOJI['author'],
        'dm_purchase': EMOJI['dm_label'],
        'ref_earning': EMOJI['referral_title'],
        'ref_bonus': EMOJI['gift'],
        'author_withdraw': EMOJI['withdraw'],
    }
    
    for i, (tx_type, amount, amount_rub, bonus, discount, desc, related_id, created_at) in enumerate(txs):
        dt = datetime.fromisoformat(created_at).strftime('%d.%m %H:%M')
        
        type_emoji = type_emoji_map.get(tx_type, EMOJI['circle'])
        
        rub_text = f" ({amount_rub}₽)" if amount_rub else ""
        bonus_text = TEXTS[lang]["k_p0_bonus"].format(p0=bonus) if bonus else ""
        discount_text = f" -{discount}%" if discount else ""
        desc_text = f" — {desc}" if desc else ""
        
        prefix = "└" if i == len(txs) - 1 else "├"
        text += f"{prefix} {type_emoji} <b>{tx_type}</b>: {amount:,} {EMOJI['coin']}{rub_text}{bonus_text}{discount_text}{desc_text} [<code>{created_at}</code>]\n"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zakryt_2"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))
    
    await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


@dp.message(Command("history"))
async def history_command(message: Message):
    """User command: /history - view own transaction history with filters"""
    user_id = message.from_user.id
    
    # Default filters
    await show_transaction_history(message, user_id, page=0, tx_type=None, date_from=None, date_to=None)


async def show_transaction_history(message_or_callback, user_id: int, page: int = 0, tx_type: str = None, date_from: str = None, date_to: str = None):
    """Show transaction history with pagination and filters"""
    lang = (await get_user_prefs(user_id))['language']
    per_page = 10
    offset = page * per_page
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Build query with filters
        query = "SELECT type, amount, amount_rub, bonus_amount, discount_percent, description, related_id, created_at FROM transactions WHERE user_id = ?"
        params = [user_id]
        
        if tx_type:
            query += " AND type = ?"
            params.append(tx_type)
        if date_from:
            query += " AND date(created_at) >= date(?)"
            params.append(date_from)
        if date_to:
            query += " AND date(created_at) <= date(?)"
            params.append(date_to)
        
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([per_page, offset])
        
        cursor = await db.execute(query, params)
        txs = await cursor.fetchall()
        
        # Get total count for pagination
        count_query = "SELECT COUNT(*) FROM transactions WHERE user_id = ?"
        count_params = [user_id]
        if tx_type:
            count_query += " AND type = ?"
            count_params.append(tx_type)
        if date_from:
            count_query += " AND date(created_at) >= date(?)"
            count_params.append(date_from)
        if date_to:
            count_query += " AND date(created_at) <= date(?)"
            count_params.append(date_to)
        
        cursor = await db.execute(count_query, count_params)
        total = (await cursor.fetchone())[0]
        total_pages = (total + per_page - 1) // per_page
    
    type_emoji_map = {
        'balance_topup': EMOJI['buy'],
        'premium_purchase': EMOJI['fire2'],
        'circle_purchase': EMOJI['author'],
        'dm_purchase': EMOJI['dm_label'],
        'ref_earning': EMOJI['referral_title'],
        'ref_bonus': EMOJI['gift'],
        'author_withdraw': EMOJI['withdraw'],
    }
    
    if not txs:
        text = f"<b>{EMOJI['purchases']} {TEXTS[lang]['k_hist_title']}</b>\n\n<i>{TEXTS[lang]['no_transactions']}</i>"
    else:
        text = f"<b>{EMOJI['purchases']} {TEXTS[lang]['k_hist_title']}</b> {TEXTS[lang]['k_hist_page'].format(p0=page + 1, p1=total_pages)}\n\n"
        for i, (tx_type, amount, amount_rub, bonus, discount, desc, related_id, created_at) in enumerate(txs):
            dt = datetime.fromisoformat(created_at).strftime('%d.%m %H:%M')
            
            type_emoji = type_emoji_map.get(tx_type, EMOJI['circle'])
            
            rub_text = f" ({amount_rub}₽)" if amount_rub else ""
            bonus_text = TEXTS[lang]["k_bonus_suff"].format(p0=bonus) if bonus else ""
            discount_text = f" -{discount}%" if discount else ""
            desc_text = f" — {tx_desc(desc, lang)}" if desc else ""
            
            prefix = "└" if i == len(txs) - 1 else "├"
            text += f"{prefix} {type_emoji} <b>{tx_type_label(tx_type, lang)}</b>: {amount:,} {EMOJI['coin']}{rub_text}{bonus_text}{discount_text}{desc_text} [<code>{created_at}</code>]\n"
    
    # Pagination and filter buttons
    kb = InlineKeyboardBuilder()
    
    # Filter buttons
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_topup"], callback_data=f"history_filter_{user_id}_balance_topup", icon_custom_emoji_id="5258336354642697821"),
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_premium"], callback_data=f"history_filter_{user_id}_premium_purchase", icon_custom_emoji_id="5316994904847560645"),
    )
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_circles"], callback_data=f"history_filter_{user_id}_circle_purchase", icon_custom_emoji_id="6032594876506312598"),
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_dm"], callback_data=f"history_filter_{user_id}_dm_purchase", icon_custom_emoji_id="5927118708873892465"),
    )
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_refs"], callback_data=f"history_filter_{user_id}_ref_earning", icon_custom_emoji_id="6032609071373226027"),
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_bonuses"], callback_data=f"history_filter_{user_id}_ref_bonus", icon_custom_emoji_id="6032644646587338669"),
    )
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_date_from"], callback_data=f"history_date_from_{user_id}", icon_custom_emoji_id="6037083366438737901"),
        InlineKeyboardButton(text=TEXTS[lang]["k_hist_date_to"], callback_data=f"history_date_to_{user_id}", icon_custom_emoji_id="6037083366438737901"),
    )
    
    # Pagination
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text=TEXTS[lang]["k_nazad"], callback_data=f"history_page_{user_id}_{page-1}_{tx_type or ''}_{date_from or ''}_{date_to or ''}", icon_custom_emoji_id="5258236805890710909"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton(text=TEXTS[lang]["k_hist_next"], callback_data=f"history_page_{user_id}_{page+1}_{tx_type or ''}_{date_from or ''}_{date_to or ''}", icon_custom_emoji_id="5193191330079062069"))
    if nav_row:
        kb.row(*nav_row)
    
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_hist_reset"], callback_data=f"history_reset_{user_id}", icon_custom_emoji_id="5774022692642492953"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt_2"], callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))
    
    if hasattr(message_or_callback, 'message'):
        # It's a Message
        await message_or_callback.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    else:
        # It's a CallbackQuery
        await message_or_callback.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("history_page_"))
async def history_page_callback(callback_query: CallbackQuery):
    """Handle pagination"""
    parts = callback_query.data.split("_")
    user_id = int(parts[2])
    page = int(parts[3])
    tx_type = parts[4] if len(parts) > 4 and parts[4] else None
    date_from = parts[5] if len(parts) > 5 and parts[5] else None
    date_to = parts[6] if len(parts) > 6 and parts[6] else None
    
    await show_transaction_history(callback_query, user_id, page, 
                                   tx_type if tx_type else None,
                                   date_from if date_from else None,
                                   date_to if date_to else None)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("history_filter_"))
async def history_filter_callback(callback_query: CallbackQuery):
    """Handle filter selection"""
    parts = callback_query.data.split("_")
    user_id = int(parts[2])
    filter_type = parts[3]
    
    await show_transaction_history(callback_query, user_id, page=0, 
                                   tx_type=filter_type if filter_type != "all" else None)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("history_date_from_"))
async def history_date_from_callback(callback_query: CallbackQuery):
    """Prompt user for date from"""
    user_id = int(callback_query.data.split("_")[-1])
    await callback_query.message.answer(
        TEXTS['ru']["enter_start_date"],
        parse_mode='HTML'
    )
    # TODO: Implement date input handling via FSM


@dp.callback_query(F.data.startswith("history_date_to_"))
async def history_date_to_callback(callback_query: CallbackQuery):
    """Prompt user for date to"""
    user_id = int(callback_query.data.split("_")[-1])
    await callback_query.message.answer(
        TEXTS['ru']["enter_end_date"],
        parse_mode='HTML'
    )
    # TODO: Implement date input handling via FSM


@dp.callback_query(F.data.startswith("history_page_"))
async def history_page_callback(callback_query: CallbackQuery):
    """Handle pagination"""
    parts = callback_query.data.split("_")
    user_id = int(parts[2])
    page = int(parts[3])
    tx_type = parts[4] if len(parts) > 4 and parts[4] else None
    date_from = parts[5] if len(parts) > 5 and parts[5] else None
    date_to = parts[6] if len(parts) > 6 and parts[6] else None
    
    await show_transaction_history(callback_query, user_id, page, 
                                   tx_type if tx_type else None,
                                   date_from if date_from else None,
                                   date_to if date_to else None)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("history_filter_"))
async def history_filter_callback(callback_query: CallbackQuery):
    """Handle filter selection"""
    parts = callback_query.data.split("_")
    user_id = int(parts[2])
    filter_type = parts[3]
    
    await show_transaction_history(callback_query, user_id, page=0, 
                                   tx_type=filter_type if filter_type != "all" else None)
    await callback_query.answer()


@dp.callback_query(F.data.startswith("history_reset_"))
async def history_reset_callback(callback_query: CallbackQuery):
    """Reset all filters"""
    user_id = int(callback_query.data.split("_")[-1])
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    await show_transaction_history(callback_query, user_id, page=0, tx_type=None, date_from=None, date_to=None)
    await callback_query.answer(TEXTS[lang]["k_filtry_sbrosheny"])

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT type, amount, amount_rub, bonus_amount, discount_percent, description, related_id, created_at "
            "FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
            (target_id,)
        )
        txs = await cursor.fetchall()

        cursor = await db.execute("SELECT first_name, username FROM users WHERE user_id = ?", (target_id,))
        user_info = await cursor.fetchone()

    if not txs:
        await message.answer(TEXTS['ru']["no_transactions"], parse_mode='HTML')
        return

    name = user_info[0] if user_info else str(target_id)
    username = f"@{user_info[1]}" if user_info and user_info[1] else ""
    
    text = TEXTS[lang]["k_b_p0_tranzakcii"].format(p0=EMOJI['purchases'], p1=name, p2=username, p3=target_id)

    type_emoji_map = {
        'balance_topup': EMOJI['buy'],
        'premium_purchase': EMOJI['fire2'],
        'circle_purchase': EMOJI['author'],
        'dm_purchase': EMOJI['dm_label'],
        'ref_earning': EMOJI['referral_title'],
        'ref_bonus': EMOJI['gift'],
        'author_withdraw': EMOJI['withdraw'],
    }
    
    for i, (tx_type, amount, amount_rub, bonus, discount, desc, related_id, created_at) in enumerate(txs):
        dt = datetime.fromisoformat(created_at).strftime('%d.%m %H:%M')
        
        type_emoji = type_emoji_map.get(tx_type, EMOJI['circle'])

        rub_text = f" ({amount_rub}₽)" if amount_rub else ""
        bonus_text = TEXTS[lang]["k_p0_bonus"].format(p0=bonus) if bonus else ""
        discount_text = f" -{discount}%" if discount else ""
        desc_text = f" — {desc}" if desc else ""
        
        prefix = "└" if i == len(txs) - 1 else "├"
        text += f"{prefix} {type_emoji} <b>{tx_type}</b>: {amount:,} {EMOJI['coin']}{rub_text}{bonus_text}{discount_text}{desc_text} [<code>{created_at}</code>]\n"

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["k_zakryt_2"], callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

    await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


# ===== Admin callbacks for /stats menu =====

@dp.callback_query(F.data == "admin_users")
async def admin_users_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    # Get deltas
    total_users_delta, _ = await get_delta("total_users", 1)
    bots_delta, _ = await get_delta("bots", 1)
    active_24h_delta, _ = await get_delta("active_24h", 1)
    premium_users_delta, _ = await get_delta("premium_users", 1)
    authors_delta, _ = await get_delta("authors", 1)
    
    # Current values
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_new = 1")
        bots = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE circles_watched_today > 0")
        active_24h = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_new = 0")
        humans = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE premium_until IS NOT NULL AND premium_until > datetime('now')")
        premium_users = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_author_approved = 1")
        authors = (await cursor.fetchone())[0]
        
        cursor = await db.execute("""
            SELECT language, COUNT(*) FROM users GROUP BY language
        """)
        lang_stats = await cursor.fetchall()
        
        cursor = await db.execute("""
            SELECT feed_type, COUNT(*) FROM users GROUP BY feed_type
        """)
        feed_stats = await cursor.fetchall()
        
        cursor = await db.execute("""
            SELECT premium_tier, COUNT(*) FROM users WHERE premium_tier != '' GROUP BY premium_tier
        """)
        tier_stats = await cursor.fetchall()
    
    # Health indicator
    active_ratio = (active_24h / total_users * 100) if total_users > 0 else 0
    health = "🟢" if active_ratio >= 10 else "🟡" if active_ratio >= 5 else "🔴"
    
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    def d(val: int) -> str:
        s = str(val)
        return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""
    
    sec_main = fmt_section(TEXTS[lang]["k_polzovateli"], str(total_users_delta), [
        fmt_row(TEXTS[lang]["k_vsego"], f'{total_users:,}'),
        fmt_row(TEXTS[lang]["k_boty"], f'{bots:,}', str(bots_delta)),
        fmt_row(TEXTS[lang]["k_lyudi"], f'{humans:,}'),
        fmt_row(TEXTS[lang]["k_premium_2"], f'{premium_users:,}', str(premium_users_delta)),
        fmt_row(TEXTS[lang]["k_avtory_2"], f'{authors:,}', str(authors_delta)),
    ])
    
    # Languages
    lang_lines = []
    for lang_, count in lang_stats:
        lang_lines.append(fmt_row(lang_.upper(), f'{count:,}'))
    if not lang_lines:
        lang_lines.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ''))
    sec_langs = fmt_section(TEXTS[lang]["k_yazyki"], '', lang_lines)
    
    # Feed types
    feed_lines = []
    for feed, count in feed_stats:
        feed_label = {'girl': TEXTS[lang]["k_devochki"], 'boy': TEXTS[lang]["k_malchiki"], 'any': TEXTS[lang]["k_lyubye"]}.get(feed, feed)
        feed_lines.append(fmt_row(feed_label, f'{count:,}'))
    if not feed_lines:
        feed_lines.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ''))
    sec_feeds = fmt_section(TEXTS[lang]["k_lenta"], '', feed_lines)
    
    # Premium tiers
    tier_lines = []
    for tier, count in tier_stats:
        tier_emoji = {'lite': '🔥', 'premium': '🔥', 'max': '🔥'}.get(tier, '💎')
        tier_lines.append(fmt_row(f'{tier_emoji} {tier.capitalize()}', f'{count:,}'))
    if not tier_lines:
        tier_lines.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ''))
    sec_tiers = fmt_section(TEXTS[lang]["k_premium_po_tire"], '', tier_lines)
    
    text = (
        TEXTS[lang]["k_b_p0_polzovateli"].format(p0=EMOJI['user'], p1=health, p2=sec_main, p3=sec_langs, p4=sec_feeds, p5=sec_tiers)
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_users", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_stat_tx")
async def admin_stat_tx_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("""
            SELECT type, COUNT(*), SUM(amount_rub), SUM(amount)
            FROM transactions GROUP BY type
        """)
        tx_stats = await cursor.fetchall()

        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'balance_topup'")
        total_topup_rub = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT COUNT(*) FROM transactions WHERE type = 'balance_topup'")
        total_topup_count = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'premium_purchase'")
        total_premium_rub = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT COUNT(*) FROM transactions WHERE type = 'premium_purchase'")
        total_premium_count = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'circle_purchase'")
        total_profile_rub = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT COUNT(*) FROM transactions WHERE type = 'circle_purchase'")
        total_profile_count = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'dm_purchase'")
        total_dm_rub = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT COUNT(*) FROM transactions WHERE type = 'dm_purchase'")
        total_dm_count = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'author_withdraw'")
        total_withdraw_rub = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT COUNT(*) FROM transactions WHERE type = 'author_withdraw'")
        total_withdraw_count = (await cursor.fetchone())[0] or 0

    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    def d(val: int) -> str:
        s = str(val)
        return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""
    
    sec_tx = fmt_section(TEXTS[lang]["k_statistika_tranzakciy"], '', [
        fmt_row(TEXTS[lang]["k_popolneniya"], TEXTS[lang]["k_p0_op_p1"].format(p0=total_topup_count, p1=total_topup_rub)),
        fmt_row(TEXTS[lang]["k_premium_2"], TEXTS[lang]["k_p0_op_p1"].format(p0=total_premium_count, p1=total_premium_rub)),
        fmt_row(TEXTS[lang]["k_profili"], TEXTS[lang]["k_p0_op_p1"].format(p0=total_profile_count, p1=total_profile_rub)),
        fmt_row(TEXTS[lang]["k_lichka"], TEXTS[lang]["k_p0_op_p1"].format(p0=total_dm_count, p1=total_dm_rub)),
        fmt_row(TEXTS[lang]["k_vyvody_avtorov"], TEXTS[lang]["k_p0_op_p1"].format(p0=total_withdraw_count, p1=total_withdraw_rub)),
        fmt_row(TEXTS[lang]["k_vsego_oborota"], f'{total_topup_rub + total_premium_rub + total_profile_rub + total_dm_rub + total_withdraw_rub:,}₽'),
    ])
    
    text = TEXTS[lang]["k_b_p0_statistika"].format(p0=EMOJI['money'], p1=sec_tx)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_stat_tx", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_stats_menu")
async def admin_stats_menu_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_statistika"]), callback_data="admin_overview", icon_custom_emoji_id="5258330865674494479"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_polzovateli"]), callback_data="admin_users", icon_custom_emoji_id="5348085180965888383")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_kontent"]), callback_data="admin_content", icon_custom_emoji_id="5258508428212445001"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_referalka"]), callback_data="admin_refs", icon_custom_emoji_id="5345899231590789685")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zadaniya"]), callback_data="admin_tasks", icon_custom_emoji_id="5346207434148980520"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_sponsory"]), callback_data="admin_sponsors", icon_custom_emoji_id="5346047231868842344")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_finansy_2"]), callback_data="admin_finance", icon_custom_emoji_id="5260221883940347555"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_topy"]), callback_data="admin_tops", icon_custom_emoji_id="5348375383316146088")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_moderaciya_2"]), callback_data="admin_moderation", icon_custom_emoji_id="5348568648254529148")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zakryt_2"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))

    text = (
        TEXTS[lang]["k_b_p0_admin"].format(p0=EMOJI['stats'])
    )
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_overview")
async def admin_overview_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    # Get all metrics with deltas
    total_users_delta, _ = await get_delta("total_users", 1)
    active_users_delta, _ = await get_delta("active_users", 1)
    premium_users_delta, _ = await get_delta("premium_users", 1)
    authors_delta, _ = await get_delta("authors", 1)
    bots_delta, _ = await get_delta("bots", 1)
    active_24h_delta, _ = await get_delta("active_24h", 1)
    active_circles_delta, _ = await get_delta("active_circles", 1)
    pending_circles_delta, _ = await get_delta("pending_circles", 1)
    total_views_delta, _ = await get_delta("total_views", 1)
    views_24h_delta, _ = await get_delta("views_24h", 1)
    topup_rub_delta, _ = await get_delta("topup_rub", 1)
    topup_count_delta, _ = await get_delta("topup_count", 1)
    withdraw_rub_delta, _ = await get_delta("withdraw_rub", 1)
    author_rub_delta, _ = await get_delta("author_rub", 1)
    special_completed_delta, _ = await get_delta("special_completed", 1)
    any_completed_delta, _ = await get_delta("any_completed", 1)
    total_invited_delta, _ = await get_delta("total_invited", 1)
    total_completed_delta, _ = await get_delta("total_completed", 1)
    total_ref_earned_delta, _ = await get_delta("total_ref_earned", 1)
    own_subs_24h_delta, _ = await get_delta("own_subs_24h", 1)
    pf_subs_24h_delta, _ = await get_delta("pf_subs_24h", 1)
    # Task metrics
    tasks_completed_delta, _ = await get_delta("tasks_completed", 1)
    tasks_views_earned_delta, _ = await get_delta("tasks_views_earned", 1)
    tasks_coins_earned_delta, _ = await get_delta("tasks_coins_earned", 1)
    # Sponsor metrics
    own_subs_total_delta, _ = await get_delta("own_subs_completed", 1)
    own_unique_delta, _ = await get_delta("own_unique", 1)
    own_views_issued_delta, _ = await get_delta("own_views_issued", 1)
    pf_subs_total_delta, _ = await get_delta("pf_subs_completed", 1)
    pf_unique_delta, _ = await get_delta("pf_unique", 1)
    pf_views_issued_delta, _ = await get_delta("pf_views_issued", 1)

    # Current values
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cursor.fetchone())[0]

        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE created_at > datetime('now', '-1 day')")
        new_users_24h = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_new = 1")
        bots = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE circles_watched_today > 0")
        active_24h = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_new = 0")
        humans = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE premium_until IS NOT NULL AND premium_until > datetime('now')")
        premium_users = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_author_approved = 1")
        authors = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM circles WHERE status = 1")
        active_circles = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT COUNT(*) FROM circles WHERE status IN (2, 3)")
        pending_circles = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(views) FROM circles WHERE status = 1")
        total_views = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM circle_views WHERE date(created_at) = date('now')")
        views_24h = (await cursor.fetchone())[0] or 0
        
        # All-time finance stats
        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'balance_topup'")
        topup_all = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'premium_purchase'")
        premium_purchases_rub = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'author_withdraw'")
        withdraw_all = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM daily_tasks WHERE json_array_length(completed_json) = 5")
        special_reward_recipients = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM daily_tasks WHERE json_array_length(completed_json) > 0")
        any_completed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(invited_count) FROM users")
        total_invited = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(completed_count) FROM users")
        total_completed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(ref_earned) FROM users")
        total_ref_earned = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE invited_count > 0")
        users_with_refs = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'own' AND action IN ('subscribed', 'issued') AND date(created_at, 'unixepoch') = date('now')")
        own_subs_24h = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'piarflow' AND action IN ('subscribed', 'issued') AND date(created_at, 'unixepoch') = date('now')")
        pf_subs_24h = (await cursor.fetchone())[0] or 0
        
        # Спонсоры: единый слой метрик sponsors_core.stats
        pfm = await piarflow_metrics(sponsor_integration)
        lm = await local_metrics(db)
        om = await own_core.own_metrics("krug")
        own_total, own_views_issued, own_unique = om["subs"], lm["own_issued"], om["unique"]
        pf_sold_subs, pf_completed = pfm["sold_subs"], pfm["counted"]
        pf_views_issued, pf_unique = lm["pf_issued"], lm["pf_unique"]
        pf_earned, pf_available = pfm["earned"], pfm["available"]
        piarflow_bot = {"earned": pfm["earned"]}
        sponsor_earned_all = sum((await sponsors_earned(sponsor_integration, "krug")).values())
        
        # All-time task stats: всего выполненных заданий = строк в daily_task_completions
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_task_completions'")
        if await cursor.fetchone():
            cursor = await db.execute("SELECT COUNT(*) FROM daily_task_completions")
            tasks_completed_all = (await cursor.fetchone())[0] or 0
            cursor = await db.execute("SELECT COUNT(*) FROM daily_task_completions WHERE date(completed_at) = date('now')")
            tasks_completed_24h = (await cursor.fetchone())[0] or 0
        else:
            tasks_completed_all = tasks_completed_24h = 0
        cursor = await db.execute("SELECT COUNT(*) FROM daily_tasks WHERE json_array_length(completed_json) > 0")
        tasks_started_all = (await cursor.fetchone())[0] or 0
        
        # Get likes/dislikes for overview
        cursor = await db.execute("SELECT SUM(likes) FROM circles WHERE status = 1")
        total_likes = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT SUM(dislikes) FROM circles WHERE status = 1")
        total_dislikes = (await cursor.fetchone())[0] or 0
        total_ratings = total_likes + total_dislikes
        
        # Views/coins earned from tasks (from daily_task_completions)
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_task_completions'")
        if await cursor.fetchone():
            cursor = await db.execute("SELECT COALESCE(SUM(reward_views),0), COALESCE(SUM(reward_coins),0) FROM daily_task_completions")
            task_views_earned, task_coins_earned = (await cursor.fetchone()) or (0, 0)
        else:
            task_views_earned = task_coins_earned = 0
        
        # 24h task category stats (check if table exists)
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_task_completions'")
        has_completions_table = await cursor.fetchone()
        
        if has_completions_table:
            cursor = await db.execute("""
                SELECT category, COUNT(*) 
                FROM daily_task_completions
                WHERE date(completed_at) = date('now')
                GROUP BY category
            """)
            task_cats_24h = dict(await cursor.fetchall())
        else:
            task_cats_24h = {}
        
        # Add online stats (need last_activity column)
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE last_activity IS NOT NULL AND last_activity > datetime('now', '-5 minutes')")
        online_5m = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE last_activity IS NOT NULL AND last_activity > datetime('now', '-24 hours')")
        online_24h = (await cursor.fetchone())[0] or 0
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE last_activity IS NOT NULL AND last_activity > datetime('now', '-30 days')")
        online_30d = (await cursor.fetchone())[0] or 0
    
    # Health indicators
    referral_conversion = (total_completed / total_invited * 100) if total_invited > 0 else 0
    ref_health = await get_health_indicator("referral_conversion", referral_conversion)
    mod_health = await get_health_indicator("pending_moderation", pending_circles)
    
    profit_all = topup_all + sponsor_earned_all - withdraw_all
    
    # Helper for delta formatting
    def d(val: int) -> str:
        s = str(val)
        return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""
    
    # Build pre-formatted tables (monospace, perfect alignment in Telegram)
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    sec_users = fmt_section(TEXTS[lang]["k_polzovateli"], str(total_users_delta), [
        fmt_row(TEXTS[lang]["k_vsego"], f'{total_users:,}', str(total_users_delta)),
        fmt_row(TEXTS[lang]["k_za_24ch"], f'{new_users_24h:,}'),
        fmt_row(TEXTS[lang]["k_onlayn_5_min"], f'{online_5m:,}'),
        fmt_row(TEXTS[lang]["k_onlayn_24ch"], f'{online_24h:,}'),
        fmt_row(TEXTS[lang]["k_onlayn_30_dn"], f'{online_30d:,}'),
        fmt_row(TEXTS[lang]["k_boty"], f'{bots:,}', str(bots_delta)),
        fmt_row(TEXTS[lang]["k_lyudi"], f'{humans:,}'),
        fmt_row(TEXTS[lang]["k_premium_2"], f'{premium_users:,}', str(premium_users_delta)),
        fmt_row(TEXTS[lang]["k_avtory_2"], f'{authors:,}', str(authors_delta)),
    ])

    sec_circles = fmt_section(TEXTS[lang]["k_kruzhki"], str(active_circles_delta), [
        fmt_row(TEXTS[lang]["k_kruzhkov"], f'{active_circles:,}'),
        fmt_row(TEXTS[lang]["k_prosmotrov"], f'{total_views:,}', str(total_views_delta)),
        fmt_row(TEXTS[lang]["k_ocenok"], f'{total_ratings:,}'),
    ])
    
    sec_finance = fmt_section(TEXTS[lang]["k_finansy_za_vse"], '', [
        fmt_row(TEXTS[lang]["k_popolneniya"], f'{topup_all:,.2f}₽', ''),
        fmt_row(TEXTS[lang]["k_piarflow_zarabotok"], f'{sponsor_earned_all:,.2f}₽', ''),
        fmt_row(TEXTS[lang]["k_vyvody_avtorov"], f'{withdraw_all:,.2f}₽', ''),
        fmt_row(TEXTS[lang]["k_pribyl_2"], f'{profit_all:,.2f}₽', ''),
    ])
    
    sec_tasks = fmt_section(TEXTS[lang]["k_zadaniya"], str(tasks_completed_delta), [
        fmt_row(TEXTS[lang]["k_vsego_vypolneno"], f'{tasks_completed_all:,}', ''),
        fmt_row(TEXTS[lang]["k_vypolneno_24ch"], f'{tasks_completed_24h:,}', ''),
        fmt_row(TEXTS[lang]["k_nachali_vypolnenie"], f'{tasks_started_all:,}', str(any_completed_delta)),
        fmt_row(TEXTS[lang]["k_osobyh_nagrad_5"], f'{special_reward_recipients:,}', str(special_completed_delta)),
        fmt_row(TEXTS[lang]["k_prosmotrov_polucheno"], f'{task_views_earned:,}', str(tasks_views_earned_delta)),
        fmt_row(TEXTS[lang]["k_monet_polucheno"], f'{task_coins_earned:,}', str(tasks_coins_earned_delta)),
        fmt_row(TEXTS[lang]["k_po_kategoriyam"], f"💎{task_cats_24h.get('donation',0)} 🔴{task_cats_24h.get('hard',0)} 🟡{task_cats_24h.get('medium',0)} 🟢{task_cats_24h.get('easy',0)}", ''),
    ])
    
    sec_refs = fmt_section(TEXTS[lang]["k_referalka"], str(total_invited_delta), [
        fmt_row(TEXTS[lang]["k_priglasheno_2"], f'{total_invited:,}', ''),
        fmt_row(TEXTS[lang]["k_vypolnili_uslovie"], f'       {total_completed:,} ({referral_conversion:.2f}%)', str(total_completed_delta)),
        fmt_row(TEXTS[lang]["k_zarabotano_refovodami"], f'{total_ref_earned:,}', str(total_ref_earned_delta)),
        fmt_row(TEXTS[lang]["k_refovodov"], f'{users_with_refs:,}', ''),
    ])
    
    # OWN + PIARFLOW sponsor summary (same format as admin_sponsors)
    own_total_delta, _ = await get_delta("own_total", 1)
    pf_subs_total_delta, _ = await get_delta("pf_subs_completed", 1)
    
    sec_own = fmt_section(TEXTS[lang]["k_sponsory_own"], str(own_total_delta), [
        fmt_row(TEXTS[lang]["k_podpisok"], f'{own_total:,}'),
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{own_views_issued:,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{own_unique:,}'),
    ])
    
    pool = await pool_metrics("krug")
    _pm = pool["total"]
    _mg_earn = (await sponsor_integration.get_service_stats("mgram")).get("earnings") or {}
    try:
        _mg_earned = float(_mg_earn.get("total_earned") or 0)
    except (TypeError, ValueError):
        _mg_earned = 0.0
    _tg_stats = await sponsor_integration.get_service_stats("tgrass")
    try:
        _tg_earned = float(_tg_stats.get("total_earned") or 0)
    except (TypeError, ValueError):
        _tg_earned = 0.0
    _tf_stats = await sponsor_integration.get_service_stats("trafsly")
    try:
        _tf_earned = float(_tf_stats.get("total_earned") or 0)
    except (TypeError, ValueError):
        _tf_earned = 0.0
    _ty_stats = await sponsor_integration.get_service_stats("traffy")
    try:
        _ty_earned = float(_ty_stats.get("total_earned_rub") or 0)
    except (TypeError, ValueError):
        _ty_earned = 0.0
    _ln_stats = await sponsor_integration.get_service_stats("linkni")
    try:
        _ln_earned = float(_ln_stats.get("total_earned_rub") or 0)
    except (TypeError, ValueError):
        _ln_earned = 0.0
    _bh_stats = await sponsor_integration.get_service_stats("botohub")
    try:
        _bh_earned = float(_bh_stats.get("total_earned_rub") or 0)
    except (TypeError, ValueError):
        _bh_earned = 0.0
    _earned_all = pf_earned + pool["by_source"].get("flyer", {}).get("earned_est", 0) + (_mg_earned or pool["by_source"].get("mgram", {}).get("earned_est", 0)) + (_tg_earned or pool["by_source"].get("tgrass", {}).get("earned_est", 0)) + (_bh_earned or pool["by_source"].get("botohub", {}).get("earned_est", 0)) + (_tf_earned or pool["by_source"].get("trafsly", {}).get("earned_est", 0)) + _ty_earned + (_ln_earned or pool["by_source"].get("linkni", {}).get("earned_est", 0))
    _subs_all = pf_sold_subs + sum(s.get("subscribed", 0) for src, s in pool["by_source"].items() if src != "piarflow")
    sec_pf = fmt_section(TEXTS[lang]["k_sponsory_all"], str(pf_subs_total_delta), [
        fmt_row(TEXTS[lang]["k_podpisok"], f'{_subs_all:,}'),
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{_pm["issued"]:,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{_pm["unique_users"]:,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{_earned_all:,.2f}₽'),
    ])
    
    # Card-style sections
    text = (
        TEXTS[lang]["k_b_p0_statistika_2"].format(p0=EMOJI['stats'], p1=ref_health, p2=mod_health, p3=sec_users, p4=sec_circles, p5=sec_finance, p6=sec_tasks, p7=sec_refs, p8=sec_own, p9=sec_pf)
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_overview", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_content")
async def admin_content_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    # Get deltas
    active_circles_delta, _ = await get_delta("active_circles", 1)
    pending_circles_delta, _ = await get_delta("pending_circles", 1)
    total_views_delta, _ = await get_delta("total_views", 1)
    views_24h_delta, _ = await get_delta("views_24h", 1)
    
    # Current values
    async with aiosqlite.connect(get_db_path()) as db:
        # Circles
        cursor = await db.execute("SELECT status, COUNT(*) FROM circles GROUP BY status")
        circles_by_status = await cursor.fetchall()
        circles_by_status_dict = dict(circles_by_status)
        pending_circles = circles_by_status_dict.get(2, 0) + circles_by_status_dict.get(3, 0)
        active_circles = circles_by_status_dict.get(1, 0)
        
        cursor = await db.execute("SELECT SUM(views) FROM circles WHERE status = 1")
        total_views = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(likes) FROM circles WHERE status = 1")
        total_likes = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(dislikes) FROM circles WHERE status = 1")
        total_dislikes = (await cursor.fetchone())[0] or 0
        total_ratings = total_likes + total_dislikes
        
        # Check for circles with status=1 but missing video_hash (improperly approved)
        cursor = await db.execute("SELECT COUNT(*) FROM circles WHERE status = 1 AND (video_hash IS NULL OR video_hash = '')")
        active_no_hash = (await cursor.fetchone())[0] or 0
        
        # Circles 24h
        cursor = await db.execute("SELECT COUNT(*) FROM circles WHERE date(created_at) = date('now')")
        circles_24h = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM circle_views WHERE date(created_at) = date('now')")
        views_24h = (await cursor.fetchone())[0] or 0
        
        # Authors
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_author_approved = 1")
        total_authors = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM author_applications WHERE status = 2")
        pending_apps = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM author_applications WHERE status = 1")
        rejected_apps = (await cursor.fetchone())[0] or 0
        
        # Author earnings: actual author_earned from purchase tables (coins), rub = coins / 2
        cursor = await db.execute("SELECT COUNT(*), COALESCE(SUM(author_earned), 0) FROM profile_purchases")
        pp_count, pp_earned = await cursor.fetchone()
        cursor = await db.execute("SELECT COUNT(*), COALESCE(SUM(author_earned), 0) FROM dm_purchases")
        dm_count, dm_earned = await cursor.fetchone()
        cursor = await db.execute("""
            SELECT COUNT(*), COALESCE(SUM(author_earned), 0) FROM (
              SELECT p.author_earned FROM profile_purchases p WHERE EXISTS(
                 SELECT 1 FROM profile_purchases q WHERE q.buyer_id = p.buyer_id AND q.author_id = p.author_id AND q.id < p.id)
              UNION ALL
              SELECT d.author_earned FROM dm_purchases d WHERE EXISTS(
                 SELECT 1 FROM dm_purchases e WHERE e.buyer_id = d.buyer_id AND e.author_id = d.author_id AND e.id < d.id))""")
        repeat_count, repeat_earned = await cursor.fetchone()

        total_author_earned = (pp_earned or 0) + (dm_earned or 0)
        total_author_earned_rub = total_author_earned / 2

        # Premium purchases: per-tier stats from transaction descriptions
        cursor = await db.execute(
            "SELECT user_id, amount, description FROM transactions WHERE type = 'premium_purchase'")
        prem_rows_raw = await cursor.fetchall()

        # Top authors by earnings
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, u.total_earned
            FROM users u
            WHERE u.is_author_approved = 1 AND u.total_earned > 0
            ORDER BY u.total_earned DESC
            LIMIT 5
        """)
        top_authors = await cursor.fetchall()
    
    status_emoji = {0: EMOJI['timer'], 1: EMOJI['circle'], 2: EMOJI['check_close'], 4: EMOJI['ban']}
    status_name = {0: TEXTS[lang]["k_moderaciya"], 1: TEXTS[lang]["k_aktivnye"], 2: TEXTS[lang]["k_otklonennye"], 4: TEXTS[lang]["k_udalennye"]}
    
    # Health indicator
    mod_health = await get_health_indicator("pending_moderation", pending_apps)
    
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    def d(val: int) -> str:
        s = str(val)
        return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""
    
    sec_circles = fmt_section(TEXTS[lang]["k_kruzhki"], str(active_circles_delta), [
        fmt_row(TEXTS[lang]["k_kruzhkov"], f'{active_circles:,}'),
        fmt_row(TEXTS[lang]["k_na_moderacii_2"], f'{pending_circles:,}', str(pending_circles_delta)),
        fmt_row(TEXTS[lang]["k_otkloneno"], f'{dict(circles_by_status).get(0, 0):,}'),
        fmt_row(TEXTS[lang]["k_dublikaty"], f'{dict(circles_by_status).get(5, 0):,}'),
        fmt_row(TEXTS[lang]["k_udalennye"], f'{dict(circles_by_status).get(4, 0):,}'),
        fmt_row(TEXTS[lang]["k_prosmotry"], f'{total_views:,}', str(total_views_delta)),
        fmt_row(TEXTS[lang]["k_prosmotry_24ch"], f'{views_24h:,}', str(views_24h_delta)),
        fmt_row(TEXTS[lang]["k_ocenok"], f'{total_ratings:,}'),
        fmt_row(TEXTS[lang]["k_layki"], f'{total_likes:,}'),
        fmt_row(TEXTS[lang]["k_dizlayki"], f'{total_dislikes:,}'),
    ])
    
    sec_authors = fmt_section(TEXTS[lang]["k_avtory"], '', [
        fmt_row(TEXTS[lang]["k_vsego"], f'{total_authors:,}'),
        fmt_row(TEXTS[lang]["k_na_moderacii_2"], f'{pending_apps:,}'),
        fmt_row(TEXTS[lang]["k_otkloneno"], f'{rejected_apps:,}'),
    ])

    sec_earnings = fmt_section(TEXTS[lang]["k_dohod_avtorov"], '', [
        fmt_row(TEXTS[lang]["k_profili"], f'      {pp_count} • {pp_earned or 0:,} ({(pp_earned or 0) / 2:,.2f}₽)'),
        fmt_row(TEXTS[lang]["k_lichki"], f'      {dm_count} • {dm_earned or 0:,} ({(dm_earned or 0) / 2:,.2f}₽)'),
        fmt_row(TEXTS[lang]["k_povtornye_skidka"], f'      {repeat_count:,} • {repeat_earned or 0:,} ({(repeat_earned or 0) / 2:,.2f}₽)'),
        fmt_row(TEXTS[lang]["k_itogo"], f'      {total_author_earned:,} ({total_author_earned_rub:,.2f}₽)'),
    ])
    
    # Top 5 authors
    top_lines = []
    if top_authors:
        for i, (uid, fname, uname, earned) in enumerate(top_authors, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            top_lines.append(fmt_row(f'{i}. {name}', f'{earned:,.0f} ({earned / 2:,.2f}₽)'))
    else:
        top_lines.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ''))
    
    sec_top = fmt_section(TEXTS[lang]["k_top_5_avtorov"], '', top_lines)

    # Premium stats: per-tier purchases, coins spent, unique buyers
    prem_tiers = {"LITE": [0, 0, 0], "PRIME": [0, 0, 0], "MAX": [0, 0, 0]}
    prem_other = [0, 0, 0]
    prem_buyers = set()
    for uid, amount, desc in prem_rows_raw:
        prem_buyers.add(uid)
        m = re.search(r"(?:Премиум|Premium)\s+(\w+).*?(\d+)\s*(?:дн|days?)", desc or "")
        tier = (m.group(1).upper() if m else "OTHER")
        days = int(m.group(2)) if m and m.group(2) else 0
        if tier == "PREMIUM":
            tier = "PRIME"
        if tier in prem_tiers:
            prem_tiers[tier][0] += 1
            prem_tiers[tier][1] += amount or 0
            prem_tiers[tier][2] += days
        else:
            prem_other[0] += 1
            prem_other[1] += amount or 0
            prem_other[2] += days

    prem_lines = [fmt_row(TEXTS[lang]["k_unik_pokupatelej"], f'      {len(prem_buyers):,}')]
    total_prem_cnt = sum(v[0] for v in prem_tiers.values()) + prem_other[0]
    total_prem_coins = sum(v[1] for v in prem_tiers.values()) + prem_other[1]
    total_prem_days = sum(v[2] for v in prem_tiers.values()) + prem_other[2]
    prem_lines.append(fmt_row(TEXTS[lang]["k_itogo"], f'      {total_prem_cnt} • {total_prem_coins:,} • {total_prem_days}д'))
    for tier in ("LITE", "PRIME", "MAX"):
        cnt, coins, days = prem_tiers[tier]
        prem_lines.append(fmt_row(tier, f'      {cnt} • {coins:,} • {days}д'))
    if prem_other[0]:
        prem_lines.append(fmt_row(TEXTS[lang]["k_prochee"], f'      {prem_other[0]} • {prem_other[1]:,} • {prem_other[2]}д'))
    sec_premium = fmt_section(TEXTS[lang]["k_premium_3"], '', prem_lines)

    text = (
        TEXTS[lang]["k_b_p0_kontent"].format(p0=EMOJI['circle'], p1=mod_health, p2=sec_circles, p3=sec_authors, p4=sec_earnings, p5=sec_premium, p6=sec_top)
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_content", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_finance")
async def admin_finance_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    # Only all-time view — period tabs removed (sponsor earnings are all-time anyway)
    period = 'all'
    date_filter = ""
    period_label = TEXTS[lang]["k_vse_vremya"]
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Revenue
        cursor = await db.execute(f"SELECT SUM(amount_rub) FROM transactions WHERE type = 'balance_topup' {date_filter}")
        topup_rub = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute(f"SELECT COUNT(*) FROM transactions WHERE type = 'balance_topup' {date_filter}")
        topup_count = (await cursor.fetchone())[0] or 0

        # Topup revenue by payment method (provider embedded in description)
        cursor = await db.execute(f"""
            SELECT CASE
                WHEN description LIKE '%(sbp)%' THEN 'sbp'
                WHEN description LIKE '%(cryptobot)%' THEN 'cryptobot'
                WHEN description LIKE '%(xrocket)%' THEN 'xrocket'
                WHEN description LIKE '%(direct)%' THEN 'direct'
                WHEN description LIKE '%(stars)%' THEN 'stars'
            END, SUM(amount_rub), COUNT(*)
            FROM transactions WHERE type = 'balance_topup' {date_filter} GROUP BY 1""")
        method_stats = {m: (s or 0, c or 0) for m, s, c in await cursor.fetchall() if m}

        cursor = await db.execute(f"SELECT COUNT(DISTINCT user_id) FROM transactions WHERE type = 'balance_topup' {date_filter}")
        topup_uniq = (await cursor.fetchone())[0] or 0
        
        # Author earnings (content purchases)
        cursor = await db.execute(f"SELECT SUM(amount) FROM transactions WHERE type IN ('circle_purchase', 'dm_purchase') {date_filter}")
        content_coins = (await cursor.fetchone())[0] or 0
        content_rub = content_coins / 2
        
        # Withdrawals
        cursor = await db.execute(f"SELECT SUM(amount_rub) FROM transactions WHERE type = 'author_withdraw' {date_filter}")
        withdraw_rub = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute(f"SELECT COUNT(*) FROM transactions WHERE type = 'author_withdraw' {date_filter}")
        withdraw_count = (await cursor.fetchone())[0] or 0
        
        # Sponsor earnings (all services, all-time)
        earned_map = await sponsors_earned(sponsor_integration, "krug")
        sponsor_earned_rub = sum(earned_map.values())

    # Owner's profit: deposits + sponsor earnings - withdrawals
    owner_revenue = topup_rub + sponsor_earned_rub
    owner_expenses = withdraw_rub
    profit = owner_revenue - owner_expenses
    
    # Health indicator
    health = "🟢" if profit >= 0 else "🔴"
    
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    def d(val: int) -> str:
        s = str(val)
        return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""
    
    def method_row(key: str) -> str:
        s, c = method_stats.get(key, (0, 0))
        return fmt_row(TEXTS[lang][f"k_metod_{key}"], f'         {s:,.2f}₽ ({c} {TEXTS[lang]["k_op_short"]})')

    topup_rows = [
        method_row("sbp"),
        method_row("cryptobot"),
        method_row("xrocket"),
        method_row("direct"),
        method_row("stars"),
        fmt_row(TEXTS[lang]["k_itogo"], f'         {topup_rub:,.2f}₽ ({topup_count} {TEXTS[lang]["k_op_short"]})'),
        fmt_row(TEXTS[lang]["k_sredniy_chek"], f'         {topup_rub / topup_count:,.2f}₽ ({topup_rub:,.2f}₽ / {topup_uniq})' if topup_count and topup_uniq else f'         0.00₽'),
    ]
    sec_topups = fmt_section(TEXTS[lang]["k_dohod_popolneniya"], '', topup_rows)

    sponsor_rows = [fmt_row(svc.upper(), f'         {earned_map.get(svc, 0):,.2f}₽')
                    for svc in ("piarflow", "flyer", "subgram", "mgram", "tgrass", "trafsly", "traffy", "botohub", "linkni")]
    sponsor_rows.append(fmt_row(TEXTS[lang]["k_itogo"], f'         {sponsor_earned_rub:,.2f}₽'))
    sec_sponsors = fmt_section(TEXTS[lang]["k_dohod_sponsory"], '', sponsor_rows)

    sec_revenue = sec_topups + "\n\n" + sec_sponsors
    
    sec_expenses = fmt_section(TEXTS[lang]["k_rashod"], '', [
        fmt_row(TEXTS[lang]["k_vyplaty"], f'         {withdraw_rub:,.2f}₽'),
        fmt_row(TEXTS[lang]["k_itogo"], f'         {owner_expenses:,.2f}₽'),
    ])
    
    sec_profit = fmt_section(TEXTS[lang]["k_pribyl"], '', [
        fmt_row(TEXTS[lang]["k_itogo"], f'         {profit:,.2f}₽'),
    ])
    
    text = (
        TEXTS[lang]["k_b_p0_finansy"].format(p0=EMOJI['money'], p1=period_label, p2=health, p3=sec_revenue, p4=sec_expenses, p5=sec_profit)
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_finance", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.regexp(r"^admin_finance_(today|7d|30d|all)$"))
async def admin_finance_tab_callback(callback_query: CallbackQuery):
    """Handle period switching in finance section"""
    await admin_finance_callback(callback_query)


@dp.callback_query(F.data == "admin_refs")
async def admin_refs_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    # Get deltas
    total_invited_delta, _ = await get_delta("total_invited", 1)
    total_completed_delta, _ = await get_delta("total_completed", 1)
    total_ref_earned_delta, _ = await get_delta("total_ref_earned", 1)
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT SUM(invited_count) FROM users")
        total_invited = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(completed_count) FROM users")
        total_completed = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT SUM(ref_earned) FROM users")
        total_ref_earned = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("SELECT COUNT(*) FROM users WHERE invited_count > 0")
        users_with_refs = (await cursor.fetchone())[0] or 0
        
        # Referral purchases: sum of purchases made by referred users
        cursor = await db.execute("""
            SELECT SUM(t.amount_rub) 
            FROM transactions t
            JOIN users u ON t.user_id = u.user_id
            WHERE u.referred_by > 0 AND t.type IN ('circle_purchase', 'dm_purchase', 'premium_purchase', 'balance_topup')
        """)
        referral_revenue_rub = (await cursor.fetchone())[0] or 0
        
        # ROI: revenue from referred users / total invited
        roi = (referral_revenue_rub / total_invited) if total_invited > 0 else 0
        
        # Conversion rate
        conversion = (total_completed / total_invited * 100) if total_invited > 0 else 0
        
        # Top 30 referrers by earned, then by invited_count (fallback for users with 0 earned)
        cursor = await db.execute("""
            SELECT user_id, first_name, username, invited_count, completed_count, ref_earned
            FROM users WHERE invited_count > 0 ORDER BY ref_earned DESC, invited_count DESC LIMIT 30
        """)
        top_refs = await cursor.fetchall()
    
    # Health indicator
    ref_health = await get_health_indicator("referral_conversion", conversion)
    
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    def d(val: int) -> str:
        s = str(val)
        return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""
    
    sec_stats = fmt_section(TEXTS[lang]["k_obschaya_statistika"], str(total_invited_delta), [
        fmt_row(TEXTS[lang]["k_priglasheno_2"], f'         {total_invited:,}'),
        fmt_row(TEXTS[lang]["k_vypolnili_uslovie"], f'         {total_completed:,} ({conversion:.2f}%)', str(total_completed_delta)),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'         {total_ref_earned:,} {EMOJI["circle"]}'),
        fmt_row(TEXTS[lang]["k_refovodov"], f'         {users_with_refs:,}'),
    ])
    
    sec_roi = fmt_section('📈 ROI', '', [
        fmt_row(TEXTS[lang]["k_vyruchka"], f'         {referral_revenue_rub:,.2f}₽'),
        fmt_row(TEXTS[lang]["k_roi_invayt"], f'         {roi:.2f}₽'),
    ])
    
    # Top 30 referrers
    top_lines = []
    if top_refs:
        for i, (uid, fname, uname, invited, completed, earned) in enumerate(top_refs, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            top_lines.append(fmt_row(f'{i}. {name}', TEXTS[lang]["k_p0_inv_p1"].format(p0=invited, p1=completed, p2=earned, e_user=EMOJI['user'], e_check=EMOJI['check'], e_circle=EMOJI['circle'])))
    else:
        top_lines.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ''))
    
    sec_top = fmt_section(TEXTS[lang]["k_top_30_refovodov"], '', top_lines)
    
    text = (
        TEXTS[lang]["k_b_p0_referalka"].format(p0=EMOJI['referral_title'], p1=ref_health, p2=sec_stats, p3=sec_roi, p4=sec_top)
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_refs", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_moderation")
async def admin_moderation_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_proverit_yuzera"]), callback_data="admin_check_user", icon_custom_emoji_id="6030506650522096180"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_ban_razban"]), callback_data="admin_ban", icon_custom_emoji_id="5774077015388852135")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_rassylka"]), callback_data="admin_broadcast", icon_custom_emoji_id="5890925363067886150"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_cheki"]), callback_data="admin_checks", icon_custom_emoji_id="6032644646587338669")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_tranzakcii_yuzera"]), callback_data="admin_user_tx", icon_custom_emoji_id="5258011929993026890")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    text = (
        TEXTS[lang]["k_b_moderaciya_b"]
    )
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


def render_subscription_stats(
        pf_total=0,
        pf_active=0,
        pf_completed=0,
        pf_not_counted=0,
        pf_unsub=0,
        pf_returned=0,
        own_total=0,
        own_active=0,
        own_completed=0,
        own_not_counted=0,
        own_unsub=0,
        own_returned=0,
        pf_unsub_free=0,
        pf_active_subscribed=0,
        pf_active_not_counted=0,
        show_penalty=True,
        block="both",
        lang: str = "ru",
) -> str:
    pf_real_penalty = max(0, (pf_unsub or 0) - (pf_returned or 0))
    own_real_penalty = max(0, (own_unsub or 0) - (own_returned or 0))
    pf_total_subscribed = max(0, (pf_total or 0) - (pf_not_counted or 0))
    pf_total_unsub = (pf_unsub or 0) + (pf_unsub_free or 0)
    pf_penalty_block = (
        TEXTS[lang]["k_otpiski_p0_bez"].format(p0=pf_total_unsub, p1=pf_unsub_free, p2=pf_unsub, p3=pf_returned, p4=pf_real_penalty)
    ) if show_penalty else ""
    own_block = (
        TEXTS[lang]["k_p0_podpiski_own"].format(p0=EMOJI['total'], p1=own_total, p2=own_active, p3=own_not_counted or 0, p4=own_completed)
    )
    if show_penalty:
        own_block += (
            TEXTS[lang]["k_otpiski_p0_vernul"].format(p0=own_unsub, p1=own_returned, p2=own_real_penalty)
        )
    else:
        own_block = own_block.rstrip("\n")
    pf_block = (
        TEXTS[lang]["k_p0_podpiski_piarflow"].format(p0=EMOJI['total'], p1=pf_total, p2=pf_total_subscribed, p3=pf_not_counted or 0, p4=pf_active, p5=pf_active_subscribed, p6=pf_active_not_counted, p7=pf_completed, p8=pf_penalty_block)
    )
    if block == "pf":
        return f"<b>{pf_block.rstrip()}</b>"
    if block == "own":
        return f"<b>{own_block}</b>"
    return f"<b>{pf_block}{own_block}</b>"


# ===== Sponsors section =====

@dp.callback_query(F.data.regexp(r"^admin_sponsors(_p2)?$"))
async def admin_sponsors_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']

    await callback_query.answer()

    # Helper functions for formatting (same as admin_overview)
    def d(val: int) -> str:
        s = str(val)
        return f" (+{s})" if s and not s.startswith("-") else f" ({s})" if s else ""

    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str, delta: str = "") -> str:
        return f"<h3>{_admin_title(title)}{_adm_d(delta)}</h3>" if title else ""
    def fmt_section(title: str, delta: str, rows: list) -> str:
        return _adm_sec(title, delta, rows)
    # OWN sponsors metrics - shared DB via core
    own_enabled, own_disabled, own_check_required = await own_core.sponsor_counts()
    
    # OWN stats from local DB (subscription_stats) - we track these locally
    om = await own_core.own_metrics("krug")
    own_total, own_unique = om["subs"], om["unique"]

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("""
            SELECT COUNT(*) FROM subscription_stats
            WHERE type = 'own' AND action = 'issued'
        """)
        own_issued = (await cursor.fetchone())[0] or 0

        cursor = await db.execute("""
            SELECT COUNT(*) FROM subscription_stats
            WHERE type = 'own' AND action IN ('subscribed', 'issued') AND date(created_at, 'unixepoch') = date('now')
        """)
        own_subs_24h = (await cursor.fetchone())[0] or 0

    pfm = await piarflow_metrics(sponsor_integration)
    pf_sold_subs, pf_earned = pfm["sold_subs"], pfm["earned"]
    pf_completed, pf_available = pfm["counted"], pfm["available"]
    pf_not_counted = pfm.get("not_counted", 0)
    async with aiosqlite.connect(get_db_path()) as db:
        lm = await local_metrics(db)

    pool = await pool_metrics("krug")
    pm = pool["total"]
    pfs = pool["by_source"].get("piarflow", {})
    fls = pool["by_source"].get("flyer", {})

    # MGRAM: earnings/balance из API (RUB, per-bot ключ)
    mg_stats = await sponsor_integration.get_service_stats("mgram")
    mg_earn = mg_stats.get("earnings") or {}
    mg_bal = mg_stats.get("balance") or {}
    try:
        mg_earned_api = float(mg_earn.get("total_earned") or 0)
    except (TypeError, ValueError):
        mg_earned_api = 0.0
    try:
        mg_avail = float(mg_bal.get("balance") or 0)
    except (TypeError, ValueError):
        mg_avail = 0.0
    mgs = pool["by_source"].get("mgram", {})
    tgs = pool["by_source"].get("tgrass", {})
    bhs = pool["by_source"].get("botohub", {})
    tfs = pool["by_source"].get("trafsly", {})
    tys = pool["by_source"].get("traffy", {})
    lns = pool["by_source"].get("linkni", {})

    # TGRASS: balance + all-time earned (накопление daily /statistics в sponsors.db)
    tg_avail = 0.0
    tg_earned_api = 0.0
    try:
        tg_stats = await sponsor_integration.get_service_stats("tgrass")
        tg_avail = float((tg_stats.get("balance") or {}).get("balance") or 0)
        tg_earned_api = float(tg_stats.get("total_earned") or 0)
    except Exception:
        pass

    # TRAFSLY: all-time earned из /statistic?action=summary (per-bot Auth token)
    tf_earned_api = 0.0
    tf_avail = 0.0
    try:
        tf_stats = await sponsor_integration.get_service_stats("trafsly")
        tf_earned_api = float(tf_stats.get("total_earned") or 0)
        tf_avail = float((tf_stats.get("balance") or {}).get("available_to_withdraw") or 0)
    except Exception:
        pass

    # TRAFFY: USD -> ₽ по курсу ЦБ (внутри адаптера). Включаем в общие суммы.
    try_earned = 0.0
    try_avail = 0.0
    try:
        ty_stats = await sponsor_integration.get_service_stats("traffy")
        try_earned = float(ty_stats.get("total_earned_rub") or 0)
        try_avail = float(ty_stats.get("available_rub") or 0)
    except Exception:
        pass

    # LINKNI: оценка заработка $0.006/подписка × курс ЦБ (внутри адаптера)
    ln_earned_api = 0.0
    try:
        ln_stats = await sponsor_integration.get_service_stats("linkni")
        ln_earned_api = float(ln_stats.get("total_earned_rub") or 0)
    except Exception:
        pass

    # BOTOHUB: API статистики нет — оценка subs × BOTOHUB_PAY_PER_SUB_USD × курс
    bh_earned_api = 0.0
    bh_avail_api = 0.0
    try:
        bh_stats = await sponsor_integration.get_service_stats("botohub")
        bh_earned_api = float(bh_stats.get("total_earned_rub") or 0)
        bh_avail_api = float(bh_stats.get("available_rub") or 0)
    except Exception:
        pass

    # FLOWLY: статистика через API
    flw_earned_api = 0.0
    flw_avail_api = 0.0
    try:
        flw_stats = await sponsor_integration.get_service_stats("flowly")
        flw_earned_api = float(flw_stats.get("total_earned_rub") or 0)
        flw_avail_api = float(flw_stats.get("available_rub") or 0)
    except Exception:
        pass

    earned_all = pf_earned + fls.get("earned_est", 0) + (mg_earned_api or mgs.get("earned_est", 0)) + (tg_earned_api or tgs.get("earned_est", 0)) + (bh_earned_api or bhs.get("earned_est", 0)) + (tf_earned_api or tfs.get("earned_est", 0)) + try_earned + (ln_earned_api or lns.get("earned_est", 0)) + (flw_earned_api or 0)
    subs_all = pf_sold_subs + sum(s.get("subscribed", 0) for src, s in pool["by_source"].items() if src != "piarflow")

    # FLYER доступный баланс: client API, free(USD) * usdt(RUB/USD) — аккаунт общий для всех ботов
    fl_avail = 0.0
    try:
        fst = await sponsor_integration.get_service_stats("flyer")
        prof = ((fst.get("profile") or {}).get("result")) or {}
        fl_avail = float(prof.get("free") or prof.get("balance") or 0) * (float(prof.get("usdt") or 0) or 1.0)
    except Exception:
        pass

    # Get delta for OWN total
    own_total_delta, _ = await get_delta("own_total", 1)

    sec_own = fmt_section(TEXTS[lang]["k_sponsory_own"], str(own_total_delta), [
        fmt_row(TEXTS[lang]["k_podpisok"], f'{own_total:,}'),
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{own_issued:,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{own_unique:,}'),
    ])

    avail_all = pf_available + fl_avail + mg_avail + tg_avail + tf_avail + try_avail + bh_avail_api + flw_avail_api
    sec_all = fmt_section(TEXTS[lang]["k_sponsory_all"], '', [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{pm["issued"]:,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{subs_all:,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{pm["unique_users"]:,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{pm["unsubscribed"]:,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{pm["returned"]:,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{pm["active_penalties"]:,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{earned_all:,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{avail_all:,.2f}₽'),
    ])

    pf_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{pfs.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{pf_sold_subs:,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{pfs.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{pfs.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{pfs.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{pfs.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{pf_earned:,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{pf_available:,.2f}₽'),
    ]
    sec_pf = fmt_section(TEXTS[lang]["k_sponsory_piarflow"], '', pf_rows)

    fl_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{fls.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{fls.get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{fls.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{fls.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{fls.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{fls.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{fls.get("earned_est", 0):,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{fl_avail:,.2f}₽'),
    ]
    sec_flyer = fmt_section(TEXTS[lang]["k_sponsory_flyer"], '', fl_rows)

    mg_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{mgs.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{mgs.get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{mgs.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{mgs.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{mgs.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{mgs.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{(mg_earned_api or mgs.get("earned_est", 0)):,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{mg_avail:,.2f}₽'),
    ]
    sec_mgram = fmt_section(TEXTS[lang]["k_sponsory_mgram"], '', mg_rows)

    tg_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{tgs.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{tgs.get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{tgs.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{tgs.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{tgs.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{tgs.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{(tg_earned_api or tgs.get("earned_est", 0)):,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{tg_avail:,.2f}₽'),
    ]
    sec_tgrass = fmt_section(TEXTS[lang]["k_sponsory_tgrass"], '', tg_rows)

    bh_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{bhs.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{bhs.get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{bhs.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{bhs.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{bhs.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{bhs.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{(bh_earned_api or bhs.get("earned_est", 0)):,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{bh_avail_api:,.2f}₽'),
    ]
    sec_botohub = fmt_section(TEXTS[lang]["k_sponsory_botohub"], '', bh_rows)

    tf_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{tfs.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{tfs.get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{tfs.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{tfs.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{tfs.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{tfs.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{(tf_earned_api or tfs.get("earned_est", 0)):,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{tf_avail:,.2f}₽'),
    ]
    sec_trafsly = fmt_section(TEXTS[lang]["k_sponsory_trafsly"], '', tf_rows)

    ty_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{tys.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{tys.get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{tys.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{tys.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{tys.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{tys.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{try_earned:,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{try_avail:,.2f}₽'),
    ]
    sec_traffy = fmt_section(TEXTS[lang]["k_sponsory_traffy"], '', ty_rows)

    ln_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{lns.get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{lns.get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{lns.get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{lns.get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{lns.get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{lns.get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{(ln_earned_api or lns.get("earned_est", 0)):,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], '0.00₽'),
    ]
    sec_linkni = fmt_section(TEXTS[lang]["k_sponsory_linkni"], '', ln_rows)

    # FLOWLY section
    flw_rows = [
        fmt_row(TEXTS[lang]["k_vydano_sponsorov"], f'{pool["by_source"].get("flowly", {}).get("issued", 0):,}'),
        fmt_row(TEXTS[lang]["k_podpisok"], f'{pool["by_source"].get("flowly", {}).get("subscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_unikalnyh_yuzerov"], f'{pool["by_source"].get("flowly", {}).get("unique_users", 0):,}'),
        fmt_row(TEXTS[lang]["k_otpisalos"], f'{pool["by_source"].get("flowly", {}).get("unsubscribed", 0):,}'),
        fmt_row(TEXTS[lang]["k_vernulis"], f'{pool["by_source"].get("flowly", {}).get("returned", 0):,}'),
        fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{pool["by_source"].get("flowly", {}).get("active_penalties", 0):,}'),
        fmt_row(TEXTS[lang]["k_zarabotano_2"], f'{(flw_earned_api or pool["by_source"].get("flowly", {}).get("earned_est", 0)):,.2f}₽'),
        fmt_row(TEXTS[lang]["k_dostupno_k_vyvodu"], f'{flw_avail_api:,.2f}₽'),
    ]
    sec_flowly = fmt_section('FLOWLY', '', flw_rows)

    secs = [sec_own, sec_all, sec_pf, sec_flyer, sec_mgram, sec_tgrass, sec_botohub, sec_trafsly, sec_traffy, sec_linkni, sec_flowly]
    text = TEXTS[lang]["k_b_p0_sponsory"].format(p0=EMOJI['stats'], p1="\n\n".join(secs))

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data=callback_query.data))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))

    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')


@dp.callback_query(F.data.regexp(r"^admin_sponsors_(own|piarflow)$"))
async def admin_sponsors_tab_callback(callback_query: CallbackQuery):
    """Handle tab switching in sponsors section - redirect to main sponsors view"""
    await admin_sponsors_callback(callback_query)


@dp.callback_query(F.data == "admin_own_sponsors_manage")
async def admin_own_sponsors_manage_callback(callback_query: CallbackQuery):
    """Full inline management for OWN sponsors"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    sponsors = [(s["id"], s["title"], s["url"], s["chat_id"], s["check"], s["enabled"])
                for s in await own_core.list_sponsors()]

    if not sponsors:
        text = TEXTS[lang]["k_b_upravlenie_own"]
    else:
        lines = []
        for sid, title, url, chat_id, check_required, enabled in sponsors:
            status = "✅" if enabled else "❌"
            check = "🔒" if check_required else "🔓"
            chat_info = f" (ID: {chat_id})" if chat_id else ""
            lines.append(f"{status}{check} <b>{title}</b>{chat_info}\n    {url}")
        
        text = TEXTS[lang]["k_b_upravlenie_own_2"] + "\n\n".join(lines)
    
    kb = InlineKeyboardBuilder()
    # Add new sponsor
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_dobavit"]), callback_data="admin_own_sponsor_add", icon_custom_emoji_id="5409181322679706928"))
    
    # Edit/delete existing
    for sid, title, url, chat_id, check_required, enabled in sponsors:
        status = "🟢" if enabled else "🔴"
        kb.row(
            InlineKeyboardButton(text=f"{status} {title[:30]}", callback_data=f"admin_own_sponsor_edit_{sid}"),
            InlineKeyboardButton(text="🗑", callback_data=f"admin_own_sponsor_del_{sid}")
        )
    
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_perezagruzit"]), callback_data="admin_own_sponsors_reload", icon_custom_emoji_id="5409181322679706928")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_sponsors_own", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_own_sponsors_reload")
async def admin_own_sponsors_reload_callback(callback_query: CallbackQuery):
    """Reload OWN sponsors from shared DB"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await load_own_sponsors()
    await callback_query.answer(TEXTS[lang]["k_sponsory_perezagruzheny"])
    # Refresh the management screen directly
    await admin_own_sponsors_manage_callback(callback_query)


@dp.callback_query(F.data == "admin_own_sponsor_add")
async def admin_own_sponsor_add_callback(callback_query: CallbackQuery, state: FSMContext):
    """Start adding new OWN sponsor"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await state.set_state(AdminStates.own_sponsor_add_title)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data="admin_own_sponsors_manage", icon_custom_emoji_id="5258236805890710909"))
    
    await edit_active_message(
        callback_query.message,
        TEXTS[lang]["k_b_dobavlenie_own"],
        kb,
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(AdminStates.own_sponsor_add_title)
async def process_own_sponsor_add_title(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.update_data(title=message.text.strip())
    await state.set_state(AdminStates.own_sponsor_add_url)
    
    try:
        await message.delete()
    except:
        pass
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data="admin_own_sponsors_manage", icon_custom_emoji_id="5409181322679706928"))
    
    await bot.edit_message_text(
        TEXTS[lang]["k_b_dobavlenie_own_2"].format(p0=data['title']),
        ADMIN_ID,
        admin_msg_id,
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )


@dp.message(AdminStates.own_sponsor_add_url)
async def process_own_sponsor_add_url(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    url = message.text.strip()
    
    if not url.startswith("http"):
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data="admin_own_sponsors_manage", icon_custom_emoji_id="5409181322679706928"))
        await bot.edit_message_text(
            TEXTS['ru']["invalid_link"],
            ADMIN_ID,
            admin_msg_id,
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
        return
    
    await state.update_data(url=url)
    await state.set_state(AdminStates.own_sponsor_add_chat_id)
    
    try:
        await message.delete()
    except:
        pass
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_propustit"]), callback_data="admin_own_sponsor_add_skip_chat", icon_custom_emoji_id="5409181322679706928"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data="admin_own_sponsors_manage", icon_custom_emoji_id="5409181322679706928"))
    
    await bot.edit_message_text(
        TEXTS[lang]["k_b_dobavlenie_own_3"].format(p0=data['title'], p1=url),
        ADMIN_ID,
        admin_msg_id,
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )


@dp.callback_query(F.data == "admin_own_sponsor_add_skip_chat")
async def admin_own_sponsor_add_skip_chat(callback_query: CallbackQuery, state: FSMContext):
    """Skip chat_id and create sponsor"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    # Save to shared DB (ядро)
    await own_core.add_sponsor("channel", data['title'], data['url'], "", 1, ADMIN_ID)

    await callback_query.answer(TEXTS['ru']["sponsor_added"])
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_own_sponsors_manage", icon_custom_emoji_id="5346005218498749366"))
    
    await bot.edit_message_text(
        TEXTS['ru']["sponsor_added"],
        ADMIN_ID,
        admin_msg_id,
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    
    # Reload cache
    await load_own_sponsors()


@dp.message(AdminStates.own_sponsor_add_chat_id)
async def process_own_sponsor_add_chat_id(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    chat_id = message.text.strip()
    await state.clear()
    
    try:
        await message.delete()
    except:
        pass
    
    # Save to shared DB (ядро)
    await own_core.add_sponsor("channel", data['title'], data['url'], chat_id, 1, ADMIN_ID)

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_own_sponsors_manage", icon_custom_emoji_id="5346005218498749366"))
    
    await bot.edit_message_text(
        TEXTS['ru']["sponsor_added"],
        ADMIN_ID,
        admin_msg_id,
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    
    # Reload cache
    await load_own_sponsors()


@dp.callback_query(F.data.regexp(r"^admin_own_sponsor_edit_"))
async def admin_own_sponsor_edit_callback(callback_query: CallbackQuery, state: FSMContext):
    """Edit OWN sponsor"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    sponsor_id = int(callback_query.data.replace("admin_own_sponsor_edit_", ""))
    
    sponsor = await own_core.sponsor_by_id(sponsor_id)

    if not sponsor:
        await callback_query.answer(TEXTS[lang]["k_sponsor_ne_nayden"], show_alert=True)
        return

    sid, title, url = sponsor["id"], sponsor["title"], sponsor["url"]
    chat_id, check_required, enabled = sponsor["chat_id"], sponsor["check"], sponsor["enabled"]
    status = TEXTS[lang]["k_vkl"] if enabled else TEXTS[lang]["k_vykl"]
    check = TEXTS[lang]["k_obyaz"] if check_required else TEXTS[lang]["k_ne_obyaz"]
    
    text = (
        TEXTS[lang]["k_b_redaktirovanie_sponsora"].format(p0=sid, p1=title, p2=url, p3=chat_id or '—', p4=status, p5=check, p6=TEXTS['ru']['select_field'])
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=f"{status}", callback_data=f"admin_own_sponsor_toggle_{sid}"),
        InlineKeyboardButton(text=f"{check}", callback_data=f"admin_own_sponsor_toggle_check_{sid}")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazvanie"]), callback_data=f"admin_own_sponsor_field_{sid}_title"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_ssylka"]), callback_data=f"admin_own_sponsor_field_{sid}_url")
    )
    kb.row(
        InlineKeyboardButton(text="Chat ID", callback_data=f"admin_own_sponsor_field_{sid}_chat_id"),
    )
    disabled_bots = {b for b in (sponsor.get("disabled_bots") or "").split(",") if b}
    for bot_name in ("hearts", "miner", "krug"):
        mark = "❌" if bot_name in disabled_bots else "✅"
        kb.row(InlineKeyboardButton(text=f"{mark} {bot_name}", callback_data=f"admin_own_sponsor_bot_{sid}_{bot_name}"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_own_sponsors_manage", icon_custom_emoji_id="5346005218498749366"))

    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.regexp(r"^admin_own_sponsor_bot_"))
async def admin_own_sponsor_bot_callback(callback_query: CallbackQuery):
    """Toggle own-sponsor enabled state for a single bot"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']

    data = callback_query.data.replace("admin_own_sponsor_bot_", "")
    sponsor_id_str, bot_name = data.rsplit("_", 1)
    sponsor_id = int(sponsor_id_str)

    sponsor = await own_core.sponsor_by_id(sponsor_id)
    if not sponsor or bot_name not in ("hearts", "miner", "krug"):
        await callback_query.answer(TEXTS[lang]["k_sponsor_ne_nayden"], show_alert=True)
        return

    disabled = bot_name in {b for b in (sponsor.get("disabled_bots") or "").split(",") if b}
    await own_core.set_bot_disabled(sponsor_id, bot_name, not disabled)
    await callback_query.answer(f"{bot_name}: {'off' if not disabled else 'on'}")
    await load_own_sponsors()

    fake = type('obj', (object,), {'data': f'admin_own_sponsor_edit_{sponsor_id}', 'from_user': callback_query.from_user, 'message': callback_query.message})()
    await admin_own_sponsor_edit_callback(fake, None)


@dp.callback_query(F.data.regexp(r"^admin_own_sponsor_toggle_"))
async def admin_own_sponsor_toggle_callback(callback_query: CallbackQuery):
    """Toggle sponsor enabled/disabled or check_required"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    data = callback_query.data.replace("admin_own_sponsor_toggle_", "")
    if "_check_" in data:
        # Toggle check_required
        sponsor_id = int(data.replace("_check", ""))
        field = "check_required"
    else:
        sponsor_id = int(data)
        field = "enabled"
    
    sponsor = await own_core.sponsor_by_id(sponsor_id)
    if not sponsor:
        await callback_query.answer(TEXTS[lang]["k_sponsor_ne_nayden"], show_alert=True)
        return
    cur_val = sponsor["check"] if field == "check_required" else sponsor["enabled"]
    new_val = 0 if cur_val else 1
    await own_core.update_sponsor_field(sponsor_id, field, new_val)
    
    await callback_query.answer(f"{TEXTS[lang]["k_vkl_2"] if new_val else TEXTS[lang]["k_vykl_2"]}")
    await load_own_sponsors()
    
    # Refresh edit screen
    fake = type('obj', (object,), {'data': f'admin_own_sponsor_edit_{sponsor_id}', 'from_user': callback_query.from_user, 'message': callback_query.message})()
    await admin_own_sponsor_edit_callback(fake, None)


@dp.callback_query(F.data.regexp(r"^admin_own_sponsor_field_"))
async def admin_own_sponsor_field_callback(callback_query: CallbackQuery, state: FSMContext):
    """Handle field selection for editing"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    data = callback_query.data.replace("admin_own_sponsor_field_", "")
    sponsor_id_str, field = data.rsplit("_", 1)
    sponsor_id = int(sponsor_id_str)
    
    field_labels = {
        "title": TEXTS[lang]["k_nazvanie_tekst"],
        "url": TEXTS[lang]["k_ssylka_https"],
        "chat_id": TEXTS[lang]["k_chat_id_kanala"]
    }
    
    field_name = field_labels.get(field, field)
    
    await state.set_state(AdminStates.own_sponsor_edit_field)
    await state.update_data(sponsor_id=sponsor_id, field=field, admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data=f"admin_own_sponsor_edit_{sponsor_id}", icon_custom_emoji_id="5258236805890710909"))
    
    await edit_active_message(
        callback_query.message,
        TEXTS[lang]["k_b_redaktirovanie_polya"].format(p0=sponsor_id, p1=field_name),
        kb,
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(AdminStates.own_sponsor_edit_field)
async def process_own_sponsor_edit_value(message: Message, state: FSMContext):
    """Process new value for sponsor field"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    sponsor_id = data.get('sponsor_id')
    field = data.get('field')
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    try:
        await message.delete()
    except:
        pass
    
    value = message.text.strip()
    
    # Validate
    if field == "url" and not value.startswith("http"):
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data=f"admin_own_sponsor_edit_{sponsor_id}"))
        await bot.send_message(
            ADMIN_ID,
            TEXTS['ru']["invalid_link"],
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
        return
    
    await own_core.update_sponsor_field(sponsor_id, field, value)

    await load_own_sponsors()
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data=f"admin_own_sponsor_edit_{sponsor_id}"))
    
    try:
        await bot.edit_message_text(
            TEXTS['ru']["field_updated"].format(field=field),
            ADMIN_ID,
            admin_msg_id,
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
    except:
        await bot.send_message(
            ADMIN_ID,
            TEXTS['ru']["field_updated"].format(field=field),
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )


@dp.callback_query(F.data.regexp(r"^admin_own_sponsor_del_"))
async def admin_own_sponsor_del_callback(callback_query: CallbackQuery):
    """Delete OWN sponsor"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    sponsor_id = int(callback_query.data.replace("admin_own_sponsor_del_", ""))

    await own_core.del_sponsor(sponsor_id)

    await load_own_sponsors()
    await callback_query.answer(TEXTS[lang]["k_sponsor_udalen"])
    
    # Refresh management screen
    fake = type('obj', (object,), {'data': 'admin_own_sponsors_manage', 'from_user': callback_query.from_user, 'message': callback_query.message})()
    await admin_own_sponsors_manage_callback(fake)


# ===== Tasks section =====

@dp.callback_query(F.data == "admin_tasks")
async def admin_tasks_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    # Parse tab from callback data (default to 'stats')
    data = callback_query.data
    tab = 'stats'
    if '_' in data:
        tab = data.split('_')[-1]
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_task_completions'")
        has_completions_table = await cursor.fetchone()
    
    if tab == 'stats':
        await admin_tasks_stats_callback(callback_query)
    else:
        await admin_tasks_config_callback(callback_query)


@dp.callback_query(F.data.regexp(r"^admin_tasks_(stats|config)$"))
async def admin_tasks_tab_callback(callback_query: CallbackQuery):
    """Handle tab switching in tasks section"""
    await admin_tasks_callback(callback_query)


async def admin_tasks_stats_callback(callback_query: CallbackQuery):
    """Statistics tab - per-task completion counts (24h/all-time), conversion rates"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Check if daily_task_completions table exists
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_task_completions'")
        has_completions_table = await cursor.fetchone()
        
        if has_completions_table:
            # All-time stats per task
            cursor = await db.execute("""
                SELECT task_id, category, COUNT(*) as total_completed,
                       SUM(reward_coins) as total_coins,
                       SUM(reward_views) as total_views
                FROM daily_task_completions
                GROUP BY task_id
                ORDER BY total_completed DESC
            """)
            all_time_stats = await cursor.fetchall()

            # All-time unique users/completions per task
            cursor = await db.execute("""
                SELECT task_id,
                       COUNT(DISTINCT user_id) as unique_users,
                       COUNT(*) as total_completions
                FROM daily_task_completions
                GROUP BY task_id
            """)
            conversion_stats = await cursor.fetchall()
        else:
            all_time_stats = []
            conversion_stats = []
        
        # Get task configs for display names
        cursor = await db.execute("SELECT task_id, category, display_name, target, reward_coins, reward_views, enabled FROM task_configs ORDER BY category, weight DESC")
        task_configs = await cursor.fetchall()
    
    # Build lookup dicts
    views_dict = {row[0]: row[4] for row in all_time_stats}  # total_views granted per task
    conv_dict = {row[0]: (row[1], row[2]) for row in conversion_stats}
    
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str) -> str:
        return f"<h3>{_admin_title(title)}{_adm_d("")}</h3>" if title else ""
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Build sections by category
    categories = ["donation", "hard", "medium", "easy"]
    cat_emoji = {"donation": "💎", "hard": "🔴", "medium": "🟡", "easy": "🟢"}
    cat_name = {"donation": TEXTS[lang]["k_donatnye"], "hard": TEXTS[lang]["k_tyazhelye"], "medium": TEXTS[lang]["k_srednie"], "easy": TEXTS[lang]["k_legkie"]}
    
    all_sections = []
    for cat in categories:
        cat_rows = []
        for task_id, category, display_name, target, reward_coins, reward_views, enabled in task_configs:
            if category != cat:
                continue
            status = "✅" if enabled else "❌"
            unique_users, total_completions = conv_dict.get(task_id, (0, 0))
            views_granted = views_dict.get(task_id, 0)
            reward_val = reward_views + reward_coins

            name = display_name or task_id
            cat_rows.append(fmt_row(f"{status} {name}", f"+{reward_val}👁 · {total_completions}✅ · {unique_users}👤 · {views_granted}🎬"))
        if cat_rows:
            all_sections.append(fmt_section(f"{cat_emoji[cat]} {cat_name[cat]}", cat_rows))
        else:
            all_sections.append(fmt_section(f"{cat_emoji[cat]} {cat_name[cat]}", [fmt_row(TEXTS[lang]["k_net_zadaniy"], "")]))
    
    text = (
        TEXTS[lang]["k_b_p0_zadaniya"].format(p0=EMOJI['stats'], p1='\n\n'.join(all_sections))
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_statistika_2"]), callback_data="admin_tasks_stats", icon_custom_emoji_id="5778145208411624388"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_konfig"]), callback_data="admin_tasks_config", icon_custom_emoji_id="6007983438294949171")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tasks_stats", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


async def admin_tasks_config_callback(callback_query: CallbackQuery):
    """Configuration tab - enable/disable tasks, edit reward/target/weight, category quotas"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT task_id, category, display_name, target, reward_coins, reward_views, weight, enabled FROM task_configs ORDER BY category, weight DESC")
        task_configs = await cursor.fetchall()
    
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str) -> str:
        return f"<h3>{_admin_title(title)}{_adm_d("")}</h3>" if title else ""
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    categories = ["donation", "hard", "medium", "easy"]
    cat_emoji = {"donation": "💎", "hard": "🔴", "medium": "🟡", "easy": "🟢"}
    cat_name = {"donation": TEXTS[lang]["k_donatnye"], "hard": TEXTS[lang]["k_tyazhelye"], "medium": TEXTS[lang]["k_srednie"], "easy": TEXTS[lang]["k_legkie"]}
    
    all_sections = []
    for cat in categories:
        cat_rows = []
        for task_id, category, display_name, target, reward_coins, reward_views, weight, enabled in task_configs:
            if category != cat:
                continue
            status = "✅" if enabled else "❌"
            reward = f"{reward_coins}{EMOJI['coin']}" if reward_coins > 0 else f"{reward_views}{EMOJI['circle']}"
            name = display_name or task_id
            cat_rows.append(fmt_row(
                f"{status} {name}",
                f"T:{target} R:{reward} W:{weight}"
            ))
        if cat_rows:
            all_sections.append(fmt_section(f"{cat_emoji[cat]} {cat_name[cat]}", cat_rows))
        else:
            all_sections.append(fmt_section(f"{cat_emoji[cat]} {cat_name[cat]}", [fmt_row(TEXTS[lang]["k_net_zadaniy"], "")]))
    
    text = (
        TEXTS[lang]["k_b_zadaniya_konfiguraciya"].format(p0='\n\n'.join(all_sections), p1=TEXTS['ru']['select_category'])
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_statistika"]), callback_data="admin_tasks_stats", icon_custom_emoji_id="5778145208411624388"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_konfig_2"]), callback_data="admin_tasks_config", icon_custom_emoji_id="6007983438294949171")
    )
    
    # Category selection buttons
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_legkie_2"]), callback_data="admin_tasks_cat_easy", icon_custom_emoji_id="6007983438294949171"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_srednie_2"]), callback_data="admin_tasks_cat_medium", icon_custom_emoji_id="6007983438294949171")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_tyazhelye_2"]), callback_data="admin_tasks_cat_hard", icon_custom_emoji_id="6007983438294949171"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_donatnye_2"]), callback_data="admin_tasks_cat_donation", icon_custom_emoji_id="6007983438294949171")
    )
    
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.regexp(r"^admin_tasks_cat_(easy|medium|hard|donation)$"))
async def admin_tasks_category_callback(callback_query: CallbackQuery):
    """Show tasks in selected category for editing"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    category = callback_query.data.split("_")[-1]
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT task_id, category, display_name, target, reward_coins, reward_views, weight, enabled FROM task_configs WHERE category = ? ORDER BY weight DESC",
            (category,)
        )
        task_configs = await cursor.fetchall()
    
    cat_emoji = {"donation": "💎", "hard": "🔴", "medium": "🟡", "easy": "🟢"}
    cat_name = {"donation": TEXTS[lang]["k_donatnye"], "hard": TEXTS[lang]["k_tyazhelye"], "medium": TEXTS[lang]["k_srednie"], "easy": TEXTS[lang]["k_legkie"]}
    
    def fmt_row(label: str, value: str, delta: str = "") -> str:
        return _adm_row(label, value, delta)
    def fmt_header(title: str) -> str:
        return f"<h3>{_admin_title(title)}{_adm_d("")}</h3>" if title else ""
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    cat_rows = []
    for task_id, cat, display_name, target, reward_coins, reward_views, weight, enabled in task_configs:
        status = "✅" if enabled else "❌"
        reward = f"{reward_coins}🪙" if reward_coins > 0 else f"{reward_views}🎬"
        name = display_name or task_id
        cat_rows.append(fmt_row(f"{status} {name}", f"T:{target} R:{reward} W:{weight}"))
    
    if not cat_rows:
        cat_rows.append(fmt_row(TEXTS[lang]["k_net_zadaniy"], ""))
    
    text = (
        f"<b>⚙️ {cat_emoji[category]} {cat_name[category]}</b>\n\n"
        f"{fmt_section('', cat_rows)}\n\n"
        f"{TEXTS['ru']['click_task_to_edit']}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_statistika"]), callback_data="admin_tasks_stats", icon_custom_emoji_id="5778145208411624388"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_konfig_2"]), callback_data="admin_tasks_config", icon_custom_emoji_id="6007983438294949171")
    )
    
    # Task edit buttons
    for task_id, cat, display_name, target, reward_coins, reward_views, weight, enabled in task_configs:
        status = "✅" if enabled else "❌"
        name = display_name or task_id
        kb.row(
            InlineKeyboardButton(
                text=f"{status} {name}", 
                callback_data=f"admin_task_edit_{task_id}"
            )
        )
    
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tasks_config", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


# ===== Топы (Tops) section =====

@dp.callback_query(F.data == "admin_tops")
async def admin_tops_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_balans_3"]), callback_data="admin_tops_balance", icon_custom_emoji_id="5280769763398671636"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_prosmotry_3"]), callback_data="admin_tops_views", icon_custom_emoji_id="5280769763398671636")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_pokupateli"]), callback_data="admin_tops_buyers", icon_custom_emoji_id="5280769763398671636"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_avtory_3"]), callback_data="admin_tops_authors", icon_custom_emoji_id="5280769763398671636")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zadaniya"]), callback_data="admin_tops_tasks", icon_custom_emoji_id="5280769763398671636"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_sponsory_2"]), callback_data="admin_tops_sponsors", icon_custom_emoji_id="5409181322679706928")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_referalka"]), callback_data="admin_tops_refs", icon_custom_emoji_id="6032609071373226027"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_zarabotok"]), callback_data="admin_tops_earnings", icon_custom_emoji_id="5280769763398671636")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    text = (
        TEXTS[lang]["k_b_p0_topy"].format(p0=EMOJI['fire1'])
    )
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_balance")
async def admin_tops_balance_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("""
            SELECT user_id, first_name, username, coins_balance
            FROM users WHERE coins_balance > 0
            ORDER BY coins_balance DESC LIMIT 30
        """)
        top_coins = await cursor.fetchall()
        
        cursor = await db.execute("""
            SELECT user_id, first_name, username, views_balance
            FROM users WHERE views_balance > 0
            ORDER BY views_balance DESC LIMIT 30
        """)
        top_views = await cursor.fetchall()
        
        cursor = await db.execute("""
            SELECT user_id, first_name, username, author_balance
            FROM users WHERE author_balance > 0
            ORDER BY author_balance DESC LIMIT 30
        """)
        top_author = await cursor.fetchall()
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Coins
    coin_rows = []
    if top_coins:
        for i, (uid, fname, uname, balance) in enumerate(top_coins, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            coin_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{balance:,} {EMOJI['coin']} ({balance // 2:,}₽)"))
    else:
        coin_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_coins = fmt_section(TEXTS[lang]["k_monety_p0"].format(p0=EMOJI['coin']), coin_rows)
    
    # Views
    view_rows = []
    if top_views:
        for i, (uid, fname, uname, balance) in enumerate(top_views, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            view_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{balance:,} {EMOJI['eye']}"))
    else:
        view_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_views = fmt_section(TEXTS[lang]["k_prosmotry_p0"].format(p0=EMOJI['eye']), view_rows)
    
    # Author balance
    author_rows = []
    if top_author:
        for i, (uid, fname, uname, balance) in enumerate(top_author, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            author_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{balance:,.2f}₽"))
    else:
        author_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_author = fmt_section(TEXTS[lang]["k_avtorskiy_balans_p0"].format(p0=EMOJI['money']), author_rows)
    
    text = TEXTS[lang]["k_b_p0_top"].format(p0=EMOJI['fire1'], p1=sec_coins, p2=sec_views, p3=sec_author)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_balance", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_views")
async def admin_tops_views_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("""
            SELECT user_id, first_name, username, circles_watched
            FROM users WHERE circles_watched > 0
            ORDER BY circles_watched DESC LIMIT 30
        """)
        top_circles = await cursor.fetchall()
        
        cursor = await db.execute("""
            SELECT user_id, first_name, username, viewed_authors
            FROM users WHERE viewed_authors > 0
            ORDER BY viewed_authors DESC LIMIT 30
        """)
        top_authors = await cursor.fetchall()
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Circles watched
    circle_rows = []
    if top_circles:
        for i, (uid, fname, uname, watched) in enumerate(top_circles, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            circle_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{watched:,} {EMOJI['circle']}"))
    else:
        circle_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_circles = fmt_section(TEXTS[lang]["k_kruzhki_p0"].format(p0=EMOJI['circle']), circle_rows)
    
    # Authors viewed
    author_rows = []
    if top_authors:
        for i, (uid, fname, uname, viewed) in enumerate(top_authors, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            author_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{viewed:,} {EMOJI['author']}"))
    else:
        author_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_authors = fmt_section(TEXTS[lang]["k_ankety_p0"].format(p0=EMOJI['author']), author_rows)
    
    text = TEXTS[lang]["k_b_p0_top_2"].format(p0=EMOJI['fire1'], p1=sec_circles, p2=sec_authors)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_views", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_buyers")
async def admin_tops_buyers_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Top by total deposits
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, 
                   COALESCE(SUM(t.amount), 0) as total_deposits
            FROM users u
            LEFT JOIN transactions t ON t.user_id = u.user_id AND t.type = 'balance_topup'
            GROUP BY u.user_id
            HAVING total_deposits > 0
            ORDER BY total_deposits DESC LIMIT 30
        """)
        top_deposits = await cursor.fetchall()
        
        # Top by profile purchases
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, COUNT(cp.id) as purchases
            FROM circle_purchases cp
            JOIN users u ON cp.buyer_id = u.user_id
            GROUP BY u.user_id
            ORDER BY purchases DESC LIMIT 30
        """)
        top_profile_buys = await cursor.fetchall()
        
        # Top by dm purchases
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, COUNT(dp.id) as purchases
            FROM dm_purchases dp
            JOIN users u ON dp.buyer_id = u.user_id
            GROUP BY u.user_id
            ORDER BY purchases DESC LIMIT 30
        """)
        top_dm_buys = await cursor.fetchall()
        
        # Total buyers count for % calculation
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT buyer_id) FROM circle_purchases
        """)
        total_profile_buyers = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT buyer_id) FROM dm_purchases
        """)
        total_dm_buyers = (await cursor.fetchone())[0] or 0
        
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT u.user_id) FROM users u
            LEFT JOIN circle_purchases cp ON cp.buyer_id = u.user_id
            LEFT JOIN dm_purchases dp ON dp.buyer_id = u.user_id
            WHERE cp.buyer_id IS NOT NULL OR dp.buyer_id IS NOT NULL
        """)
        total_buyers = (await cursor.fetchone())[0] or 0
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Top by deposits
    deposit_rows = []
    if top_deposits:
        for i, (uid, fname, uname, total) in enumerate(top_deposits, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            deposit_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{total:,}💰"))
    else:
        deposit_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_deposits = fmt_section(TEXTS[lang]["k_top_po_popolneniyam"].format(p0=EMOJI['wallet']), deposit_rows)
    
    # Profile purchases with %
    profile_rows = []
    if top_profile_buys:
        for i, (uid, fname, uname, purchases) in enumerate(top_profile_buys, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            pct = (purchases / total_profile_buyers * 100) if total_profile_buyers > 0 else 0
            profile_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{purchases:,} ({pct:.1f}%)"))
    else:
        profile_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_profile = fmt_section(TEXTS[lang]["k_kupleno_profiley_p0"].format(p0=EMOJI['author']), profile_rows)
    
    # DM purchases with %
    dm_rows = []
    if top_dm_buys:
        for i, (uid, fname, uname, purchases) in enumerate(top_dm_buys, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            pct = (purchases / total_dm_buyers * 100) if total_dm_buyers > 0 else 0
            dm_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{purchases:,} ({pct:.1f}%)"))
    else:
        dm_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_dm = fmt_section(TEXTS[lang]["k_kupleno_lichek_p0"].format(p0=EMOJI['dm']), dm_rows)
    
    text = TEXTS[lang]["k_b_p0_top_3"].format(p0=EMOJI['fire1'], p1=sec_deposits, p2=sec_profile, p3=sec_dm)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_buyers", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_refs")
async def admin_tops_refs_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Top by earnings
        cursor = await db.execute("""
            SELECT user_id, first_name, username, invited_count, completed_count, ref_earned
            FROM users WHERE invited_count > 0 ORDER BY ref_earned DESC LIMIT 30
        """)
        top_refs = await cursor.fetchall()
        
        # Top by invited with conversion
        cursor = await db.execute("""
            SELECT user_id, first_name, username, invited_count, completed_count, ref_earned
            FROM users WHERE invited_count > 0 ORDER BY invited_count DESC LIMIT 30
        """)
        top_invited = await cursor.fetchall()
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Top by earnings
    ref_rows = []
    if top_refs:
        for i, (uid, fname, uname, invited, completed, earned) in enumerate(top_refs, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            ref_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", TEXTS[lang]["k_p0_inv_p1"].format(p0=invited, p1=completed, p2=earned, e_user=EMOJI['user'], e_check=EMOJI['check'], e_circle=EMOJI['circle'])))
    else:
        ref_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_refs = fmt_section(TEXTS[lang]["k_po_zarabotku_p0"].format(p0=EMOJI['refs']), ref_rows)
    
    # Top by invited with conversion %
    invited_rows = []
    if top_invited:
        for i, (uid, fname, uname, invited, completed, earned) in enumerate(top_invited, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            conv = (completed / invited * 100) if invited > 0 else 0
            invited_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", TEXTS[lang]["k_p0_inv_p1_2"].format(p0=invited, p1=completed, p2=conv, p3=earned, e_user=EMOJI['user'], e_check=EMOJI['check'], e_circle=EMOJI['circle'])))
    else:
        invited_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_invited = fmt_section(TEXTS[lang]["k_po_priglashennym_p0"].format(p0=EMOJI['invite']), invited_rows)
    
    text = TEXTS[lang]["k_b_p0_top_4"].format(p0=EMOJI['fire1'], p1=sec_refs, p2=sec_invited)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_refs", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_tasks")
async def admin_tops_tasks_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_task_completions'")
        has_table = await cursor.fetchone()

        top_tasks, top_users, category_stats, task_names = [], [], [], {}
        if has_table:
            cursor = await db.execute("""
                SELECT dtc.task_id, COUNT(*) cnt,
                       COALESCE(SUM(dtc.reward_views),0) + COALESCE(SUM(dtc.reward_coins),0) rw
                FROM daily_task_completions dtc
                GROUP BY dtc.task_id ORDER BY cnt DESC LIMIT 15
            """)
            top_tasks = await cursor.fetchall()

            cursor = await db.execute("""
                SELECT u.user_id, u.first_name, u.username, COUNT(*) cnt,
                       COALESCE(SUM(dtc.reward_views),0) + COALESCE(SUM(dtc.reward_coins),0) rw
                FROM daily_task_completions dtc
                JOIN users u ON dtc.user_id = u.user_id
                GROUP BY u.user_id ORDER BY cnt DESC LIMIT 15
            """)
            top_users = await cursor.fetchall()

            cursor = await db.execute("""
                SELECT category, COUNT(*) as completed
                FROM daily_task_completions
                WHERE completed_at >= datetime('now', '-1 day')
                GROUP BY category
            """)
            category_stats = await cursor.fetchall()

            cursor = await db.execute("SELECT task_id, display_name FROM task_configs")
            task_names = {r[0]: r[1] for r in await cursor.fetchall()}

    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Top tasks by completions
    task_rows = []
    if top_tasks:
        for i, (tid, cnt, rw) in enumerate(top_tasks, 1):
            if tid == 'special_all':
                label = TEXTS[lang].get("k_task_special_all", tid)
            else:
                label = task_names.get(tid) or tid
            task_rows.append(fmt_row(f"{i}. {label}", f"{cnt:,} (+{rw:,})"))
    else:
        task_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_tasks = fmt_section(TEXTS[lang]["k_top_zadaniy_p0"].format(p0=EMOJI['tasks']), task_rows)

    # Top users by completions
    user_rows = []
    if top_users:
        for i, (uid, fname, uname, cnt, rw) in enumerate(top_users, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            user_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{cnt:,} (+{rw:,})"))
    else:
        user_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_users = fmt_section(TEXTS[lang]["k_top_yuzerov_p0"].format(p0=EMOJI['user']), user_rows)

    # Category stats
    cat_rows = []
    cat_emoji = {'donation': EMOJI['gift'], 'hard': EMOJI['fire3'], 'medium': EMOJI['fire2'], 'easy': EMOJI['fire1'], 'special': EMOJI['emoji_special_reward']}
    if category_stats:
        for cat, count in category_stats:
            cat_label = TEXTS[lang].get(f"k_cat_{cat}", cat.capitalize())
            cat_rows.append(fmt_row(f"{cat_emoji.get(cat, EMOJI['circle'])} {cat_label}", f"{count:,}"))
    else:
        cat_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_cats = fmt_section(TEXTS[lang]["k_kategorii_za_24ch"].format(p0=EMOJI['stats']), cat_rows)

    text = TEXTS[lang]["k_b_p0_top_5"].format(p0=EMOJI['fire1'], p1=sec_tasks, p2=sec_users, p3=sec_cats)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_tasks", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_authors")
async def admin_tops_authors_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Top authors by circles
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, COUNT(c.id) as circle_count
            FROM circles c
            JOIN users u ON c.author_id = u.user_id
            WHERE c.status = 1
            GROUP BY u.user_id
            ORDER BY circle_count DESC LIMIT 30
        """)
        top_by_circles = await cursor.fetchall()
        
        # Top authors by total views
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, SUM(c.views) as total_views
            FROM circles c
            JOIN users u ON c.author_id = u.user_id
            WHERE c.status = 1
            GROUP BY u.user_id
            ORDER BY total_views DESC LIMIT 30
        """)
        top_by_views = await cursor.fetchall()
        
        # Top authors by earnings (profile + dm purchases) — отдельные агрегаты,
        # иначе JOIN circle_purchases × dm_purchases дублирует суммы (fan-out)
        earned_map: dict[int, list] = {}
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, COALESCE(SUM(cp.price), 0) as total_earned
            FROM circle_purchases cp
            JOIN users u ON cp.author_id = u.user_id
            GROUP BY u.user_id
        """)
        for r in await cursor.fetchall():
            earned_map[r[0]] = [r[1], r[2], float(r[3] or 0)]
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, COALESCE(SUM(dp.price), 0) as total_earned
            FROM dm_purchases dp
            JOIN users u ON dp.author_id = u.user_id
            GROUP BY u.user_id
        """)
        for r in await cursor.fetchall():
            e = earned_map.setdefault(r[0], [r[1], r[2], 0.0])
            e[2] += float(r[3] or 0)
        top_by_earnings = sorted(
            ((uid, v[0], v[1], v[2]) for uid, v in earned_map.items() if v[2] > 0),
            key=lambda x: x[3], reverse=True)[:30]
        
        # Top authors by likes
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, SUM(c.likes) as total_likes
            FROM circles c
            JOIN users u ON c.author_id = u.user_id
            WHERE c.status = 1
            GROUP BY u.user_id
            ORDER BY total_likes DESC LIMIT 30
        """)
        top_by_likes = await cursor.fetchall()
        
        # Top authors by dislikes
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username, SUM(c.dislikes) as total_dislikes
            FROM circles c
            JOIN users u ON c.author_id = u.user_id
            WHERE c.status = 1
            GROUP BY u.user_id
            ORDER BY total_dislikes DESC LIMIT 30
        """)
        top_by_dislikes = await cursor.fetchall()
        
        # ARPU and CTR for top authors — отдельные агрегаты на таблицу,
        # иначе JOIN circles × purchases даёт fan-out и завышает views/earned
        arpu_map: dict[int, list] = {}
        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username,
                   SUM(c.views) as total_views, COUNT(c.id) as circle_count
            FROM circles c
            JOIN users u ON c.author_id = u.user_id
            WHERE c.status = 1 AND u.is_author_approved = 1
            GROUP BY u.user_id
        """)
        for r in await cursor.fetchall():
            arpu_map[r[0]] = [r[1], r[2], 0.0, r[3] or 0, r[4] or 0, 0, 0]
        for tbl, author_col, buyer_col, price_col, off in (
            ("circle_purchases", "author_id", "buyer_id", "price", (2, 5)),
            ("dm_purchases", "author_id", "buyer_id", "price", (2, 6)),
        ):
            cursor = await db.execute(f"""
                SELECT u.user_id, u.first_name, u.username,
                       COALESCE(SUM(p.{price_col}), 0) as earned,
                       COUNT(DISTINCT p.{buyer_col}) as buyers
                FROM {tbl} p
                JOIN users u ON p.{author_col} = u.user_id
                WHERE u.is_author_approved = 1
                GROUP BY u.user_id
            """)
            for r in await cursor.fetchall():
                e = arpu_map.setdefault(r[0], [r[1], r[2], 0.0, 0, 0, 0, 0])
                e[off[0]] += float(r[3] or 0)
                e[off[1]] = r[4] or 0
        top_arpu_ctr = sorted(
            ((uid, *v) for uid, v in arpu_map.items()
             if v[2] > 0 or v[3] > 0),
            key=lambda x: x[3], reverse=True)[:30]
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Circles
    circle_rows = []
    if top_by_circles:
        for i, (uid, fname, uname, count) in enumerate(top_by_circles, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            circle_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{count:,} {EMOJI['circle']}"))
    else:
        circle_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_circles = fmt_section(TEXTS[lang]["k_kruzhkov_p0"].format(p0=EMOJI['circle']), circle_rows)
    
    # Views
    views_rows = []
    if top_by_views:
        for i, (uid, fname, uname, views) in enumerate(top_by_views, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            views_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{views:,} {EMOJI['eye']}"))
    else:
        views_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_views = fmt_section(TEXTS[lang]["k_prosmotrov_p0"].format(p0=EMOJI['eye']), views_rows)
    
    # Earnings
    earn_rows = []
    if top_by_earnings:
        for i, (uid, fname, uname, earned) in enumerate(top_by_earnings, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            earn_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{earned:,}{EMOJI['coin']} ({(earned//2):,}₽)"))
    else:
        earn_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_earn = fmt_section(TEXTS[lang]["k_zarabotok_p0"].format(p0=EMOJI['money']), earn_rows)
    
    # Likes
    likes_rows = []
    if top_by_likes:
        for i, (uid, fname, uname, likes) in enumerate(top_by_likes, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            likes_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{likes:,} {EMOJI['like']}"))
    else:
        likes_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_likes = fmt_section(TEXTS[lang]["k_laykov_p0"].format(p0=EMOJI['like']), likes_rows)
    
    # Dislikes
    dislike_rows = []
    if top_by_dislikes:
        for i, (uid, fname, uname, dislikes) in enumerate(top_by_dislikes, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            dislike_rows.append(fmt_row(f"{i}. <a href='tg://user?id={uid}'>{name}</a>", f"{dislikes:,} {EMOJI['dislike']}"))
    else:
        dislike_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_dislikes = fmt_section(TEXTS[lang]["k_dizlaykov_p0"].format(p0=EMOJI['dislike']), dislike_rows)
    
    # ARPU & CTR
    arpu_rows = []
    if top_arpu_ctr:
        for i, (uid, fname, uname, earned, views, circles, profile_buyers, dm_buyers) in enumerate(top_arpu_ctr, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            # ARPU = earnings / total unique buyers (profile + dm)
            total_buyers = (profile_buyers or 0) + (dm_buyers or 0)
            arpu = (earned / total_buyers) if total_buyers > 0 else 0
            # CTR = profile_buyers / views
            ctr = (profile_buyers / views * 100) if views > 0 else 0
            arpu_rows.append(fmt_row(
                f"{i}. {name} (<a href='tg://user?id={uid}'>{uid}</a>)",
                TEXTS[lang]["k_arpu_p0_1f"].format(p0=arpu, p1=ctr, p2=profile_buyers, p3=dm_buyers)
            ))
    else:
        arpu_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_arpu = fmt_section(f"ARPU / CTR {EMOJI['stats']}", arpu_rows)
    
    text = TEXTS[lang]["k_b_p0_top_6"].format(p0=EMOJI['fire1'], p1=sec_circles, p2=sec_views, p3=sec_earn, p4=sec_likes, p5=sec_dislikes, p6=sec_arpu)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_authors", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_sponsors")
async def admin_tops_sponsors_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    sponsor_detail = await sponsor_task_counts_detail("krug")
    async with aiosqlite.connect(get_db_path()) as db:
        combined_counts = await sponsor_task_counts_all("krug", db)

    merged: dict[int, dict] = {}
    for uid, srcs in sponsor_detail.items():
        merged[uid] = {"srcs": srcs}

    names = {}
    name_uids = set(combined_counts) | set(merged)
    if name_uids:
        uids = list(name_uids)
        async with aiosqlite.connect(get_db_path()) as db:
            cur = await db.execute(
                f"SELECT user_id, first_name, username FROM users WHERE user_id IN ({','.join('?' * len(uids))})",
                uids)
            for r in await cur.fetchall():
                names[r[0]] = (r[1] or "", r[2] or "")

    def disp_name(uid: int) -> str:
        fname, uname = names.get(uid, ("", ""))
        name = fname or str(uid)
        if uname:
            name += f" (@{uname})"
        return name

    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    def top_rows(items: list, limit: int = 30) -> list:
        rows = []
        for i, (uid, cnt) in enumerate(items[:limit], 1):
            rows.append(fmt_row(
                f"{i}. <a href='tg://user?id={uid}'>{disp_name(uid)}</a>", f"{cnt:,}"))
        if not rows:
            rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
        return rows

    combined_items = sorted(combined_counts.items(), key=lambda x: x[1], reverse=True)

    sec_combined = fmt_section(f"{EMOJI['fire1']} ВСЕ СПОНСОРЫ", top_rows(combined_items))

    src_totals: dict[str, int] = {}
    src_users: dict[str, set] = {}
    for uid, srcs in sponsor_detail.items():
        for src, cnt in srcs.items():
            src_totals[src] = src_totals.get(src, 0) + cnt
            src_users.setdefault(src, set()).add(uid)
    svc_rows = []
    for src in sorted(src_totals, key=lambda s: -src_totals[s]):
        svc_rows.append(fmt_row(src.upper(), f"{src_totals[src]:,} 👥 {len(src_users[src]):,}"))
    if not svc_rows:
        svc_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_svc = fmt_section(f"{EMOJI['chart']} ПО СЕРВИСАМ", svc_rows[:10])

    text = TEXTS[lang]["k_b_p0_top_7"].format(p0=EMOJI['fire1'], p1=sec_combined, p2=sec_svc)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_sponsors", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_tops_earnings")
async def admin_tops_earnings_callback(callback_query: CallbackQuery):
    """Top by total free earnings (sponsors + tasks + referrals) with breakdown by source"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Спонсоры: уникальные подтверждённые подписки всех сервисов (sponsors.db ∪ legacy stats)
        sponsor_counts = await sponsor_task_counts_all("krug", db)

        cursor = await db.execute("""
            SELECT user_id, first_name, username,
                   SUM(reward_views) as total_views,
                   SUM(reward_coins) as total_coins
            FROM daily_task_completions
            GROUP BY user_id
        """)
        task_all = await cursor.fetchall()

        cursor = await db.execute("""
            SELECT user_id, first_name, username,
                   ref_earned, invited_count, completed_count
            FROM users WHERE ref_earned > 0
        """)
        ref_all = await cursor.fetchall()

        top_sponsor_uids = sorted(sponsor_counts, key=lambda u: sponsor_counts[u], reverse=True)[:30]
        top_sponsors = []
        if top_sponsor_uids:
            cur = await db.execute(
                f"SELECT user_id, first_name, username FROM users WHERE user_id IN ({','.join('?' * len(top_sponsor_uids))})",
                top_sponsor_uids)
            names = {r[0]: (r[1] or "", r[2] or "") for r in await cur.fetchall()}
            for uid in top_sponsor_uids:
                fname, uname = names.get(uid, ("", ""))
                top_sponsors.append((uid, fname, uname, sponsor_counts[uid]))

        cursor = await db.execute("""
            SELECT u.user_id, u.first_name, u.username,
                   SUM(dtc.reward_views) as total_views,
                   SUM(dtc.reward_coins) as total_coins
            FROM daily_task_completions dtc
            JOIN users u ON dtc.user_id = u.user_id
            GROUP BY u.user_id
            ORDER BY (COALESCE(SUM(dtc.reward_views),0) + COALESCE(SUM(dtc.reward_coins),0)) DESC LIMIT 30
        """)
        top_tasks = await cursor.fetchall()

        cursor = await db.execute("""
            SELECT user_id, first_name, username, invited_count, completed_count, ref_earned
            FROM users WHERE invited_count > 0 ORDER BY invited_count DESC LIMIT 30
        """)
        top_refs_invited = await cursor.fetchall()

    combined = {}

    def entry(uid: int) -> dict:
        return combined.setdefault(uid, {
            "fname": "", "uname": "",
            "sponsor_views": 0, "task_views": 0, "task_coins": 0, "ref_views": 0,
        })

    for uid, cnt in sponsor_counts.items():
        entry(uid)["sponsor_views"] = cnt * 2

    for uid, fname, uname, tv, tc in task_all:
        e = entry(uid)
        e["fname"] = fname or ""
        e["uname"] = uname or ""
        e["task_views"] = tv or 0
        e["task_coins"] = tc or 0

    for uid, fname, uname, earned, _inv, _comp in ref_all:
        e = entry(uid)
        e["fname"] = fname or ""
        e["uname"] = uname or ""
        e["ref_views"] = earned or 0

    missing = [uid for uid, d in combined.items() if not d["fname"] and not d["uname"]]
    if missing:
        async with aiosqlite.connect(get_db_path()) as db:
            cur = await db.execute(
                f"SELECT user_id, first_name, username FROM users WHERE user_id IN ({','.join('?' * len(missing))})",
                missing)
            for r in await cur.fetchall():
                combined[r[0]]["fname"] = r[1] or ""
                combined[r[0]]["uname"] = r[2] or ""

    sorted_combined = sorted(
        combined.items(),
        key=lambda x: (x[1]["sponsor_views"] + x[1]["task_views"] + x[1]["ref_views"]
                       + x[1]["task_coins"]),
        reverse=True
    )[:30]
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Combined top with breakdown
    combined_rows = []
    if sorted_combined:
        for i, (uid, data) in enumerate(sorted_combined, 1):
            name = data['fname'] or ''
            if data['uname']:
                name += f" (@{data['uname']})"
            total_views = data['sponsor_views'] + data['task_views'] + data['ref_views']
            parts = []
            if total_views > 0:
                parts.append(f"{total_views:,} 👁")
            if data['task_coins'] > 0:
                parts.append(f"{data['task_coins']:,} 🪙")
            breakdown_str = " + ".join(parts) if parts else "—"
            combined_rows.append(fmt_row(
                f"{i}. <a href='tg://user?id={uid}'>{name}</a>",
                breakdown_str
            ))
    else:
        combined_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_combined = fmt_section(TEXTS[lang]["k_obschiy_zarabotok_p0"].format(p0=EMOJI['money']), combined_rows)

    # Sponsors breakdown (completed links × 2 views)
    sponsor_rows = []
    if top_sponsors:
        for i, (uid, fname, uname, cnt) in enumerate(top_sponsors, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            sponsor_rows.append(fmt_row(
                f"{i}. <a href='tg://user?id={uid}'>{name}</a>",
                f"{cnt * 2:,} 👁"
            ))
    else:
        sponsor_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_sponsors = fmt_section(TEXTS[lang]["k_sponsory_p0"].format(p0=EMOJI['globe']), sponsor_rows)
    
    # Tasks breakdown
    task_rows = []
    if top_tasks:
        for i, (uid, fname, uname, total_views, total_coins) in enumerate(top_tasks, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            parts = []
            if total_views > 0:
                parts.append(f"{total_views:,} 👁")
            if total_coins > 0:
                parts.append(f"{total_coins:,} 🪙")
            task_rows.append(fmt_row(
                f"{i}. <a href='tg://user?id={uid}'>{name}</a>",
                " | ".join(parts) if parts else "—"
            ))
    else:
        task_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_tasks = fmt_section(TEXTS[lang]["k_zadaniya_p0"].format(p0=EMOJI['tasks']), task_rows)
    
    # Referrals breakdown
    ref_rows = []
    if top_refs_invited:
        for i, (uid, fname, uname, invited, completed, earned) in enumerate(top_refs_invited, 1):
            name = fname or ''
            if uname:
                name += f" (@{uname})"
            parts = []
            parts.append(TEXTS[lang]["k_p0_inv"].format(p0=invited))
            parts.append(TEXTS[lang]["k_p0_got"].format(p0=completed))
            if earned > 0:
                parts.append(f"{earned:,} 👁")
            ref_rows.append(fmt_row(
                f"{i}. <a href='tg://user?id={uid}'>{name}</a>",
                " | ".join(parts)
            ))
    else:
        ref_rows.append(fmt_row(TEXTS[lang]["k_net_dannyh"], ""))
    sec_refs = fmt_section(TEXTS[lang]["k_referalka_p0"].format(p0=EMOJI['refs']), ref_rows)
    
    text = TEXTS[lang]["k_b_p0_top_8"].format(p0=EMOJI['fire1'], p1=sec_combined, p2=sec_sponsors, p3=sec_tasks, p4=sec_refs)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data="admin_tops_earnings", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tops", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "admin_checks")
async def admin_checks_callback(callback_query: CallbackQuery, state: FSMContext):
    """Admin checks management - main menu"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_sozdat_chek"]), callback_data="admin_checks_create", icon_custom_emoji_id="6032644646587338669"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_upravlenie_chekami"]), callback_data="admin_checks_manage", icon_custom_emoji_id="5341715473882955310")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(
        callback_query.message,
        TEXTS[lang]["k_b_upravlenie_chekami"],
        kb,
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.callback_query(F.data == "admin_checks_create")
async def admin_checks_create_callback(callback_query: CallbackQuery, state: FSMContext):
    """Start check creation flow"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await state.set_state(CheckStates.waiting_for_type)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_monetki_2"]), callback_data="check_type_coins", icon_custom_emoji_id="5199552030615558774"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_prosmotry_3"]), callback_data="check_type_views", icon_custom_emoji_id="5258508428212445001")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_checks", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(
        callback_query.message,
        f"<b>{TEXTS[lang]['check_create_title']}</b>\n\n"
        f"{TEXTS[lang]['select_reward_type']}",
        kb,
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.callback_query(F.data == "admin_checks_manage")
async def admin_checks_manage_callback(callback_query: CallbackQuery):
    """Show list of checks with management options"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await admin_checks_list_show(callback_query, 0)


async def admin_checks_list_show(callback_query: CallbackQuery, page: int = 0):
    """Paginated checks list with management options"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    
    per_page = 15
    offset = page * per_page
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT code, type, amount, max_uses, used_count, expires_at, created_at "
            "FROM checks ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (per_page, offset)
        )
        checks = await cursor.fetchall()
        
        cursor = await db.execute("SELECT COUNT(*) FROM checks")
        total = (await cursor.fetchone())[0]
        
        # Aggregated stats across ALL checks (including deleted ones via check_activations)
        cursor = await db.execute("""
            SELECT 
                COUNT(DISTINCT c.code) as total_checks,
                SUM(CASE WHEN c.code IS NOT NULL AND c.used_count < c.max_uses 
                    AND (c.expires_at IS NULL OR c.expires_at > ?) THEN 1 ELSE 0 END) as active_checks,
                SUM(COALESCE(c.used_count, 0)) as total_used,
                SUM(CASE WHEN c.type = 'coins' THEN COALESCE(c.used_count, 0) * c.amount ELSE 0 END) as total_coins_given,
                SUM(CASE WHEN c.type = 'views' THEN COALESCE(c.used_count, 0) * c.amount ELSE 0 END) as total_views_given,
                SUM(COALESCE(c.used_count, 0)) +
                (SELECT COUNT(*) FROM check_activations ca WHERE ca.check_code NOT IN (SELECT code FROM checks)) as total_activations_all_time
            FROM checks c
        """, (datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),))
        agg_stats = await cursor.fetchone()
    
    total_pages = (total + per_page - 1) // per_page
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_header(title: str) -> str:
        return f"<h3>{_admin_title(title)}{_adm_d("")}</h3>" if title else ""
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    if not checks:
        text = TEXTS[lang]["k_b_p0_chekov"].format(p0=EMOJI['gift'])
    else:
        rows = []
        for code, check_type, amount, max_uses, used, expires, created in checks:
            now_iso = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
            is_active = used < max_uses and (not expires or expires > now_iso)
            status = EMOJI['check_btn'] if is_active else EMOJI['cross']
            reward_emoji = EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']
            # Format time nicely - handle microseconds
            if expires:
                try:
                    # Handle ISO format with or without microseconds
                    exp_str = expires.split('.')[0]  # Remove microseconds
                    exp_dt = datetime.fromisoformat(exp_str)
                    expires_text = exp_dt.strftime('%d.%m %H:%M')
                except:
                    expires_text = expires
            else:
                expires_text = TEXTS[lang]["k_bessrochno"]
            # Format created time
            try:
                created_str = created.split('.')[0]
                created_dt = datetime.fromisoformat(created_str)
                created_text = created_dt.strftime('%d.%m %H:%M')
            except:
                created_text = created
            short_link = f"t.me/{BOT_USERNAME}?start=check_{code}"
            rows.append(fmt_row(f"{code} {amount}{reward_emoji} {status}", f"{used}/{max_uses} {created_text}"))
            rows.append(fmt_row(f"  ↳ {short_link}", ""))
        
        # Aggregated stats section
        total_checks, active_checks, total_used, total_coins, total_views, total_activations = agg_stats
        agg_rows = [
            fmt_row(TEXTS[lang]["k_vsego_chekov_sozdano"], f"{total_checks or 0}"),
            fmt_row(TEXTS[lang]["k_aktivnyh_seychas"], f"{active_checks or 0}"),
            fmt_row(TEXTS[lang]["k_vsego_aktivaciy_tekuschie"], f"{total_used or 0}"),
            fmt_row(TEXTS[lang]["k_vsego_aktivaciy_za"], f"{total_activations or 0}"),
            fmt_row(TEXTS[lang]["k_vydano_monet_za"], f"{total_coins or 0:,} {EMOJI['coin']}"),
            fmt_row(TEXTS[lang]["k_vydano_prosmotrov_za"], f"{total_views or 0:,} {EMOJI['circle']}"),
        ]
        
        text = (
            TEXTS[lang]["k_b_p0_upravlenie"].format(p0=EMOJI['gift'], p1=page + 1, p2=total_pages, p3=fmt_section('', rows), p4=fmt_section(TEXTS[lang]["k_stats_all"], agg_rows))
        )
    
    kb = InlineKeyboardBuilder()
    
    # Management buttons for each check (delete + stats only, no add uses)
    for code, check_type, amount, max_uses, used, expires, created in checks:
        kb.row(
            InlineKeyboardButton(text=code, callback_data=f"admin_check_del_{code}", icon_custom_emoji_id="5774077015388852135"),
            InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_statistika_3"]), callback_data=f"admin_check_stats_{code}", icon_custom_emoji_id="5778145208411624388")
        )
    
    if page > 0:
        kb.add(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data=f"admin_checks_list_{page - 1}", icon_custom_emoji_id="5346005218498749366"))
    if page < total_pages - 1:
        kb.add(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_vperyod"]), callback_data=f"admin_checks_list_{page + 1}", icon_custom_emoji_id="5193191330079062069"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data=f"admin_checks_list_{page}", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_v_menyu"]), callback_data="admin_checks", icon_custom_emoji_id="5280769763398671636"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML', disable_web_page_preview=True)
    await callback_query.answer()


@dp.callback_query(F.data.regexp(r"^admin_checks_list_(\d+)$"))
async def admin_checks_list_page_callback(callback_query: CallbackQuery):
    page = int(callback_query.data.split("_")[-1])
    await admin_checks_list_show(callback_query, page)


@dp.callback_query(F.data.regexp(r"^admin_check_del_(.+)$"))
async def admin_check_del_callback(callback_query: CallbackQuery):
    """Delete a check"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    code = callback_query.data.split("_", 3)[-1]
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("DELETE FROM checks WHERE code = ?", (code,))
        await db.commit()
        if cursor.rowcount == 0:
            await callback_query.answer(TEXTS[lang]["k_chek_ne_nayden"], show_alert=True)
            return
    
    await callback_query.answer(TEXTS[lang]["k_chek_p0_udalyon"].format(p0=code))
    await admin_checks_list_show(callback_query, 0)


@dp.callback_query(F.data.regexp(r"^admin_check_stats_(.+)$"))
async def admin_check_stats_callback(callback_query: CallbackQuery):
    """Show check statistics"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    code = callback_query.data.split("_", 3)[-1]
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT code, type, amount, max_uses, used_count, expires_at, created_at FROM checks WHERE code = ?",
            (code,)
        )
        check = await cursor.fetchone()
        
        if not check:
            await callback_query.answer(TEXTS[lang]["k_chek_ne_nayden"], show_alert=True)
            return
        
        code, check_type, amount, max_uses, used, expires, created = check
        
        # Get activations
        cursor = await db.execute(
            "SELECT user_id, activated_at FROM check_activations WHERE check_code = ? ORDER BY activated_at DESC",
            (code,)
        )
        activations = await cursor.fetchall()
    
    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    is_active = used < max_uses and (not expires or expires > now_iso)
    status = TEXTS[lang]["k_aktiven"] if is_active else TEXTS[lang]["k_neaktiven"]
    reward_emoji = EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']
    reward_name = TEXTS[lang]["k_monetki"] if check_type == 'coins' else TEXTS[lang]["k_prosmotry"]
    
    if expires:
        try:
            exp_str = expires.split('.')[0]
            exp_dt = datetime.fromisoformat(exp_str)
            expires_text = exp_dt.strftime('%d.%m.%Y %H:%M')
        except:
            expires_text = expires
    else:
        expires_text = TEXTS[lang]["k_bessrochno"]
    
    try:
        created_str = created.split('.')[0]
        created_dt = datetime.fromisoformat(created_str)
        created_text = created_dt.strftime('%d.%m.%Y %H:%M')
    except:
        created_text = created
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_row_right(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_row_left(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_row_act(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Main info section
    info_rows = [
        fmt_row_right(TEXTS[lang]["k_kod"],       code),
        fmt_row_right(TEXTS[lang]["k_tip"], f"{reward_name}"),
        fmt_row_right(TEXTS[lang]["k_summa"], f"{amount:,}"),
        fmt_row_right(TEXTS[lang]["k_maks_aktivaciy"],     str(max_uses)),
        fmt_row_right(TEXTS[lang]["k_ispolzovano"],     f"{used}/{max_uses}"),
        fmt_row_right(TEXTS[lang]["k_status"],     re.sub(r'<[^>]+>', '', status).replace("✅ ", "").replace("❌ ", "").strip()),
        fmt_row_left(TEXTS[lang]["k_sozdan"], created_text),
        fmt_row_left(TEXTS[lang]["k_istekaet"], expires_text),
    ]
    sec_info = fmt_section(TEXTS[lang]["k_informaciya"], info_rows)
    
    # Activations section
    act_rows = []
    if activations:
        for i, (user_id, activated_at) in enumerate(activations[:20], 1):
            try:
                act_str = activated_at.split('.')[0]
                act_dt = datetime.fromisoformat(act_str)
                act_text = act_dt.strftime('%d.%m %H:%M')
            except:
                act_text = activated_at
            act_rows.append(fmt_row_act(f"{i}. <code>{user_id}</code>",                  act_text))
        if len(activations) > 20:
            act_rows.append(fmt_row_act(TEXTS[lang]["k_i_eschyo_p0"].format(p0=len(activations) - 20), ""))
    else:
        act_rows.append(fmt_row_act(TEXTS[lang]["k_net_aktivaciy"], ""))
    sec_act = fmt_section(TEXTS[lang]["k_aktivacii"], act_rows)
    
    text = TEXTS[lang]["k_b_p0_statistika_3"].format(p0=EMOJI['gift'], p1=sec_info, p2=sec_act)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_checks_manage", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML', disable_web_page_preview=True)
    await callback_query.answer()


@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_callback(callback_query: CallbackQuery, state: FSMContext):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await state.set_state(AdminStates.broadcast)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_rassylka_b"],
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(AdminStates.broadcast)
async def process_broadcast(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    if not message.text and not message.caption:
        await message.answer(TEXTS[lang]["k_tekst_obyazatelen_dlya"])
        return
    
    text = message.text or message.caption
    entities = message.entities or message.caption_entities
    
    # Delete user's input message
    try:
        await message.delete()
    except:
        pass
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT user_id FROM users")
        user_ids = [row[0] for row in await cursor.fetchall()]
    
    sent = 0
    failed = 0
    
    for user_id in user_ids:
        try:
            if message.photo:
                await bot.send_photo(user_id, message.photo[-1].file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.video:
                await bot.send_video(user_id, message.video.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.video_note:
                await bot.send_video_note(user_id, message.video_note.file_id)
                if text:
                    await bot.send_message(user_id, text, entities=entities, parse_mode='HTML')
            elif message.animation:
                await bot.send_animation(user_id, message.animation.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.document:
                await bot.send_document(user_id, message.document.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.voice:
                await bot.send_voice(user_id, message.voice.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            elif message.audio:
                await bot.send_audio(user_id, message.audio.file_id, caption=text, caption_entities=entities, parse_mode='HTML')
            else:
                await bot.send_message(user_id, text, entities=entities, parse_mode='HTML')
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)  # Rate limit
    
    # Send result to admin message
    result_text = (
        TEXTS[lang]["k_b_rassylka_zavershena"].format(p0=sent, p1=failed, p2=sent + failed)
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    try:
        await bot.edit_message_text(chat_id=ADMIN_ID, message_id=admin_msg_id, text=result_text, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception as e:
        try:
            await bot.delete_message(ADMIN_ID, admin_msg_id)
        except:
            pass
        sent_msg = await bot.send_message(ADMIN_ID, result_text, reply_markup=kb.as_markup(), parse_mode='HTML')
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET active_msg_id = ? WHERE user_id = ?", (sent_msg.message_id, ADMIN_ID))
            await db.commit()


@dp.callback_query(F.data == "admin_ban")
async def admin_ban_callback(callback_query: CallbackQuery, state: FSMContext):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await state.set_state(AdminStates.ban_user)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_ban_razban"],
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(AdminStates.ban_user)
async def process_ban_user(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    # Delete user's input message
    try:
        await message.delete()
    except:
        pass
    
    args = message.text.strip().split()
    if not args:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
        await bot.send_message(ADMIN_ID, TEXTS['ru']["need_user_id"], reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    
    try:
        target_id = int(args[0])
        action = args[1].lower() if len(args) > 1 else "ban"
    except ValueError:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
        await bot.send_message(ADMIN_ID, TEXTS['ru']["invalid_id_format"], reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT is_new FROM users WHERE user_id = ?", (target_id,))
        user = await cursor.fetchone()
        
        if not user:
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
            await bot.send_message(ADMIN_ID, TEXTS['ru']["user_not_found_admin"], reply_markup=kb.as_markup(), parse_mode='HTML')
            return
        
        is_banned = action == "ban"
        await db.execute("UPDATE users SET is_new = ? WHERE user_id = ?", (0 if is_banned else 1, target_id))
        await db.commit()
    
    action_text = "banned" if is_banned else "unbanned"
    result_text = TEXTS['ru']["user_action_done"].format(target_id=target_id, action_text=action_text)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    try:
        await bot.edit_message_text(chat_id=ADMIN_ID, message_id=admin_msg_id, text=result_text, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception as e:
        try:
            await bot.delete_message(ADMIN_ID, admin_msg_id)
        except:
            pass
        sent_msg = await bot.send_message(ADMIN_ID, result_text, reply_markup=kb.as_markup(), parse_mode='HTML')
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET active_msg_id = ? WHERE user_id = ?", (sent_msg.message_id, ADMIN_ID))
            await db.commit()


async def admin_balances_show(callback_query: CallbackQuery, page: int = 0):
    """Paginated balances view"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    per_page = 20
    offset = page * per_page
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("""
            SELECT user_id, coins_balance, views_balance, author_balance,
                   first_name, username, premium_tier
            FROM users 
            WHERE coins_balance > 0 OR views_balance > 0 OR author_balance > 0
            ORDER BY (coins_balance + views_balance + author_balance * 100) DESC
            LIMIT ? OFFSET ?
        """, (per_page, offset))
        top_balances = await cursor.fetchall()
        
        cursor = await db.execute("""
            SELECT COUNT(*) FROM users 
            WHERE coins_balance > 0 OR views_balance > 0 OR author_balance > 0
        """)
        total = (await cursor.fetchone())[0]
        
        cursor = await db.execute("SELECT SUM(coins_balance), SUM(views_balance), SUM(author_balance) FROM users")
        totals = await cursor.fetchone()
    
    total_pages = (total + per_page - 1) // per_page
    
    text = (
        TEXTS[lang]["k_b_p0_top_9"].format(p0=EMOJI['balance'], p1=page + 1, p2=total_pages, p3=EMOJI['coin'], p4=totals[0] or 0, p5=EMOJI['eye'], p6=totals[1] or 0, p7=EMOJI['money'], p8=totals[2] or 0)
    )
    
    for i, (uid, coins, views, author, first_name, username, premium_tier) in enumerate(top_balances, offset + 1):
        name = first_name or ''
        if username:
            name += f" (@{username})"
        premium_emoji = {'lite': EMOJI['fire1'], 'premium': EMOJI['fire2'], 'max': EMOJI['fire3']}.get(premium_tier, '')
        text += f"{i}. <code>{uid}</code> {premium_emoji} {name}: {coins:,} {EMOJI['coin']} | {views:,} {EMOJI['circle']} | {author:,.2f}₽\n"
    
    kb = InlineKeyboardBuilder()
    if page > 0:
        kb.add(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data=f"admin_balances_{page - 1}", icon_custom_emoji_id="5346005218498749366"))
    if page < total_pages - 1:
        kb.add(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_vperyod"]), callback_data=f"admin_balances_{page + 1}", icon_custom_emoji_id="5193191330079062069"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data=f"admin_balances_{page}", icon_custom_emoji_id="5348235921433080508"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_v_menyu"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5258236805890710909"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.regexp(r"^admin_balances_(\d+)$"))
async def admin_balances_page_callback(callback_query: CallbackQuery):
    page = int(callback_query.data.split("_")[-1])
    await admin_balances_show(callback_query, page)


@dp.callback_query(F.data == "admin_balances")
async def admin_balances_callback(callback_query: CallbackQuery):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    # Redirect to page 0
    await admin_balances_show(callback_query, 0)


@dp.callback_query(F.data == "admin_check_user")
async def admin_check_user_callback(callback_query: CallbackQuery, state: FSMContext):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await state.set_state(AdminStates.check_user)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_proverit_yuzera"],
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(AdminStates.check_user)
async def process_check_user(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    try:
        target_id = int(message.text.strip())
    except ValueError:
        await message.answer(TEXTS['ru']["invalid_id"])
        return
    
    # Delete user's input message
    try:
        await message.delete()
    except:
        pass
    
    # Get user data
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT coins_balance, views_balance, author_balance, viewed_circles, viewed_authors, language, premium_tier, premium_until, "
            "ref_earned, invited_count, completed_count, is_author_approved, "
            "profile_photo, profile_desc, profile_gender, circle_price, dm_price, "
            "total_circles, total_likes, total_dislikes, profile_views, "
            "profile_purchases, dm_purchases, total_earned, pending_circles, "
            "first_name, username, referred_by, circles_watched, ref_notify, is_new "
            "FROM users WHERE user_id = ?",
            (target_id,)
        )
        user = await cursor.fetchone()
    
    if not user:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
        await bot.edit_message_text(chat_id=ADMIN_ID, message_id=admin_msg_id, text=TEXTS['ru']["user_not_found_admin"], reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    
    (coins_balance, views_balance, author_balance, viewed_circles, viewed_authors, language, premium_tier, premium_until,
     ref_earned, invited_count, completed_count, is_author_approved,
     profile_photo, profile_desc, profile_gender, circle_price, dm_price,
     total_circles, total_likes, total_dislikes, profile_views,
     profile_purchases, dm_purchases, total_earned, pending_circles,
     first_name, username, referred_by, circles_watched, ref_notify, is_new) = user
    
    # Get transaction stats
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT type, SUM(amount), SUM(amount_rub), COUNT(*) FROM transactions "
            "WHERE user_id = ? GROUP BY type",
            (target_id,)
        )
        tx_stats = await cursor.fetchall()
        
        cursor = await db.execute(
            "SELECT COUNT(*), COALESCE(SUM(likes), 0), COALESCE(SUM(dislikes), 0), COALESCE(SUM(views), 0), "
            "SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) "
            "FROM circles WHERE author_id = ?",
            (target_id,)
        )
        author_stats = await cursor.fetchone()
    
    if author_stats is None:
        author_stats = (0, 0, 0, 0, 0)
    else:
        # Ensure no None values in the tuple
        author_stats = tuple(v if v is not None else 0 for v in author_stats)
    
    # Compute finance stats from transactions
    total_topup_rub = 0
    total_premium_rub = 0
    total_ref_rub = 0
    for tx_type, amount_sum, amount_rub_sum, count in tx_stats:
        if tx_type == 'balance_topup':
            total_topup_rub = amount_rub_sum or 0
        elif tx_type == 'premium_purchase':
            total_premium_rub = amount_rub_sum or 0
        elif tx_type in ('ref_earning', 'ref_bonus'):
            total_ref_rub = amount_rub_sum or 0
    
    clickable_name = get_clickable_name(target_id, first_name or '', username)
    username_display = f"@{username}" if username else TEXTS[lang]["k_net"]
    premium_emoji, premium_text = format_premium(premium_until, 'ru', premium_tier)
    premium_line = f"{premium_text}" if premium_tier else TEXTS[lang]["k_b_net_b"]
    
    def fmt_row(label: str, value: str) -> str:
        return _adm_row(label, value)
    def fmt_section(title: str, rows: list) -> str:
        return _adm_sec(title, "", rows)
    # Balance section
    bal_rows = [
        fmt_row(TEXTS[lang]["k_monety"], f"{coins_balance:,} 🪙"),
        fmt_row(TEXTS[lang]["k_prosmotry_2"], f"{views_balance:,} 🎬"),
        fmt_row(TEXTS[lang]["k_avtorskiy_balans"], f"{author_balance:,.2f}₽"),
    ]
    sec_bal = fmt_section(TEXTS[lang]["k_balans"], bal_rows)
    
    # Activity section
    act_rows = [
        fmt_row(TEXTS[lang]["k_kruzhek_prosmotreno"], f"{viewed_circles:,}"),
        fmt_row(TEXTS[lang]["k_anket_prosmotreno"], f"{viewed_authors:,}"),
        fmt_row(TEXTS[lang]["k_kruzhek_zagruzheno"], f"{total_circles or 0:,}"),
        fmt_row(TEXTS[lang]["k_na_moderacii"], f"{pending_circles or 0:,}"),
        fmt_row(TEXTS[lang]["k_laykov"], f"{total_likes or 0:,}"),
        fmt_row(TEXTS[lang]["k_dizlaykov"], f"{total_dislikes or 0:,}"),
        fmt_row(TEXTS[lang]["k_profilya_prosmotreno"], f"{profile_views or 0:,}"),
        fmt_row(TEXTS[lang]["k_kupleno_profiley"], f"{profile_purchases or 0:,}"),
        fmt_row(TEXTS[lang]["k_kupleno_lichek"], f"{dm_purchases or 0:,}"),
        fmt_row(TEXTS[lang]["k_zarabotano"], f"{total_earned or 0:,} 🪙 ({(total_earned or 0)//2:,}₽)"),
    ]
    sec_act = fmt_section(TEXTS[lang]["k_aktivnost"], act_rows)
    
    # Referrals section
    ref_rows = [
        fmt_row(TEXTS[lang]["k_priglasheno"], f"{invited_count or 0:,}"),
        fmt_row(TEXTS[lang]["k_zavershili"], f"{completed_count or 0:,}"),
        fmt_row(TEXTS[lang]["k_zarabotano"], f"{ref_earned or 0:,} 🪙 ({ref_earned//2:,}₽)"),
    ]
    sec_ref = fmt_section(TEXTS[lang]["k_referaly"], ref_rows)
    
    # Finance section
    fin_rows = [
        fmt_row(TEXTS[lang]["k_popolneno"], f"{total_topup_rub:,}₽"),
        fmt_row(TEXTS[lang]["k_premium"], f"{total_premium_rub:,}₽"),
        fmt_row(TEXTS[lang]["k_ref_zarabotok"], f"{total_ref_rub:,}₽"),
    ]
    sec_fin = fmt_section(TEXTS[lang]["k_finansy"], fin_rows)
    
    # Author section
    is_author = is_author_approved
    author_text = ""
    if author_stats:
        circles_count, total_likes, total_dislikes, total_views, active_circles = author_stats
        auth_rows = [
            fmt_row(TEXTS[lang]["k_kruzhek"], f"{active_circles:,}"),
            fmt_row(TEXTS[lang]["k_laykov"], f"{total_likes or 0:,}"),
            fmt_row(TEXTS[lang]["k_dizlaykov"], f"{total_dislikes or 0:,}"),
            fmt_row(TEXTS[lang]["k_prosmotrov_2"], f"{total_views or 0:,}"),
        ]
        author_text = fmt_section(TEXTS[lang]["k_avtor"], auth_rows)
    
    # Profile section
    if is_author:
        gender_text = (TEXTS[lang]["k_devushka"] if profile_gender == "girl" else TEXTS[lang]["k_paren"] if profile_gender == "boy" else "—")
        circle_price_text = f"{circle_price:,} 🪙"
        dm_price_text = f"{dm_price:,} 🪙" if dm_price else TEXTS[lang]["k_ne_prodavat"]
    else:
        gender_text = TEXTS[lang]["k_net_profilya_avtora"]
        circle_price_text = TEXTS[lang]["k_net_profilya_avtora"]
        dm_price_text = TEXTS[lang]["k_net_profilya_avtora"]
    
    prof_rows = [
        fmt_row(TEXTS[lang]["k_imya"], clickable_name),
        fmt_row(TEXTS[lang]["k_yuzerneym"], username_display),
        fmt_row("ID:", f"<code>{target_id}</code>"),
        fmt_row(TEXTS[lang]["k_yazyk"], language),
        fmt_row(TEXTS[lang]["k_premium"], premium_line.replace("<b>", "").replace("</b>", "")),
        fmt_row(TEXTS[lang]["k_pol"], gender_text),
        fmt_row(TEXTS[lang]["k_cena_kruzhkov"], circle_price_text),
        fmt_row(TEXTS[lang]["k_cena_lichki"], dm_price_text),
    ]
    sec_prof = fmt_section(TEXTS[lang]["k_profil"], prof_rows)
    
    text = TEXTS[lang]["k_b_profil_polzovatelya"].format(p0=sec_prof, p1=sec_bal, p2=sec_act, p3=sec_ref, p4=sec_fin)
    if author_text:
        text = TEXTS[lang]["k_b_profil_polzovatelya_2"].format(p0=sec_prof, p1=sec_bal, p2=sec_act, p3=sec_ref, p4=sec_fin, p5=author_text)

    # Sponsor subscriptions stats (sponsors.db)
    try:
        st = await user_sponsor_stats("krug", target_id)
        subs_rows = [
            fmt_row(TEXTS[lang]["k_vsego"], f'{st["total"]:,}'),
            fmt_row(TEXTS[lang]["k_aktivnye"], f'{st["active"]:,}'),
            fmt_row(TEXTS[lang]["k_otpisok"], f'{st["unsubscribed"]:,}'),
            fmt_row(TEXTS[lang]["k_vernulis"], f'{st["returned"]:,}'),
            fmt_row(TEXTS[lang]["k_aktivnyh_shtrafov"], f'{st["active_penalties"]:,}'),
        ]
        subs_sec = fmt_section(TEXTS[lang]["k_sponsory"], subs_rows)
        svc = dict(st["by_source"])
        order = sorted(SERVICES, key=lambda s: -svc.get(s, 0)) + \
            sorted((s for s in svc if s not in SERVICES), key=lambda s: -svc[s])
        svc_rows = [
            fmt_row(SERVICES.get(src, {}).get("name", src.upper()), f'{svc.get(src, 0):,}')
            for src in order
        ]
        text += "\n\n" + subs_sec + "\n\n" + fmt_section(TEXTS[lang]["k_po_servisam"], svc_rows)
    except Exception:
        pass

    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_obnovit"]), callback_data=f"admin_check_{target_id}"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_tranzakcii"]), callback_data=f"admin_tx_{target_id}"))
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    # Edit the admin message in place
    try:
        await bot.edit_message_text(text, ADMIN_ID, admin_msg_id, reply_markup=kb.as_markup(), parse_mode='HTML')
    except Exception as e:
        # If edit fails (message deleted, not found, etc.), delete old if possible and send new
        try:
            await bot.delete_message(ADMIN_ID, admin_msg_id)
        except:
            pass
        sent_msg = await bot.send_message(ADMIN_ID, text, reply_markup=kb.as_markup(), parse_mode='HTML')
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET active_msg_id = ? WHERE user_id = ?", (sent_msg.message_id, ADMIN_ID))
            await db.commit()


@dp.callback_query(F.data == "admin_user_tx")
async def admin_user_tx_callback(callback_query: CallbackQuery, state: FSMContext):
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    await state.set_state(AdminStates.user_transactions)
    await state.update_data(admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
    
    await callback_query.message.edit_text(
        TEXTS[lang]["k_b_tranzakcii_yuzera"],
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(AdminStates.user_transactions)
async def process_user_transactions(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    # Delete user's input message
    try:
        await message.delete()
    except:
        pass
    
    try:
        target_id = int(message.text.strip())
    except ValueError:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
        await bot.edit_message_text(chat_id=ADMIN_ID, message_id=admin_msg_id, text=TEXTS['ru']["invalid_id"], reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT type, amount, amount_rub, bonus_amount, discount_percent, description, related_id, created_at "
            "FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
            (target_id,)
        )
        txs = await cursor.fetchall()
        
        cursor = await db.execute("SELECT first_name, username FROM users WHERE user_id = ?", (target_id,))
        user_info = await cursor.fetchone()
    
    if not txs:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
        await bot.edit_message_text(chat_id=ADMIN_ID, message_id=admin_msg_id, text=TEXTS['ru']["no_transactions"], reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    
    name = user_info[0] if user_info else str(target_id)
    username = f"@{user_info[1]}" if user_info and user_info[1] else ""
    
    text = TEXTS[lang]["k_b_p0_tranzakcii"].format(p0=EMOJI['purchases'], p1=name, p2=username, p3=target_id)
    
    type_emoji_map = {
        'balance_topup': EMOJI['buy'],
        'premium_purchase': EMOJI['fire2'],
        'circle_purchase': EMOJI['author'],
        'dm_purchase': EMOJI['dm_label'],
        'ref_earning': EMOJI['referral_title'],
        'ref_bonus': EMOJI['gift'],
        'author_withdraw': EMOJI['withdraw'],
    }
    
    for i, (tx_type, amount, amount_rub, bonus, discount, desc, related_id, created_at) in enumerate(txs):
        dt = datetime.fromisoformat(created_at).strftime('%d.%m %H:%M')
        
        type_emoji = type_emoji_map.get(tx_type, EMOJI['circle'])
        
        rub_text = f" ({amount_rub}₽)" if amount_rub else ""
        bonus_text = TEXTS[lang]["k_p0_bonus"].format(p0=bonus) if bonus else ""
        discount_text = f" -{discount}%" if discount else ""
        desc_text = f" — {desc}" if desc else ""
        
        prefix = "└" if i == len(txs) - 1 else "├"
        text += f"{prefix} {type_emoji} <b>{tx_type}</b>: {amount:,} {EMOJI['coin']}{rub_text}{bonus_text}{discount_text}{desc_text} [<code>{created_at}</code>]\n"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data=f"admin_check_{target_id}"))
    
    try:
        await bot.edit_message_text(text, ADMIN_ID, admin_msg_id, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    except Exception as e:
        try:
            await bot.delete_message(ADMIN_ID, admin_msg_id)
        except:
            pass
        sent_msg = await bot.send_message(ADMIN_ID, text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute("UPDATE users SET active_msg_id = ? WHERE user_id = ?", (sent_msg.message_id, ADMIN_ID))
            await db.commit()


@dp.callback_query(F.data.regexp(r"^admin_task_edit_"))
async def admin_task_edit_callback(callback_query: CallbackQuery, state: FSMContext):
    """Handle task edit button click - show field selection"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    task_id = callback_query.data.replace("admin_task_edit_", "")
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT task_id, category, display_name, name, target, reward_coins, reward_views, weight, enabled, description FROM task_configs WHERE task_id = ?",
            (task_id,)
        )
        task = await cursor.fetchone()
    
    if not task:
        await callback_query.answer(TEXTS[lang]["k_zadanie_ne_naydeno"], show_alert=True)
        return
    
    task_id, category, display_name, name, target, reward_coins, reward_views, weight, enabled, description = task
    name_display = display_name or name
    reward = f"{reward_coins}{EMOJI['coin']}" if reward_coins > 0 else f"{reward_views}{EMOJI['circle']}"
    status = TEXTS[lang]["k_vklyucheno"] if enabled else TEXTS[lang]["k_vyklyucheno"]
    cat_emoji = {"donation": "💎", "hard": "🔴", "medium": "🟡", "easy": "🟢"}
    
    text = (
        TEXTS[lang]["k_b_redaktirovanie_zadaniya"].format(p0=cat_emoji.get(category, '📋'), p1=category, p2=task_id, p3=name_display, p4=description or '—', p5=target, p6=reward, p7=weight, p8=status, p9=TEXTS['ru']['select_field_edit'])
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_p0_vkl_vykl"]).format(p0='🟢' if enabled else '🔴'), callback_data=f"admin_task_toggle_{task_id}", icon_custom_emoji_id="5774077015388852135"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_cel_p0"]).format(p0=target), callback_data=f"admin_task_field_{task_id}_target", icon_custom_emoji_id="5774077015388852135")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_monety_p0_2"]).format(p0=reward_coins), callback_data=f"admin_task_field_{task_id}_reward_coins", icon_custom_emoji_id="5197423762651226991"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_prosmotry_p0_2"]).format(p0=reward_views), callback_data=f"admin_task_field_{task_id}_reward_views", icon_custom_emoji_id="5778145208411624388")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_ves_p0"]).format(p0=weight), callback_data=f"admin_task_field_{task_id}_weight", icon_custom_emoji_id="5774077015388852135"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_kategoriya_p0"]).format(p0=category), callback_data=f"admin_task_field_{task_id}_category", icon_custom_emoji_id="5193191330079062069")
    )
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazvanie"]), callback_data=f"admin_task_field_{task_id}_display_name", icon_custom_emoji_id="5774077015388852135"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_opisanie_2"]), callback_data=f"admin_task_field_{task_id}_description", icon_custom_emoji_id="5774077015388852135")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_tasks_config", icon_custom_emoji_id="5346005218498749366"))
    
    await edit_active_message(callback_query.message, text, kb, parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.regexp(r"^admin_task_toggle_"))
async def admin_task_toggle_callback(callback_query: CallbackQuery):
    """Toggle task enabled/disabled"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    task_id = callback_query.data.replace("admin_task_toggle_", "")
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("SELECT enabled FROM task_configs WHERE task_id = ?", (task_id,))
        row = await cursor.fetchone()
        if not row:
            await callback_query.answer(TEXTS[lang]["k_zadanie_ne_naydeno"], show_alert=True)
            return
        new_enabled = 0 if row[0] else 1
        await db.execute(
            "UPDATE task_configs SET enabled = ?, updated_at = datetime('now') WHERE task_id = ?",
            (new_enabled, task_id)
        )
        await db.commit()
    
    await callback_query.answer(f"{TEXTS[lang]["k_vklyucheno_2"] if new_enabled else TEXTS[lang]["k_vyklyucheno_2"]}")
    # Refresh the edit screen
    fake_callback = type('obj', (object,), {'data': f'admin_task_edit_{task_id}', 'from_user': callback_query.from_user, 'message': callback_query.message})()
    await admin_task_edit_callback(fake_callback, None)


@dp.callback_query(F.data.regexp(r"^admin_task_field_"))
async def admin_task_field_callback(callback_query: CallbackQuery, state: FSMContext):
    """Handle field selection for editing"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    data = callback_query.data.replace("admin_task_field_", "")
    task_id, field = data.rsplit("_", 1)
    
    field_labels = {
        "target": TEXTS[lang]["k_cel_chislo"],
        "reward_coins": TEXTS[lang]["k_nagrada_v_monetah"],
        "reward_views": TEXTS[lang]["k_nagrada_v_prosmotrah"],
        "weight": TEXTS[lang]["k_ves_chislo_chem"],
        "category": TEXTS[lang]["k_kategoriya_donation_hard"],
        "display_name": TEXTS[lang]["k_otobrazhaemoe_nazvanie_tekst"],
        "description": TEXTS[lang]["k_opisanie_tekst"]
    }
    
    field_name = field_labels.get(field, field)
    
    await state.set_state(AdminStates.task_edit_field)
    await state.update_data(task_id=task_id, field=field, admin_msg_id=callback_query.message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data=f"admin_task_edit_{task_id}", icon_custom_emoji_id="5258236805890710909"))
    
    await edit_active_message(
        callback_query.message,
        TEXTS[lang]["k_b_p0_redaktirovanie"].format(p0=EMOJI['settings'], p1=task_id, p2=field_name),
        kb,
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(AdminStates.task_edit_field)
async def process_task_edit_value(message: Message, state: FSMContext):
    """Process new value for task field"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    data = await state.get_data()
    task_id = data.get('task_id')
    field = data.get('field')
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    # Delete user's input message
    try:
        await message.delete()
    except:
        pass
    
    value = message.text.strip()
    
    # Validate based on field
    try:
        if field in ("target", "reward_coins", "reward_views", "weight"):
            value = int(value)
            if value < 0:
                raise ValueError("Negative value")
        elif field == "category":
            if value not in ("donation", "hard", "medium", "easy"):
                raise ValueError("Invalid category")
    except ValueError:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data=f"admin_task_edit_{task_id}", icon_custom_emoji_id="5346005218498749366"))
        await bot.send_message(
            ADMIN_ID,
            TEXTS['ru']["invalid_field_value"].format(field=field),
            reply_markup=kb.as_markup(),
            parse_mode='HTML'
        )
        return
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            f"UPDATE task_configs SET {field} = ?, updated_at = datetime('now') WHERE task_id = ?",
            (value, task_id)
        )
        await db.commit()
    
    # Refresh the edit screen by calling the edit callback
    fake_callback = type('obj', (object,), {
        'data': f'admin_task_edit_{task_id}',
        'from_user': message.from_user,
        'message': type('obj', (object,), {'message_id': admin_msg_id})()
    })()
    await admin_task_edit_callback(fake_callback, state)


# ===== Own-спонсоры (управление по командам, как в miner.py) =====
OWN_CHANNELS = []

def _is_own_channel_id(value) -> bool:
    """True для числовых chat_id (канал/группа), False для ботов (@username)."""
    return own_core.is_channel_id(value)

async def init_own_sponsors_db():
    """Схемы общих БД own_sponsors.db + own_orders.db (ядро)."""
    await own_core.init_dbs()

async def load_own_sponsors():
    """Перечитывает список OWN-спонсоров из общей БД в кеш OWN_CHANNELS (ядро)."""
    global OWN_CHANNELS
    try:
        OWN_CHANNELS = [
            {"type": s.get("sponsor_type", "channel"), "title": s.get("name", ""),
             "url": s.get("url", ""), "chat_id": s.get("chat_id", ""),
             "check": s.get("check", True)}
            for s in await own_core.load_sponsors("krug")
        ]
    except Exception as e:
        print(f"load_own_sponsors error: {e}")

async def check_sponsors_subscribed(user_id: int) -> bool:
    """True, если подписан на все проверяемые (check_required=1) каналы.
    Боты/веб-аппы и спонсоры с check=0 засчитываются по доверию."""
    ok, _unsub = await own_core.check_subscriptions(bot, user_id, OWN_CHANNELS)
    return ok


async def get_unsubscribed_channels(user_id: int) -> list:
    """OWN-каналы, на которые пользователь НЕ подписан (ядро)."""
    return await own_core.get_unsubscribed(bot, user_id, OWN_CHANNELS)

@dp.message(Command("add"))
async def add_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(
            TEXTS[lang]["k_ispolzovanie_code_add"],
            parse_mode="HTML"
        )
        return
    url = parts[1].strip()
    title = TEXTS[lang]["k_klikni"]
    task_id = 0
    target = 0
    pos = []
    i = 2
    while i < len(parts):
        tok = parts[i]
        try:
            if tok == "--title" and i + 1 < len(parts):
                title = parts[i + 1]
                i += 2
                continue
            if tok == "--limit" and i + 1 < len(parts):
                target = int(parts[i + 1])
                i += 2
                continue
            if tok == "--task_id" and i + 1 < len(parts):
                task_id = int(parts[i + 1])
                i += 2
                continue
            if tok == "--target" and i + 1 < len(parts):
                target = int(parts[i + 1])
                i += 2
                continue
        except ValueError:
            await message.answer(TEXTS[lang]["k_nekorrektnoe_chislo_v"], parse_mode="HTML")
            return
        pos.append(tok)
        i += 1
    if target < 0 or task_id < 0:
        await message.answer(TEXTS[lang]["k_parametry_ne_mogut"], parse_mode="HTML")
        return
    chat_id_arg = pos[0].strip() if pos else ""
    lower = url.lower()
    path_no_query = url.split("?", 1)[0].rstrip("/")

    warn = ""
    if "startapp" in lower or path_no_query.endswith("/app"):
        # Веб-апп: открытие Mini App не создаёт чат с ботом, get_chat_member
        # его не видит — проверить переход нельзя, только по доверию (check=0).
        app_path = path_no_query[:-4] if path_no_query.endswith("/app") else path_no_query
        webapp_user = app_path.split("/")[-1].strip("@")
        sponsor_type, check_required = "webapp", 0
        chat_id = "@" + webapp_user if webapp_user else chat_id_arg
        warn = (TEXTS[lang]["k_b_veb_app"])
    else:
        username = path_no_query.rsplit("/", 1)[-1] if "/" in path_no_query else path_no_query
        username = username.strip("@")
        if username.startswith("+"):
            # Приватный инвайт: без chat_id проверить нельзя
            if _is_own_channel_id(chat_id_arg):
                sponsor_type, check_required, chat_id = "channel", 1, chat_id_arg
            else:
                sponsor_type, check_required, chat_id = "channel", 0, chat_id_arg
                warn = (TEXTS[lang]["k_privatnyy_invayt_bez"])
        else:
            chat_type = None
            resolved_chat_id = ""
            try:
                chat = await bot.get_chat("@" + username)
                chat_type = getattr(chat, "type", None)
                resolved_chat_id = str(getattr(chat, "id", ""))
            except Exception:
                chat_type = None
            if chat_type in ("channel", "group", "supergroup"):
                sponsor_type, check_required = "channel", 1
                chat_id = resolved_chat_id or chat_id_arg
                # Проверка: бот должен быть в администраторах канала/группы
                try:
                    bot_member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
                    if bot_member.status not in ("administrator", "creator"):
                        await message.answer(TEXTS[lang]["k_p0_bot_ne"].format(p0=EMOJI['check_close'], p1=chat_id), parse_mode="HTML")
                        return
                except Exception as e:
                    await message.answer(TEXTS[lang]["k_p0_ne_udalos_2"].format(p0=EMOJI['check_close'], p1=e), parse_mode="HTML")
                    return
            elif chat_type == "private":
                sponsor_type, check_required, chat_id = "bot", 0, "@" + username
                warn = TEXTS[lang]["k_p0_b_bot"].format(p0=EMOJI['author'])
            else:
                sponsor_type, check_required, chat_id = "bot", 0, "@" + username
                warn = (TEXTS[lang]["k_p0_ne_udalos"].format(p0=EMOJI['author']))

    await own_core.add_sponsor(sponsor_type, title, url, chat_id, check_required,
                               message.from_user.id, task_id, target)
    await load_own_sponsors()

    text = (
        TEXTS[lang]["k_p0_own_sponsor"].format(p0=EMOJI['check'], p1=sponsor_type, p2=url, p3=chat_id or '—', p4=TEXTS[lang]["k_vklyuchena"] if check_required else TEXTS[lang]["k_vyklyuchena_doverie"], p5=task_id, p6=target, p7=warn, p8=len(OWN_CHANNELS))
    )
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(Command("del"))
async def del_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(TEXTS[lang]["k_ispolzovanie_code_del"], parse_mode="HTML")
        return
    try:
        sid = int(parts[1])
    except Exception:
        await message.answer(TEXTS[lang]["k_nekorrektnyy_id"])
        return
    if not await own_core.sponsor_exists(sid):
        await message.answer(TEXTS[lang]["k_sponsor_p0_ne"].format(p0=sid))
        return
    await own_core.del_sponsor(sid)
    await load_own_sponsors()
    await message.answer(TEXTS[lang]["k_sponsor_p0_udalyon"].format(p0=sid, p1=len(OWN_CHANNELS)), parse_mode="HTML")


@dp.message(Command("off"))
async def off_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(TEXTS[lang]["k_ispolzovanie_code_off"], parse_mode="HTML")
        return
    try:
        sid = int(parts[1])
    except Exception:
        await message.answer(TEXTS[lang]["k_nekorrektnyy_id"])
        return
    if not await own_core.sponsor_exists(sid):
        await message.answer(TEXTS[lang]["k_sponsor_p0_ne"].format(p0=sid))
        return
    if len(parts) >= 3 and parts[2].strip().lower() in ("hearts", "miner", "krug"):
        bn = parts[2].strip().lower()
        await own_core.set_bot_disabled(sid, bn, True)
        await load_own_sponsors()
        await message.answer(TEXTS[lang]["k_own_off_bot"].format(p0=sid, p1=bn), parse_mode="HTML")
        return
    await own_core.set_sponsor_enabled(sid, 0)
    await load_own_sponsors()
    await message.answer(TEXTS[lang]["k_sponsor_p0_otklyuchyon"].format(p0=sid, p1=len(OWN_CHANNELS)), parse_mode="HTML")


@dp.message(Command("on"))
async def on_own_sponsor(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(TEXTS[lang]["k_ispolzovanie_code_on"], parse_mode="HTML")
        return
    try:
        sid = int(parts[1])
    except Exception:
        await message.answer(TEXTS[lang]["k_nekorrektnyy_id"])
        return
    if not await own_core.sponsor_exists(sid):
        await message.answer(TEXTS[lang]["k_sponsor_p0_ne"].format(p0=sid))
        return
    if len(parts) >= 3 and parts[2].strip().lower() in ("hearts", "miner", "krug"):
        bn = parts[2].strip().lower()
        await own_core.set_bot_disabled(sid, bn, False)
        await load_own_sponsors()
        await message.answer(TEXTS[lang]["k_own_on_bot"].format(p0=sid, p1=bn), parse_mode="HTML")
        return
    await own_core.set_sponsor_enabled(sid, 1)
    await load_own_sponsors()
    await message.answer(TEXTS[lang]["k_sponsor_p0_vklyuchyon"].format(p0=sid, p1=len(OWN_CHANNELS)), parse_mode="HTML")


@dp.message(Command("list_own"))
async def list_own_sponsors(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    rows = await own_core.list_sponsors()
    if not rows:
        await message.answer(TEXTS[lang]["k_own_sponsorov_poka"])
        return
    text = TEXTS[lang]["k_b_own_sponsory"]
    for s in rows:
        state = "🟢" if s["enabled"] else "⚪"
        line = f"{state} #{s['id']} [{s['type']}] check={'1' if s['check'] else '0'} {s['url']}"
        if s["chat_id"]:
            line += f" (<code>{s['chat_id']}</code>)"
        dis = sorted({b for b in (s.get("disabled_bots") or "").split(",") if b})
        if dis:
            line += " ⛔" + ",".join(dis)
        text += line + "\n"
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(Command("restore_all"))
async def restore_all_command(message: Message):
    """Admin command: /restore_all - re-upload all circles with missing file_id and refresh cached_file_id"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']

    status_msg = await message.answer(TEXTS['ru']["restoring_file_ids"].format(i=1, total=1, emoji_check=EMOJI['emoji_check']), parse_mode='HTML')

    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT id, author_id, filename, likes, dislikes FROM circles WHERE status = 1 AND (cached_file_id IS NULL OR cached_file_id = '')"
        )
        circles = await cursor.fetchall()

    if not circles:
        await status_msg.edit_text(TEXTS['ru']["all_circles_have_file_id"].format(emoji_check=EMOJI['emoji_check']), parse_mode='HTML')
        return

    total = len(circles)
    restored = 0
    failed = 0

    for i, (circle_id, author_id, filename, likes, dislikes) in enumerate(circles):
        try:
            filepath = f"C:/python/MilkGram/PROJECTS/krug/videos/{author_id}/{filename}"
            
            # Upload to admin chat to get new file_id
            sent = await bot.send_video_note(ADMIN_ID, video_note=FSInputFile(filepath))
            new_file_id = sent.video_note.file_id

            # Delete the temporary message
            try:
                await bot.delete_message(ADMIN_ID, sent.message_id)
            except:
                pass

            # Update cached_file_id in database
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute(
                    "UPDATE circles SET cached_file_id = ? WHERE id = ?",
                    (new_file_id, circle_id)
                )
                # Also update media_log_sent table to map new file_id to same hash
                cursor = await db.execute("SELECT video_hash FROM circles WHERE id = ?", (circle_id,))
                row = await cursor.fetchone()
                if row and row[0]:
                    video_hash = row[0]
                    # Update or insert media_log_sent with new file_id and hash
                    await db.execute(
                        "INSERT OR REPLACE INTO media_log_sent (file_id, file_hash) VALUES (?, ?)",
                        (new_file_id, video_hash)
                    )
                await db.commit()

            restored += 1

            # Update progress every 10 circles
            if (i + 1) % 10 == 0 or (i + 1) == total:
                await status_msg.edit_text(
                    TEXTS[lang]["k_b_p0_vosstanovlenie_2"].format(p0=EMOJI['check'], p1=i + 1, p2=total, p3=EMOJI['check'], p4=restored, p5=EMOJI['check_close'], p6=failed),
                    parse_mode='HTML'
                )

        except Exception as e:
            failed += 1
            print(f"Error restoring circle {circle_id}: {e}")

    await status_msg.edit_text(
        TEXTS[lang]["k_b_p0_vosstanovlenie"].format(p0=EMOJI['check'], p1=total, p2=EMOJI['check'], p3=restored, p4=EMOJI['check_close'], p5=failed),
        parse_mode='HTML'
    )


# ===== Promo codes commands =====

@dp.message(Command("add_promo"))
async def add_promo_command(message: Message):
    """Admin command: /add_promo {code} {type} {value} [max_uses] [days]"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    parts = message.text.split()
    if len(parts) < 4:
        await message.answer(
            TEXTS[lang]["k_b_ispolzovanie_b_3"],
            parse_mode="HTML"
        )
        return
    
    code = parts[1].strip().upper()
    ptype = parts[2].strip().lower()
    try:
        value = int(parts[3])
    except ValueError:
        await message.answer(TEXTS[lang]["k_b_oshibka_b"], parse_mode="HTML")
        return
    
    valid_types = ["coins", "views", "premium_days", "premium_tier"]
    if ptype not in valid_types:
        await message.answer(TEXTS[lang]["k_b_nevernyy_tip"].format(p0=', '.join(valid_types)), parse_mode="HTML")
        return
    
    if ptype == "premium_tier":
        if str(value).lower() not in ["lite", "premium", "max"]:
            await message.answer(TEXTS[lang]["k_b_nevernyy_tarif"], parse_mode="HTML")
            return
    
    max_uses = 1
    if len(parts) >= 5:
        try:
            max_uses = int(parts[4])
        except ValueError:
            await message.answer(TEXTS[lang]["k_b_oshibka_b_3"], parse_mode="HTML")
            return
    
    expires_at = None
    if len(parts) >= 6:
        try:
            days = int(parts[5])
            expires_at = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=days)).isoformat()
        except ValueError:
            await message.answer(TEXTS[lang]["k_b_oshibka_b_4"], parse_mode="HTML")
            return
    
    try:
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                """INSERT INTO promocodes (code, type, value, max_uses, used_count, expires_at, created_at, created_by)
                   VALUES (?, ?, ?, ?, 0, ?, datetime('now'), ?)""",
                (code, ptype, value, max_uses, expires_at, message.from_user.id)
            )
            await db.commit()
    except aiosqlite.IntegrityError:
        await message.answer(TEXTS[lang]["k_b_oshibka_b_2"], parse_mode="HTML")
        return
    
    await message.answer(
        TEXTS[lang]["k_b_p0_promokod"].format(p0=EMOJI['check'], p1=code, p2=ptype, p3=value, p4=max_uses, p5=(parts[5] + TEXTS[lang]["k_days_suffix"]) if len(parts) >= 6 else TEXTS[lang]["k_forever"]),
        parse_mode="HTML"
    )


@dp.message(Command("del_promo"))
async def del_promo_command(message: Message):
    """Admin command: /del_promo {code}"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(TEXTS[lang]["k_b_ispolzovanie_b_4"], parse_mode="HTML")
        return
    
    code = parts[1].strip().upper()
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute("DELETE FROM promocodes WHERE code = ?", (code,))
        await db.commit()
        if cursor.rowcount == 0:
            await message.answer(TEXTS['ru']["promo_not_found"], parse_mode="HTML")
            return
    
    await message.answer(f"<b>{EMOJI['check']} {TEXTS['ru']['promo_deleted'].format(code=code, emoji_check=EMOJI['emoji_check'])}</b>", parse_mode="HTML")


@dp.message(Command("list_promo"))
async def list_promo_command(message: Message):
    """Admin command: /list_promo"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    
    async with aiosqlite.connect(get_db_path()) as db:
        # Get all promocodes with activation stats from promo_activations
        cursor = await db.execute("""
            SELECT p.code, p.type, p.value, p.max_uses, p.used_count, p.expires_at, p.created_at,
                   COALESCE(pa.activation_count, 0) as total_activations
            FROM promocodes p
            LEFT JOIN (
                SELECT promo_code, COUNT(*) as activation_count
                FROM promo_activations
                GROUP BY promo_code
            ) pa ON pa.promo_code = p.code
            ORDER BY 
                CASE 
                    WHEN (p.max_uses = 0 OR p.used_count < p.max_uses) 
                         AND (p.expires_at IS NULL OR p.expires_at > ?) THEN 0 
                    ELSE 1 
                END,
                p.created_at DESC
            LIMIT 50
        """, (now_iso,))
        promocodes = await cursor.fetchall()
    
    if not promocodes:
        await message.answer(TEXTS['ru']["no_promos"], parse_mode="HTML")
        return
    
    text = TEXTS[lang]["k_b_promokody_b"]
    for code, ptype, value, max_uses, used, expires, created, total_activations in promocodes:
        is_active = (max_uses == 0 or used < max_uses) and (expires is None or expires > now_iso)
        status = "✅" if is_active else "❌"
        expires_text = expires if expires else TEXTS[lang]["k_bessrochno"]
        text += (
            TEXTS[lang]["k_code_p0_code"].format(p0=code, p1=ptype, p2=value, p3=max_uses, p4=used, p5=total_activations, p6=expires_text, p7=status)
        )
    
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(Command("promo"))
async def promo_command(message: Message):
    """User command: /promo {code} — redeem a promo code"""
    user_id = message.from_user.id
    lang = (await get_user_prefs(message.from_user.id))['language']
    parts = message.text.split()
    
    if len(parts) < 2:
        await message.answer(
            TEXTS[lang]["k_b_ispolzovanie_b_5"],
            parse_mode="HTML"
        )
        return
    
    code = parts[1].strip().upper()
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT code, type, value, max_uses, used_count, expires_at "
            "FROM promocodes WHERE code = ?",
            (code,)
        )
        promo = await cursor.fetchone()
    
    if not promo:
        await message.answer(TEXTS['ru']["promo_not_found"], parse_mode="HTML")
        return
    
    code, ptype, value, max_uses, used_count, expires_at = promo
    
    # Check if expired
    if expires_at and expires_at < datetime.now(timezone.utc).replace(tzinfo=None).isoformat():
        await message.answer(TEXTS['ru']["promo_expired"], parse_mode="HTML")
        return
    
    # Check max uses
    if max_uses > 0 and used_count >= max_uses:
        await message.answer(TEXTS['ru']["promo_exhausted"], parse_mode="HTML")
        return
    
    # Apply promo
    if ptype == "coins":
        await update_coins_balance(user_id, value)
        await credit_coins(user_id, value, "promo")
        reward_text = f"{value} {EMOJI['coin']}"
    elif ptype == "views":
        await update_views_balance(user_id, value)
        reward_text = f"{value} {EMOJI['circle']}"
    elif ptype == "premium_days":
        await add_premium_days(user_id, value)
        reward_text = TEXTS[lang]["k_premium_na_p0"].format(p0=value)
    elif ptype == "premium_tier":
        await set_premium_tier(user_id, value)
        reward_text = f"Premium {value.capitalize()}"
    else:
        await message.answer(TEXTS['ru']["unknown_promo_type"], parse_mode="HTML")
        return
    
    # Increment used count and record activation
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE promocodes SET used_count = used_count + 1 WHERE code = ?",
            (code,)
        )
        await db.execute(
            "INSERT OR IGNORE INTO promo_activations (promo_code, user_id, activated_at) VALUES (?, ?, datetime('now'))",
            (code, user_id)
        )
        await db.commit()
    
    await message.answer(
        TEXTS[lang]["k_b_p0_promokod_2"].format(p0=EMOJI['check'], p1=reward_text, p2=used_count + 1, p3=max_uses if max_uses > 0 else '∞'),
        parse_mode="HTML"
    )


# ===== Checks (чеки) commands =====

@dp.message(Command("create_check"))
async def create_check_command(message: Message, state: FSMContext):
    """Admin command: /create_check - starts FSM to create a check"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    await state.set_state(CheckStates.waiting_for_type)
    await state.update_data(admin_msg_id=message.message_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_monetki"]), callback_data="check_type_coins", icon_custom_emoji_id="5199552030615558774"),
        InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_prosmotry"]), callback_data="check_type_views", icon_custom_emoji_id="5258508428212445001")
    )
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))
    
    await message.answer(
        f"<b>{TEXTS[lang]['check_create_title']}</b>\n\n"
        f"{TEXTS[lang]['select_reward_type']}",
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )


@dp.callback_query(F.data.in_(["check_type_coins", "check_type_views"]))
async def process_check_type(callback_query: CallbackQuery, state: FSMContext):
    """Process check type selection"""
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer(TEXTS[lang]["k_net_dostupa"], show_alert=True)
        return
    lang = (await get_user_prefs(callback_query.from_user.id))['language']
    
    check_type = "coins" if callback_query.data == "check_type_coins" else "views"
    await state.update_data(check_type=check_type)
    await state.set_state(CheckStates.waiting_for_amount)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))
    
    unit = TEXTS[lang]["k_monetkah"] if check_type == "coins" else TEXTS[lang]["k_prosmotrah"]
    await callback_query.message.edit_text(
        f"<b>{TEXTS[lang]['check_create_title']}</b>\n\n"
        f"{TEXTS[lang]['enter_amount'].format(unit=unit)}",
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )
    await callback_query.answer()


@dp.message(CheckStates.waiting_for_amount)
async def process_check_amount(message: Message, state: FSMContext):
    """Process check amount input"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    try:
        amount = int(message.text.strip())
        if amount < 10 or amount > 10000:
            raise ValueError
    except ValueError:
        await message.delete()
        data = await state.get_data()
        admin_msg_id = data.get('admin_msg_id')
        if admin_msg_id:
            try:
                await message.bot.edit_message_text(
                    chat_id=ADMIN_ID,
                    message_id=admin_msg_id,
                    text=f"<b>{TEXTS[lang]['check_create_title']}</b>\n\n"
                    f"{TEXTS[lang]['invalid_amount']}",
                    parse_mode='HTML'
                )
            except:
                pass
        return
    
    await state.update_data(check_amount=amount)
    await state.set_state(CheckStates.waiting_for_max_uses)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_otmena"]), callback_data="close_message", icon_custom_emoji_id="5449503162849318231"))
    
    await message.delete()
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    if admin_msg_id:
        try:
            await message.bot.edit_message_text(
                chat_id=ADMIN_ID,
                message_id=admin_msg_id,
                text=f"<b>{TEXTS[lang]['check_create_max_uses_prompt']}</b>",
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
        except:
            pass


@dp.message(CheckStates.waiting_for_max_uses)
async def process_check_max_uses(message: Message, state: FSMContext):
    """Process check max uses input and create the check"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    try:
        max_uses = int(message.text.strip())
        if max_uses < 1 or max_uses > 100:
            raise ValueError
    except ValueError:
        await message.delete()
        data = await state.get_data()
        admin_msg_id = data.get('admin_msg_id')
        if admin_msg_id:
            try:
                await message.bot.edit_message_text(
                    chat_id=ADMIN_ID,
                    message_id=admin_msg_id,
                    text=f"<b>{TEXTS[lang]['check_create_title']}</b>\n\n"
                    f"{TEXTS[lang]['invalid_count']}",
                    parse_mode='HTML'
                )
            except:
                pass
        return
    
    data = await state.get_data()
    amount = data.get('check_amount')
    check_type = data.get('check_type', 'coins')
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    # Generate unique code
    code = secrets.token_urlsafe(8)[:12]
    
    # 24 hours expiry
    expires_at = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)).isoformat()
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO checks (code, type, amount, max_uses, used_count, expires_at, created_at, created_by)
               VALUES (?, ?, ?, ?, 0, ?, datetime('now'), ?)""",
            (code, check_type, amount, max_uses, expires_at, message.from_user.id)
        )
        await db.commit()
    
    check_link = f"https://t.me/{BOT_USERNAME}?start=check_{code}"
    
    reward_emoji = EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']
    reward_text = f"{amount} {reward_emoji}"
    
    await message.delete()
    
    if admin_msg_id:
        try:
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_cheki"]), callback_data="admin_checks", icon_custom_emoji_id="6032644646587338669"))
            kb.row(InlineKeyboardButton(text=_adm_btn(TEXTS[lang]["k_nazad"]), callback_data="admin_stats_menu", icon_custom_emoji_id="5346005218498749366"))
            
            type_text = TEXTS[lang]["k_monetki"] if check_type == "coins" else TEXTS[lang]["k_prosmotry"]
            await message.bot.edit_message_text(
                chat_id=ADMIN_ID,
                message_id=admin_msg_id,
                text=TEXTS[lang]["check_created_final"].format(
                    type_text=type_text,
                    reward_text=reward_text,
                    max_uses=max_uses,
                    check_link=check_link
                ),
                reply_markup=kb.as_markup(),
                parse_mode='HTML',
                disable_web_page_preview=True
            )
        except:
            pass


@dp.message(Command("list_checks"))
async def list_checks_command(message: Message):
    """Admin command: /list_checks - list all checks"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    
    async with aiosqlite.connect(get_db_path()) as db:
        cursor = await db.execute(
            "SELECT code, type, amount, max_uses, used_count, expires_at, created_at "
            "FROM checks ORDER BY created_at DESC LIMIT 50"
        )
        checks = await cursor.fetchall()
    
    if not checks:
        await message.answer(TEXTS['ru']["no_checks"].format(emoji_gift=EMOJI['gift']), parse_mode="HTML")
        return
    
    text = TEXTS[lang]["k_b_cheki_b"]
    for code, check_type, amount, max_uses, used, expires, created in checks:
        status = "✅" if used < max_uses and expires > datetime.now(timezone.utc).replace(tzinfo=None).isoformat() else "❌"
        expires_text = expires if expires else TEXTS[lang]["k_bessrochno"]
        reward_emoji = EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']
        text += (
            TEXTS[lang]["k_code_p0_code_2"].format(p0=code, p1='🪙' if check_type == 'coins' else '👁', p2=amount, p3=reward_emoji, p4=max_uses, p5=used, p6=expires_text, p7=status)
        )
    
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)


# ===== Media history log channel =====
MEDIA_LOG_LINK = "https://t.me/+4Uk0D2-SZ3kxMDMy"
MEDIA_LOG_CHAT_ID = -1004408345103
MEDIA_LOG_FILE = Path(__file__).parent / "data" / "media_log_channel.json"

async def get_media_log_chat_id() -> int:
    try:
        return json.loads(MEDIA_LOG_FILE.read_text(encoding="utf-8")).get("chat_id", MEDIA_LOG_CHAT_ID)
    except Exception:
        return MEDIA_LOG_CHAT_ID

async def save_media_log_chat_id(chat_id: int):
    # Hard guard: never save a channel other than the hardcoded log channel
    if chat_id != MEDIA_LOG_CHAT_ID:
        print(f"Media log save BLOCKED: {chat_id} != {MEDIA_LOG_CHAT_ID}")
        return
    try:
        MEDIA_LOG_FILE.parent.mkdir(exist_ok=True)
        MEDIA_LOG_FILE.write_text(json.dumps({"chat_id": chat_id}), encoding="utf-8")
        print(f"Media log channel saved: {chat_id}")
    except Exception as e:
        print(f"Media log save error: {e}")

async def log_user_media(message: Message):
    """Send user media to the log channel with a button linking to the sender (sends by file_id to preserve caption entities)"""
    try:
        chat_id = await get_media_log_chat_id()
        if not chat_id:
            return
        u = message.from_user
        url = f"https://t.me/{u.username}" if u.username else f"tg://user?id={u.id}"
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=u.full_name, url=url, style="success", icon_custom_emoji_id="6032693626394382504"))
        markup = kb.as_markup()

        # Get file_id from message
        file_id = None
        media_type = None
        if message.photo:
            file_id = message.photo[-1].file_id
            media_type = 'photo'
        elif message.video:
            file_id = message.video.file_id
            media_type = 'video'
        elif message.animation:
            file_id = message.animation.file_id
            media_type = 'animation'
        elif message.audio:
            file_id = message.audio.file_id
            media_type = 'audio'
        elif message.voice:
            file_id = message.voice.file_id
            media_type = 'voice'
        elif message.document:
            file_id = message.document.file_id
            media_type = 'document'
        elif message.video_note:
            file_id = message.video_note.file_id
            media_type = 'video_note'
        elif message.sticker:
            file_id = message.sticker.file_id
            media_type = 'sticker'
        
        if not file_id:
            return

        # Check for duplicate by file_id first
        async with aiosqlite.connect(get_db_path()) as db:
            cursor = await db.execute("SELECT 1 FROM media_log_sent WHERE file_id = ?", (file_id,))
            row = await cursor.fetchone()
        
        if row:
            # File_id already logged, skip
            return

        async def _send():
            if media_type == 'photo':
                await bot.send_photo(chat_id, file_id, caption=message.caption, caption_entities=message.caption_entities, reply_markup=markup)
            elif media_type == 'video':
                await bot.send_video(chat_id, file_id, caption=message.caption, caption_entities=message.caption_entities, reply_markup=markup)
            elif media_type == 'animation':
                await bot.send_animation(chat_id, file_id, caption=message.caption, caption_entities=message.caption_entities, reply_markup=markup)
            elif media_type == 'audio':
                await bot.send_audio(chat_id, file_id, caption=message.caption, caption_entities=message.caption_entities, reply_markup=markup)
            elif media_type == 'voice':
                await bot.send_voice(chat_id, file_id, caption=message.caption, caption_entities=message.caption_entities, reply_markup=markup)
            elif media_type == 'document':
                await bot.send_document(chat_id, file_id, caption=message.caption, caption_entities=message.caption_entities, reply_markup=markup)
            elif media_type == 'video_note':
                await bot.send_video_note(chat_id, file_id, reply_markup=markup)
            elif media_type == 'sticker':
                await bot.send_sticker(chat_id, file_id, reply_markup=markup)

        try:
            await _send()
            # Record in media_log_sent after successful send
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute(
                    "INSERT OR IGNORE INTO media_log_sent (file_id) VALUES (?)",
                    (file_id,)
                )
                await db.commit()
        except Exception as e:
            print(f"Media log send error: {e}")
            try:
                await bot.copy_message(chat_id, message.chat.id, message.message_id, reply_markup=markup)
            except Exception as e2:
                print(f"Media log copy error: {e2}")
                await bot.copy_message(chat_id, message.chat.id, message.message_id)
    except Exception as e:
        print(f"Media log error: {e}")

class MediaLogMiddleware(BaseMiddleware):
    """Logs all user media (photos, videos, gifs, circles, files) regardless of other handlers"""
    async def __call__(self, handler, event: Message, data: dict):
        if event.chat.type == "private" and event.from_user and not event.from_user.is_bot and \
           (event.photo or event.video or event.animation or event.video_note or event.voice or event.audio or event.document or event.sticker):
            await log_user_media(event)
        return await handler(event, data)


class LastActivityMiddleware(BaseMiddleware):
    """Updates last_activity timestamp for all user interactions (messages and callback queries)"""
    async def __call__(self, handler, event, data: dict):
        # Extract user from Update object (message, callback_query, etc.)
        user = None
        if hasattr(event, 'message') and event.message and event.message.from_user:
            user = event.message.from_user
        elif hasattr(event, 'callback_query') and event.callback_query and event.callback_query.from_user:
            user = event.callback_query.from_user
        elif hasattr(event, 'inline_query') and event.inline_query and event.inline_query.from_user:
            user = event.inline_query.from_user
        elif hasattr(event, 'chosen_inline_result') and event.chosen_inline_result and event.chosen_inline_result.from_user:
            user = event.chosen_inline_result.from_user
        
        if user and not user.is_bot:
            user_id = user.id
            now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
            async with aiosqlite.connect(get_db_path()) as db:
                await db.execute(
                    "UPDATE users SET last_activity = ? WHERE user_id = ?",
                    (now, user_id)
                )
                await db.commit()
        return await handler(event, data)

dp.message.outer_middleware(MediaLogMiddleware())
dp.update.outer_middleware(LastActivityMiddleware())

@dp.channel_post()
async def media_log_channel_post(post: Message):
    """Auto-learn the log channel id from any new post in it - ONLY for the correct log channel"""
    # Only auto-learn if it's the hardcoded MEDIA_LOG_CHAT_ID
    if post.chat.type == "channel" and post.chat.id == MEDIA_LOG_CHAT_ID and await get_media_log_chat_id() != post.chat.id:
        await save_media_log_chat_id(post.chat.id)

@dp.my_chat_member()
async def media_log_chat_member(event: ChatMemberUpdated):
    """Auto-learn the log channel id when the bot is added/promoted there - ONLY for the correct log channel"""
    if event.chat.type == "channel" and event.chat.id == MEDIA_LOG_CHAT_ID and await get_media_log_chat_id() != event.chat.id:
        await save_media_log_chat_id(event.chat.id)

@dp.message((F.forward_origin.chat.type == "channel") & (F.from_user.id == ADMIN_ID))
async def media_log_forward(message: Message):
    """Admin forwards a message from the log channel -> save its id (only if it's the correct log channel)"""
    chat = message.forward_origin.chat
    # Only save if it's the hardcoded log channel or already saved one
    current_id = await get_media_log_chat_id()
    if chat.id == MEDIA_LOG_CHAT_ID or chat.id == current_id:
        await save_media_log_chat_id(chat.id)
        await message.answer(TEXTS['ru']["log_channel_saved"].format(chat_id=chat.id))
    else:
        await message.answer(TEXTS['ru']["log_channel_error"].format(main_id=MEDIA_LOG_CHAT_ID, current_id=current_id, chat_id=chat.id))

@dp.message(Command("mediaid"))
async def mediaid_command(message: Message):
    """Admin: show media log channel setup status"""
    if message.from_user.id != ADMIN_ID:
        return
    lang = (await get_user_prefs(message.from_user.id))['language']
    cid = await get_media_log_chat_id()
    state_text = f"<code>{cid}</code>" if cid else TEXTS[lang]["k_ne_zadan"]
    await message.answer(
        TEXTS[lang]["k_b_log_media"].format(p0=state_text, p1=MEDIA_LOG_LINK)
    )


async def daily_snapshots_worker():
    """Take daily snapshots of key metrics for delta calculations in admin panel"""
    import time
    while True:
        try:
            now = datetime.now()
            # Run at 00:05 UTC every day
            next_run = (now + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
            wait_seconds = (next_run - now).total_seconds()
            await asyncio.sleep(wait_seconds)
            
            # Yesterday's date for snapshot
            yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
            
            async with aiosqlite.connect(get_db_path()) as db:
                # Offadd daily bonus: +5 просмотров каждому с активным отключением рекламы
                cursor = await db.execute(
                    "SELECT user_id FROM users WHERE offadd_until IS NOT NULL AND offadd_until > ?",
                    (datetime.now().isoformat(),))
                for (offadd_uid,) in await cursor.fetchall():
                    await db.execute(
                        "UPDATE users SET views_balance = views_balance + 5 WHERE user_id = ?",
                        (offadd_uid,))

                # Users metrics
                cursor = await db.execute("SELECT COUNT(*) FROM users")
                total_users = (await cursor.fetchone())[0]
                
                cursor = await db.execute("SELECT COUNT(*) FROM users WHERE circles_watched >= 1")
                active_users = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM users WHERE premium_until IS NOT NULL AND premium_until > datetime('now')")
                premium_users = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_author_approved = 1")
                authors = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_new = 1")
                bots = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM users WHERE circles_watched_today > 0")
                active_24h = (await cursor.fetchone())[0] or 0
                
                # Circles
                cursor = await db.execute("SELECT COUNT(*) FROM circles WHERE status = 1")
                active_circles = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM circles WHERE status IN (2, 3)")
                pending_circles = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT SUM(views) FROM circles WHERE status = 1")
                total_views = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT SUM(likes) FROM circles WHERE status = 1")
                total_likes = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT SUM(dislikes) FROM circles WHERE status = 1")
                total_dislikes = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM circle_views WHERE date(created_at) = date('now', '-1 day')")
                views_24h = (await cursor.fetchone())[0] or 0
                
                # Finance
                cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'balance_topup' AND date(created_at) = date('now', '-1 day')")
                topup_rub = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM transactions WHERE type = 'balance_topup' AND date(created_at) = date('now', '-1 day')")
                topup_count = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT SUM(amount_rub) FROM transactions WHERE type = 'author_withdraw' AND date(created_at) = date('now', '-1 day')")
                withdraw_rub = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT SUM(amount) FROM transactions WHERE type IN ('circle_purchase', 'dm_purchase') AND date(created_at) = date('now', '-1 day')")
                author_coins = (await cursor.fetchone())[0] or 0
                author_rub = author_coins / 2
                
                # Tasks
                cursor = await db.execute("SELECT COUNT(*) FROM daily_tasks WHERE date = date('now', '-1 day') AND json_array_length(completed_json) = 5")
                special_completed = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM daily_tasks WHERE date = date('now', '-1 day') AND json_array_length(completed_json) > 0")
                any_completed = (await cursor.fetchone())[0] or 0
                
                # Referrals
                cursor = await db.execute("SELECT SUM(invited_count) FROM users")
                total_invited = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT SUM(completed_count) FROM users")
                total_completed = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT SUM(ref_earned) FROM users")
                total_ref_earned = (await cursor.fetchone())[0] or 0
                
                # Sponsors (OWN) — счётчики из общей БД через ядро
                own_enabled, _own_disabled, _own_check_req = await own_core.sponsor_counts()

                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'own' AND action IN ('subscribed', 'issued') AND date(created_at, 'unixepoch') = date('now', '-1 day')")
                own_subs_24h = (await cursor.fetchone())[0] or 0

                cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE type = 'own' AND action IN ('subscribed', 'issued')")
                own_total_subs = (await cursor.fetchone())[0] or 0
                
                # Sponsors (PiarFlow)
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'piarflow' AND action IN ('subscribed', 'issued', 'completed') AND date(created_at, 'unixepoch') = date('now', '-1 day')")
                pf_subs_24h = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE type = 'piarflow' AND action IN ('subscribed', 'issued', 'completed')")
                pf_total_subs = (await cursor.fetchone())[0] or 0
                
                # All-time sponsor totals
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'own' AND action IN ('subscribed', 'issued')")
                own_subs_total = (await cursor.fetchone())[0] or 0
                cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE type = 'own' AND action IN ('subscribed', 'issued')")
                own_unique = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'piarflow' AND action IN ('subscribed', 'issued', 'completed')")
                pf_subs_total = (await cursor.fetchone())[0] or 0
                cursor = await db.execute("SELECT COUNT(DISTINCT user_id) FROM subscription_stats WHERE type = 'piarflow' AND action IN ('subscribed', 'issued', 'completed')")
                pf_unique = (await cursor.fetchone())[0] or 0
                
                # Task rewards (views/coins from tasks)
                cursor = await db.execute("SELECT SUM(amount), SUM(amount_rub) FROM transactions WHERE type = 'task_reward' AND date(created_at) = date('now', '-1 day')")
                task_views, task_coins = (await cursor.fetchone()) or (0, 0)
                if task_views is None: task_views = 0
                if task_coins is None: task_coins = 0
                
                # All-time task rewards
                cursor = await db.execute("SELECT SUM(amount), SUM(amount_rub) FROM transactions WHERE type = 'task_reward'")
                task_views_all, task_coins_all = (await cursor.fetchone()) or (0, 0)
                if task_views_all is None: task_views_all = 0
                if task_coins_all is None: task_coins_all = 0
                
                # Save all snapshots
                # OWN: own_total = subscribed+issued (never completed for OWN)
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'own' AND action IN ('subscribed', 'issued')")
                own_total = (await cursor.fetchone())[0] or 0
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'own' AND action = 'issued'")
                own_views_issued = (await cursor.fetchone())[0] or 0
                
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'piarflow' AND action IN ('subscribed', 'completed')")
                pf_subs_completed = (await cursor.fetchone())[0] or 0
                cursor = await db.execute("SELECT COUNT(*) FROM subscription_stats WHERE type = 'piarflow' AND action = 'issued'")
                pf_views_issued = (await cursor.fetchone())[0] or 0
                
                metrics = {
                    "total_users": total_users,
                    "active_users": active_users,
                    "premium_users": premium_users,
                    "authors": authors,
                    "bots": bots,
                    "active_24h": active_24h,
                    "active_circles": active_circles,
                    "pending_circles": pending_circles,
                    "total_views": total_views,
                    "total_likes": total_likes,
                    "total_dislikes": total_dislikes,
                    "views_24h": views_24h,
                    "topup_rub": topup_rub,
                    "topup_count": topup_count,
                    "withdraw_rub": withdraw_rub,
                    "author_rub": author_rub,
                    "special_completed": special_completed,
                    "any_completed": any_completed,
                    "total_invited": total_invited,
                    "total_completed": total_completed,
                    "total_ref_earned": total_ref_earned,
                    "own_enabled": own_enabled,
                    "own_subs_24h": own_subs_24h,
                    "own_total": own_total,
                    "own_unique": own_unique,
                    "own_views_issued": own_views_issued,
                    "pf_subs_24h": pf_subs_24h,
                    "pf_subs_completed": pf_subs_completed,
                    "pf_unique": pf_unique,
                    "pf_views_issued": pf_views_issued,
                    "tasks_completed": special_completed,
                    "tasks_started": any_completed,
                    "tasks_views_earned": task_views_all,
                    "tasks_coins_earned": task_coins_all,
                }
                
                for metric, value in metrics.items():
                    await db.execute(
                        "INSERT OR REPLACE INTO daily_snapshots (date, metric, value) VALUES (?, ?, ?)",
                        (yesterday, metric, value)
                    )
                await db.commit()
                
        except Exception as e:
            print(f"Daily snapshots worker error: {e}")
            await asyncio.sleep(60)


async def get_delta(metric: str, days_back: int = 1) -> tuple[str, float]:
    """Get delta string for a metric comparing today vs days_back ago.
    Returns (formatted_string, delta_percent)"""
    today = datetime.now().strftime("%Y-%m-%d")
    past_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    
    db = await aiosqlite.connect(get_db_path())
    try:
        cursor = await db.execute(
            "SELECT value FROM daily_snapshots WHERE date = ? AND metric = ?",
            (today, metric)
        )
        today_row = await cursor.fetchone()
        
        cursor = await db.execute(
            "SELECT value FROM daily_snapshots WHERE date = ? AND metric = ?",
            (past_date, metric)
        )
        past_row = await cursor.fetchone()
    finally:
        await db.close()
    
    today_val = today_row[0] if today_row else 0
    past_val = past_row[0] if past_row else 0
    
    if past_val == 0:
        return f"{today_val:,}", 0.0
    
    delta_pct = ((today_val - past_val) / past_val) * 100
    arrow = "▲" if delta_pct >= 0 else "▼"
    sign = "+" if delta_pct >= 0 else ""
    return f"{today_val:,}  {arrow} {sign}{delta_pct:.1f}% ({past_val:,})", delta_pct


async def get_health_indicator(metric: str, value: float) -> str:
    """Return health emoji based on metric value"""
    # Thresholds
    if metric == "referral_conversion":
        if value >= 5: return "🟢"
        elif value >= 2: return "🟡"
        return "🔴"
    elif metric == "pending_moderation":
        if value == 0: return "🟢"
        elif value <= 5: return "🟡"
        return "🔴"
    elif metric == "authors_no_payout":
        if value == 0: return "🟢"
        elif value <= 3: return "🟡"
        return "🔴"
    elif metric == "sponsor_ctr":
        if value >= 10: return "🟢"
        elif value >= 3: return "🟡"
        return "🔴"
    elif metric == "new_users_wow":
        if value >= 0: return "🟢"
        elif value >= -10: return "🟡"
        return "🔴"
    return "⚪"


async def on_startup():
    await sponsor_integration.startup()

    asyncio.create_task(sponsor_penalty_loop())
    asyncio.create_task(sponsor_verify_loop())
    # Reload own sponsors cache periodically
    async def own_sponsors_reload_loop():
        while True:
            await asyncio.sleep(60)
            await load_own_sponsors()
    asyncio.create_task(own_sponsors_reload_loop())
    # Daily snapshots for admin panel deltas
    asyncio.create_task(daily_snapshots_worker())
    asyncio.create_task(desc_i18n_warmup())


async def desc_i18n_warmup():
    """Pre-translate existing author descriptions so first opposite-language view is instant"""
    try:
        async with aiosqlite.connect(get_db_path()) as db:
            rows = await (await db.execute(
                "SELECT user_id, profile_desc FROM users WHERE is_author_approved = 1 AND profile_desc != ''")).fetchall()
        for uid, desc in rows:
            for lang in ('ru', 'en'):
                await get_translated_desc(uid, desc, lang)
            await asyncio.sleep(1)
    except Exception:
        pass


async def on_shutdown(dispatcher: Dispatcher):
    await sponsor_integration.shutdown()


# ========== SPONSORS INTEGRATION REPLACEMENTS ==========
# piarflow_request, get_piarflow_sponsors, get_piarflow_ad_sponsors, check_piarflow_subscriptions removed - use sponsor_integration instead

SPONSOR_SPLIT_TTL = 24 * 3600
SPONSOR_POOL_LIMIT = 10


async def _fetch_sponsor_pool(user_id: int, limit: int = SPONSOR_POOL_LIMIT) -> list:
    """Сырой пул спонсоров для сплита 60/40 (tab + ad)."""
    sponsors = await sponsor_integration.get_sponsors_for_user(user_id, user_id, limit, surface=None)
    # Convert Sponsor objects to dict format expected by existing code
    return [{"link": s.url, "title": s.title, "status": "subscribed", "id": s.ext_id, "price": s.reward, "source": s.source} for s in sponsors]


async def get_piarflow_split(user_id: int) -> dict:
    """Кэшированный сплит пула: {'tab': [60%], 'ad': [40%]}.
    Кэш в users.piarflow_sponsors_json + piarflow_sponsors_ts (TTL 24ч),
    сбрасывается при полной переподписке. Пустой пул не кэшируется."""
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute(
            "SELECT piarflow_sponsors_json, piarflow_sponsors_ts FROM users WHERE user_id=?",
            (user_id,))
        row = await cur.fetchone()
    cached = json.loads(row[0]) if row and row[0] else {}
    ts = int(row[1] or 0) if row else 0
    if (cached.get("tab") or cached.get("ad")) and ts and time.time() - ts < SPONSOR_SPLIT_TTL:
        return cached
    pool = await _fetch_sponsor_pool(user_id)
    if not pool:
        return {"tab": [], "ad": []}
    random.shuffle(pool)
    tab_count = max(1, int(len(pool) * 0.6))
    split = {"tab": pool[:tab_count], "ad": pool[tab_count:]}
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE users SET piarflow_sponsors_json=?, piarflow_sponsors_ts=? WHERE user_id=?",
            (json.dumps(split, ensure_ascii=False), int(time.time()), user_id))
        await db.commit()
    return split


_sponsor_prefetch_tasks: set = set()


def schedule_sponsor_prefetch(user_id: int):
    """Фоновый прогрев кэша спонсоров — ad/вкладка откроются без ожидания API."""
    if user_id in _sponsor_prefetch_tasks:
        return
    _sponsor_prefetch_tasks.add(user_id)

    async def _run():
        try:
            await get_piarflow_split(user_id)
        except Exception:
            pass
        finally:
            _sponsor_prefetch_tasks.discard(user_id)

    asyncio.create_task(_run())


SPONSOR_TAB_TARGET = 6
SPONSOR_TAB_MIN = 3
SPONSOR_AD_MIN = 2
SPONSOR_AD_TARGET = 4
SPONSOR_REFILL_COOLDOWN = 300


async def _dead_done_links(user_id: int) -> set:
    """Мёртвые (not_counted) и уже подтверждённые (subscribed/completed) ссылки юзера."""
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT sponsor_statuses FROM users WHERE user_id = ?", (user_id,))
        srow = await cur.fetchone()
        cur = await db.execute(
            "SELECT link FROM subscription_stats WHERE user_id = ? AND action IN ('subscribed','completed')",
            (user_id,))
        done_rows = await cur.fetchall()
    dead = {l for l, st in parse_json_dict(srow[0] if srow else '{}').items() if st == "not_counted"}
    dead |= {r[0] for r in done_rows}
    return dead


async def _rebalanced_split(user_id: int) -> tuple:
    """Живой сплит (tab, ad): мёртвые/подтверждённые ссылки выкидываются,
    tab и ad-резерв пополняются свежими выдачами ядра. Ad-спонсоры никогда
    не попадают во вкладку — резидентный запас только для ad-сообщений."""
    split = await get_piarflow_split(user_id)
    dead = await _dead_done_links(user_id)
    tab = [s for s in split.get("tab", []) if s.get("link") not in dead]
    ad = [s for s in split.get("ad", []) if s.get("link") not in dead]
    refill_ts = int(split.get("_refill_ts") or 0)
    if (len(tab) < SPONSOR_TAB_MIN or len(ad) < SPONSOR_AD_MIN) \
            and time.time() - refill_ts > SPONSOR_REFILL_COOLDOWN:
        have = {s.get("link") for s in tab + ad}
        need = (SPONSOR_TAB_TARGET - len(tab)) + (SPONSOR_AD_TARGET - len(ad)) + 2
        try:
            fresh = await _fetch_sponsor_pool(user_id, max(need, 4))
        except Exception:
            fresh = []
        fresh = [s for s in fresh if s.get("link") not in dead and s.get("link") not in have]
        while len(ad) < SPONSOR_AD_MIN and fresh:
            ad.append(fresh.pop(0))
        while len(tab) < SPONSOR_TAB_TARGET and fresh:
            tab.append(fresh.pop(0))
        while len(ad) < SPONSOR_AD_TARGET and fresh:
            ad.append(fresh.pop(0))
        async with aiosqlite.connect(get_db_path()) as db:
            await db.execute(
                "UPDATE users SET piarflow_sponsors_json=?, piarflow_sponsors_ts=? WHERE user_id=?",
                (json.dumps({"tab": tab, "ad": ad, "_refill_ts": int(time.time())},
                            ensure_ascii=False), int(time.time()), user_id))
            await db.commit()
    return tab, ad


async def get_piarflow_sponsors(user_id: int) -> list:
    """Спонсоры для вкладки «Спонсоры» — tab-часть живого сплита."""
    return (await _rebalanced_split(user_id))[0]


async def get_piarflow_ad_sponsors(user_id: int) -> list:
    """Спонсоры для ad-сообщения после 3 кружков — зарезервированная ad-часть."""
    return (await _rebalanced_split(user_id))[1]


async def get_ad_sponsors_filtered(user_id: int) -> list:
    """Ad sponsors minus dead (not_counted) and already-confirmed links — same filter as show_ad_message."""
    sponsors = await get_piarflow_ad_sponsors(user_id)
    if not sponsors:
        return sponsors
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT sponsor_statuses FROM users WHERE user_id = ?", (user_id,))
        srow = await cur.fetchone()
        cur = await db.execute(
            "SELECT link FROM subscription_stats WHERE user_id = ? AND action IN ('subscribed','completed')",
            (user_id,))
        done_rows = await cur.fetchall()
    dead = {l for l, st in parse_json_dict(srow[0] if srow else '{}').items() if st == "not_counted"}
    dead |= {r[0] for r in done_rows}
    return [s for s in sponsors if s.get("link", "") not in dead] if dead else sponsors


async def check_piarflow_subscriptions(user_id: int, links: list) -> list:
    """Wrapper for backward compatibility - use sponsor_integration instead."""
    if not links:
        return []
    statuses = await sponsor_integration.check_user_subscriptions(user_id, links)
    return [{"link": url, "status": status} for url, status in statuses.items()]


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands([BotCommand(command="start", description="Start Bot")])
    await init_db()
    await init_own_sponsors_db()
    await load_own_sponsors()
    await on_startup()
    asyncio.create_task(payments_worker())
    try:
        await dp.start_polling(bot)
    finally:
        await on_shutdown(dp)


if __name__ == "__main__":
    asyncio.run(main())